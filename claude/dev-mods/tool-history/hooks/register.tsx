import { atom, read, update } from "claude-code";
import type { EngineInterface, Register } from "claude-code";

import type {
  AgentMessageRecord,
  ToolCallRecord,
  ToolHistoryTab
} from "../types";

const PANE = "tool-history";
const DOCK_MAX_COLUMNS = 1000;
const OUTPUT_DIR = "/tmp/tool-history";
const calls = atom({ plugin: "tool-history", key: "calls" } as const, []);
const messages = atom({ plugin: "tool-history", key: "messages" } as const, []);
const isOpen = atom({ plugin: "tool-history", key: "isOpen" } as const, false);
// why: the session starts collapsed so the band shows the reopen button
// without the pane taking dock space until it is clicked.
const isCollapsed = atom(
  { plugin: "tool-history", key: "isCollapsed" } as const,
  true
);
const activeTab = atom(
  { plugin: "tool-history", key: "activeTab" } as const,
  "calls" as ToolHistoryTab
);
// why: full, untruncated results keyed by tool_use_id, so the pane can write
// them out on click without re-running the tool or growing `calls` itself.
const fullResults = atom(
  { plugin: "tool-history", key: "fullResults" } as const,
  {} as Record<string, string>
);
// why: `calls` keeps only the last 200 records with truncated summaries, so
// the diff tab keeps its own full list of every file the session edited.
const editedFiles = atom(
  { plugin: "tool-history", key: "editedFiles" } as const,
  [] as string[]
);
// why: passive auto-scroll (new tool call/message) should not yank the
// window back down once the person has scrolled up to read something.
const isAtBottom = atom(
  { plugin: "tool-history", key: "isAtBottom" } as const,
  true
);

/**
 * Builds a one-line summary of a tool call's arguments for display in the pane.
 * @param e - The tool.call event, carrying `tool` and that tool's own args spread on it.
 * @returns A short string describing the call, or empty string if there is nothing notable to show.
 */
const SUMMARY_CHARS_SHOWN = 300;

function summarize(e: Record<string, unknown>): string {
  const raw =
    (typeof e.command === "string" && e.command) ||
    (typeof e.file_path === "string" && e.file_path) ||
    (typeof e.pattern === "string" && e.pattern) ||
    (typeof e.url === "string" && e.url) ||
    (typeof e.query === "string" && e.query) ||
    (typeof e.description === "string" && e.description) ||
    "";
  if (!raw) return raw;
  const oneLine = raw.replace(/\s+/g, " ").trim();
  return oneLine.length <= SUMMARY_CHARS_SHOWN
    ? oneLine
    : `${oneLine.slice(0, SUMMARY_CHARS_SHOWN)}…`;
}

/**
 * Formats a tool call's run time for its card header.
 * @param ms - Elapsed milliseconds between the call starting and its result.
 * @returns "40ms" under a second, else seconds with one decimal ("2.3s").
 */
function formatDuration(ms: number): string {
  return ms < 1000 ? `${Math.round(ms)}ms` : `${(ms / 1000).toFixed(1)}s`;
}

/**
 * Formats a tool result's size for its card header.
 * @param bytes - UTF-8 byte length of the raw result text.
 * @returns "512B", "2.0KB", "3.0MB" or "1.2GB" (1024-based).
 */
function formatSize(bytes: number): string {
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (bytes >= 1024 && i < units.length - 1) {
    bytes /= 1024;
    i++;
  }
  return i === 0 ? `${bytes}B` : `${bytes.toFixed(1)}${units[i]}`;
}

const RESULT_LINES_SHOWN = 4;
// why: engine's ui.render chokes past ~100k chars in one draw (observed crash)
const RESULT_CHARS_SHOWN = 2000;
// why: per-card caps don't bound the sum; 200 cards still pass ~100k per draw.
const PANE_CHARS_BUDGET = 80000;
// invariant: below PANE_CHARS_BUDGET so one huge message never hides itself.
const MESSAGE_CHARS_SHOWN = 20000;

function trimMessage(text: string): string {
  return text.length <= MESSAGE_CHARS_SHOWN
    ? text
    : `${text.slice(0, MESSAGE_CHARS_SHOWN)}… +${text.length - MESSAGE_CHARS_SHOWN} chars`;
}

/**
 * Resolves a human-readable label for the agent loop a tool call ran in.
 * @param $ - The engine interface, used to list known agents.
 * @param agentId - The loop's agent id, or undefined for the main loop.
 * @returns "Main" for the main loop, or the agent's name/type/id.
 */
async function resolveAgentLabel(
  $: EngineInterface,
  agentId: string | undefined
): Promise<string> {
  if (!agentId) return "Main";
  const agents = await $.agent.list();
  const info = agents.find((a) => a.id === agentId);
  if (!info) return agentId;
  return info.name ?? info.type ?? info.description ?? agentId;
}

// why: unfiltered ANSI/control bytes (e.g. from MCP console-log tools) can
// throw while the pane draws, which makes the engine render it empty.
// eslint-disable-next-line no-control-regex
const ANSI_AND_CONTROL = /\x1b\[[0-9;]*[a-zA-Z]|[\x00-\x08\x0b\x0c\x0e-\x1f]/g;

/**
 * Trims a tool result's text down to the first few lines for pane display.
 * @param text - The raw result text, or undefined when the call produced none.
 * @returns The trimmed text, or undefined when there was nothing to show.
 */
function trimResult(text: string | undefined): string | undefined {
  if (!text) return undefined;
  const clean = text.replace(ANSI_AND_CONTROL, "");
  const lines = clean.split("\n");
  const byLines =
    lines.length <= RESULT_LINES_SHOWN
      ? clean
      : [
          ...lines.slice(0, RESULT_LINES_SHOWN),
          `… +${lines.length - RESULT_LINES_SHOWN} lines`
        ].join("\n");
  if (byLines.length <= RESULT_CHARS_SHOWN) return byLines;
  return `${byLines.slice(0, RESULT_CHARS_SHOWN)}… +${byLines.length - RESULT_CHARS_SHOWN} chars`;
}

// invariant: result written to disk first — OS handler opens a file path, not stdin/stdout
async function openFullResult(
  $: EngineInterface,
  call: ToolCallRecord
): Promise<void> {
  const map = await read($, fullResults);
  const text = map[call.id];
  if (!text) return;
  const path = `${OUTPUT_DIR}/${call.id}.md`;
  const doc = [
    `# ${call.tool}`,
    "",
    "## Command",
    "",
    "```",
    call.summary || "(no arguments)",
    "```",
    "",
    "## Result",
    "",
    "```",
    text,
    "```"
  ].join("\n");
  await $.fs.write(path, doc);
  // why: no platform-detection API is exposed to plugins; try both openers.
  await $.process
    .run(["xdg-open", path])
    .catch(() => $.process.run(["open", path]))
    .catch(() => {});
}

const EDIT_TOOLS = new Set(["Edit", "Write", "MultiEdit", "NotebookEdit"]);
type FileDiff = {
  file: string;
  cwd: string;
  label: string;
  added: number;
  removed: number;
  isNew: boolean;
  isDeleted: boolean;
  isBinary: boolean;
  isGone: boolean;
  error: string;
};

// hazard: each file costs two git runs per render; a repo with hundreds of
// changed or unignored files would stall the pane, so the list is capped.
const MAX_DIFF_FILES = 50;

/**
 * Lists every file the session directory's git repo has changed against HEAD
 * (staged, unstaged, deleted) plus its untracked, unignored files.
 * @param $ - The engine interface, used to run git in the session directory.
 * @returns The repo root and absolute paths; no paths outside a repo or when
 *          git fails.
 */
async function listRepoChanges(
  $: EngineInterface
): Promise<{ root: string; paths: string[] }> {
  const git = (args: string[]) =>
    $.process.run(["git", ...args]).catch(() => undefined);
  const top = await git(["rev-parse", "--show-toplevel"]);
  if (top?.exitCode !== 0) return { root: "", paths: [] };
  const root = top.stdout.trim();
  const lists = await Promise.all([
    // why: diff.relative=true would print cwd-relative paths, and rename
    // detection would hide a moved file's old path.
    git(["diff", "HEAD", "--name-only", "--no-relative", "--no-renames", "-z"]),
    git(["ls-files", "--others", "--exclude-standard", "--full-name", "-z"])
  ]);
  const paths = lists
    .flatMap((res) => (res?.exitCode === 0 ? res.stdout.split("\0") : []))
    .filter(Boolean)
    .map((path) => `${root}/${path}`);
  return { root, paths };
}

/**
 * Counts changed lines (`git diff --numstat`) for every file the session
 * edited, plus the session repo's changed and untracked files, against git
 * HEAD. Untracked or out-of-repo files count against /dev/null.
 * @param $ - The engine interface, used to read state and run git.
 * @returns One entry per file with changes, labeled with its parent dir and
 *          name (`…/dir/name`); shorter paths stay as they are.
 */
async function buildSessionDiff($: EngineInterface): Promise<FileDiff[]> {
  // why: Bash edits never reach editedFiles; the repo's own change list
  // catches them (and changes made before the session).
  const repo = await listRepoChanges($);
  const repoPaths = new Set(repo.paths);
  const files = [
    ...new Set([...(await read($, editedFiles)), ...repo.paths])
  ].slice(0, MAX_DIFF_FILES);
  const parts = await Promise.all(
    files.map(async (file): Promise<FileDiff | undefined> => {
      // why: a nested repo (its own .git) under the session repo would
      // otherwise own files the session repo listed.
      const cwd = repoPaths.has(file)
        ? repo.root
        : file.slice(0, file.lastIndexOf("/")) || "/";
      const git = (args: string[]) =>
        $.process.run(["git", ...args], { cwd }).catch(() => undefined);
      const full =
        repo.root && file.startsWith(`${repo.root}/`)
          ? file.slice(repo.root.length + 1)
          : file;
      // why: deep paths overflow the dock; parent dir + name is usually enough.
      const label = full.replace(/^.+\/([^/]+\/[^/]+)$/, "…/$1");
      const base = {
        file,
        cwd,
        label,
        added: 0,
        removed: 0,
        isNew: false,
        isDeleted: false,
        isBinary: false,
        isGone: false,
        error: ""
      };
      const tracked = await git(["ls-files", "--error-unmatch", "--", file]);
      const isTracked = tracked?.exitCode === 0;
      const exists = await $.fs.exists(file);
      // why: git has no old content for an untracked file that is gone, so
      // `--no-index` only errors; say it was removed instead.
      if (!isTracked && !exists) return { ...base, isGone: true };
      const range = isTracked
        ? ["HEAD", "--", file]
        : ["--no-index", "--", "/dev/null", file];
      const res = await git(["diff", "--numstat", ...range]);
      const stdout = res?.stdout.trim() ?? "";
      // why: a failed diff (repo with no HEAD yet) shows git's error, not nothing.
      if (!stdout) {
        const error = res?.stderr.trim() ?? "";
        return error ? { ...base, error } : undefined;
      }
      const [added, removed] = stdout.split("\t");
      return {
        ...base,
        added: Number(added) || 0,
        removed: Number(removed) || 0,
        isNew: !isTracked,
        isDeleted: isTracked && !exists,
        isBinary: added === "-"
      };
    })
  );
  return parts.filter((part): part is FileDiff => part !== undefined);
}

/**
 * Opens one file's diff in VS Code (`code --diff`): its HEAD version on the
 * left, the file now on the right. Sides git or the disk lack (untracked,
 * deleted) open as empty files.
 * @param $ - The engine interface, used to run git and write temp files.
 * @param diff - The file and the git cwd its diff ran in.
 */
async function openDiffInVscode(
  $: EngineInterface,
  { file, cwd }: FileDiff
): Promise<void> {
  const flat = file.replaceAll("/", "_");
  // why: `HEAD:./x` resolves against cwd, which may be the repo root or the
  // file's own directory.
  const spec = file.startsWith(`${cwd}/`)
    ? `./${file.slice(cwd.length + 1)}`
    : file;
  const head = await $.process
    .run(["git", "show", `HEAD:${spec}`], { cwd })
    .catch(() => undefined);
  const left = `${OUTPUT_DIR}/HEAD${flat}`;
  await $.fs.write(left, head?.exitCode === 0 ? head.stdout : "");
  let right = file;
  if (!(await $.fs.exists(file))) {
    right = `${OUTPUT_DIR}/deleted${flat}`;
    await $.fs.write(right, "");
  }
  await $.process.run(["code", "--diff", left, right]).catch(() => {});
}

// why: fire-and-forget; with no surface attached the scroll rejects, and an
// unhandled rejection there must not fail the hook that asked for it.
function scrollToEnd($: EngineInterface) {
  $.ui.scroll({ to: "end", in: PANE }).catch(() => {});
}

// why: with another plugin wrapping AbovePrompt (router), two band renders can
// settle out of order and the terminal keeps the stale tree's button handles;
// nothing redraws the band mid-turn, so presses die until the turn ends.
// ponytail: blind 100ms re-render per press; drop once the engine orders renders.
const BAND_HEAL_MS = 100;
function healBand($: EngineInterface) {
  $.clock.after(BAND_HEAL_MS, () => {
    $.ui.invalidate("ui.render");
  });
}

const onBand =
  ($: EngineInterface, act: () => Promise<void> | void) => async () => {
    await act();
    healBand($);
  };

// why: module variables, not atoms: a question never outlives a mod reload.
let pendingAsks = 0;
let reopenAfterAsk = false;

// why: the dock never narrows below 24 columns, so collapsing closes the pane
// outright and leaves the reopen button in the band above the prompt.
async function setCollapsed($: EngineInterface, collapsed: boolean) {
  // invariant: any toggle (press, command, /clear) outranks the reopen a
  // pending question booked; the question hook books it after this runs.
  reopenAfterAsk = false;
  await update($, isCollapsed, () => collapsed);
  await update($, isOpen, () => !collapsed);
  if (collapsed) {
    await $.ui.close({ id: PANE });
    return;
  }
  // why: the engine clamps the dock to 45% of the terminal, so asking for
  // more than any screen has opens it at that maximum.
  await $.ui.open({ id: PANE, title: "Tool calls", columns: DOCK_MAX_COLUMNS });
  scrollToEnd($);
}

const findPane = async ($: EngineInterface) =>
  (await $.ui.panes()).find((pane) => pane.id === PANE);

/**
 * Collapses the pane when a question starts, if it is up.
 * @param $ - The engine interface.
 */
async function minimizeForAsk($: EngineInterface): Promise<void> {
  // why: the pane's own close mark leaves `isOpen` true; the engine's list is
  // what tells a pane the person already closed.
  if (!(await findPane($))) return;
  await setCollapsed($, true);
  reopenAfterAsk = true;
}

/**
 * Reopens the pane a question collapsed, once no question is pending.
 * @param $ - The engine interface.
 */
async function restoreAfterAsk($: EngineInterface): Promise<void> {
  if (pendingAsks > 0 || !reopenAfterAsk) return;
  await setCollapsed($, false);
  // why: reopened by a hook, not a press, a pane on a narrow terminal waits
  // undrawn; collapse again so the band keeps the expand button.
  if (!(await findPane($))?.isPlaced) await setCollapsed($, true);
}

export const register: Register = (on) => {
  on("session.start", async ($, e, next) => {
    await $.command.register({
      name: "tool-history",
      description: "Toggle the tool calls pane for this session"
    });
    scrollToEnd($);

    return next(e);
  });

  // why: `/clear` keeps the process (and these atoms) alive and fires no
  // session.start, so the new session would inherit an open pane.
  on("session.end", async ($, e, next) => {
    if (e.reason === "clear") await setCollapsed($, true);
    return next(e);
  });

  on("command.run", { command: "tool-history" }, async ($) => {
    const open = await read($, isOpen);
    await setCollapsed($, open);
    return {
      text: open ? "Tool calls pane closed." : "Tool calls pane opened."
    };
  });

  on(
    "ui.scroll",
    { component: "Pane", requestId: PANE },
    async ($, e, next) => {
      const maxOffset = Math.max(0, e.contentRows - e.bodyRows);
      await update($, isAtBottom, () => e.offset >= maxOffset);
      return next(e);
    }
  );

  on("tool.call", { tool: "AskUserQuestion" }, async ($, e, next) => {
    pendingAsks++;
    try {
      // why: a pane that fails to close or open must not cost the question.
      await minimizeForAsk($).catch(() => {});
      return await next(e);
    } finally {
      pendingAsks--;
      await restoreAfterAsk($).catch(() => {});
    }
  });

  on("tool.call", async ($, e, next) => {
    const record: ToolCallRecord = {
      id: e.tool_use_id,
      tool: e.tool,
      summary: summarize(e as unknown as Record<string, unknown>),
      isDone: false,
      agentId: e.agentId,
      agentLabel: await resolveAgentLabel($, e.agentId),
      at: Date.now()
    };
    await update($, calls, (list) => [...list, record].slice(-200));
    const startedAt = await $.clock.now();
    const args = e as unknown as Record<string, unknown>;
    if (e.tool === "Agent" && typeof args.prompt === "string") {
      const delegation: AgentMessageRecord = {
        id: `agent-call-${e.tool_use_id}`,
        kind: "agent",
        text: `**${args.subagent_type ?? "agent"}** — ${args.description ?? ""}\n\n${args.prompt}`,
        agentId: e.agentId,
        agentLabel: record.agentLabel,
        at: record.at
      };
      await update($, messages, (list) => [...list, delegation].slice(-200));
    }
    const ran = await next(e);
    const durationMs = (await $.clock.now()) - startedAt;
    const rawText = "text" in ran ? ran.text : undefined;
    const resultText = trimResult(rawText);
    const isError = "isError" in ran ? ran.isError : undefined;
    const editedPath = args.file_path ?? args.notebook_path;
    if (EDIT_TOOLS.has(e.tool) && !isError && typeof editedPath === "string") {
      await update($, editedFiles, (list) =>
        list.includes(editedPath) ? list : [...list, editedPath]
      );
    }
    const sizeBytes = rawText
      ? new TextEncoder().encode(rawText).length
      : undefined;
    let trimmed: ToolCallRecord[] = [];
    await update($, calls, (list) => {
      trimmed = list.map((one) =>
        one.id === record.id
          ? { ...one, isDone: true, resultText, isError, durationMs, sizeBytes }
          : one
      );
      return trimmed;
    });
    if (rawText) {
      const liveIds = new Set(trimmed.map((one) => one.id));
      await update($, fullResults, (map) => {
        const nextMap: Record<string, string> = { [record.id]: rawText };
        for (const [id, text] of Object.entries(map)) {
          if (liveIds.has(id)) nextMap[id] = text;
        }
        return nextMap;
      });
    }

    if ((await read($, isOpen)) && (await read($, isAtBottom))) {
      scrollToEnd($);
    }

    return ran;
  });

  on("prompt.submit", async ($, e, next) => {
    if (!e.isMeta) {
      const record: AgentMessageRecord = {
        id: `user-${Date.now()}-${Math.random().toString(36).slice(2)}`,
        kind: "user",
        text: e.text,
        agentLabel: "Main",
        at: Date.now()
      };
      await update($, messages, (list) => [...list, record].slice(-200));
    }
    return next(e);
  });

  on("turn.step", async function* ($, e, next) {
    const agentLabel = await resolveAgentLabel($, e.agentId);
    const buffers = new Map<
      number,
      { kind: "text" | "thinking"; text: string; at: number }
    >();

    const stream = next(e);
    for await (const chunk of stream) {
      if (chunk.kind === "text" || chunk.kind === "thinking") {
        const buf = buffers.get(chunk.index);
        if (buf && buf.kind === chunk.kind) buf.text += chunk.text;
        // why: tools run mid-stream; stamping at step end would sort the
        // text after the calls it introduced in the all tab.
        else
          buffers.set(chunk.index, {
            kind: chunk.kind,
            text: chunk.text,
            at: Date.now()
          });
      }
      yield chunk;
    }

    const turnId = e.turnId;
    const newRecords: AgentMessageRecord[] = [...buffers.entries()]
      .sort(([a], [b]) => a - b)
      .filter(([, buf]) => buf.text.trim().length > 0)
      .map(([index, buf]) => ({
        id: `${turnId}-${index}`,
        turnId,
        kind: buf.kind,
        text: buf.text,
        agentId: e.agentId,
        agentLabel,
        at: buf.at
      }));

    if (newRecords.length > 0) {
      await update($, messages, (list) => [...list, ...newRecords].slice(-200));
      if (
        (await read($, isOpen)) &&
        (await read($, activeTab)) !== "calls" &&
        (await read($, isAtBottom))
      ) {
        scrollToEnd($);
      }
    }
  });

  on("ui.render", { component: "AbovePrompt" }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e);
    if (await read($, isCollapsed)) {
      const { Button } = $.ui.resolve(e);
      return (
        <Button
          key="expand"
          plain
          onPress={onBand($, () => setCollapsed($, false))}
        >
          » Tool-History
        </Button>
      );
    }
    if (!(await read($, isOpen))) return next(e);

    // why: the pane body scrolls; the band is the only spot that stays
    // visible while the person reads further up, so the toolbar lives here.
    const { Box, Button } = $.ui.resolve(e);
    const tab = await read($, activeTab);
    const atBottom = await read($, isAtBottom);
    const selectTab = (target: ToolHistoryTab) =>
      onBand($, async () => {
        await update($, activeTab, () => target);
        scrollToEnd($);
      });
    // why: a tall status line (subagents) shrinks maxRows; the bordered
    // toolbar takes 3 rows and, past that, the band scrolls it apart.
    const frame =
      e.props.maxRows >= 3
        ? { borderStyle: "round" as const, borderColor: "subtle", paddingX: 1 }
        : {};
    return (
      <Box
        key="toolbar"
        flexDirection="row"
        gap={1}
        {...frame}
        alignSelf="flex-start"
      >
        <Button
          key="calls"
          plain
          variant={tab === "calls" ? "primary" : "secondary"}
          onPress={selectTab("calls")}
        >
          🔧
        </Button>
        <Button
          key="messages"
          plain
          variant={tab === "messages" ? "primary" : "secondary"}
          onPress={selectTab("messages")}
        >
          💬
        </Button>
        <Button
          key="all"
          plain
          variant={tab === "all" ? "primary" : "secondary"}
          onPress={selectTab("all")}
        >
          🔀
        </Button>
        <Button
          key="errors"
          plain
          variant={tab === "errors" ? "primary" : "secondary"}
          onPress={selectTab("errors")}
        >
          🚨
        </Button>
        <Button
          key="diff"
          plain
          variant={tab === "diff" ? "primary" : "secondary"}
          onPress={selectTab("diff")}
        >
          📝
        </Button>
        <Button
          key="collapse"
          plain
          onPress={onBand($, () => setCollapsed($, true))}
        >
          📋
        </Button>
        {!atBottom && (
          <Button key="to-end" plain onPress={onBand($, () => scrollToEnd($))}>
            ⬇ fim
          </Button>
        )}
      </Box>
    );
  });

  on("ui.render", { component: "Pane", requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Markdown } = $.ui.resolve(e);
    const tab = await read($, activeTab);
    if (tab === "diff") {
      // hazard: runs git on every pane render; cache per edit if renders get slow.
      const diffs = await buildSessionDiff($);
      const hasFiles = (await read($, editedFiles)).length > 0;
      return (
        <Box key="root" flexDirection="column">
          <Box key="list" flexDirection="column" gap={0}>
            {diffs.length > 0 ? (
              diffs.map((diff) => (
                <Box key={`diff-${diff.file}`} flexDirection="row" gap={1}>
                  {diff.isGone ? (
                    <Text color="redBright" bold>
                      {`${diff.label} --- Removed`}
                    </Text>
                  ) : (
                    [
                      <Button
                        key={`vscode-${diff.file}`}
                        plain
                        onPress={() => openDiffInVscode($, diff)}
                      >
                        {`↗ ${diff.label}`}
                      </Button>,
                      <Text key="stat">
                        {diff.added > 0 && (
                          <Text
                            key="added"
                            color="green"
                          >{`+${diff.added}`}</Text>
                        )}
                        {diff.added > 0 && diff.removed > 0 && " "}
                        {diff.removed > 0 && (
                          <Text
                            key="removed"
                            color="red"
                          >{`−${diff.removed}`}</Text>
                        )}
                        {diff.isNew && " (novo)"}
                        {diff.isDeleted && " (removido)"}
                        {diff.isBinary && "(binário)"}
                        {diff.error && (
                          <Text key="error" dimColor>
                            {diff.error}
                          </Text>
                        )}
                      </Text>
                    ]
                  )}
                </Box>
              ))
            ) : (
              <Text dimColor>
                {hasFiles ? "No changes." : "No files edited in this session."}
              </Text>
            )}
          </Box>
        </Box>
      );
    }
    const msgs =
      tab === "calls" || tab === "errors" ? [] : await read($, messages);
    const allCalls = tab === "messages" ? [] : await read($, calls);
    const callList =
      tab === "errors" ? allCalls.filter((call) => call.isError) : allCalls;
    const results = await read($, fullResults);

    const messageCard = (msg: AgentMessageRecord) => (
      <Box
        key={msg.id}
        flexDirection="column"
        borderStyle="round"
        paddingX={1}
        borderColor={
          msg.kind === "user"
            ? "green"
            : msg.agentId
              ? "yellow"
              : msg.kind === "thinking"
                ? "subtle"
                : "claude"
        }
      >
        <Text bold dimColor>
          {msg.kind === "user" ? "User" : `${msg.agentLabel} - ${msg.kind}`}
        </Text>
        <Markdown
          text={trimMessage(msg.text)}
          dimColor={msg.kind === "thinking"}
        />
      </Box>
    );

    const callCard = (call: ToolCallRecord) => {
      const isBash = call.tool === "Bash";
      const icon = call.isDone ? (isBash ? "$" : "✓") : "⚙";
      const borderColor = call.isError
        ? "danger"
        : call.isDone
          ? "subtle"
          : "claude";
      return (
        <Box
          key={call.id}
          flexDirection="column"
          borderStyle="round"
          paddingX={1}
          borderColor={borderColor}
        >
          <Box flexDirection="row" gap={1}>
            <Text bold color={borderColor}>
              {`${call.agentLabel} - ${icon} ${call.tool.toUpperCase()}`}
            </Text>
            {call.durationMs !== undefined && (
              <Text key={`duration-${call.id}`} dimColor>
                {formatDuration(call.durationMs)}
              </Text>
            )}
            {call.sizeBytes !== undefined && (
              <Text key={`size-${call.id}`} dimColor>
                {formatSize(call.sizeBytes)}
              </Text>
            )}
            {results[call.id] && (
              <Button
                key={`open-${call.id}`}
                plain
                onPress={() => openFullResult($, call)}
              >
                [{call.id.slice(-8)}]
              </Button>
            )}
          </Box>
          {call.summary && <Text color="yellow">{call.summary}</Text>}
          {call.resultText && (
            <Text color="cyan" dimColor={call.isDone}>
              {call.resultText}
            </Text>
          )}
        </Box>
      );
    };

    // invariant: stable sort keeps a step's messages ahead of the tool calls
    // it spawned when both carry the same `at`.
    const sorted = [
      ...msgs.map((msg) => ({
        at: msg.at ?? 0,
        chars: Math.min(msg.text.length, MESSAGE_CHARS_SHOWN),
        card: () => messageCard(msg)
      })),
      ...callList.map((call) => ({
        at: call.at ?? 0,
        chars:
          call.summary.length +
          (call.resultText?.length ?? 0) +
          call.tool.length,
        card: () => callCard(call)
      }))
    ].sort((a, b) => a.at - b.at);
    // invariant: newest cards win the char budget; older ones collapse to a note.
    let budget = PANE_CHARS_BUDGET;
    let firstShown = sorted.length;
    for (const { chars } of sorted.toReversed()) {
      if (budget < chars) break;
      budget -= chars;
      firstShown--;
    }
    const items = sorted.slice(firstShown);
    const hiddenCount = firstShown;

    const empty =
      tab === "calls"
        ? "No tool calls yet."
        : tab === "messages"
          ? "No agent messages yet."
          : tab === "errors"
            ? "No failed tool calls."
            : "Nothing yet.";

    return (
      <Box key="root" flexDirection="column">
        <Box key="list" flexDirection="column" gap={0}>
          {sorted.length === 0 && <Text dimColor>{empty}</Text>}
          {hiddenCount > 0 && (
            <Text key="hidden" dimColor>
              {`… ${hiddenCount} older items hidden (pane size limit)`}
            </Text>
          )}
          {items.map((item) => item.card())}
        </Box>
      </Box>
    );
  });
};
