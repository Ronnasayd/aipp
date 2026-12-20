import { expect, mock, test } from "claude-code/testing";

const BAND = {
  plugin: "statusline-band",
  component: "AbovePrompt",
  requestId: "above-prompt",
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 80,
    scroll: { offset: 0, bodyRows: 10 },
    view: {}
  }
} as const;

const OUTPUT =
  "me@x.io\n\x1b]8;;vscode://file/work\x07aipp\x1b]8;;\x07 \x1b]8;;https://github.com/o/r\x1b\\main\x1b]8;;\x1b\\\n";
const USAGE = {
  input_tokens: 10,
  output_tokens: 20,
  cache_read_input_tokens: 90,
  cache_creation_input_tokens: 0
};
const STEP_MS = 500;
const AFTER_TICK_MS = 2100;

const SESSION: Record<string, unknown> = {
  "session.root": "/work",
  "session.cwd": "/work",
  "session.model": "claude-opus-5-5",
  "session.id": "s",
  "session.repo": undefined,
  "session.info": {},
  "session.version": { version: "1" },
  "session.usage": {
    context: { tokens: 1000, window: 200000 },
    rateLimits: [],
    startedAt: 0,
    promptCache: { isWarm: true, ttl: "5m" }
  }
};

/**
 * Starts a session on `surfaces` whose statusLine script prints OUTPUT.
 * @returns The mocked clock, every opener argv and every script stdin.
 */
async function start($: any, on: any, surfaces: readonly string[]) {
  const clock = mock.clock(on, { now: 0 });
  const opened: string[][] = [];
  const payloads: any[] = [];
  on(
    "env.get",
    (_: any, e: any) =>
      ({
        value: e.name === "AI_PROJECT_ROOT_DIR" ? "/aipp" : undefined
      }) as never
  );
  on("process.run", (_: any, e: any) => {
    if (e.argv[0] === "bash") payloads.push(JSON.parse(e.init.stdin));
    else opened.push([...e.argv]);
    return { value: { exitCode: 0, stdout: OUTPUT, stderr: "" } } as never;
  });
  for (const [name, value] of Object.entries(SESSION))
    on(name as never, (() => ({ value })) as never);
  on("session.surfaces", () => ({ value: surfaces }) as never);
  on("turn.step", async function* () {
    await clock.advance(STEP_MS);
    return {
      turnId: "t",
      index: 0,
      answer: "",
      toolUses: [],
      stopReason: "end_turn",
      usage: { ...USAGE, model: "m" }
    };
  } as never);
  on(
    "ui.render",
    { component: "AbovePrompt" },
    () => ({ type: "Text", children: ["engine"] }) as never
  );
  on("session.start", (_: any, e: any) => ({ cwd: e.cwd }));
  await $.session.start({
    cwd: "/work",
    surface: surfaces[0],
    isInteractive: true
  });
  return { clock, opened, payloads };
}

// why: VS Code draws a non-https Link as plain text, so those links must be Buttons there
test("a non-https link is a Button that opens it; https stays a Link", async ($, on) => {
  const { clock, opened } = await start($, on, ["vscode"]);
  await clock.advance(AFTER_TICK_MS);
  const band = await $.ui.mount({ ...BAND, surface: "vscode" });
  expect(await band.find({ type: "Link" })).toBeDefined();
  const buttons = (await band.findAll({ type: "Button" })).filter(
    (button: any) => button.key !== "toggle"
  );
  expect(buttons).toHaveLength(1);
  await band.press({ key: buttons[0]!.key! });
  expect(opened).toEqual([["xdg-open", "vscode://file/work"]]);
  await band.unmount();
});

// why: the CLI draws the same script through settings.json statusLine; the band would repeat it
test("the terminal gets no band and a terminal-only session never runs the script", async ($, on) => {
  const { clock, payloads } = await start($, on, ["terminal"]);
  await clock.advance(AFTER_TICK_MS);
  expect(payloads).toEqual([]);
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });
  expect(await band.find({ type: "Text", text: "engine" })).toBeDefined();
  await band.unmount();
});

test("the payload carries the last main-thread step's usage, effort, API time and model name", async ($, on) => {
  const { clock, payloads } = await start($, on, ["terminal", "vscode"]);
  for await (const chunk of $.turn.step({
    turnId: "t",
    index: 0,
    model: "claude-opus-5-5",
    effort: "medium",
    messageCount: 1
  } as never))
    void chunk;
  await clock.advance(AFTER_TICK_MS);

  const payload = payloads.at(-1);
  expect(payload.model).toEqual({
    display_name: "Opus 5.5",
    id: "claude-opus-5-5"
  });
  expect(payload.effort).toEqual({ level: "medium" });
  expect(payload.context_window.current_usage).toMatchObject(USAGE);
  expect(payload.prompt_cache.hit_ratio).toBe(0.9);
  expect(payload.cost.total_api_duration_ms).toBe(STEP_MS);
});

test("the email toggles the band down to itself and back", async ($, on) => {
  const { clock } = await start($, on, ["vscode"]);
  await clock.advance(AFTER_TICK_MS);
  const band = await $.ui.mount({ ...BAND, surface: "vscode" });
  expect((await band.find({ type: "Button", key: "toggle" }))?.text).toBe(
    "me@x.io"
  );
  await band.press({ key: "toggle" });
  expect(await band.find({ type: "Link" })).toBeFalsy();
  expect(await band.find({ type: "Button", key: "toggle" })).toBeDefined();
  await band.press({ key: "toggle" });
  expect(await band.find({ type: "Link" })).toBeDefined();
  await band.unmount();
});
