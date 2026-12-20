import { atom, read, update } from "claude-code";
import type {
  EngineInterface,
  ModelUsage,
  Register,
  SessionRateLimit,
  SessionUsage
} from "claude-code";

import type { Line, Segment } from "../types";
import { FILL_PLACEHOLDER, ICONS } from "./icons";

// why: same text the terminal statusLine command prints, drawn as the band above the prompt,
// which Desktop and the VS Code extension draw too; links become <Link>, colors <Text color>.

const REFRESH_MS = 2000;
const SCRIPT_TIMEOUT_MS = 10_000;
const MS_PER_SECOND = 1000;
const SCRIPT_RELATIVE_PATH = "scripts/statusline-command.sh";
const lines = atom(
  { plugin: "statusline-band", key: "lines" } as const,
  [] as Line[]
);
const isCollapsed = atom(
  { plugin: "statusline-band", key: "isCollapsed" } as const,
  false
);
const TOGGLE_KEY = "toggle";

// invariant: the script emits only SGR (`ESC[...m`) and OSC 8 (`ESC]8;;url` ended by BEL or ST)
const ESCAPE_PATTERN =
  /\x1b\]8;;([^\x07\x1b]*)(?:\x07|\x1b\\)|\x1b\[([0-9;]*)m/g;
const SGR_RESET = "0";
const SGR_TRUECOLOR_PREFIX = "38;2;";
// why: an Svg is drawn as an image, so it cannot inherit the text color; this is the script's plain-text color
const DEFAULT_ICON_COLOR = "#c8d3f5";
const ICON_HEIGHT_PX = 20;
const WEB_SCHEME = "https:";

/**
 * Opens a link the surface would not, with the host's URL handler.
 * @param $ - The engine interface.
 * @param href - A `file://` or `vscode://` URL from the script.
 */
async function openHref($: EngineInterface, href: string): Promise<void> {
  // why: no platform-detection API is exposed to plugins; try both openers
  await $.process
    .run(["xdg-open", href])
    .catch(() => $.process.run(["open", href]))
    .catch(() => undefined);
}

/**
 * Splits the script's ANSI output into lines of styled segments.
 * @param output - Raw stdout with SGR colors and OSC 8 links.
 * @returns One array of segments per non-empty output line.
 */
export function parseAnsi(output: string): Line[] {
  return output
    .split("\n")
    .map(parseLine)
    .filter((line) => line.some((segment) => segment.text.trim() !== ""));
}

/**
 * Parses one output line into segments, tracking the current color and link.
 * @param raw - One line of script output.
 * @returns The line's segments in order.
 */
function parseLine(raw: string): Line {
  const segments: Segment[] = [];
  let color: string | undefined;
  let href: string | undefined;
  let cursor = 0;
  const push = (text: string) => {
    if (text !== "")
      segments.push({ text, ...(color && { color }), ...(href && { href }) });
  };
  for (const match of raw.matchAll(ESCAPE_PATTERN)) {
    push(raw.slice(cursor, match.index));
    cursor = match.index + match[0].length;
    if (match[1] !== undefined) href = match[1] || undefined;
    else color = colorOf(match[2] ?? SGR_RESET, color);
  }
  push(raw.slice(cursor));
  return segments;
}

/**
 * Maps one SGR parameter string to a hex color.
 * @param params - The digits between `ESC[` and `m`.
 * @param current - The color in effect before this sequence.
 * @returns The color in effect after it; undefined after a reset.
 */
function colorOf(
  params: string,
  current: string | undefined
): string | undefined {
  if (params === "" || params === SGR_RESET) return undefined;
  if (!params.startsWith(SGR_TRUECOLOR_PREFIX)) return current;
  const hex = params
    .slice(SGR_TRUECOLOR_PREFIX.length)
    .split(";")
    .map((channel) => Number(channel).toString(16).padStart(2, "0"))
    .join("");
  return `#${hex}`;
}

/**
 * Reads `host/owner/name` from a git remote URL, https or ssh form.
 * @param remote - The remote URL, or null when the repo has none.
 * @returns The statusLine payload's `workspace.repo` object, or undefined.
 */
function repoOf(remote: string | null | undefined) {
  const match = remote?.match(
    /^(?:https?:\/\/|git@|ssh:\/\/git@)([^/:]+)[/:]([^/]+)\/(.+?)(?:\.git)?$/
  );
  return match
    ? { host: match[1], owner: match[2], name: match[3] }
    : undefined;
}

/**
 * Converts the engine's rate-limit windows to the statusLine payload's `rate_limits`.
 * @param limits - The windows `$.session.usage()` reports.
 * @returns An object keyed by window kind, resets in epoch seconds.
 */
function rateLimitsOf(limits: readonly SessionRateLimit[]) {
  const toSeconds = (at?: string) => {
    if (at === undefined) return undefined;
    const numeric = Number(at);
    return Number.isFinite(numeric)
      ? numeric
      : Math.floor(Date.parse(at) / MS_PER_SECOND);
  };
  return Object.fromEntries(
    limits.map((limit) => [
      limit.kind,
      {
        used_percentage: limit.percentUsed,
        resets_at: toSeconds(limit.resetsAt)
      }
    ])
  );
}

/**
 * Converts the prompt cache state to the statusLine payload's `prompt_cache`.
 * @param cache - The cache state, absent before the first response.
 * @returns The payload object, or undefined.
 */
function promptCacheOf(cache: SessionUsage["promptCache"]) {
  if (!cache) return undefined;
  return {
    warm: cache.isWarm,
    expires_at: cache.expiresAt && Math.floor(cache.expiresAt / MS_PER_SECOND),
    ttl: cache.ttl,
    recache_tokens_if_cold: cache.recacheTokens ?? 0
  };
}

/**
 * What the main thread's model calls reported, which `$.session.usage()` does not carry.
 */
export type StepStats = {
  usage?: ModelUsage;
  effort?: string | number;
  apiMs: number;
};

/**
 * Turns a model id into the name the statusLine payload's `display_name` holds.
 * @param id - The model id, like `claude-opus-5-5`.
 * @returns `Opus 5.5`; the id itself when it is not a `claude-<family>-<version>` id.
 */
export function displayName(id: string): string {
  const match = id.match(
    /^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?(?:\[.*\])?$/
  );
  if (!match) return id;
  const [, family, major, minor] = match;
  return `${family![0]!.toUpperCase()}${family!.slice(1)} ${major}${minor ? `.${minor}` : ""}`;
}

/**
 * Share of the last call's prompt the cache served, as the payload's `prompt_cache.hit_ratio`.
 * @param usage - The last main-thread call's usage.
 * @returns A ratio in 0..1, or undefined before a call with input.
 */
function hitRatioOf(usage: ModelUsage | undefined): number | undefined {
  if (!usage) return undefined;
  const prompt =
    usage.input_tokens +
    usage.cache_read_input_tokens +
    usage.cache_creation_input_tokens;
  return prompt > 0 ? usage.cache_read_input_tokens / prompt : undefined;
}

/**
 * Builds the JSON the statusLine command reads on stdin from what the engine exposes to mods.
 * @param $ - The engine interface.
 * @param stats - The main thread's last call usage, effort and summed API time.
 * @returns The payload as a JSON string.
 */
async function buildPayload(
  $: EngineInterface,
  stats: StepStats
): Promise<string> {
  const [root, cwd, model, sessionId, repo, info, usage, version, now] =
    await Promise.all([
      $.session.root(),
      $.session.cwd(),
      $.session.model(),
      $.session.id(),
      $.session.repo(),
      $.session.info(),
      $.session.usage(),
      $.session.version(),
      $.clock.now()
    ]);
  const promptCache = promptCacheOf(usage.promptCache);
  return JSON.stringify({
    workspace: {
      project_dir: root,
      current_dir: cwd,
      repo: repoOf(repo?.remote)
    },
    cwd,
    model: { display_name: displayName(model), id: model },
    effort:
      stats.effort === undefined ? undefined : { level: String(stats.effort) },
    version: version.version,
    session_id: sessionId,
    transcript_path: info.transcriptPath,
    context_window: {
      used_percentage: usage.context.percent ?? 0,
      context_window_size: usage.context.window,
      // why: before the first call there is no per-call usage; the context total stands in as input
      current_usage: stats.usage ?? { input_tokens: usage.context.tokens ?? 0 }
    },
    prompt_cache: promptCache && {
      ...promptCache,
      hit_ratio: hitRatioOf(stats.usage)
    },
    cost: {
      total_cost_usd: usage.cost?.usd,
      total_duration_ms: now - usage.startedAt,
      total_api_duration_ms: stats.apiMs
    },
    rate_limits: rateLimitsOf(usage.rateLimits)
  });
}

/**
 * Runs the statusLine script with a fresh payload and stores its parsed lines.
 * @param $ - The engine interface.
 * @param script - Absolute path of statusline-command.sh.
 * @param stats - The main thread's call stats for the payload.
 */
async function refresh(
  $: EngineInterface,
  script: string,
  stats: StepStats
): Promise<void> {
  const root = await $.session.root();
  const result = await $.process.run(["bash", script], {
    stdin: await buildPayload($, stats),
    env: { CLAUDE_PROJECT_DIR: root },
    timeoutMs: SCRIPT_TIMEOUT_MS
  });
  if (result.exitCode !== 0) return;
  const parsed = parseAnsi(result.stdout);
  await update($, lines, () => parsed);
}

export const register: Register = (on) => {
  let isRunning = false;
  const stats: StepStats = { apiMs: 0 };

  // why: `$.session.usage()` has no per-call tokens, effort or API time; the main thread's steps do
  on("turn.step", async function* ($, e, next) {
    const startedAt = await $.clock.now();
    const result = yield* next(e);
    if (e.agentId !== undefined) return result;
    // why: no API-time field reaches mods; step wall time (stream delivery included) is close enough for a %
    stats.apiMs += (await $.clock.now()) - startedAt;
    if (result.usage) stats.usage = result.usage;
    if (e.effort !== undefined) stats.effort = e.effort;
    return result;
  });

  on("session.start", async ($, e, next) => {
    const projectRoot = await $.env.get("AI_PROJECT_ROOT_DIR");
    if (!projectRoot) return next(e);
    const script = `${projectRoot}/${SCRIPT_RELATIVE_PATH}`;
    // why: the script takes ~0.6s; skipping a tick while one runs keeps runs from piling up
    $.clock.every(REFRESH_MS, () => {
      if (isRunning) return;
      isRunning = true;
      // why: with only the terminal attached the CLI's own statusLine runs the script; a second run is waste
      void $.session
        .surfaces()
        .then((surfaces) =>
          surfaces.some((surface) => surface !== "terminal")
            ? refresh($, script, stats)
            : undefined
        )
        .catch(() => undefined)
        .finally(() => (isRunning = false));
    });
    return next(e);
  });

  on("ui.render", { component: "AbovePrompt" }, async ($, e, next) => {
    // why: the CLI draws statusline-command.sh itself through settings.json statusLine
    if (e.surface === "terminal") return next(e);
    const all = await read($, lines);
    if (e.props.hasSurvey || all.length === 0) return next(e);
    const collapsed = await read($, isCollapsed);
    // invariant: the first segment (the email) stays drawn so it can expand the band again
    const current = collapsed ? [all[0]!.slice(0, 1)] : all;
    const elements = $.ui.resolve(e);
    const { Box, Text, Link, Button } = elements;
    // why: these surfaces lack the Nerd Font, so the glyphs are drawn as Svg pictures
    const Svg = "Svg" in elements ? elements.Svg : undefined;
    return (
      <Box flexDirection="column">
        {current.map((line, row) => (
          <Box key={`row-${row}`} flexDirection="row" alignItems="center">
            {line.flatMap((segment, col) =>
              splitIcons(segment.text).map((piece, index) => {
                const key = `${row}-${col}-${index}`;
                if (piece.icon !== undefined) {
                  return (
                    Svg && (
                      <Svg
                        key={key}
                        alt=" "
                        {...iconSize(piece.icon)}
                        source={paintIcon(piece.icon, segment.color)}
                      />
                    )
                  );
                }
                const text = (
                  <Text key={key} color={segment.color}>
                    {piece.text}
                  </Text>
                );
                // why: an Svg inside a Button turns it into a card, so only the email text toggles
                if (row === 0 && col === 0) {
                  return (
                    <Button
                      key={TOGGLE_KEY}
                      plain
                      onPress={() => update($, isCollapsed, (was) => !was)}
                    >
                      {text}
                    </Button>
                  );
                }
                const { href } = segment;
                if (!href) return text;
                // why: a remote surface (the VS Code extension) draws a non-https Link as plain text
                if (!href.startsWith(WEB_SCHEME)) {
                  return (
                    <Button key={key} plain onPress={() => openHref($, href)}>
                      {text}
                    </Button>
                  );
                }
                return (
                  <Text key={key}>
                    <Link href={href}>{text}</Link>
                  </Text>
                );
              })
            )}
          </Box>
        ))}
      </Box>
    );
  });
};

type Piece =
  { text: string; icon?: undefined } | { text?: undefined; icon: string };

/**
 * Splits a segment's text around the Nerd Font glyphs that have an SVG.
 * @param text - The segment text.
 * @returns Text and icon pieces in order.
 */
export function splitIcons(text: string): Piece[] {
  const pieces: Piece[] = [];
  let buffer = "";
  for (const char of text) {
    if (ICONS[char] === undefined) {
      buffer += char;
      continue;
    }
    if (buffer !== "") pieces.push({ text: buffer });
    pieces.push({ icon: char });
    buffer = "";
  }
  if (buffer !== "") pieces.push({ text: buffer });
  return pieces;
}

/**
 * Colors an icon's SVG with its segment's color.
 * @param glyph - The Nerd Font glyph.
 * @param color - The segment color; absent, the default text color.
 * @returns The SVG markup.
 */
function paintIcon(glyph: string, color: string | undefined): string {
  return ICONS[glyph]!.replaceAll(
    FILL_PLACEHOLDER,
    color ?? DEFAULT_ICON_COLOR
  );
}

/**
 * Sizes an icon at the line height, keeping the glyph's aspect ratio.
 * @param glyph - The Nerd Font glyph.
 * @returns Width and height in CSS pixels.
 */
function iconSize(glyph: string): { width: number; height: number } {
  const [, , boxWidth, boxHeight] = (
    ICONS[glyph]!.match(/viewBox="([^"]+)"/)?.[1] ?? "0 0 1 2"
  )
    .split(" ")
    .map(Number);
  return {
    width: Math.round((ICON_HEIGHT_PX * boxWidth!) / boxHeight!),
    height: ICON_HEIGHT_PX
  };
}
