import { expect, mock, test } from "claude-code/testing";

import { answersOf, focusRow, goToTab, pressRow } from "../hooks/form";
import { rowLabels, wrappedRows } from "../hooks/register";

const band = (bodyColumns = 150, props = {}) =>
  ({
    plugin: "ask-preview",
    component: "AbovePrompt",
    requestId: "band",
    surface: "terminal",
    props: {
      hasSurvey: false,
      isCollapsed: false,
      isWorking: true,
      maxRows: 20,
      bodyColumns,
      scroll: { offset: 0, bodyRows: 20 },
      view: {},
      ...props
    }
  }) as const;

const PLAIN = {
  question: "Qual banco?",
  header: "Banco",
  multiSelect: false,
  options: [
    { label: "PostgreSQL", description: "**Servidor** dedicado" },
    { label: "SQLite", description: "Um `arquivo` só" }
  ]
};

const QUESTION = {
  ...PLAIN,
  options: PLAIN.options.map((option) => ({
    ...option,
    preview: option.description
  }))
};

type Engine = {
  clock: ReturnType<typeof mock.clock>;
  passed: any[];
  native: number;
  draft: string;
  surfaces: string[];
  ran: string[][];
  canRun: boolean;
  env: Record<string, string>;
  panes: any[];
  closed: string[];
  opened: Promise<void>;
  interrupt: () => void;
};

// invariant: the idle child ends only through `interrupt`, as when the turn aborts.
function engine(on: any): Engine {
  let markOpened: () => void = () => {};
  let interrupt: () => void = () => {};
  const interrupted = new Promise<void>((resolve) => (interrupt = resolve));
  const state: Engine = {
    clock: mock.clock(on),
    passed: [],
    native: 0,
    draft: "",
    surfaces: ["terminal"],
    ran: [],
    canRun: true,
    env: {},
    panes: [],
    closed: [],
    opened: new Promise((resolve) => (markOpened = resolve)),
    interrupt
  };
  on("process.spawn", async function* () {
    markOpened();
    await interrupted;
    return { value: { code: 0, signal: null } };
  });
  on("process.run", (_: any, e: any) => {
    if (!state.canRun) throw new Error("ENOENT");
    state.ran.push([...e.argv]);
    return { value: { exitCode: 0, stdout: "", stderr: "" } };
  });
  on("env.get", (_: any, e: any) => ({ value: state.env[e.name] }));
  on("prompt.read", () => ({
    value: { text: state.draft, cursor: state.draft.length }
  }));
  on("prompt.fill", (_: any, e: any) => {
    state.draft = e.text;
    return { isFilled: true, text: e.text, cursor: e.text.length };
  });
  on("session.surfaces", () => ({ value: state.surfaces }));
  on("ui.focus", { plugin: "*" }, () => ({}));
  on("ui.open", (_: any, e: any) => {
    state.panes.push(e);
    return { value: { isPlaced: true } };
  });
  on("ui.close", (_: any, e: any) => {
    state.closed.push(e.id);
    return { value: undefined };
  });
  on("tool.call", (_: any, e: any) => {
    state.native++;
    state.passed.push(e.questions);
    return { result: "native" };
  });
  return state;
}

// why: typing `$.tool.call` against the full tool union trips TS2589.
const ask = ($: any, questions: unknown[]): Promise<any> =>
  $.tool.call({ tool: "AskUserQuestion", questions });

const focus = ($: any, element: string) =>
  $.ui.focus({
    component: "AbovePrompt",
    requestId: "band",
    plugin: "ask-preview",
    element,
    origin: { kind: "person" }
  });

// why: the question is drawn only once the hook has stored it.
async function open($: any, beneath: Engine, columns = 150) {
  await beneath.opened;
  await beneath.clock.settle();
  const ui = await $.ui.mount(band(columns));
  return {
    ui,
    shown: async () => (await ui.find({ type: "Markdown" }))?.props.text
  };
}

async function answerFirstOption($: any, beneath: Engine) {
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);
  await ui.press({ key: "opt-0" });
  expect((await answer).result.answers).toEqual({
    "Qual banco?": "PostgreSQL"
  });
  await ui.unmount();
}

const form = (...multi: boolean[]) => ({
  questions: multi.map((isMulti, index) => ({
    header: `H${index}`,
    question: `Q${index}?`,
    isMulti,
    options: ["A", "B"].map((label) => ({ label, explanation: "" })),
    chosen: [],
    free: "",
    focused: 0
  })),
  tab: 0,
  submitFocused: 0
});

test("tabs stop at the first question and at the submit tab", () => {
  const two = form(false, false);
  expect(goToTab(two, -1).tab).toBe(0);
  expect(goToTab(two, 2).tab).toBe(2);
  expect(goToTab(two, 3).tab).toBe(2);
  expect(goToTab(form(false), 1).tab).toBe(0);
});

test("the focus wraps past the first and last rows", () => {
  expect(focusRow(form(false), -1).questions[0]!.focused).toBe(2);
  expect(focusRow(form(false), 3).questions[0]!.focused).toBe(0);
  expect(focusRow(form(true), -1).questions[0]!.focused).toBe(3);
  expect(focusRow(form(true), 4).questions[0]!.focused).toBe(0);
  const submit = goToTab(form(false, false), 2);
  expect(focusRow(submit, -1).submitFocused).toBe(1);
  expect(focusRow(submit, 2).submitFocused).toBe(0);
});

test("a lone question answers at once, several end on the submit tab", () => {
  expect(pressRow(form(false), 1).outcome).toBe("submit");

  const first = pressRow(form(false, false), 1);
  expect([first.outcome, first.form.tab]).toEqual([undefined, 1]);
  const second = pressRow(first.form, 0);
  expect([second.outcome, second.form.tab]).toEqual([undefined, 2]);
  expect(answersOf(second.form)).toEqual({ "Q0?": "B", "Q1?": "A" });
  expect(pressRow(second.form, 0).outcome).toBe("submit");
  expect(pressRow(second.form, 1).outcome).toBe("cancel");
});

test("a revisited question keeps its mark and takes a new answer", () => {
  const back = goToTab(pressRow(form(false, false), 1).form, 0);
  expect(rowLabels(back)).toEqual(["A", "B ✔", "Outra resposta…"]);
  expect(answersOf(pressRow(back, 0).form)).toEqual({ "Q0?": "A" });
});

test("a multi-select toggles, keeps the tab and joins its answers", () => {
  const picked = pressRow(pressRow(form(true, false), 1).form, 0).form;
  expect(picked.tab).toBe(0);
  const typed = pressRow(picked, 2, " C ");
  expect(typed.tookDraft).toBe(true);
  expect(rowLabels(typed.form)).toEqual(["[✔] A", "[✔] B", "[✔] C", "Próxima"]);
  expect(answersOf(typed.form)).toEqual({ "Q0?": "A, B, C" });
  expect(pressRow(typed.form, 3).form.tab).toBe(1);
  expect(answersOf(pressRow(typed.form, 0).form)).toEqual({ "Q0?": "B, C" });
});

test("a lone multi-select is sent only with an answer", () => {
  expect(pressRow(form(true), 3).outcome).toBe(undefined);
  expect(pressRow(pressRow(form(true), 0).form, 3).outcome).toBe("submit");
});

test("a typed answer replaces the option picked", () => {
  const picked = goToTab(pressRow(form(false, false), 1).form, 0);
  expect(pressRow(picked, 2, "  ").form.tab).toBe(0);
  const typed = pressRow(picked, 2, "mysql");
  expect([typed.form.tab, typed.tookDraft]).toEqual([1, true]);
  expect(answersOf(typed.form)).toEqual({ "Q0?": "mysql" });
});

test("a press on an option answers the tool", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);

  await ui.press({ key: "opt-1" });

  expect((await answer).result.answers).toEqual({ "Qual banco?": "SQLite" });
  expect(beneath.native).toBe(0);
  expect(await ui.find({ type: "Markdown" })).toBeFalsy();
  await ui.unmount();
});

for (const columns of [150, 60]) {
  test(`the explanation follows the focus (${columns})`, async ($, on) => {
    const beneath = engine(on);
    const answer = ask($, [QUESTION]);
    const { ui, shown } = await open($, beneath, columns);
    expect(await shown()).toBe("**Servidor** dedicado");

    await focus($, "opt-1");

    expect(await shown()).toBe("Um `arquivo` só");
    await ui.press({ key: "opt-0" });
    await answer;
    await ui.unmount();
  });
}

test("wrapped rows count long and blank lines", () => {
  expect(wrappedRows("12345\n\n123", 3)).toBe(4);
  expect(wrappedRows("[ab](file:///a/very/long/path)", 4)).toBe(1);
});

test("the status line hides only while a question is open", async ($, on) => {
  const beneath = engine(on);
  const line = await $.ui.mount({
    plugin: "ask-preview",
    component: "StatusLine",
    requestId: "status",
    surface: "terminal",
    props: {
      text: "minha linha",
      isManaged: false,
      isWorking: true,
      maxRows: 5,
      columns: 150
    }
  } as any);
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);
  expect(await line.keepsBeneath()).toBe(false);

  await ui.press({ key: "opt-0" });
  await answer;
  expect(await line.keepsBeneath()).toBe(true);
  await line.unmount();
  await ui.unmount();
});

test("the preview is framed only where the frame fits", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  await beneath.opened;
  await beneath.clock.settle();
  const gaps = async (maxRows: number) => {
    const ui = await $.ui.mount(band(150, { maxRows }));
    const boxes = await ui.findAll({ type: "Box" });
    await ui.unmount();
    return boxes.filter(({ props }: any) => props.gap === 1).length;
  };
  const frames = async (maxRows: number) => {
    const ui = await $.ui.mount(band(150, { maxRows }));
    const boxes = await ui.findAll({ type: "Box" });
    await ui.unmount();
    return boxes.filter(({ props }: any) => props.borderStyle).length;
  };

  expect(await frames(12)).toBe(2);
  expect(await frames(4)).toBe(1);
  expect(await gaps(40)).toBe(0);

  beneath.interrupt();
  await answer;
});

test("a collapsed band hands over to the native dialog", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  await beneath.opened;
  await beneath.clock.settle();
  const ui = await $.ui.mount(band(150, { isCollapsed: true }));

  expect((await answer).result).toBe("native");
  await ui.unmount();
});

test("a session that draws no band asks natively", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  await beneath.clock.settle();
  await beneath.clock.advance(2000);

  expect((await answer).result).toBe("native");
});

test("vscode links are drawn as links and open in VS Code", async ($, on) => {
  const beneath = engine(on);
  const options = [
    {
      label: "A",
      description: "",
      preview: "[x](vscode://file/tmp/a.ts:3) [y](https://e.com)"
    }
  ];
  const answer = ask($, [{ ...QUESTION, options }]);
  const { ui, shown } = await open($, beneath);
  expect(await shown()).toBe("[x](file:///tmp/a.ts:3) [y](https://e.com)");

  const markdown: any = await ui.find({ type: "Markdown" });
  expect(markdown.props.key ?? markdown.key).toBe("explanation");
  await ui.press({
    key: "explanation",
    link: { href: "file:///tmp/a.ts:3" }
  } as any);
  expect(beneath.ran).toEqual([["xdg-open", "vscode://file/tmp/a.ts:3"]]);

  await ui.press({ key: "opt-0" });
  await answer;
  await ui.unmount();
});

const SECOND = { ...QUESTION, question: "E no teste?", header: "Teste" };

test("several questions are sent together from the submit tab", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION, SECOND]);
  const { ui } = await open($, beneath);
  const settle = () => beneath.clock.advance(300);

  await ui.press({ key: "opt-1" });
  await ui.press({ key: "opt-1" });
  await settle();
  expect(await ui.find({ text: /^E no teste\?$/ })).toBeDefined();
  await ui.press({ key: "tab-2" });
  expect(await ui.find({ text: /Sem resposta/ })).toBeDefined();
  await ui.press({ key: "tab-1" });
  await ui.press({ key: "opt-0" });
  await settle();
  await ui.press({ key: "opt-0" });

  expect((await answer).result.answers).toEqual({
    "Qual banco?": "SQLite",
    "E no teste?": "PostgreSQL"
  });
  expect(beneath.native).toBe(0);
  await ui.unmount();
});

test("cancelling refuses the call and asks nothing else", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION, SECOND]);
  const { ui } = await open($, beneath);
  await ui.press({ key: "tab-2" });

  await ui.press({ key: "opt-1" });

  expect((await answer).deny).toMatch(/cancelled/);
  expect(beneath.native).toBe(0);
  await ui.unmount();
});

test("the draft becomes the typed answer and leaves the box", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);
  beneath.draft = "MySQL";

  await ui.press({ key: "opt-2" });

  expect((await answer).result.answers).toEqual({ "Qual banco?": "MySQL" });
  expect(beneath.draft).toBe("");
  await ui.unmount();
});

test("the typed-answer row keeps the numbers but frees the digits", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);
  const first = async () => (await ui.find({ key: "opt-0" }))?.props as any;
  expect((await first()).hotkey).toBe("1");

  await ui.press({ key: "opt-2" });

  expect((await first()).hotkey).toBe(undefined);
  expect((await first()).label).toBe("1: PostgreSQL");
  await ui.press({ key: "opt-0" });
  await answer;
  await ui.unmount();
});

test("a multi-select is drawn with boxes and answered here", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [{ ...QUESTION, multiSelect: true }]);
  const { ui } = await open($, beneath);

  await ui.press({ key: "opt-0" });
  await ui.press({ key: "opt-1" });
  await ui.press({ key: "opt-3" });

  expect((await answer).result.answers).toEqual({
    "Qual banco?": "PostgreSQL, SQLite"
  });
  await ui.unmount();
});

test("repeated questions stay native", async ($, on) => {
  const beneath = engine(on);
  await ask($, [QUESTION, QUESTION]);
  expect(beneath.native).toBe(1);
});

test("a second question while one is open stays native", async ($, on) => {
  const beneath = engine(on);
  const first = ask($, [QUESTION]);
  await beneath.opened;

  expect((await ask($, [QUESTION])).result).toBe("native");

  beneath.interrupt();
  await first;
});

const WITH_PREVIEW = {
  ...QUESTION,
  options: QUESTION.options.map((option) => ({
    ...option,
    preview: `# ${option.label}`
  }))
};

test("a preview is drawn in place of the description", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [WITH_PREVIEW]);
  await beneath.opened;
  await beneath.clock.settle();
  const ui = await $.ui.mount(band());

  expect((await ui.find({ type: "Markdown" }))?.props.text).toBe(
    "# PostgreSQL"
  );

  beneath.interrupt();
  await answer;
  await ui.unmount();
});

// hazard: Claude Code 2.1.355 refuses a call whose options carry `preview`.
test("the native dialog never receives a preview", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [WITH_PREVIEW]);
  await beneath.opened;
  beneath.interrupt();
  await answer;
  await ask($, [WITH_PREVIEW, WITH_PREVIEW]);

  expect(beneath.passed).toEqual([[PLAIN], [PLAIN, PLAIN]]);
});

for (const surfaces of [["vscode"], ["desktop"], []]) {
  test(`outside the terminal the previews go on (${surfaces})`, async ($, on) => {
    const beneath = engine(on);
    beneath.surfaces = surfaces;

    expect((await ask($, [WITH_PREVIEW])).result).toBe("native");
    expect(beneath.passed).toEqual([[WITH_PREVIEW]]);
  });
}

test("a phone attached to a terminal session changes nothing", async ($, on) => {
  const beneath = engine(on);
  beneath.surfaces = ["terminal", "mobile"];
  await answerFirstOption($, beneath);
});

// why: the hook runs ahead of the engine's validation, so it meets input the
// engine would refuse; that input goes on, and the next question still opens.
test("malformed questions go to the engine and lock nothing", async ($, on) => {
  const beneath = engine(on);
  const many = Array.from({ length: 12 }, (_, i) => ({
    label: `o${i}`,
    description: ""
  }));
  const malformed: unknown[] = [
    undefined,
    null,
    "x",
    [],
    [null],
    [{}],
    [{ ...QUESTION, options: undefined }],
    [{ ...QUESTION, options: [] }],
    [{ ...QUESTION, options: [null, null] }],
    [{ ...QUESTION, options: many }]
  ];

  for (const questions of malformed) {
    expect((await ask($, questions as unknown[])).result).toBe("native");
  }
  const answer = ask($, [QUESTION]);
  await beneath.opened;
  beneath.interrupt();
  await answer;
});

const ALERT = ["python3", "/aipp/hooks/scripts/notify_sound.py"];

test("the alert plays once, when the question is drawn", async ($, on) => {
  const beneath = engine(on);
  beneath.env = { AI_PROJECT_ROOT_DIR: "/aipp" };
  const answer = ask($, [QUESTION, SECOND]);
  await beneath.opened;
  await beneath.clock.settle();
  expect(beneath.ran).toEqual([]);

  const { ui } = await open($, beneath);
  await ui.press({ key: "opt-0" });
  await beneath.clock.advance(300);
  expect(beneath.ran).toEqual([ALERT]);

  beneath.interrupt();
  await answer;
  await ui.unmount();
});

// why: there the settings hook plays it, so a second one would overlap.
test("a question handed over undrawn plays no alert", async ($, on) => {
  const beneath = engine(on);
  beneath.env = { AI_PROJECT_ROOT_DIR: "/aipp" };
  const answer = ask($, [QUESTION]);
  await beneath.opened;
  await beneath.clock.settle();
  const ui = await $.ui.mount(band(150, { isCollapsed: true }));

  expect((await answer).result).toBe("native");
  expect(beneath.ran).toEqual([]);
  await ui.unmount();
});

test("an alert that fails leaves the question open", async ($, on) => {
  const beneath = engine(on);
  beneath.env = { AI_PROJECT_ROOT_DIR: "/aipp" };
  beneath.canRun = false;
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);

  await ui.press({ key: "opt-1" });

  expect((await answer).result.answers).toEqual({ "Qual banco?": "SQLite" });
  await ui.unmount();
});

for (const value of ["1", " 1 "]) {
  test(`an autonomous session asks natively (${value})`, async ($, on) => {
    const beneath = engine(on);
    beneath.env = { AIPP_AUTONOMOUS: value, AI_PROJECT_ROOT_DIR: "/aipp" };
    beneath.interrupt();

    expect((await ask($, [WITH_PREVIEW])).result).toBe("native");
    expect(beneath.passed).toEqual([[PLAIN]]);
    // why: a format refusal would have Claude ask again, not stop asking.
    expect((await ask($, [PLAIN])).result).toBe("native");
    expect(beneath.ran).toEqual([]);
  });
}

test("AIPP_AUTONOMOUS=0 still draws the question", async ($, on) => {
  const beneath = engine(on);
  beneath.env = { AIPP_AUTONOMOUS: "0" };
  await answerFirstOption($, beneath);
});

const labelled = (label: string) => ({
  ...QUESTION,
  options: [{ ...QUESTION.options[0]!, label }, QUESTION.options[1]!]
});

for (const [name, asked, reason] of [
  ["a long header", { ...QUESTION, header: "Treze letras!" }, /header/],
  ["a long label", labelled("um dois três quatro cinco seis"), /label/],
  ["no preview", PLAIN, /preview/],
  [
    "a blank preview",
    {
      ...QUESTION,
      options: [QUESTION.options[0]!, { ...PLAIN.options[1]!, preview: " " }]
    },
    /preview/
  ],
  [
    "a code reference",
    { ...QUESTION, question: "Mudar src/db.ts:12?" },
    /src\/db\.ts:12/
  ]
] as const) {
  test(`a question with ${name} is refused unseen`, async ($, on) => {
    const beneath = engine(on);
    // why: the interruption ends a question wrongly opened, so a miss fails fast.
    beneath.interrupt();

    expect((await ask($, [SECOND, asked])).deny).toMatch(reason);
    expect(beneath.native).toBe(0);
  });
}

const asker = {
  name: "asker",
  register: (on: any) => {
    on("turn.complete", async ($: any) => ({
      text: await $.ui.ask("Ligar o MCP aipp:github?", ["Sim", "Não"])
    }));
  }
};

// why: `$.ui.ask` cannot send a preview, and the asking mod takes a refusal
// for a dismissal, so the person would have said no without being asked.
test(
  "a question another mod asks is drawn without previews",
  { plugins: [asker] },
  async ($, on) => {
    const beneath = engine(on);
    const answer = $.turn.complete({ turnId: "t1", answer: "ok" } as never);
    // why: a refused question never opens, so its error must end the wait.
    await Promise.race([beneath.opened, answer]);
    const { ui } = await open($, beneath);

    await ui.press({ key: "opt-0" });

    expect(((await answer) as any).text).toBe("Sim");
    expect(beneath.native).toBe(0);
    await ui.unmount();
  }
);

test("one refusal names every problem", async ($, on) => {
  const beneath = engine(on);
  beneath.interrupt();
  const asked = { ...PLAIN, header: "Treze letras!", question: "Ver a.py:3?" };

  const { deny } = await ask($, [asked]);

  for (const part of [/header/, /preview/, /a\.py:3/]) {
    expect(deny).toMatch(part);
  }
});

for (const [name, asked] of [
  ["a header of 12", { ...QUESTION, header: "Doze letras!" }],
  ["a label of five words", labelled(" um dois três quatro  cinco ")],
  ["a multi-select without previews", { ...PLAIN, multiSelect: true }],
  ["a host and port", { ...QUESTION, question: "Usar db.internal:5432?" }],
  ["a file without a line", { ...QUESTION, question: "Mudar src/db.ts?" }]
] as const) {
  test(`${name} is asked`, async ($, on) => {
    const beneath = engine(on);
    const answer = ask($, [asked]);
    const { ui, shown } = await open($, beneath);
    expect(await shown()).toBe("**Servidor** dedicado");

    beneath.interrupt();
    await answer;
    await ui.unmount();
  });
}

const pane = (columns = 150) =>
  ({
    plugin: "ask-preview",
    component: "Pane",
    requestId: "ask-preview",
    surface: "terminal",
    props: {
      title: "Pergunta",
      isFocused: true,
      bodyColumns: columns,
      placement: "full",
      scroll: { offset: 0, bodyRows: 40 },
      view: {}
    }
  }) as any;

async function expand($: any, beneath: Engine, columns = 150) {
  const { ui } = await open($, beneath);
  await ui.press({ key: "expand" });
  const full = await $.ui.mount(pane(columns));
  const settle = () => beneath.clock.advance(300);
  return { ui, full, settle };
}

test("the full pane shows the question, its options and the preview", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [WITH_PREVIEW]);
  const { ui, full } = await expand($, beneath);

  expect(beneath.panes[0]).toMatchObject({
    id: "ask-preview",
    placement: "full"
  });
  expect(await full.find({ text: /^Qual banco\?$/ })).toBeTruthy();
  for (const key of ["opt-0", "opt-1", "opt-2"]) {
    expect(await full.find({ key })).toBeTruthy();
  }
  const shown = async () => (await full.find({ type: "Markdown" }))?.props.text;
  expect(await shown()).toBe("# PostgreSQL");
  await full.key({ key: "down" });
  expect(await shown()).toBe("# SQLite");
  await full.key({ key: "up" });
  await full.key({ key: "down" });

  await full.key({ key: "return" });

  expect((await answer).result.answers).toEqual({ "Qual banco?": "SQLite" });
  expect(beneath.closed).toEqual(["ask-preview"]);
  await full.unmount();
  await ui.unmount();
});

for (const [bodyRows, padding, optionGap] of [
  [24, 1, 1],
  [23, 0, 0]
] as const) {
  test(`the full pane frames each part (${bodyRows} rows)`, async ($, on) => {
    const beneath = engine(on);
    const answer = ask($, [QUESTION, SECOND]);
    const { ui, full } = await expand($, beneath);
    await full.unmount();
    const base = pane();
    const sized: any = await $.ui.mount({
      ...base,
      props: { ...base.props, scroll: { offset: 0, bodyRows } }
    });
    const framed = async () =>
      (await sized.findAll({ type: "Box" }))
        .map(({ props }: any) => props)
        .filter(({ borderStyle }: any) => borderStyle);

    const parts = await framed();
    expect(parts.map(({ paddingY }: any) => paddingY)).toEqual([
      padding,
      padding,
      padding
    ]);
    expect(parts.map(({ paddingX }: any) => paddingX)).toEqual([2, 2, 2]);
    expect(parts[1].gap).toBe(optionGap);
    expect(parts[1].width).toBe("1: Outra resposta… ◄".length + 6);
    // invariant: the frames side by side fill the row and never pass it.
    expect(parts[1].width + 2 + parts[2].width).toBe(parts[0].width);

    await sized.key({ key: "right" });
    await sized.key({ key: "right" });
    expect((await framed()).length).toBe(2);

    beneath.interrupt();
    await answer;
    await sized.unmount();
    await ui.unmount();
  });
}

for (const leave of ["key", "press"] as const) {
  test(`leaving the full pane keeps the question (${leave})`, async ($, on) => {
    const beneath = engine(on);
    const answer = ask($, [QUESTION]);
    const { ui, full } = await expand($, beneath);
    await beneath.clock.advance(1000);
    await full.key({ key: "down" });
    await full.key({ key: "e", ctrl: true });
    expect(beneath.closed).toEqual([]);

    if (leave === "key") await full.key({ key: "e" });
    else await full.press({ key: "back" });

    expect(beneath.closed).toEqual(["ask-preview"]);
    expect(beneath.native).toBe(0);
    expect((await ui.find({ key: "opt-1" }))?.props.label).toBe("SQLite ◄");
    await full.unmount();
    await ui.press({ key: "opt-1" });
    expect((await answer).result.answers).toEqual({ "Qual banco?": "SQLite" });
    expect(beneath.closed).toEqual(["ask-preview"]);
    await ui.unmount();
  });
}

test("one chord presses the button of either site, and both name it", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  const { ui, full } = await expand($, beneath);
  const there = (await ui.find({ key: "expand" }))?.props as any;
  const back = (await full.find({ key: "back" }))?.props as any;

  expect(there.action).toBe("app:cycleDiffBase");
  expect(back.action).toBe(there.action);
  expect(there.label).toContain("Ctrl+X B");
  expect(back.label).toContain("Ctrl+X B");

  await full.unmount();
  await ui.press({ key: "opt-0" });
  await answer;
  await ui.unmount();
});

test("several questions are answered from the full pane", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [{ ...QUESTION, multiSelect: true }, SECOND]);
  const { ui, full, settle } = await expand($, beneath);

  await full.key({ key: "1" });
  await full.key({ key: "down" });
  await full.key({ key: "space" });
  await full.key({ key: "right" });
  expect(await full.find({ text: /^E no teste\?$/ })).toBeTruthy();
  await full.key({ key: "2" });
  await settle();
  expect(await full.find({ text: /PostgreSQL, SQLite/ })).toBeTruthy();
  await full.key({ key: "return" });

  expect((await answer).result.answers).toEqual({
    "Qual banco?": "PostgreSQL, SQLite",
    "E no teste?": "SQLite"
  });
  await full.unmount();
  await ui.unmount();
});

test("a typed answer is taken in the full pane, not from the prompt", async ($, on) => {
  const beneath = engine(on);
  beneath.draft = "rascunho";
  const answer = ask($, [QUESTION]);
  const { ui, full } = await expand($, beneath);
  const label = async (key: string) =>
    ((await full.find({ key }))?.props as any).label;
  await full.key({ key: "3" });
  expect(await label("opt-2")).toMatch(/◄/);
  await $.ui.focus({
    component: "Pane",
    requestId: "ask-preview",
    plugin: "ask-preview",
    element: "opt-2",
    origin: { kind: "person" }
  } as any);
  expect(await label("opt-1")).toMatch(/◄/);
  await full.key({ key: "3" });

  await full.input({ key: "free", text: "MySQL" });

  expect((await answer).result.answers).toEqual({ "Qual banco?": "MySQL" });
  expect(beneath.draft).toBe("rascunho");
  await full.unmount();
  await ui.unmount();
});

test("a pane that is not full gives way to the band", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  const { ui, full } = await expand($, beneath);

  await full.redraw({ ...pane().props, placement: "dock" });

  expect(beneath.closed).toEqual(["ask-preview"]);
  await full.unmount();
  await ui.press({ key: "opt-0" });
  await answer;
  await ui.unmount();
});

test("a pane never seated full closes itself", async ($, on) => {
  const beneath = engine(on);
  const toasts: string[] = [];
  on("ui.toast", (_: any, e: any) => {
    toasts.push(e.text);
    return { value: undefined };
  });
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);
  await ui.press({ key: "expand" });
  const inline = pane();
  const seat = await $.ui.mount({
    ...inline,
    props: { ...inline.props, placement: "inline" }
  });
  expect(beneath.closed).toEqual([]);

  await beneath.clock.advance(1000);

  expect(beneath.closed).toEqual(["ask-preview"]);
  expect(toasts).toHaveLength(1);
  await seat.unmount();
  await ui.press({ key: "opt-0" });
  await answer;
  await ui.unmount();
});

test("a question never expanded closes no pane", async ($, on) => {
  const beneath = engine(on);
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);
  await ui.press({ key: "opt-0" });
  await answer;
  expect(beneath.closed).toEqual([]);
  await ui.unmount();
});

// why: the store file is shared by every session, so one mock stands for it.
async function remote(
  $: any,
  on: any,
  stored: Record<string, unknown> | "locked" = {}
) {
  const beneath = engine(on);
  if (stored === "locked") {
    on("store.get", () => ({ value: undefined }));
    on("store.set", () => {
      throw new Error("locked");
    });
  } else mock.store(on, stored);
  on("session.start", () => ({ cwd: "/work" }));
  on("command.register", () => ({ value: undefined }));
  on("prompt.submit", (_: any, e: any) => ({ text: e.text }));
  await $.session.start({
    surface: "terminal",
    isInteractive: true,
    cwd: "/work"
  });
  return {
    beneath,
    command: async (args: string): Promise<string> =>
      (await $.command.run({ command: "ask-preview", args })).text,
    submit: (kind: string) =>
      $.prompt.submit({ text: "oi", wait: false, origin: { kind } })
  };
}

test("/ask-preview off asks natively and on draws again", async ($, on) => {
  const { beneath, command } = await remote($, on);

  expect(await command(" OFF ")).toContain("desligado");
  expect((await ask($, [WITH_PREVIEW])).result).toBe("native");
  // why: switched off, the format rules rest too, as in an autonomous session.
  expect((await ask($, [PLAIN])).result).toBe("native");
  expect(beneath.passed).toEqual([[PLAIN], [PLAIN]]);

  expect(await command("on")).toContain("está ligado");
  await answerFirstOption($, beneath);
});

test("off is read from what another session stored", async ($, on) => {
  const { command } = await remote($, on, { enabled: false });

  expect((await ask($, [WITH_PREVIEW])).result).toBe("native");
  expect(await command("")).toContain("desligado");
});

for (const args of ["", "talvez"]) {
  test(`/ask-preview "${args}" tells the state and changes nothing`, async ($, on) => {
    const { beneath, command } = await remote($, on);

    expect(await command(args)).toContain("está ligado");
    await answerFirstOption($, beneath);
  });
}

test("off hands the open question to the native dialog", async ($, on) => {
  const { beneath, command } = await remote($, on);
  const answer = ask($, [WITH_PREVIEW]);
  const { ui } = await open($, beneath);
  await command("on");
  expect(beneath.native).toBe(0);
  await command("off");

  expect((await answer).result).toBe("native");
  expect(beneath.passed).toEqual([[PLAIN]]);
  await ui.unmount();
});

test("off frees the open question even when it cannot be stored", async ($, on) => {
  const { beneath, command } = await remote($, on, "locked");
  const answer = ask($, [WITH_PREVIEW]);
  const { ui } = await open($, beneath);

  expect(await command("off")).toContain("Não foi possível gravar");
  expect((await answer).result).toBe("native");
  await ui.unmount();
});

test("a prompt from the phone asks natively until one from the terminal", async ($, on) => {
  const { beneath, submit } = await remote($, on);

  await submit("bridge");
  expect((await ask($, [WITH_PREVIEW])).result).toBe("native");
  // why: a notification says nothing about where the person is.
  await submit("task-notification");
  expect((await ask($, [WITH_PREVIEW])).result).toBe("native");
  expect(beneath.passed).toEqual([[PLAIN], [PLAIN]]);

  await submit("composer");
  await answerFirstOption($, beneath);
});

test("after a phone prompt the state tells the questions are native", async ($, on) => {
  const { command, submit } = await remote($, on);

  await submit("bridge");
  for (const args of ["", "on"]) {
    expect(await command(args)).toContain("último prompt veio do celular");
  }
  expect(await command("off")).toContain("desligado");

  await submit("composer");
  expect(await command("on")).toContain("aparecem no terminal");
});
