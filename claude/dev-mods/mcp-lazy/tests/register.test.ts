import { expect, test } from "claude-code/testing";

const TOOL = "mcp__mcp-lazy__mcp_enable";
const SERVERS = [
  { name: "aipp:github", scope: "project", state: "disabled" },
  { name: "aipp:mcp-manager", scope: "project", state: "connected" },
  { name: "plugin:rag-rat:rag-rat", scope: "plugin", state: "disabled" }
];

// why: every tool test needs the same host: the engine's server list, the person's answer
// and a record of what the mod asked to connect.
function host(on: any, answer: string | Error, refusal?: object) {
  const connected: string[] = [];
  on("state.get", () => ({ value: { value: SERVERS, version: 1 } }));
  // why: $.ui.ask is a tool.call of AskUserQuestion; a dismissed dialog is a refused call.
  on("tool.call", { tool: "AskUserQuestion" }, (_: any, e: any) =>
    answer instanceof Error
      ? { deny: answer.message }
      : {
          result: {
            questions: e.questions,
            answers: { [e.questions[0].question]: answer }
          }
        }
  );
  on("mcp.connect", (_: any, e: any) => {
    connected.push(e.server);
    return {
      value: refusal ?? {
        isConnected: true,
        server: `plugin:mcp-lazy:${e.server}`
      }
    };
  });
  return connected;
}

const resultText = (r: any) => JSON.stringify(r);

// hazard: the test engine's $ has no mcp noun, so the hold at the engine's own dial of
// mcp.connect cannot be raised here; it is checked live (/mcp lists the server as held).

test("no server lists only the non-plugin disabled ones", async ($, on) => {
  host(on, "Sim");
  const r = await $.tool.run({ tool: TOOL } as any);
  expect(resultText(r)).toContain("aipp:github");
  expect(resultText(r)).not.toContain("mcp-manager");
  expect(resultText(r)).not.toContain("rag-rat");
});

test("a confirmed server connects", async ($, on) => {
  const connected = host(on, "Sim");
  const r = await $.tool.run({ tool: TOOL, server: "aipp:github" } as any);
  expect(connected).toEqual(["aipp:github"]);
  expect(resultText(r)).toContain("mcp__plugin_mcp-lazy_aipp_github__");
});

test("a refused connect denies with its reason", async ($, on) => {
  host(on, "Sim", {
    isConnected: false,
    reason: "disabled",
    message: "turned off"
  });
  const r: any = await $.tool.run({ tool: TOOL, server: "aipp:github" } as any);
  expect(r.deny).toContain(
    "aipp:github did not connect (disabled): turned off"
  );
});

for (const answer of ["Não", new Error("dismissed")])
  test(`an ask answered ${String(answer)} connects nothing`, async ($, on) => {
    const connected = host(on, answer);
    const r: any = await $.tool.run({
      tool: TOOL,
      server: "aipp:github"
    } as any);
    expect(connected).toEqual([]);
    expect(r.deny ?? resultText(r)).toContain("declined");
  });

test("a server not disabled is never connected", async ($, on) => {
  const connected = host(on, "Sim");
  await $.tool.run({ tool: TOOL, server: "aipp:mcp-manager" } as any);
  expect(connected).toEqual([]);
});

test("a crash in the tool denies with its cause", async ($, on) => {
  on("state.get", () => ({ deny: "state store offline" }) as any);
  const r: any = await $.tool.run({ tool: TOOL, server: "aipp:github" } as any);
  expect(r.deny).toContain("mcp_enable failed");
  expect(r.deny).toContain("state store offline");
});

const DATE = { name: "currentDate", text: "today" };

test("the context names the disabled servers and the tool that turns them on", async ($, on) => {
  host(on, "Sim");
  on("prompt.context", (_: any, e: any) => ({ blocks: e.blocks }));
  const { blocks } = await $.prompt.context({ blocks: [DATE] } as any);
  expect(blocks.length).toBe(2);
  expect(blocks[0]).toEqual(DATE);
  const added = blocks[1]!;
  expect(added.name).toBe("disabledMcpServers");
  expect(added.text).toContain("aipp:github");
  expect(added.text).toContain(TOOL);
  expect(added.text).not.toContain("mcp-manager");
  expect(added.text).not.toContain("rag-rat");
});

for (const [name, answer] of [
  ["no disabled server", () => ({ value: { value: [], version: 1 } })],
  ["an unreadable server list", () => ({ deny: "no state" })]
] as const)
  test(`${name} leaves the context as it was`, async ($, on) => {
    on("state.get", answer as any);
    on("prompt.context", (_: any, e: any) => ({ blocks: e.blocks }));
    const { blocks } = await $.prompt.context({ blocks: [DATE] } as any);
    expect(blocks).toEqual([DATE]);
  });
