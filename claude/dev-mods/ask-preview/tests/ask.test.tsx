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

const QUESTION = {
  question: "Qual banco?",
  header: "Banco",
  multiSelect: false,
  options: [
    { label: "PostgreSQL", description: "**Servidor** dedicado" },
    { label: "SQLite", description: "Um `arquivo` só" }
  ]
};

type Engine = {
  clock: ReturnType<typeof mock.clock>;
  passed: any[];
  native: number;
  draft: string;
  surfaces: string[];
  ran: string[][];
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
    opened: new Promise((resolve) => (markOpened = resolve)),
    interrupt
  };
  on("process.spawn", async function* () {
    markOpened();
    await interrupted;
    return { value: { code: 0, signal: null } };
  });
  on("process.run", (_: any, e: any) => {
    state.ran.push([...e.argv]);
    return { value: { exitCode: 0, stdout: "", stderr: "" } };
  });
  on("prompt.read", () => ({
    value: { text: state.draft, cursor: state.draft.length }
  }));
  on("prompt.fill", (_: any, e: any) => {
    state.draft = e.text;
    return { isFilled: true, text: e.text, cursor: e.text.length };
  });
  on("session.surfaces", () => ({ value: state.surfaces }));
  on("ui.focus", { plugin: "*" }, () => ({}));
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
  const frames = async (maxRows: number) => {
    const ui = await $.ui.mount(band(150, { maxRows }));
    const boxes = await ui.findAll({ type: "Box" });
    await ui.unmount();
    return boxes.filter(({ props }: any) => props.borderStyle).length;
  };

  expect(await frames(12)).toBe(2);
  expect(await frames(4)).toBe(1);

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

  expect(beneath.passed).toEqual([[QUESTION], [QUESTION, QUESTION]]);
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
  const answer = ask($, [QUESTION]);
  const { ui } = await open($, beneath);

  await ui.press({ key: "opt-0" });

  expect((await answer).result.answers).toEqual({
    "Qual banco?": "PostgreSQL"
  });
  await ui.unmount();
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
