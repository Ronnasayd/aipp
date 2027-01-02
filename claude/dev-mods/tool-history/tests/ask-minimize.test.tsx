import { expect, test } from "claude-code/testing";
import { BAND, setupHooks } from "./helpers";

const question = (text: string) =>
  ({
    tool: "AskUserQuestion",
    questions: [
      { question: text, header: "H", options: [], multiSelect: false }
    ]
  }) as never;

/** Mocks the pane seat and holds every question until the test answers it. */
function setupAsk(on: any, seat: any = { isPlaced: true }) {
  const log: string[] = [];
  const answers: Array<(ran: object) => void> = [];
  let isUp = false;
  const state = { seat, closeByHand: () => (isUp = false) };
  setupHooks(on);
  on("ui.open", () => {
    log.push("open");
    isUp = true;
    return { value: state.seat };
  });
  on("ui.close", () => {
    log.push("close");
    isUp = false;
    return { value: undefined };
  });
  on("ui.panes", () => ({
    value: isUp
      ? [
          {
            id: "tool-history",
            title: "",
            isShown: true,
            isFocused: false,
            isPlaced: state.seat.isPlaced
          }
        ]
      : []
  }));
  on("session.end", (_: any, e: any) => ({ sessionId: e.sessionId }));
  on("tool.call", { tool: "AskUserQuestion" }, () => {
    log.push("ask");
    return new Promise((resolve) => answers.push(resolve));
  });
  return { log, answers, state };
}

const until = async (done: () => boolean) => {
  for (let i = 0; i < 200 && !done(); i++)
    await new Promise((resolve) => (globalThis as any).setTimeout(resolve, 1));
  expect(done()).toBe(true);
};
const toggle = ($: any) =>
  $.command.run({ command: "tool-history", args: "" } as never);
const ask = ($: any, call: never): Promise<unknown> => $.tool.call(call);
const answer = { result: {}, text: "ok" };

test("an open pane minimizes during a question and comes back", async ($, on) => {
  const { log, answers } = setupAsk(on);
  await toggle($);
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });

  const asked = ask($, question("a?"));
  await until(() => answers.length === 1);
  expect(log).toEqual(["open", "close", "ask"]);
  expect(await band.find({ type: "Button", key: "expand" })).toBeTruthy();

  answers[0]?.(answer);
  await asked;
  expect(log).toEqual(["open", "close", "ask", "open"]);
  expect(await band.find({ type: "Button", key: "collapse" })).toBeTruthy();
  await band.unmount();
});

test("a pane that is not up stays closed after a question", async ($, on) => {
  const { log, answers, state } = setupAsk(on);
  await toggle($);
  state.closeByHand();
  const asked = ask($, question("a?"));
  await until(() => answers.length === 1);
  answers[0]?.(answer);
  await asked;
  expect(log).toEqual(["open", "ask"]);
});

test("parallel questions reopen the pane only after the last", async ($, on) => {
  const { log, answers } = setupAsk(on);
  await toggle($);
  const first = ask($, question("a?"));
  await until(() => answers.length === 1);
  const second = ask($, question("b?"));
  await until(() => answers.length === 2);
  answers[0]?.(answer);
  await first;
  expect(log).toEqual(["open", "close", "ask", "ask"]);
  answers[1]?.(answer);
  await second;
  expect(log.at(-1)).toBe("open");
});

test("/clear during a question leaves the pane closed", async ($, on) => {
  const { log, answers } = setupAsk(on);
  await toggle($);
  const asked = ask($, question("a?"));
  await until(() => answers.length === 1);
  await $.session.end({ reason: "clear", sessionId: "s" } as never);
  answers[0]?.(answer);
  await asked;
  expect(log.filter((one) => one === "open").length).toBe(1);
});

test("a pane the terminal will not seat again keeps the expand button", async ($, on) => {
  const { answers, state } = setupAsk(on);
  await toggle($);
  state.seat = { isPlaced: false, reason: "narrow" };
  const asked = ask($, question("a?"));
  await until(() => answers.length === 1);
  answers[0]?.(answer);
  await asked;
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });
  expect(await band.find({ type: "Button", key: "expand" })).toBeTruthy();
  await band.unmount();
});
