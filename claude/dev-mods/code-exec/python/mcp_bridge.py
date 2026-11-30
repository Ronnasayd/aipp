"""Call Claude Code MCP tools from code run by the code-exec mod's execute_code."""

import atexit
import functools
import itertools
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any

MARK = "\x1eMCP "
POLL_SECONDS = 0.01

Json = dict[str, "Json"] | list["Json"] | str | int | float | bool | None

_ids = itertools.count(1)


class McpToolError(RuntimeError):
    """Raised when the MCP server reports the call as failed."""


@functools.cache
def _get_token() -> str:
    # why: the mod answers only marker lines that carry this per-run token, so
    # untrusted data the code prints cannot forge a request.
    token = os.environ.get("CODE_EXEC_TOKEN")
    if not token:
        raise McpToolError(
            "CODE_EXEC_TOKEN is not set: run the code through the code-exec mod"
        )
    return token


@functools.cache
def _get_resp_dir() -> Path:
    # invariant: the mod writes only under a dir named code-exec-<token>-*.
    path = Path(tempfile.mkdtemp(prefix=f"code-exec-{_get_token()}-"))
    atexit.register(shutil.rmtree, path, True)
    return path


def _wait_for(done: Path) -> None:
    # why: the mod writes the response then an empty .done file; waiting on .done
    # avoids reading a response the mod is still writing.
    while not done.exists():
        time.sleep(POLL_SECONDS)


def _unwrap(result: dict[str, Any]) -> Json:
    blocks = result.get("content", [])
    joined = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    if result.get("isError"):
        raise McpToolError(joined or json.dumps(result.get("content")))
    if result.get("structuredContent") is not None:
        return result["structuredContent"]
    try:
        return json.loads(joined)
    except ValueError:
        return joined


def _send(request: dict[str, Json]) -> None:
    # why: __stdout__, not stdout, so a redirect_stdout in the caller's code
    # cannot swallow the request the mod waits for.
    stdout = sys.__stdout__
    if stdout is None:
        raise McpToolError("stdout is closed: the code-exec mod cannot be reached")
    stdout.write(f"{MARK}{_get_token()} {json.dumps(request)}\n")
    stdout.flush()


def call_mcp_tool(
    server: str, tool: str, arguments: dict[str, Json] | None = None
) -> Json:
    """Call a tool on one of the session's MCP servers and return its result.

    Args:
        server: The server's name as /mcp lists it.
        tool: The tool's name on that server.
        arguments: The tool's arguments; none when absent.

    Returns:
        structuredContent, else the text parsed as JSON, else the text.

    Raises:
        McpToolError: The server reported the call as failed.
    """
    resp = _get_resp_dir() / f"{next(_ids)}.json"
    args = arguments or {}
    _send({"server": server, "tool": tool, "args": args, "resp": str(resp)})
    done = resp.with_name(resp.name + ".done")
    _wait_for(done)
    result = json.loads(resp.read_text(encoding="utf-8"))
    resp.unlink()
    done.unlink()
    return _unwrap(result)
