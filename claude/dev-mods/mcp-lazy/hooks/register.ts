import type { Register } from "claude-code";

const TOOL = "mcp_enable";
const YES = "Sim";

// why: the person turned these off in /mcp; this mod ships its own copy of each
// (.mcp.json links claude/.mcp.json) and that copy is what it may connect.
// invariant: plugin servers (`plugin:<p>:<s>`) are never offered, this mod's own included.
async function disabledServers($: any): Promise<string[]> {
  const { value } = await $.state.get({ plugin: "engine", key: "servers" });
  return ((value ?? []) as { name: string; state: string }[])
    .filter((s) => s.state === "disabled" && !s.name.startsWith("plugin:"))
    .map((s) => s.name);
}

const text = (t: string) => ({
  result: t,
  content: [{ type: "text", text: t }]
});

export const register: Register = (on) => {
  // why: every server of this mod's manifest stays held at start; only $.mcp.connect,
  // raised with this mod as origin, lets one through.
  // hazard: e.provider.plugin reads `mcp-lazy@inline` here, so the server name is the test.
  on("mcp.connect", ($, e, next) => {
    return e.server.startsWith(`plugin:${$.plugin.name}:`) &&
      next.origin.plugin !== $.plugin.name
      ? {
          value: {
            isConnected: false,
            reason: "disabled",
            message: `${$.plugin.name}: held until the agent asks for it`
          }
        }
      : next(e);
    // why: a failed gate fails open; the server then loads as it would without this mod.
  }).catch(($, e, next) => next(e));

  on("session.start", async ($, e, next) => {
    await $.tool.register({
      name: TOOL,
      description:
        "Turns on an MCP server that is disabled in /mcp, after the user confirms. " +
        "Call with no `server` to list the ones available; then call with `server` set to one of them. " +
        "Its tools are callable on your next step.",
      inputSchema: {
        type: "object",
        properties: {
          server: {
            type: "string",
            description: "Server name as listed, e.g. aipp:github"
          }
        }
      },
      searchHint: "enable turn on connect mcp server disabled",
      isDeferred: true
    });
    return next(e);
  });

  // why: mcp_enable is deferred, so without this the agent sees only the tool's name,
  // not which servers it can turn on. The engine asks again after /clear and a compaction.
  on("prompt.context", async ($, e, next) => {
    const servers = await disabledServers($);
    if (!servers.length) return next(e);
    const block = {
      name: "disabledMcpServers",
      text:
        `MCP servers turned off in /mcp: ${servers.join(", ")}. ` +
        "When the task needs one, load mcp__mcp-lazy__mcp_enable with ToolSearch and call it with that server; it asks the user to confirm."
    };
    return next({ ...e, blocks: [...e.blocks, block] });
  }).catch(($, e, next) => next(e));

  on("tool.run", { tool: "mcp__mcp-lazy__mcp_enable" }, async ($, e) => {
    const server = (e as { server?: string }).server?.trim();
    const available = await disabledServers($);
    if (!server || !available.includes(server))
      return text(
        available.length
          ? `${server ? `"${server}" is not available. ` : ""}Disabled servers: ${available.join(", ")}`
          : "No disabled MCP server to turn on."
      );

    // why: a dismissed ask, or a run with nobody to ask (-p), rejects: both mean no.
    const answer = await $.ui
      .ask(`Ligar o MCP ${server}?`, [YES, "Não"])
      .catch(() => "");
    if (answer !== YES)
      return { deny: `The user declined turning on ${server}.` };

    const r = await $.mcp.connect(server);
    return r.isConnected
      ? text(
          `${server} is on as "${r.server}"; its tools are mcp__${r.server.replace(/[^A-Za-z0-9_-]/g, "_")}__*.`
        )
      : { deny: `${server} did not connect (${r.reason}): ${r.message}` };
  }).catch((_$, _e, next) => ({
    deny: `mcp-lazy: mcp_enable failed (${next.error.kind}): ${next.error.message ?? "no detail"}`
  }));
};
