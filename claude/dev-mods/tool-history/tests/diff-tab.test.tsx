import { expect, test } from "claude-code/testing";
import { PANE, BAND, setupHooks } from "./helpers";

async function start(
  $: any,
  on: any,
  hasDifft: boolean,
  repoFiles: Record<string, string> = {}
) {
  setupHooks(on);
  on("ui.open", () => ({ value: { isPlaced: true } }));
  on("tool.call", () => ({ result: { text: "ok" } }) as never);
  on("agent.list", () => ({ value: [] }) as never);
  const runs: { argv: string[]; init?: { env?: Record<string, string> } }[] =
    [];
  on("process.run", (_: any, e: any) => {
    runs.push(e);
    if (e.argv[0] === "difft") {
      return {
        value: { exitCode: hasDifft ? 0 : 127, stdout: "", stderr: "" }
      } as never;
    }
    const isDiff = e.argv.includes("diff") && !e.argv.includes("--name-only");
    const listed = repoFiles[e.argv[1]];
    if (listed !== undefined) {
      return { value: { exitCode: 0, stdout: listed, stderr: "" } } as never;
    }
    return {
      value: {
        exitCode: 0,
        stdout: isDiff
          ? `\x1b[92;1mDIFF\x1b[0m ${e.argv.at(-1)}\x1b[38;2;255;0;0m!\x1b[K`
          : "",
        stderr: ""
      }
    } as never;
  });
  await $.session.start({ cwd: "/", surface: "terminal", isInteractive: true });
  await $.command.run({ command: "tool-history", args: "" } as never);
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });
  const pane = await $.ui.mount({ ...PANE, surface: "terminal" });
  return { band, pane, runs };
}

test("diff tab diffs only edited files, through difft when present", async ($, on) => {
  const writes: string[] = [];
  on("fs.write", (_: any, e: any) => {
    writes.push(e.path);
    return { value: undefined } as never;
  });
  on("fs.exists", () => ({ value: true }) as never);
  const { band, pane, runs } = await start($, on, true);
  await $.tool.call({ tool: "Bash", command: "ls", tool_use_id: "b" } as never);
  await $.tool.call({
    tool: "Edit",
    file_path: "/repo/a.ts",
    tool_use_id: "e"
  } as never);

  expect((await band.find({ type: "Button", key: "diff" }))?.text).toBe("📝");
  await band.press({ key: "diff" });

  const text = (await pane.find({ type: "Box", key: "list" }))?.text ?? "";
  expect(text).toBe("↗ VS CodeDIFF /repo/a.ts!");
  const diffRun = runs.find((r) => r.argv.includes("--color=always"))!;
  expect(diffRun.argv).toContain("--ext-diff");
  expect(diffRun.init?.env?.GIT_EXTERNAL_DIFF).toContain("--color always");
  const list = (await pane.find({ type: "Box", key: "list" })) as any;
  const drawn = list.children[0].children[1].children.map((seg: any) => [
    seg.props,
    seg.children[0]
  ]);
  expect(drawn).toEqual([
    [{ color: "greenBright", bold: true }, "DIFF"],
    [undefined, " /repo/a.ts"],
    [{ color: "#ff0000" }, "!"]
  ]);

  await pane.press({ key: "vscode-/repo/a.ts" });
  const show = runs.find((r) => r.argv[1] === "show")!;
  expect(show.argv).toEqual(["git", "show", "HEAD:./a.ts"]);
  const code = runs.find((r) => r.argv[0] === "code")!;
  expect(code.argv).toEqual([
    "code",
    "--diff",
    "/tmp/tool-history/HEAD_repo_a.ts",
    "/repo/a.ts"
  ]);
  expect(writes).toEqual(["/tmp/tool-history/HEAD_repo_a.ts"]);
});

test("diff tab falls back to plain git diff without difft", async ($, on) => {
  const { band, runs } = await start($, on, false);
  await $.tool.call({
    tool: "Write",
    file_path: "/repo/b.ts",
    tool_use_id: "w"
  } as never);
  await band.press({ key: "diff" });

  const diffRun = runs.find((r) => r.argv.includes("--color=always"))!;
  expect(diffRun.argv).toContain("--no-ext-diff");
});

test("diff tab says so when nothing was edited", async ($, on) => {
  const { band, pane } = await start($, on, true);
  await band.press({ key: "diff" });

  const text = (await pane.find({ type: "Box", key: "list" }))?.text ?? "";
  expect(text).toBe("No files edited in this session.");
});

test("diff tab marks an untracked file that is gone as removed", async ($, on) => {
  setupHooks(on);
  on("ui.open", () => ({ value: { isPlaced: true } }));
  on("tool.call", () => ({ result: { text: "ok" } }) as never);
  on("agent.list", () => ({ value: [] }) as never);
  on("fs.exists", () => ({ value: false }) as never);
  on(
    "process.run",
    () => ({ value: { exitCode: 1, stdout: "", stderr: "" } }) as never
  );
  await $.session.start({ cwd: "/", surface: "terminal", isInteractive: true });
  await $.command.run({ command: "tool-history", args: "" } as never);
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });
  const pane = await $.ui.mount({ ...PANE, surface: "terminal" });
  await $.tool.call({
    tool: "Write",
    file_path: "/tmp/gone.txt",
    tool_use_id: "w"
  } as never);
  await band.press({ key: "diff" });

  const list = (await pane.find({ type: "Box", key: "list" })) as any;
  const [seg] = list.children[0].children[1].children;
  expect(seg.children[0]).toBe("/tmp/gone.txt --- Removed");
  expect(seg.props).toEqual({ color: "redBright", bold: true });
});

test("diff tab also lists the session repo's changed and untracked files", async ($, on) => {
  const { band, runs } = await start($, on, true, {
    "rev-parse": "/repo\n",
    diff: "bash-edited.ts\0",
    "ls-files": "new.ts\0"
  });
  await band.press({ key: "diff" });

  const diffed = runs
    .filter((r) => r.argv[1] === "diff" && !r.argv.includes("--name-only"))
    .map((r) => r.argv.at(-1));
  expect(diffed).toEqual(["/repo/bash-edited.ts", "/repo/new.ts"]);
  const diffCwds = runs
    .filter((r: any) => r.argv.includes("--color=always"))
    .map((r: any) => r.init?.cwd);
  expect(diffCwds).toEqual(["/repo", "/repo"]);
  const nameOnly = runs.find((r) => r.argv.includes("--name-only"))!;
  expect(nameOnly.argv).toContain("--no-relative");
  expect(nameOnly.argv).toContain("--no-renames");
});

test("diff tab skips background colors and cuts long diffs at a line end", async ($, on) => {
  setupHooks(on);
  on("ui.open", () => ({ value: { isPlaced: true } }));
  on("tool.call", () => ({ result: { text: "ok" } }) as never);
  on("agent.list", () => ({ value: [] }) as never);
  on("fs.exists", () => ({ value: true }) as never);
  const line = `\x1b[38;2;255;0;0m${"x".repeat(80)}\x1b[0m\n`;
  on("process.run", (_: any, e: any) => {
    const stdout = e.argv.includes("--color=always")
      ? `\x1b[32;48;2;0;34;0mADD\x1b[0m\n${line.repeat(1000)}`
      : "";
    return { value: { exitCode: 0, stdout, stderr: "" } } as never;
  });
  await $.session.start({ cwd: "/", surface: "terminal", isInteractive: true });
  await $.command.run({ command: "tool-history", args: "" } as never);
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });
  const pane = await $.ui.mount({ ...PANE, surface: "terminal" });
  await $.tool.call({
    tool: "Edit",
    file_path: "/repo/a.ts",
    tool_use_id: "e"
  } as never);
  await band.press({ key: "diff" });

  const list = (await pane.find({ type: "Box", key: "list" })) as any;
  const [first] = list.children[0].children[1].children;
  expect([first.props, first.children[0]]).toEqual([{ color: "green" }, "ADD"]);
  const text = list.text as string;
  expect(text).not.toContain("[38;2");
  expect(text).toMatch(/x\n?… \+\d+ chars$/);
});
