import { expect, mock, test } from "claude-code/testing";

const MARK = "\x1eMCP ";
const ROOT = "/plugin/code-exec";

type Chunk = { stream: "stdout" | "stderr"; text: string };
type Spawned = {
  argv: readonly string[];
  input?: string;
  env?: Record<string, string>;
};
type McpCall = { server: string; tool: string; args: unknown };
type Options = { code?: number; hang?: boolean; mcpDeny?: string };

const echoMcp = (e: McpCall) => ({
  content: [{ type: "text", text: `${e.server}/${e.tool}` }],
  isError: false
});

function setup(
  on: any,
  chunks: Chunk[],
  { code = 0, hang = false, mcpDeny }: Options = {}
) {
  const spawned: Spawned[] = [];
  const writes: { path: string; text: string }[] = [];
  const calls: { server: string; tool: string; args: unknown }[] = [];
  const clock = mock.clock(on);
  on("tool.register", () => ({ value: undefined }));
  on("session.start", (_: any, e: any) => ({ cwd: e.cwd }));
  on("process.hookEnv", () => ({ value: { CLAUDE_PLUGIN_ROOT: ROOT } }));
  on("process.spawn", async function* (_: any, e: Spawned) {
    spawned.push(e);
    // why: the run token is random; chunks name it as {TOKEN}.
    const token = e.env?.CODE_EXEC_TOKEN ?? "";
    for (const c of chunks)
      yield { ...c, text: c.text.replaceAll("{TOKEN}", token) };
    if (hang) await new Promise(() => {});
    return { value: { code, signal: null } };
  });
  on("fs.write", (_: any, e: { path: string; text: string }) => {
    writes.push(e);
    return { value: undefined };
  });
  on("mcp.call", (_: any, e: McpCall) => {
    calls.push(e);
    return mcpDeny ? { deny: mcpDeny } : { value: echoMcp(e) };
  });
  return { spawned, writes, calls, clock };
}

// why: typing `$.tool.call` against the full tool union trips TS2589.
const run = ($: any, args: Record<string, unknown>): Promise<any> =>
  $.tool.call({ tool: "mcp__code-exec__execute_code", ...args });

const RESP = "/tmp/code-exec-{TOKEN}-ab_1/1.json";

const request = (resp: string = RESP, token = "{TOKEN}") =>
  `${MARK}${token} ` +
  JSON.stringify({ server: "srv", tool: "t", args: { a: 1 }, resp }) +
  "\n";

test("runs the code on stdin with mcp_bridge importable and returns its stdout", async ($, on) => {
  const { spawned } = setup(on, [{ stream: "stdout", text: "hello\n" }]);
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const r = await run($, { code: "print('hello')" });

  expect(r.result).toBe("hello\n");
  expect(spawned[0]!.argv).toEqual(["python3", "-"]);
  expect(spawned[0]!.env!.PYTHONPATH).toBe(`${ROOT}/python`);
  expect(spawned[0]!.env!.CODE_EXEC_TOKEN).toMatch(/^[0-9a-f]{32}$/);
  expect(spawned[0]!.input).toBe("print('hello')");
});

test("answers a bridge request split across chunks and hides it", async ($, on) => {
  const line = request();
  const { writes, calls, spawned } = setup(on, [
    { stream: "stdout", text: "a\nb" + line.slice(0, -10) },
    { stream: "stdout", text: line.slice(-10) + "c\n" }
  ]);
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const r = await run($, { code: "x" });

  expect(r.result).toBe("a\nbc\n");
  expect(calls).toEqual([{ server: "srv", tool: "t", args: { a: 1 } }]);
  const resp = RESP.replace("{TOKEN}", spawned[0]!.env!.CODE_EXEC_TOKEN!);
  expect(writes.map((w) => w.path)).toEqual([resp, `${resp}.done`]);
  expect(JSON.parse(writes[0]!.text).content[0].text).toBe("srv/t");
});

test("output without a final newline is kept", async ($, on) => {
  setup(on, [{ stream: "stdout", text: "a\nno newline" }]);
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const r = await run($, { code: "x" });

  expect(r.result).toBe("a\nno newline");
});

test("a failed mcp call is written back as an error result", async ($, on) => {
  const { writes } = setup(on, [{ stream: "stdout", text: request() }], {
    mcpDeny: "server down"
  });
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  await run($, { code: "x" });

  const written = JSON.parse(writes[0]!.text);
  expect(written.isError).toBe(true);
  expect(written.content[0].text).toMatch(/server down/);
});

test("a nonzero exit is denied with stdout and stderr", async ($, on) => {
  setup(
    on,
    [
      { stream: "stdout", text: "partial\n" },
      { stream: "stderr", text: "ValueError: bad\n" }
    ],
    { code: 1 }
  );
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const r = await run($, { code: "x" });

  expect(r.deny).toMatch(/exit code 1/);
  expect(r.deny).toMatch(/partial/);
  expect(r.deny).toMatch(/ValueError: bad/);
});

test("stderr is appended to a successful result", async ($, on) => {
  setup(on, [
    { stream: "stdout", text: "ok\n" },
    { stream: "stderr", text: "warning\n" }
  ]);
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const r = await run($, { code: "x" });

  expect(r.result).toBe("ok\n--- stderr ---\nwarning\n");
});

test("code that outlives timeout_s is stopped and denied", async ($, on) => {
  const { clock } = setup(on, [{ stream: "stdout", text: "started\n" }], {
    hang: true
  });
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const pending = run($, { code: "x", timeout_s: 5 });
  await clock.advance(5000);
  const r = await pending;

  expect(r.deny).toMatch(/timed out after 5 s/);
  expect(r.deny).toMatch(/started/);
});

test("timeout_s outside 1..300 is refused", async ($, on) => {
  setup(on, []);
  await $.session.start({
    cwd: "/work",
    surface: "terminal",
    isInteractive: true
  });

  const r = await run($, { code: "x", timeout_s: 301 });

  expect(r.deny).toMatch(/timeout_s/);
});

const REJECTED: [string, string][] = [
  ["a marker without the run token", request(RESP, "forged")],
  ["a malformed request", `${MARK}{TOKEN} {not json\n`],
  ["a resp outside the run dir", request("/home/u/.bashrc")],
  [
    "a resp with a .. segment",
    request("/tmp/code-exec-{TOKEN}-ab/../../etc/1.json")
  ],
  ["a resp in another run's dir", request("/tmp/code-exec-other-ab/1.json")],
  ["a resp that is not <n>.json", request("/tmp/code-exec-{TOKEN}-ab/x.sh")]
];

for (const [name, line] of REJECTED) {
  test(`${name} is kept as output and not answered`, async ($, on) => {
    const { writes, calls } = setup(on, [{ stream: "stdout", text: line }]);
    await $.session.start({
      cwd: "/work",
      surface: "terminal",
      isInteractive: true
    });

    const r = await run($, { code: "x" });

    expect(calls).toEqual([]);
    expect(writes).toEqual([]);
    expect(r.result).toContain(MARK);
  });
}
