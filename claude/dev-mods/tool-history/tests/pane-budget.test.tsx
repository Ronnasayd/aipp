import { expect, test } from "claude-code/testing";
import { PANE, setupHooks } from "./helpers";

test("pane caps total drawn chars and notes hidden older calls", async ($, on) => {
  setupHooks(on);
  on("ui.open", () => ({ value: { isPlaced: true } }));
  on("tool.call", () => ({ result: {}, text: "x".repeat(5000) }) as never);
  on("agent.list", () => ({ value: [] }) as never);

  await $.session.start({ cwd: "/", surface: "terminal", isInteractive: true });
  await $.command.run({ command: "tool-history", args: "" } as never);
  const pane = await $.ui.mount({ ...PANE, surface: "terminal" });
  for (let i = 0; i < 100; i++) {
    await $.tool.call({
      tool: "Bash",
      command: `echo ${i}`,
      tool_use_id: `c${i}`
    } as never);
  }

  const text = (await pane.find({ type: "Box", key: "list" }))?.text ?? "";
  expect(text.length).toBeLessThan(100000);
  expect(text).toContain("older items hidden");
  expect(text).toContain("echo 99");
  expect(text).not.toContain("echo 0");
});
