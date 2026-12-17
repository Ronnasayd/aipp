"""Tests for stop_server_gate.py: block a stop while a new listener runs."""

# pylint: disable=missing-param-doc,missing-return-doc,redefined-outer-name
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import TYPE_CHECKING, Any

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import stop_server_gate
import utils

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

SID = "abcdef12-3456-7890-abcd-ef1234567890"
SCRIPT = Path(stop_server_gate.__file__).resolve()
LISTENER = (
    "import socket, time; s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(); "
    "print(s.getsockname()[1], flush=True); time.sleep(60)"
)

Row = tuple[int, list[int], str]


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the real session's root and temp dir out of every test."""
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    monkeypatch.setenv("TMPDIR", str(scratch))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Project root with no process running in it."""
    path = tmp_path / "proj"
    path.mkdir()
    return path


def _uptime() -> float:
    with open("/proc/uptime", encoding="utf-8") as f:
        return float(f.read().split()[0])


def _arm(project: Path | str, value: str | None = None) -> Path:
    """Write the turn-start marker for SID; real uptime when no value is given."""
    marker = utils.turn_start_marker(str(project), SID)
    marker.write_text(
        value if value is not None else f"{_uptime():.2f}", encoding="utf-8"
    )
    return marker


@contextlib.contextmanager
def _listener(cwd: Path) -> Iterator[tuple[int, int]]:
    """Run a real TCP listener with `cwd`; yield (pid, port)."""
    proc = subprocess.Popen(
        [sys.executable, "-c", LISTENER], cwd=cwd, stdout=subprocess.PIPE, text=True
    )
    try:
        assert proc.stdout is not None
        yield proc.pid, int(proc.stdout.readline())
    finally:
        proc.kill()
        proc.wait()


def _run(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    payload: dict[str, Any] | str,
) -> str:
    """Run main() in-process with `payload` on stdin; return stdout."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    stop_server_gate.main()
    return capsys.readouterr().out


def _payload(project: Path | str, **extra: str) -> dict[str, str]:
    return {"session_id": SID, "cwd": str(project), **extra}


def _fake(
    monkeypatch: pytest.MonkeyPatch,
    rows: list[Row],
    inodes: dict[str, set[str]],
    starts: dict[str, float | Exception],
) -> None:
    """Replace the /proc reads the hook makes with fixed answers."""

    def start(pid: str) -> float:
        value = starts[pid]
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(stop_server_gate, "project_listeners", lambda _root: rows)
    monkeypatch.setattr(stop_server_gate, "listen_inodes_by_pid", lambda: inodes)
    monkeypatch.setattr(stop_server_gate, "_pid_start", start)


def _reason(out: str) -> str:
    decision = json.loads(out)
    assert decision["decision"] == "block"
    return str(decision["reason"])


def test_blocks_real_listener_started_this_turn(root: Path) -> None:
    """A real listener bound after the marker in the root blocks, exit 0."""
    _arm(root)
    with _listener(root) as (pid, port):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(_payload(root)),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "TMPDIR": tempfile.gettempdir()},
        )
    assert result.returncode == 0
    reason = _reason(result.stdout)
    assert f"PID {pid} | ports {port} | " in reason


def test_reason_lines_sorted_by_pid_uncapped(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Three listeners: three lines sorted by pid; a 300-char cmdline kept whole."""
    long_cmd = "x" * 300
    _arm(root, "10.00")
    _fake(
        monkeypatch,
        rows=[(30, [9000], "c30"), (10, [3000, 3001], long_cmd), (20, [8080], "c20")],
        inodes={"10": {"1"}, "20": {"2"}, "30": {"3"}},
        starts={"10": 11.0, "20": 11.0, "30": 11.0},
    )
    reason = _reason(_run(monkeypatch, capsys, _payload(root)))
    lines = [line for line in reason.splitlines() if line.startswith("PID ")]
    assert lines == [
        f"PID 10 | ports 3000,3001 | {long_cmd}",
        "PID 20 | ports 8080 | c20",
        "PID 30 | ports 9000 | c30",
    ]


def test_reason_names_kill_tmux_screen_keep_running(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reason tells the agent what to stop, how, or to say why it keeps running."""
    _arm(root, "10.00")
    _fake(monkeypatch, [(10, [3000], "srv")], {"10": {"1"}}, {"10": 11.0})
    reason = _reason(_run(monkeypatch, capsys, _payload(root)))
    for text in (
        "only the processes you started",
        "kill <pid>",
        "tmux kill-session -t <name>",
        "screen -S <name> -X quit",
        "keep running",
    ):
        assert text in reason


def test_block_unlinks_marker_second_stop_passes(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A block deletes the marker; the next stop with the listener still up passes."""
    marker = _arm(root)
    with _listener(root) as (pid, _port):
        assert f"PID {pid} " in _reason(_run(monkeypatch, capsys, _payload(root)))
        assert not marker.exists()
        assert _run(monkeypatch, capsys, _payload(root)) == ""


def test_no_new_listener_passes_and_keeps_marker(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No listener in the project: empty stdout and the marker stays."""
    marker = _arm(root)
    assert _run(monkeypatch, capsys, _payload(root)) == ""
    assert marker.exists()


@pytest.mark.parametrize(
    ("start", "reported"),
    [(9.99, False), (10.0, True), (10.01, True)],
    ids=["before", "equal", "just_after"],
)
def test_starttime_vs_marker(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    start: float,
    reported: bool,
) -> None:
    """Start before the marker is not reported; equal or 0.01 s after is."""
    _arm(root, "10.00")
    _fake(monkeypatch, [(10, [3000], "srv")], {"10": {"1"}}, {"10": start})
    out = _run(monkeypatch, capsys, _payload(root))
    if reported:
        assert "PID 10 | ports 3000 | srv" in _reason(out)
    else:
        assert out == ""


def test_vanished_pid_does_not_hide_other_listener(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pid whose stat vanished is skipped; another new listener still blocks."""
    _arm(root, "10.00")
    _fake(
        monkeypatch,
        rows=[(300, [3000], "gone"), (400, [4000], "srv")],
        inodes={"300": {"3"}, "400": {"4"}},
        starts={"300": FileNotFoundError("/proc/300/stat"), "400": 20.0},
    )
    reason = _reason(_run(monkeypatch, capsys, _payload(root)))
    assert "PID 400 | ports 4000 | srv" in reason
    assert "PID 300" not in reason


def _sibling(root: Path) -> Path:
    return root.parent / f"{root.name}-other"


CWD_CASES: dict[str, tuple[Callable[[Path], Path], bool]] = {
    "outside": (lambda root: root.parent / "x", False),
    "sibling_prefix": (_sibling, False),
    "subdir": (lambda root: root / "sub", True),
}


@pytest.mark.parametrize("case", [*CWD_CASES, "symlinked_root"])
def test_cwd_filter(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: str,
) -> None:
    """Only listeners whose resolved cwd is the resolved root or under it count."""
    project: Path = root
    if case == "symlinked_root":
        project = tmp_path / "link"
        project.symlink_to(root)
        server_cwd, reported = root, True
    else:
        make_cwd, reported = CWD_CASES[case]
        server_cwd = make_cwd(root)
    server_cwd.mkdir(exist_ok=True)
    _arm(project)
    with _listener(server_cwd) as (pid, port):
        out = _run(monkeypatch, capsys, _payload(project))
    if reported:
        assert f"PID {pid} | ports {port} | " in _reason(out)
    else:
        assert out == ""


@pytest.mark.parametrize(
    ("child_inode", "reported"),
    [("111", False), ("222", True)],
    ids=["shared_old_outside_root", "own"],
)
def test_inode_shared_with_old_pid(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    child_inode: str,
    reported: bool,
) -> None:
    """A new pid sharing a socket with an older pid (outside root) is a child."""
    _arm(root, "10.00")
    _fake(
        monkeypatch,
        rows=[(200, [8000], "child")],
        inodes={"100": {"111"}, "200": {child_inode}},
        starts={"100": 5.0, "200": 20.0},
    )
    out = _run(monkeypatch, capsys, _payload(root))
    if reported:
        assert "PID 200 | ports 8000 | child" in _reason(out)
    else:
        assert out == ""


def test_starttime_parses_after_last_paren(monkeypatch: pytest.MonkeyPatch) -> None:
    """Field 22 is index 19 after the last ')' + 2, even with parens in comm."""
    monkeypatch.setattr(stop_server_gate.os, "sysconf", lambda _name: 100)
    stat = "123 (a) b (c) S " + " ".join(str(n) for n in range(1, 19)) + " 4200 7 8 9"
    assert stop_server_gate.parse_starttime(stat) == 42.0


def test_starttime_matches_uptime_clock() -> None:
    """A real process spawned between two uptime reads starts between them, ±0.02 s."""
    before = _uptime()
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"]) as proc:
        try:
            start = stop_server_gate._pid_start(str(proc.pid))  # pylint: disable=protected-access
            after = _uptime()
        finally:
            proc.kill()
    assert before - 0.02 <= start <= after + 0.02


@pytest.mark.parametrize(
    "case", ["no_marker", "bad_marker", "no_proc", "not_json", "scan_raises"]
)
def test_passes_silently(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: str,
) -> None:
    """Every stop the hook cannot judge passes with empty stdout."""
    calls: list[str] = []
    real_scan = stop_server_gate.project_listeners

    def scan(project: str) -> list[Row]:
        calls.append(project)
        if case == "scan_raises":
            raise RuntimeError("scan failed")
        return real_scan(project)

    monkeypatch.setattr(stop_server_gate, "project_listeners", scan)
    if case != "no_marker":
        _arm(root, "abc" if case == "bad_marker" else "0.00")
    if case == "no_proc":
        real_isdir = os.path.isdir
        monkeypatch.setattr(
            os.path, "isdir", lambda p: p != "/proc/self" and real_isdir(p)
        )
    payload: dict[str, Any] | str = "not json" if case == "not_json" else _payload(root)

    with _listener(root):
        assert _run(monkeypatch, capsys, payload) == ""
    if case == "bad_marker":
        assert not calls
    if case == "scan_raises":
        assert calls == [str(root)]


@pytest.mark.parametrize(
    "with_session", [True, False], ids=["with_session", "no_session"]
)
def test_codex_payload(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    with_session: bool,
) -> None:
    """A Codex payload (turn_id) blocks like Claude's; without session_id it passes."""
    _arm(root)
    payload: dict[str, str] = {"turn_id": "t-1", "cwd": str(root)}
    if with_session:
        payload["session_id"] = SID
    with _listener(root) as (pid, port):
        out = _run(monkeypatch, capsys, payload)
    if with_session:
        assert f"PID {pid} | ports {port} | " in _reason(out)
    else:
        assert out == ""
