import { atom, read, update } from "claude-code";
import type { EngineInterface, Register } from "claude-code";

import type { AskState } from "../types";
import {
  answerOf,
  answersOf,
  currentQuestion,
  focusedRow,
  focusRow,
  goToTab,
  isAnswered,
  isOnFreeRow,
  pressRow
} from "./form";
import type { Outcome } from "./form";

const SIDE_BY_SIDE_COLUMNS = 120;
const FRAME_COLUMNS = 4;
const FRAME_ROWS = 2;
const COLUMN_GAP = 2;
const MAX_FREE_LABEL = 40;
const MAX_OPTIONS = 4;
const DRAW_TIMEOUT_MS = 2000;
const REPEAT_GUARD_MS = 300;
const FREE_LABEL = "Outra resposta…";
const FREE_HINT = "Digite a resposta no prompt e tecle Enter.";
const SUBMIT_TAB = "Enviar";
const SUBMIT_LABELS = ["Enviar respostas", "Cancelar"];
const NOT_ANSWERED = "Sem resposta";
const KEYS = [
  "up",
  "down",
  "left",
  "right",
  "return",
  "escape",
  "tab",
  "space",
  "pageup",
  "pagedown"
] as const;
const EMPTY: AskState = { questions: [], tab: 0, submitFocused: 0 };

const ask = atom({ plugin: "ask-preview", key: "ask" } as const, EMPTY, {
  shape: "ask-3"
});

// why: Claude Code 2.1.355 dropped `preview` from the tool's types, yet a hook
// still receives it, ahead of the validation that refuses the call.
type SentOption = { label: string; description: string; preview?: string };
/**
 * Rewrites editor links so that `Markdown` draws them as links.
 * @param text - The option's markdown.
 * @returns The markdown with `vscode://file/x` targets as `file:///x`.
 */
// why: Markdown draws only https, http and file links; any other is plain text.
const drawableLinks = (text: string) =>
  text.replaceAll("](vscode://file/", "](file:///");

/**
 * Opens a pressed link on the host, files in VS Code.
 * @param $ - The engine interface.
 * @param href - The pressed link's target.
 */
async function openLink($: EngineInterface, href: string): Promise<void> {
  const target = href.replace(/^file:\/\//, "vscode://file");
  await $.process
    .run(["xdg-open", target])
    .catch(() => $.process.run(["open", target]))
    .catch(() => $.ui.toast(`Não foi possível abrir ${target}`));
}

/**
 * Drops the option previews, which the native dialog refuses.
 * @param e - The tool call.
 * @returns The same call without previews.
 */
const withoutPreviews = <E extends { questions: readonly any[] }>(e: E): E => ({
  ...e,
  questions: e.questions.map((asked) => ({
    ...asked,
    options: asked.options.map(
      ({ preview: _, ...option }: SentOption) => option
    )
  }))
});

/**
 * Estimates the rows a text takes once wrapped.
 * @param text - Plain text or markdown.
 * @param columns - The width it is wrapped to.
 * @returns The estimated row count.
 */
export function wrappedRows(text: string, columns: number): number {
  // why: a link shows its label alone, and an editor link's target is long.
  return text
    .replace(/\]\([^)]*\)/g, "]")
    .split("\n")
    .reduce(
      (rows, line) => rows + Math.max(1, Math.ceil(line.length / columns)),
      0
    );
}

/**
 * Scrolls the band; a scroll that fails never costs the person the question.
 * @param $ - The engine interface.
 * @param to - What to bring into view.
 * @param band - The band's request id.
 */
async function reveal(
  $: EngineInterface,
  to: "start" | "end" | { key: string },
  band: string
): Promise<void> {
  await $.ui.scroll({ to, in: band }).catch(() => undefined);
}

const clip = (text: string) =>
  text.length > MAX_FREE_LABEL ? `${text.slice(0, MAX_FREE_LABEL - 1)}…` : text;

/**
 * Labels the rows of the tab shown, with their marks.
 * @param form - The form drawn.
 * @returns One label per row, in order.
 */
export function rowLabels(form: AskState): string[] {
  const question = currentQuestion(form);
  if (!question) return SUBMIT_LABELS;
  const { options, chosen, free, isMulti } = question;
  const mark = (label: string, isPicked: boolean) => {
    if (isMulti) return `[${isPicked ? "✔" : " "}] ${label}`;
    return isPicked ? `${label} ✔` : label;
  };
  return [
    ...options.map(({ label }, index) => mark(label, chosen.includes(index))),
    mark(free ? clip(free) : FREE_LABEL, free !== ""),
    ...(isMulti ? [form.questions.length > 1 ? "Próxima" : SUBMIT_TAB] : [])
  ];
}

// invariant: `form` is the truth while a question is open and the atom is its
// drawing, so two quick keys never read a form that is yet to be stored.
let form: AskState | undefined;
let settle: (outcome: Outcome | "native") => void = () => {};
let isListening = true;
let markDrawn = () => {};
let bandId = "";
let isBandFocused = false;
let turnId: string | undefined;

/**
 * Draws the form, with the focus or a new tab's top in view.
 * @param $ - The engine interface.
 * @param next - The form to draw.
 */
async function show($: EngineInterface, next: AskState): Promise<void> {
  const isNewTab = form?.tab !== next.tab;
  form = next;
  // why: draws overlap when keys come fast, so each stores the latest form.
  await update($, ask, () => form ?? EMPTY);
  if (!form) return;
  const key = `opt-${focusedRow(form)}`;
  // why: while the band has the keyboard the engine keeps a focus ring of its
  // own there; left behind, it would mark a tab the arrows never chose.
  if (isBandFocused) {
    await $.ui.focus({ requestId: bandId, key }).catch(() => undefined);
  }
  await reveal($, isNewTab ? "start" : { key }, bandId);
}

/**
 * Presses a row of the form and draws or settles what follows.
 * @param $ - The engine interface.
 * @param tab - The tab the row was drawn on; a stale one is ignored.
 * @param row - The row pressed.
 * @param draft - The text in the prompt box.
 */
async function press(
  $: EngineInterface,
  tab: number,
  row: number,
  draft: string
): Promise<void> {
  // why: a double Enter or click would answer a question nobody has read yet.
  if (!form || form.tab !== tab || !isListening) return;
  const step = pressRow(form, row, draft);
  if (step.form.tab !== tab) {
    isListening = false;
    void $.clock
      .sleep(REPEAT_GUARD_MS)
      .catch(() => undefined)
      .then(() => (isListening = true));
  }
  form = step.form;
  if (step.tookDraft) await $.prompt.fill({ text: "" });
  if (step.outcome) settle(step.outcome);
  else await show($, step.form);
}

export const register: Register = (on) => {
  on("turn.start", ($, e, next) => {
    if (e.agentId === undefined) turnId = e.turnId;
    return next(e);
  });

  on("tool.call", { tool: "AskUserQuestion" }, async ($, e, next) => {
    // why: Desktop and VS Code still draw previews in their own dialog, so
    // there the call goes on untouched; a terminal session lists itself first.
    if ((await $.session.surfaces())[0] !== "terminal") return next(e);
    const askNatively = () => next(withoutPreviews(e));

    const texts = new Set(e.questions.map(({ question }) => question));
    const isDrawable = e.questions.every(
      ({ options }) => options.length > 0 && options.length <= MAX_OPTIONS
    );
    // why: answers are keyed by the question's text, so a repeated one is lost.
    if (
      texts.size === 0 ||
      texts.size !== e.questions.length ||
      !isDrawable ||
      form
    ) {
      return askNatively();
    }

    const questions = e.questions.map((asked) => ({
      header: asked.header,
      question: asked.question,
      isMulti: asked.multiSelect === true,
      options: asked.options.map(
        ({ label, description, preview }: SentOption) => ({
          label,
          explanation: drawableLinks(preview ?? description)
        })
      ),
      chosen: [],
      free: "",
      focused: 0
    }));
    const settled = new Promise<Outcome | "native">(
      (resolve) => (settle = resolve)
    );
    const drawn = new Promise<true>(
      (resolve) => (markDrawn = () => resolve(true))
    );
    isListening = true;
    form = { questions, tab: 0, submitFocused: 0 };
    // hazard: a hook has 10 s of its own time and only a `$` call in flight
    // stops that clock, so an idle child is read for as long as the person thinks.
    const idle = $.process.spawn({ argv: ["tail", "-f", "/dev/null"] });
    const ended = idle.next().then(
      () => "native" as const,
      () => "native" as const
    );
    let outcome: Outcome | "native" = "native";
    let answers: Record<string, string> = {};
    try {
      const opened = form;
      await update($, ask, () => opened);
      // hazard: a session that draws no band would wait forever.
      const isDrawn = await Promise.race([
        drawn,
        ended.then(() => false),
        $.clock.sleep(DRAW_TIMEOUT_MS).then(() => false)
      ]);
      if (isDrawn) outcome = await Promise.race([settled, ended]);
      answers = answersOf(form);
    } finally {
      form = undefined;
      void idle.return(undefined as never).catch(() => undefined);
      await update($, ask, () => EMPTY);
    }

    if (next.signal.aborted) {
      return { deny: "The question was interrupted before an answer." };
    }
    if (outcome === "native") return askNatively();
    if (outcome === "cancel") {
      if (turnId) await $.turn.abort({ turnId }).catch(() => undefined);
      return {
        deny: "The user cancelled the questions. Stop and wait for the user."
      };
    }
    return { result: { questions: e.questions, answers } };
  })
    // hazard: past the engine's 20 minutes this hook is dropped with its input
    // untouched, and the native dialog refuses a call that carries previews.
    .catch((_$, e, next) => next(next.called ? e : withoutPreviews(e)));

  // why: keys come from the prompt while its box is empty, or from the focused
  // band; at the prompt Esc goes on, so the engine interrupts the turn.
  // hazard: a key unanswered in 50 ms goes on to the engine, which moves its
  // own focus with it, so nothing drawn is awaited here.
  on(
    "ui.key",
    { component: ["Prompt", "AbovePrompt"], key: KEYS },
    async ($, e, next) => {
      if (!form || e.ctrl || e.meta) return next(e);
      const isInBand = e.component === "AbovePrompt";
      const isTab = isInBand && e.key === "tab";
      if (e.shift && !isTab) return next(e);
      if (!isInBand && (e.key === "tab" || e.key === "escape")) return next(e);
      const isTyping = isOnFreeRow(form);
      const draft = (await $.prompt.read()).text;
      if (!form) return next(e);
      const isAnswer = e.key === "return" && isTyping;
      if (!isInBand && draft !== "" && !isAnswer) return next(e);

      const row = focusedRow(form);
      if (e.key === "escape") {
        settle("cancel");
      } else if (isTab || e.key === "left" || e.key === "right") {
        const isBack = e.key === "left" || e.shift === true;
        void show($, goToTab(form, form.tab + (isBack ? -1 : 1)));
      } else if (e.key === "up" || e.key === "down") {
        void show($, focusRow(form, row + (e.key === "up" ? -1 : 1)));
      } else if (e.key === "return") {
        void press($, form.tab, row, draft);
      } else if (e.key === "space") {
        if (isTyping) return next(e);
        const question = currentQuestion(form);
        if (question?.isMulti && row < question.options.length) {
          void press($, form.tab, row, "");
        }
      } else {
        void reveal($, e.key === "pageup" ? "start" : "end", bandId);
      }
      return {};
    }
  );

  on("ui.focus", { component: "AbovePrompt" }, async ($, e, next) => {
    const moved = await next(e);
    const row = Number(/^opt-(\d+)$/.exec(e.element ?? "")?.[1] ?? NaN);
    if (form && moved.deny === undefined && !Number.isNaN(row)) {
      const focused = focusRow(form, row);
      form = focused;
      await update($, ask, () => focused);
    }
    return moved;
  });

  on("ui.render", { component: "AbovePrompt" }, async ($, e, next) => {
    const state = await read($, ask);
    if (!form || state.questions.length === 0) return next(e);
    if (e.props.hasSurvey || e.props.isCollapsed) {
      settle("native");
      markDrawn();
      return next(e);
    }
    bandId = e.requestId;
    isBandFocused = e.props.isFocused === true;
    markDrawn();

    const { Box, Text, Button, Markdown } = $.ui.resolve(e);
    const { tab, questions } = state;
    const question = currentQuestion(state);
    const focused = focusedRow(state);
    const isTyping = isOnFreeRow(state);
    const inner = e.props.bodyColumns - FRAME_COLUMNS;
    const labels = rowLabels(state);
    const isNumbered = (row: number) =>
      !question || row <= question.options.length;
    // why: on the typed-answer row a digit belongs to the answer, so the number
    // stays on screen as text and stops being a hotkey.
    const list = labels.map((label, row) => (
      <Button
        key={`opt-${row}`}
        label={
          (isTyping && isNumbered(row) ? `${row + 1}: ` : "") +
          label +
          (row === focused ? " ◄" : "")
        }
        {...(!isTyping && isNumbered(row) ? { hotkey: String(row + 1) } : {})}
        plain
        dimColor={row !== focused}
        // why: the band takes the keyboard on the row shown, not on a tab.
        {...(row === focused ? { autoFocus: true as const } : {})}
        onPress={async () => press($, tab, row, (await $.prompt.read()).text)}
      />
    ));
    const tabs = questions.length > 1 && (
      <Box flexDirection="row" gap={COLUMN_GAP}>
        {[...questions, undefined].map((asked, index) => (
          <Button
            key={`tab-${index}`}
            plain
            onPress={async () => {
              if (form) await show($, goToTab(form, index));
            }}
          >
            <Text
              bold={index === tab}
              inverse={index === tab}
              dimColor={index !== tab}
            >
              {asked
                ? ` ${asked.header}${isAnswered(asked) ? " ✔" : ""} `
                : ` ${SUBMIT_TAB} `}
            </Text>
          </Button>
        ))}
      </Box>
    );
    const outer = {
      flexDirection: "column",
      width: e.props.bodyColumns,
      borderStyle: "round",
      borderColor: "claude",
      paddingX: 1
    } as const;

    if (!question) {
      return (
        <Box {...outer}>
          {tabs}
          {questions.map((asked, index) => (
            <Text key={`answer-${index}`} wrap="truncate-end">
              <Text dimColor>{asked.header}: </Text>
              <Text bold={isAnswered(asked)} dimColor={!isAnswered(asked)}>
                {isAnswered(asked) ? answerOf(asked) : NOT_ANSWERED}
              </Text>
            </Text>
          ))}
          {list}
        </Box>
      );
    }

    const isWide = e.props.bodyColumns >= SIDE_BY_SIDE_COLUMNS;
    // why: the band is a few rows tall, so the width carries the layout: the
    // options take what their labels need, the question and preview the rest.
    const longest = Math.max(...labels.map((label) => label.length));
    const listColumns = isWide
      ? Math.min(longest + "1:  ◄".length, Math.floor(inner * 0.3))
      : inner;
    // why: the question reads best on top; it moves beside the options only
    // where the band is too short to show everything that way.
    const besideList = inner - listColumns - COLUMN_GAP;
    const previewRows = (columns: number) =>
      Math.max(
        ...question.options.map(({ explanation }) =>
          wrappedRows(explanation, columns - FRAME_COLUMNS)
        )
      ) + FRAME_ROWS;
    const bandRows = e.props.maxRows - FRAME_ROWS - (tabs ? 1 : 0);
    const topRows = wrappedRows(question.question, inner);
    const isOnTop =
      !isWide ||
      topRows + Math.max(labels.length, previewRows(besideList)) <= bandRows;
    const spare = besideList - COLUMN_GAP;
    const questionColumns = isOnTop ? inner : Math.floor(spare * 0.45);
    const previewColumns = !isWide
      ? inner
      : isOnTop
        ? besideList
        : spare - questionColumns;
    // why: a frame that would push the preview out of view costs more than it
    // tells, so the shortest bands go without it.
    const rowsAbovePreview = isWide ? 0 : topRows + labels.length;
    const isFramed = rowsAbovePreview + previewRows(previewColumns) <= bandRows;
    const frame = isFramed
      ? { borderStyle: "round", borderColor: "subtle", paddingX: 1 }
      : {};
    const explanation = isTyping
      ? FREE_HINT
      : (question.options[focused]?.explanation ?? "");

    return (
      <Box {...outer}>
        {tabs}
        <Box
          flexDirection={isOnTop ? "column" : "row"}
          gap={isOnTop ? 0 : COLUMN_GAP}
        >
          <Box width={questionColumns}>
            <Text bold>{question.question}</Text>
          </Box>
          <Box
            flexDirection={isWide ? "row" : "column"}
            gap={isWide ? COLUMN_GAP : 0}
          >
            <Box flexDirection="column" width={listColumns}>
              {list}
            </Box>
            {explanation !== "" && (
              <Box flexDirection="column" width={previewColumns} {...frame}>
                <Markdown
                  key="explanation"
                  text={explanation}
                  onLinkPress={({ href }) => openLink($, href)}
                />
              </Box>
            )}
          </Box>
        </Box>
      </Box>
    );
  });

  // why: the band has room for little more than the question, so the other
  // mods' rows step aside until it is answered.
  on("ui.render", { component: "AbovePromptList" }, async ($, e, next) => {
    const { questions } = await read($, ask);
    if (!form || questions.length === 0) return next(e);
    const rows = e.props.rows.filter(({ plugin }) => plugin === "ask-preview");
    return next(rows.length > 0 ? { ...e, props: { ...e.props, rows } } : e);
  });

  // why: the band shares half the screen with the footer, so the status line
  // gives its rows to the question until it is answered.
  on("ui.render", { component: "StatusLine" }, async ($, e, next) => {
    const { questions } = await read($, ask);
    if (!form || questions.length === 0) return next(e);
    const { Box } = $.ui.resolve(e);
    return <Box />;
  });
};
