import { expect, test } from "claude-code/testing";
import { PANE, BAND, setupHooks } from "./helpers";

async function start(
  $: any,
  on: any,
  opts: {
    repoFiles?: Record<string, string>;
    numstat?: (file: string) => string;
    tracked?: boolean;
    exists?: boolean;
  } = {}
) {
  const { repoFiles = {}, tracked = true, exists = true } = opts;
  const numstat = opts.numstat ?? ((f: string) => `12\t3\t${f}`);
  setupHooks(on);
  on("ui.open", () => ({ value: { isPlaced: true } }));
  on("tool.call", () => ({ result: { text: "ok" } }) as never);
  on("agent.list", () => ({ value: [] }) as never);
  on("fs.exists", () => ({ value: exists }) as never);
  const writes: string[] = [];
  on("fs.write", (_: any, e: any) => {
    writes.push(e.path);
    return { value: undefined } as never;
  });
  const runs: { argv: string[]; init?: { cwd?: string } }[] = [];
  on("process.run", (_: any, e: any) => {
    runs.push(e);
    const ok = (stdout: string, exitCode = 0) =>
      ({ value: { exitCode, stdout, stderr: "" } }) as never;
    if (e.argv.includes("--numstat")) return ok(numstat(e.argv.at(-1)));
    if (e.argv.includes("--error-unmatch")) return ok("", tracked ? 0 : 1);
    // why: no listed answer means "not a repo", so rev-parse must fail.
    const listed = repoFiles[e.argv[1]];
    return ok(listed ?? "", listed === undefined ? 1 : 0);
  });
  await $.session.start({ cwd: "/", surface: "terminal", isInteractive: true });
  await $.command.run({ command: "tool-history", args: "" } as never);
  const band = await $.ui.mount({ ...BAND, surface: "terminal" });
  const pane = await $.ui.mount({ ...PANE, surface: "terminal" });
  return { band, pane, runs, writes };
}

const listText = async (pane: any) =>
  (await pane.find({ type: "Box", key: "list" }))?.text ?? "";

test("diff tab lists edited files as VS Code links with line counts", async ($, on) => {
  const { band, pane, runs, writes } = await start($, on);
  await $.tool.call({ tool: "Bash", command: "ls", tool_use_id: "b" } as never);
  await $.tool.call({
    tool: "Edit",
    file_path: "/repo/a.ts",
    tool_use_id: "e"
  } as never);

  expect((await band.find({ type: "Button", key: "diff" }))?.text).toBe("📝");
  await band.press({ key: "diff" });

  expect(await listText(pane)).toBe("↗ /repo/a.ts+12 −3");
  const list = (await pane.find({ type: "Box", key: "list" })) as any;
  const stat = list.children[0].children[1];
  const colored = stat.children
    .filter((c: any) => typeof c === "object")
    .map((c: any) => [c.props.color, c.children[0]]);
  expect(colored).toEqual([
    ["green", "+12"],
    ["red", "−3"]
  ]);
  expect(runs.some((r) => r.argv[0] === "difft")).toBe(false);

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

test("diff tab marks untracked files as new", async ($, on) => {
  const { band, pane } = await start($, on, {
    tracked: false,
    numstat: (f) => `40\t0\t${f}`
  });
  await $.tool.call({
    tool: "Write",
    file_path: "/repo/new.ts",
    tool_use_id: "w"
  } as never);
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("↗ /repo/new.ts+40 (novo)");
});

test("diff tab marks a tracked file that is gone as removed", async ($, on) => {
  const { band, pane } = await start($, on, {
    exists: false,
    numstat: (f) => `0\t25\t${f}`
  });
  await $.tool.call({
    tool: "Edit",
    file_path: "/repo/old.ts",
    tool_use_id: "e"
  } as never);
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("↗ /repo/old.ts−25 (removido)");
});

test("diff tab marks binary files", async ($, on) => {
  const { band, pane } = await start($, on, {
    numstat: (f) => `-\t-\t${f}`
  });
  await $.tool.call({
    tool: "Write",
    file_path: "/repo/logo.png",
    tool_use_id: "w"
  } as never);
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("↗ /repo/logo.png(binário)");
});

test("diff tab hides files with no changes", async ($, on) => {
  const { band, pane } = await start($, on, { numstat: () => "" });
  await $.tool.call({
    tool: "Edit",
    file_path: "/repo/same.ts",
    tool_use_id: "e"
  } as never);
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("No changes.");
});

test("diff tab says so when nothing was edited", async ($, on) => {
  const { band, pane } = await start($, on);
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("No files edited in this session.");
});

test("diff tab marks an untracked file that is gone as removed", async ($, on) => {
  const { band, pane } = await start($, on, { tracked: false, exists: false });
  await $.tool.call({
    tool: "Write",
    file_path: "/tmp/gone.txt",
    tool_use_id: "w"
  } as never);
  await band.press({ key: "diff" });

  const list = (await pane.find({ type: "Box", key: "list" })) as any;
  const [seg] = list.children[0].children;
  expect(seg.children[0]).toBe("/tmp/gone.txt --- Removed");
  expect(seg.props).toEqual({ color: "redBright", bold: true });
  expect(
    await pane.find({ type: "Button", key: "vscode-/tmp/gone.txt" })
  ).toBeUndefined();
});

test("diff tab also lists the session repo's changed and untracked files", async ($, on) => {
  const { band, pane, runs } = await start($, on, {
    repoFiles: {
      "rev-parse": "/repo\n",
      diff: "bash-edited.ts\0",
      "ls-files": "new.ts\0"
    }
  });
  await band.press({ key: "diff" });

  const counted = runs.filter((r) => r.argv.includes("--numstat"));
  expect(counted.map((r) => r.argv.at(-1))).toEqual([
    "/repo/bash-edited.ts",
    "/repo/new.ts"
  ]);
  expect(counted.map((r) => r.init?.cwd)).toEqual(["/repo", "/repo"]);
  const nameOnly = runs.find((r) => r.argv.includes("--name-only"))!;
  expect(nameOnly.argv).toContain("--no-relative");
  expect(nameOnly.argv).toContain("--no-renames");
  expect(await listText(pane)).toContain("↗ bash-edited.ts");
});

test("diff tab shows only the parent dir and name of deep paths", async ($, on) => {
  const { band, pane, runs } = await start($, on, {
    repoFiles: { "rev-parse": "/repo\n", diff: "src/deep/x.ts\0" }
  });
  await $.tool.call({
    tool: "Edit",
    file_path: "/home/u/proj/src/deep/y.ts",
    tool_use_id: "e"
  } as never);
  await band.press({ key: "diff" });

  expect(await listText(pane)).toBe("↗ …/deep/y.ts+12 −3↗ …/deep/x.ts+12 −3");
  await pane.press({ key: "vscode-/repo/src/deep/x.ts" });
  const show = runs.find((r) => r.argv[1] === "show")!;
  expect(show.argv).toEqual(["git", "show", "HEAD:./src/deep/x.ts"]);
  const code = runs.find((r) => r.argv[0] === "code")!;
  expect(code.argv.at(-1)).toBe("/repo/src/deep/x.ts");
});

test("diff tab keeps paths of up to two segments as they are", async ($, on) => {
  const { band, pane } = await start($, on, {
    repoFiles: { "rev-parse": "/repo\n", diff: "src/a.ts\0" }
  });
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("↗ src/a.ts+12 −3");
});

test("diff tab shortens the path of a removed untracked file", async ($, on) => {
  const { band, pane } = await start($, on, { tracked: false, exists: false });
  await $.tool.call({
    tool: "Write",
    file_path: "/home/u/proj/tmp/gone.txt",
    tool_use_id: "w"
  } as never);
  await band.press({ key: "diff" });
  expect(await listText(pane)).toBe("…/tmp/gone.txt --- Removed");
});
