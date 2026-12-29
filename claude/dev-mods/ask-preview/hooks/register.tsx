import { atom, read, update } from "claude-code";
import type {
  ClientKeyEvent,
  Elements,
  EngineInterface,
  Register,
  RenderElement
} from "claude-code";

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
import { refusalOf } from "./lint";
import type { SentOption } from "./lint";

const SIDE_BY_SIDE_COLUMNS = 120;
const FRAME_COLUMNS = 4;
const FRAME_ROWS = 2;
const COLUMN_GAP = 2;
// why: two border cells and two of padding on each side.
const PART_COLUMNS = 6;
// why: below this the blank rows would push the preview out of view.
const AIRY_ROWS = 23;
const MAX_FREE_LABEL = 40;
const MAX_OPTIONS = 4;
const DRAW_TIMEOUT_MS = 2000;
const REPEAT_GUARD_MS = 300;
const SEAT_TIMEOUT_MS = 1000;
const PANE = "ask-preview";
const PANE_TITLE = "Pergunta";
// why: only a press earns the full seat, a `ui.key` hook does not, and a chord
// presses a Button through an engine action alone. This one belongs to the diff
// panel, and its default chord is Ctrl+X B.
const TOGGLE_ACTION = "app:cycleDiffBase";
const EXPAND_LABEL = "Expandir (Ctrl+X B)";
const BACK_KEY = "e";
const BACK_LABEL = "Voltar (ou Ctrl+X B; Esc cancela a pergunta)";
const NOT_FULL =
  "A tela cheia só abre em modo fullscreen e com o prompt vazio.";
const FREE_LABEL = "Outra resposta…";
const FREE_HINT = "Digite a resposta no prompt e tecle Enter.";
const FREE_PLACEHOLDER = "Digite a resposta";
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
const COMMAND = "ask-preview";
const ENABLED_KEY = "enabled";
const EMPTY: AskState = { questions: [], tab: 0, submitFocused: 0 };

const ask = atom({ plugin: "ask-preview", key: "ask" } as const, EMPTY, {
  shape: "ask-3"
});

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
 * Plays the alert sound; the settings hook does so only for a call passed on.
 * @param $ - The engine interface.
 */
async function playAlert($: EngineInterface): Promise<void> {
  const root = await $.env.get("AI_PROJECT_ROOT_DIR");
  if (!root) return;
  await $.process.run(["python3", `${root}/hooks/scripts/notify_sound.py`]);
}

/**
 * Tells whether the mod draws the questions, as last set by the command.
 * @param $ - The engine interface.
 * @returns False once switched off, in this session or another.
 */
async function isEnabled($: EngineInterface): Promise<boolean> {
  // why: read on every question, so one command reaches the sessions already open.
  const stored = await $.store.get(ENABLED_KEY).catch(() => undefined);
  return stored !== false;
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
let markDrawn: (isShown: boolean) => void = () => {};
let bandId = "";
let isBandFocused = false;
let isExpanded = false;
let wasFull = false;
let turnId: string | undefined;
let isFromPhone = false;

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
  if (isExpanded) {
    const holder = isOnFreeRow(form) ? "free" : "keys";
    await $.ui.focus({ requestId: PANE, key: holder }).catch(() => undefined);
    await reveal($, isNewTab ? "start" : { key }, PANE);
    return;
  }
  // why: while the band has the keyboard the engine keeps a focus ring of its
  // own there; left behind, it would mark a tab the arrows never chose.
  if (isBandFocused) {
    await $.ui.focus({ requestId: bandId, key }).catch(() => undefined);
  }
  await reveal($, isNewTab ? "start" : { key }, bandId);
}

/**
 * Moves the form over the whole window.
 * @param $ - The engine interface.
 */
async function expand($: EngineInterface): Promise<void> {
  isExpanded = true;
  wasFull = false;
  // hazard: while a turn runs, Esc in a full pane stops the turn, the question
  // with it, and no hook can take that key; the pane's own button leads back.
  await $.ui.open({
    id: PANE,
    title: PANE_TITLE,
    placement: "full",
    focus: true
  });
  // why: opened on the typed answer, the keys belong in its field at once.
  if (form) await show($, form);
  // why: a pane may be drawn in its ordinary seat first, so only one that never
  // reaches the full seat gives up.
  await $.clock.sleep(SEAT_TIMEOUT_MS).catch(() => undefined);
  if (!isExpanded || wasFull) return;
  await collapse($);
  await $.ui.toast(NOT_FULL);
}

/**
 * Takes the form back to the band.
 * @param $ - The engine interface.
 */
async function collapse($: EngineInterface): Promise<void> {
  if (!isExpanded) return;
  isExpanded = false;
  await $.ui.close({ id: PANE }).catch(() => undefined);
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
  if (step.tookDraft && !isExpanded) await $.prompt.fill({ text: "" });
  if (step.outcome) settle(step.outcome);
  else await show($, step.form);
}

/**
 * Does what a key asks of the form.
 * @param $ - The engine interface.
 * @param key - The key's name.
 * @param isBack - Whether a tab key walks backwards.
 * @param draft - The typed answer waiting, if any.
 */
function act(
  $: EngineInterface,
  key: string,
  isBack: boolean,
  draft: string
): void {
  if (!form) return;
  const row = focusedRow(form);
  if (key === "escape") {
    settle("cancel");
  } else if (key === "tab" || key === "left" || key === "right") {
    const step = key === "left" || isBack ? -1 : 1;
    void show($, goToTab(form, form.tab + step));
  } else if (key === "up" || key === "down") {
    void show($, focusRow(form, row + (key === "up" ? -1 : 1)));
  } else if (key === "return") {
    void press($, form.tab, row, draft);
  } else if (key === "space") {
    const question = currentQuestion(form);
    if (question?.isMulti && row < question.options.length) {
      void press($, form.tab, row, "");
    }
  } else if (key === "pageup" || key === "pagedown") {
    const site = isExpanded ? PANE : bandId;
    void reveal($, key === "pageup" ? "start" : "end", site);
  }
}

type Ui = Pick<Elements["terminal"], "Box" | "Text" | "Button" | "Markdown">;

/** The room a site gives the form, and what only the full pane adds to it. */
type Room = {
  columns: number;
  rows: number;
  /** Draws the field of the typed-answer row; the band types at the prompt. */
  typed?: RenderElement;
};

/**
 * Draws the tab shown: its question, rows and preview, or the answers to send.
 * @param $ - The engine interface.
 * @param ui - The surface's elements.
 * @param state - The form to draw.
 * @param room - The room for it.
 * @returns The form's tree.
 */
function drawForm(
  $: EngineInterface,
  ui: Ui,
  state: AskState,
  room: Room
): RenderElement {
  const { Box, Text, Button, Markdown } = ui;
  const { tab, questions } = state;
  const question = currentQuestion(state);
  const focused = focusedRow(state);
  const isTyping = isOnFreeRow(state);
  const inner = room.columns;
  const isFull = room.typed !== undefined;
  const air = isFull && room.rows >= AIRY_ROWS ? 1 : 0;
  // why: the full pane frames each part apart; the band has no rows for it.
  const part = (borderColor: "claude" | "subtle") =>
    isFull
      ? ({
          borderStyle: "round",
          borderColor,
          paddingX: 2,
          paddingY: air
        } as const)
      : {};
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
      {...(row === focused && !room.typed ? { autoFocus: true as const } : {})}
      onPress={async () =>
        press($, tab, row, room.typed ? "" : (await $.prompt.read()).text)
      }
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
  if (!question) {
    return (
      <Box flexDirection="column" width={inner} gap={air} marginTop={air}>
        {tabs}
        <Box flexDirection="column" width={inner} gap={air} {...part("claude")}>
          {questions.map((asked, index) => (
            <Text key={`answer-${index}`} wrap="truncate-end">
              <Text dimColor>{asked.header}: </Text>
              <Text bold={isAnswered(asked)} dimColor={!isAnswered(asked)}>
                {isAnswered(asked) ? answerOf(asked) : NOT_ANSWERED}
              </Text>
            </Text>
          ))}
        </Box>
        <Box flexDirection="column" width={inner} gap={air} {...part("subtle")}>
          {list}
        </Box>
      </Box>
    );
  }

  const isWide = inner + FRAME_COLUMNS >= SIDE_BY_SIDE_COLUMNS;
  // why: the band is a few rows tall, so the width carries the layout: the
  // options take what their labels need, the question and preview the rest.
  const longest = Math.max(...labels.map((label) => label.length));
  const listColumns = isWide
    ? Math.min(
        longest + "1:  ◄".length + (isFull ? PART_COLUMNS : 0),
        Math.floor(inner * 0.3)
      )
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
  const bandRows = room.rows - (tabs ? 1 : 0);
  const topRows = wrappedRows(question.question, inner);
  const isOnTop =
    !isWide ||
    isFull ||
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
  const frame = isFull
    ? part("subtle")
    : isFramed
      ? { borderStyle: "round", borderColor: "subtle", paddingX: 1 }
      : {};
  const explanation = isTyping
    ? FREE_HINT
    : (question.options[focused]?.explanation ?? "");

  return (
    <Box flexDirection="column" width={inner} gap={air} marginTop={air}>
      {tabs}
      <Box
        flexDirection={isOnTop ? "column" : "row"}
        gap={isOnTop ? air : COLUMN_GAP}
      >
        <Box width={questionColumns} {...part("claude")}>
          <Text bold>{question.question}</Text>
        </Box>
        <Box
          flexDirection={isWide ? "row" : "column"}
          gap={isWide ? COLUMN_GAP : air}
        >
          <Box
            flexDirection="column"
            width={listColumns}
            gap={air}
            {...part("subtle")}
          >
            {list}
          </Box>
          {explanation !== "" && (
            <Box flexDirection="column" width={previewColumns} {...frame}>
              {isTyping && room.typed ? (
                room.typed
              ) : (
                <Markdown
                  key="explanation"
                  text={explanation}
                  onLinkPress={({ href }) => openLink($, href)}
                />
              )}
            </Box>
          )}
        </Box>
      </Box>
    </Box>
  );
}

export const register: Register = (on) => {
  on("session.start", async ($, e, next) => {
    const started = await next(e);
    try {
      await $.command.register({
        name: COMMAND,
        description:
          "Perguntas com explicação no terminal: on, ou off para respondê-las no celular",
        argumentHint: "[on | off]",
        // why: an open question holds the turn, and `off` has to get past it.
        immediate: true
      });
    } catch {
      // why: another mod may own the name; the questions work without the command.
    }
    return started;
  });

  on("command.run", { command: COMMAND }, async ($, e) => {
    const word = e.args.trim().toLowerCase();
    if (word === "on" || word === "off") {
      const isStored = await $.store.set(ENABLED_KEY, word === "on").then(
        () => true,
        () => false
      );
      if (word === "off") settle("native");
      if (!isStored) {
        return { text: "Não foi possível gravar a mudança. Tente de novo." };
      }
    }
    if (!(await isEnabled($))) {
      return {
        text: "ask-preview está desligado: as perguntas usam o diálogo nativo, que também chega ao celular. Use /ask-preview on para religar."
      };
    }
    return {
      text: isFromPhone
        ? "ask-preview está ligado, mas o último prompt veio do celular: as perguntas usam o diálogo nativo até o próximo prompt no terminal."
        : "ask-preview está ligado: as perguntas aparecem no terminal, com a explicação. Use /ask-preview off para respondê-las no celular."
    };
  });

  // why: the phone draws no mod, so what it asked for is answered in the native
  // dialog. Other origins, such as a notification, do not tell where the person is.
  on("prompt.submit", ($, e, next) => {
    const { kind } = e.origin;
    if (kind === "bridge" || kind === "composer") {
      isFromPhone = kind === "bridge";
    }
    return next(e);
  });

  on("turn.start", ($, e, next) => {
    if (e.agentId === undefined) turnId = e.turnId;
    return next(e);
  });

  on("tool.call", { tool: "AskUserQuestion" }, async ($, e, next) => {
    // why: Desktop and VS Code still draw previews in their own dialog, so
    // there the call goes on untouched; a terminal session lists itself first.
    if ((await $.session.surfaces())[0] !== "terminal") return next(e);
    const askNatively = () => next(withoutPreviews(e));
    // why: a call passed on reaches the settings hook that refuses questions in
    // an autonomous session; one answered here never does.
    const autonomous = await $.env.get("AIPP_AUTONOMOUS");
    if (autonomous?.trim() === "1") return askNatively();
    if (isFromPhone || !(await isEnabled($))) return askNatively();

    const texts = new Set(e.questions.map(({ question }) => question));
    const isDrawable = e.questions.every(
      ({ options }) => options.length > 0 && options.length <= MAX_OPTIONS
    );
    // why: a settings PreToolUse hook cannot check this: it never runs for a
    // question answered here, and one passed on has lost its previews.
    // The rules bind Claude alone: $.ui.ask gives other mods no preview to send.
    const isFromClaude = next.origin.plugin === "engine";
    const refusal =
      isFromClaude && isDrawable ? refusalOf(e.questions) : undefined;
    if (refusal) return { deny: refusal };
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
    const drawn = new Promise<boolean>((resolve) => (markDrawn = resolve));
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
      if (isDrawn) {
        void playAlert($).catch(() => undefined);
        outcome = await Promise.race([settled, ended]);
      }
      answers = answersOf(form);
    } finally {
      form = undefined;
      await collapse($);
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

      if (e.key === "space" && isTyping) return next(e);
      act($, e.key, e.shift === true, draft);
      return {};
    }
  );

  on("ui.focus", { component: ["AbovePrompt", "Pane"] }, async ($, e, next) => {
    const moved = await next(e);
    if (!form || moved.deny !== undefined) return moved;
    const row = Number(/^opt-(\d+)$/.exec(e.element ?? "")?.[1] ?? NaN);
    const isInPane = e.requestId === PANE;
    const isByPerson = e.origin.kind === "person";
    const isLeavingField = isInPane && isByPerson && isOnFreeRow(form);
    // why: the field is drawn between the last row and the keys' element, and
    // Up and Down leave it for its neighbours, wherever the form goes next.
    if (isLeavingField && row === rowLabels(form).length - 1) {
      act($, "up", false, "");
    } else if (isLeavingField && e.element === "below") {
      act($, "down", false, "");
    } else if (!Number.isNaN(row)) {
      const focused = focusRow(form, row);
      // why: in the full pane the arrows reach the form through one element
      // alone, so a row the ring lands on hands the keys back to it.
      if (isInPane && isByPerson) void show($, focused);
      else {
        form = focused;
        await update($, ask, () => focused);
      }
    }
    return moved;
  });

  on("ui.render", { component: "AbovePrompt" }, async ($, e, next) => {
    const state = await read($, ask);
    if (!form || state.questions.length === 0) return next(e);
    if (e.props.hasSurvey || e.props.isCollapsed) {
      settle("native");
      markDrawn(false);
      return next(e);
    }
    bandId = e.requestId;
    isBandFocused = e.props.isFocused === true;
    markDrawn(true);

    const ui = $.ui.resolve(e);
    const { Box, Button } = ui;
    return (
      <Box flexDirection="column" width={e.props.bodyColumns}>
        <Box
          flexDirection="column"
          width={e.props.bodyColumns}
          borderStyle="round"
          borderColor="claude"
          paddingX={1}
        >
          {drawForm($, ui, state, {
            columns: e.props.bodyColumns - FRAME_COLUMNS,
            rows: e.props.maxRows - FRAME_ROWS
          })}
        </Box>
        {/* why: drawn over the border, it takes no row from the preview. */}
        <Box position="absolute" top={0} right={2}>
          <Button
            key="expand"
            label={EXPAND_LABEL}
            action={TOGGLE_ACTION}
            plain
            onPress={() => void expand($)}
          />
        </Box>
      </Box>
    );
  });

  on(
    "ui.render",
    { component: "Pane", requestId: PANE, surface: "terminal" },
    async ($, e) => {
      const state = await read($, ask);
      const ui = $.ui.resolve(e);
      const { Box, Button, Client, Input } = ui;
      // why: out of the full seat the band already shows the form, with more
      // room for the person's keys than a second copy beside it.
      if (e.props.placement !== "full") {
        if (wasFull) void collapse($);
        return <Box />;
      }
      wasFull = true;
      if (!form || state.questions.length === 0) return <Box />;
      const { tab } = state;
      return (
        <Box flexDirection="column" width={e.props.bodyColumns} paddingX={1}>
          <Box flexDirection="row">
            <Button
              key="back"
              label={BACK_LABEL}
              hotkey={BACK_KEY}
              action={TOGGLE_ACTION}
              plain
              dimColor
              onPress={() => collapse($)}
            />
            {/* why: the element with the keys is scrolled into view, so it sits on top. */}
            <Client
              key="keys"
              module="./keys.tsx"
              width={1}
              height={1}
              autoFocus
            />
          </Box>
          {drawForm($, ui, state, {
            columns: e.props.bodyColumns - COLUMN_GAP,
            rows: e.props.scroll.bodyRows - 1,
            typed: (
              <Input
                key="free"
                placeholder={FREE_PLACEHOLDER}
                value={currentQuestion(state)?.free ?? ""}
                submitLabel="responder"
                autoFocus
                onSubmit={(text) => press($, tab, focusedRow(state), text)}
              />
            )
          })}
          {isOnFreeRow(state) && (
            <Client key="below" module="./keys.tsx" height={1} />
          )}
        </Box>
      );
    }
  );

  on("ui.message", { element: "keys" }, ($, e, next) => {
    const { key, ctrl, meta } = e.data as ClientKeyEvent;
    if (!form || !isExpanded || ctrl || meta) return next(e);
    const digit = /^[1-9]$/.test(key) ? Number(key) - 1 : -1;
    if (key === BACK_KEY) void collapse($);
    else if (digit >= 0) {
      const last = currentQuestion(form)?.options.length ?? 1;
      if (digit <= last) void press($, form.tab, digit, "");
    } else act($, key, false, "");
    return next(e);
  });

  on("ui.close", { id: PANE }, async ($, e, next) => {
    const closed = await next(e);
    isExpanded = false;
    return closed;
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
