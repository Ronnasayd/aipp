import type { EngineInterface, McpToolResult, Register } from "claude-code";

const TOOL = "mcp__code-exec__execute_code";
const MARK = "\x1eMCP ";
const DEFAULT_TIMEOUT_S = 60;
const MAX_TIMEOUT_S = 300;
const MS_PER_S = 1000;
const TIMED_OUT = Symbol("timed out");

type BridgeRequest = {
  server: string;
  tool: string;
  args: Record<string, unknown>;
  resp: string;
};

type Output = { stdout: string; stderr: string; pending: string };

const DESCRIPTION = [
  "Run Python code that calls this session's MCP servers; only what the code prints comes back.",
  "Use it for tasks with several tool calls or large intermediate results.",
  "In the code: `from mcp_bridge import call_mcp_tool, McpToolError`, then",
  "`call_mcp_tool(server, tool, arguments)`; `server` is the name /mcp lists",
  "(the mcp__<server>__<tool> spelling of the server also works). It returns",
  "structuredContent, else the text parsed as JSON, else the text, and raises",
  "McpToolError when the server reports an error. Load a tool's schema before calling it."
].join(" ");

async function answerRequest($: EngineInterface, line: string): Promise<void> {
  const req = JSON.parse(line) as BridgeRequest;
  let result: McpToolResult;
  try {
    result = await $.mcp.call(req.server, req.tool, req.args);
  } catch (err) {
    result = { content: [{ type: "text", text: String(err) }], isError: true };
  }
  await $.fs.write(req.resp, JSON.stringify(result));
  // invariant: .done is written after the response; the Python side waits on it.
  await $.fs.write(`${req.resp}.done`, "");
}

async function consumeStdout($: EngineInterface, text: string, out: Output) {
  const lines = (out.pending + text).split("\n");
  out.pending = lines.pop()!;
  for (const line of lines) {
    const idx = line.indexOf(MARK);
    if (idx === -1) {
      out.stdout += `${line}\n`;
      continue;
    }
    out.stdout += line.slice(0, idx);
    await answerRequest($, line.slice(idx + MARK.length));
  }
}

function formatOutput(out: Output): string {
  const stdout = out.stdout + out.pending;
  return out.stderr ? `${stdout}--- stderr ---\n${out.stderr}` : stdout;
}

export const register: Register = (on) => {
  on("session.start", async ($, e, next) => {
    await $.tool.register({
      name: "execute_code",
      description: DESCRIPTION,
      inputSchema: {
        type: "object",
        properties: {
          code: { type: "string", description: "Python source to run." },
          timeout_s: {
            type: "integer",
            description: `Timeout in seconds (default ${DEFAULT_TIMEOUT_S}, maximum ${MAX_TIMEOUT_S}).`
          }
        },
        required: ["code"]
      }
    });
    return next(e);
  });

  on("tool.call", { tool: TOOL }, async ($, e) => {
    const { code, timeout_s = DEFAULT_TIMEOUT_S } = e as unknown as {
      code: string;
      timeout_s?: number;
    };
    if (
      !Number.isInteger(timeout_s) ||
      timeout_s < 1 ||
      timeout_s > MAX_TIMEOUT_S
    ) {
      return { deny: `timeout_s must be an integer in 1..${MAX_TIMEOUT_S}.` };
    }

    const { CLAUDE_PLUGIN_ROOT: root } = await $.process.hookEnv();
    const stream = $.process.spawn({
      argv: ["python3", "-"],
      env: { PYTHONPATH: `${root}/python` },
      input: code
    });
    const out: Output = { stdout: "", stderr: "", pending: "" };
    const stop = new AbortController();
    const deadline = $.clock
      .sleep(timeout_s * MS_PER_S, { signal: stop.signal })
      // why: the sleep rejects only when aborted after the run ended; that is no timeout.
      .then(
        () => TIMED_OUT,
        () => new Promise<never>(() => {})
      );

    try {
      for (;;) {
        const step = await Promise.race([stream.next(), deadline]);
        if (step === TIMED_OUT) {
          // hazard: awaiting return() would wait on the hung next(); the engine kills the child.
          void stream.return(undefined as never);
          return {
            deny: `Code timed out after ${timeout_s} s.\n${formatOutput(out)}`
          };
        }
        if (step.done) {
          if (step.value.code === 0) return { result: formatOutput(out) };
          const why =
            step.value.code === null
              ? `signal ${step.value.signal}`
              : `exit code ${step.value.code}`;
          return { deny: `Code failed with ${why}.\n${formatOutput(out)}` };
        }
        if (step.value.stream === "stderr") out.stderr += step.value.text;
        else if (
          (await Promise.race([
            consumeStdout($, step.value.text, out),
            deadline
          ])) === TIMED_OUT
        ) {
          void stream.return(undefined as never);
          return {
            deny: `Code timed out after ${timeout_s} s.\n${formatOutput(out)}`
          };
        }
      }
    } finally {
      stop.abort();
    }
  });
};
