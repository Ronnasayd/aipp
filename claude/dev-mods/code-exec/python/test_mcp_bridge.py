from collections.abc import Callable
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

HERE = Path(__file__).parent
TOKEN = "tok123"
MARK = f"\x1eMCP {TOKEN} "


class Run(NamedTuple):
    """What one run of the code produced."""

    out: str
    requests: list[dict]
    returncode: int
    stderr: str


def run(code: str, answer: Callable[[dict], dict]) -> Run:
    """Run code as the mod does, answering each bridge request with answer.

    Args:
        code: Python source given on stdin.
        answer: Maps a bridge request to the MCP result to write back.

    Returns:
        The visible stdout, the requests seen, the exit code and stderr.
    """
    env = {**os.environ, "PYTHONPATH": str(HERE), "CODE_EXEC_TOKEN": TOKEN}
    with subprocess.Popen(
        [sys.executable, "-"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    ) as proc:
        assert proc.stdin and proc.stdout and proc.stderr
        proc.stdin.write(code)
        proc.stdin.close()
        out, requests = "", []
        for line in proc.stdout:
            idx = line.find(MARK)
            if idx == -1:
                out += line
                continue
            out += line[:idx]
            req = json.loads(line[idx + len(MARK) :])
            requests.append(req)
            resp = Path(req["resp"])
            resp.write_text(json.dumps(answer(req)), encoding="utf-8")
            Path(req["resp"] + ".done").write_text("", encoding="utf-8")
        stderr = proc.stderr.read()
        returncode = proc.wait(timeout=10)
    return Run(out, requests, returncode, stderr)


def text(value: str, is_error: bool = False) -> dict:
    """Build an MCP result holding one text block.

    Args:
        value: The block's text.
        is_error: Whether the server reported an error.

    Returns:
        The MCP tool result.
    """
    return {"content": [{"type": "text", "text": value}], "isError": is_error}


def test_prints_pass_through_and_requests_are_hidden():
    r = run(
        "from mcp_bridge import call_mcp_tool\n"
        "print('before')\n"
        "r = call_mcp_tool('srv', 'tool', {'a': 1})\n"
        "print('got', r)\n",
        lambda req: text("hello"),
    )
    assert r.returncode == 0, r.stderr
    assert r.out == "before\ngot hello\n"
    got = [(q["server"], q["tool"], q["args"]) for q in r.requests]
    assert got == [("srv", "tool", {"a": 1})]


def test_partial_line_before_call_is_kept():
    r = run(
        "from mcp_bridge import call_mcp_tool\n"
        "print('x', end='')\n"
        "call_mcp_tool('s', 't')\n"
        "print('y')\n",
        lambda req: text("ok"),
    )
    assert r.out == "xy\n"


def test_json_text_is_parsed_and_structured_content_wins():
    r = run(
        "from mcp_bridge import call_mcp_tool\n"
        "print(call_mcp_tool('s', 'json')['n'] + 1)\n"
        "print(call_mcp_tool('s', 'structured')['k'])\n",
        lambda req: (
            text('{"n": 41}')
            if req["tool"] == "json"
            else {**text("ignored"), "structuredContent": {"k": "v"}}
        ),
    )
    assert r.out == "42\nv\n"


def test_error_result_raises_mcp_tool_error():
    r = run(
        "from mcp_bridge import call_mcp_tool, McpToolError\n"
        "try:\n"
        "    call_mcp_tool('s', 't')\n"
        "except McpToolError as e:\n"
        "    print('caught', e)\n",
        lambda req: text("boom", is_error=True),
    )
    assert r.returncode == 0
    assert r.out == "caught boom\n"


def test_response_files_are_removed():
    r = run(
        "from mcp_bridge import call_mcp_tool\ncall_mcp_tool('s', 't')\n",
        lambda req: text("ok"),
    )
    resp = Path(r.requests[0]["resp"])
    assert not resp.exists()
    assert not resp.parent.exists()


def test_user_exception_exits_nonzero_with_traceback():
    r = run("raise ValueError('bad')\n", lambda req: text(""))
    assert r.returncode != 0
    assert "ValueError: bad" in r.stderr


def test_response_files_are_removed_after_each_call():
    r = run(
        "import os, mcp_bridge\n"
        "mcp_bridge.call_mcp_tool('s', 't')\n"
        "print(os.listdir(mcp_bridge._get_resp_dir()))\n",
        lambda req: text("ok"),
    )
    assert r.out == "[]\n"


def test_request_reaches_the_mod_under_redirect_stdout():
    r = run(
        "import contextlib, io\n"
        "from mcp_bridge import call_mcp_tool\n"
        "with contextlib.redirect_stdout(io.StringIO()):\n"
        "    r = call_mcp_tool('s', 't')\n"
        "print(r)\n",
        lambda req: text("ok"),
    )
    assert len(r.requests) == 1
    assert r.out == "ok\n"


def test_calls_share_one_response_dir():
    r = run(
        "from mcp_bridge import call_mcp_tool\n"
        "call_mcp_tool('s', 'a')\n"
        "call_mcp_tool('s', 'b')\n",
        lambda req: text("ok"),
    )
    first, second = (Path(q["resp"]) for q in r.requests)
    assert first.parent == second.parent
    assert first != second


def test_closed_stdout_raises_mcp_tool_error():
    r = run(
        "import sys\n"
        "from mcp_bridge import call_mcp_tool, McpToolError\n"
        "real, sys.__stdout__ = sys.__stdout__, None\n"
        "try:\n"
        "    call_mcp_tool('s', 't')\n"
        "except McpToolError as e:\n"
        "    print('caught', e)\n",
        lambda req: text("ok"),
    )
    assert r.out.startswith("caught stdout is closed")
    assert r.requests == []


def test_response_dir_is_named_after_the_run_token():
    r = run(
        "from mcp_bridge import call_mcp_tool\ncall_mcp_tool('s', 't')\n",
        lambda req: text("ok"),
    )
    assert Path(r.requests[0]["resp"]).parent.name.startswith(f"code-exec-{TOKEN}-")


def test_missing_token_raises_mcp_tool_error():
    r = run(
        "import os\n"
        "del os.environ['CODE_EXEC_TOKEN']\n"
        "from mcp_bridge import call_mcp_tool, McpToolError\n"
        "try:\n"
        "    call_mcp_tool('s', 't')\n"
        "except McpToolError as e:\n"
        "    print('caught', e)\n",
        lambda req: text("ok"),
    )
    assert r.out.startswith("caught CODE_EXEC_TOKEN is not set")
    assert r.requests == []
