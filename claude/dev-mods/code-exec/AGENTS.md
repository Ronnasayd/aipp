# code-exec

Registers the tool `mcp__code-exec__execute_code(code, timeout_s)`. The model sends Python
code; the code calls any MCP server of the session (as `/mcp` lists it) and only what the
code prints returns to the context. Same idea as mcp-manager's `execute_code`, but for the
MCP servers Claude Code itself holds.

```python
from mcp_bridge import call_mcp_tool, McpToolError

issues = call_mcp_tool("aipp_github", "list_issues", {"owner": "o", "repo": "r"})
print(len(issues))
```

`call_mcp_tool` returns `structuredContent`, else the text parsed as JSON, else the text;
it raises `McpToolError` when the server reports an error.

## How it works

1. The hook runs `python3 -` (`$.process.spawn`), the code on stdin,
   `PYTHONPATH=<mod>/python` so `mcp_bridge` imports, and `CODE_EXEC_TOKEN`, a random
   token new for each run.
2. `call_mcp_tool` writes one stdout line:
   `\x1eMCP <token> {"server","tool","args","resp"}`. `resp` is `<n>.json` in a temp dir
   named `code-exec-<token>-*` that the Python side owns and deletes at exit.
3. The hook answers a line only if it carries the run's token, parses as JSON, and its
   `resp` is `<n>.json` in a `code-exec-<token>-*` dir. Any other line is plain output.
   This stops data the code prints (issue bodies, web pages) from forging a request or
   choosing where the hook writes.
4. The hook calls `$.mcp.call`, writes the result to `resp`, then an empty `resp.done`.
   Python waits on `.done`, so it never reads a half-written file.
5. Request lines are cut from stdout; the rest (plus stderr, after `--- stderr ---`) is
   the tool result. A non-zero exit or a timeout is returned as a deny, with the output.

Why files for the answer: `$.process.spawn` closes stdin after the first write, and a
mod cannot open a socket, so there is no other channel back to the child.

## Limits

- `timeout_s`: default 60, 1..300. On timeout the child is killed.
- `$.mcp.call` asks no permission: the code reaches every connected server.
- The hook budget does not apply: a `tool.call` hook on the plugin's own tool is the
  tool's body.
- Server names: both the tool-name spelling (`aipp_mcp-manager`) and the `/mcp` name
  (`aipp:mcp-manager`) work (checked end to end).

## Known conflict: context-mode

The context-mode plugin has a `PostToolUse` hook (matcher `mcp__.*`) that replaces any
MCP result over 4096 bytes (`CTX_REPLACE_TRIGGER_BYTES`) with a `ctx_search(...)` pointer.
That hook also runs on this mod's internal `$.mcp.call`. So while context-mode is on:

- results up to 4096 B reach the Python code intact;
- larger results reach it as the pointer text, not the server's JSON.

Checked end to end: `list_servers` on mcp-manager (4337 B) came back as the pointer.
Decision: documented only; the mod does not bypass other plugins' hooks.

## Tests

- `claude plugin test claude/dev-mods/code-exec`
- `uv run --with pytest pytest claude/dev-mods/code-exec/python`
