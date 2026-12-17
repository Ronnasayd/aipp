"""Tests for turn-base SHA pinning and `--session` changed-file selection."""

# ruff: noqa: F811 - `repo` is a pytest fixture imported from test_lint_changed

from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

# pylint: disable=protected-access,redefined-outer-name,unused-import

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import test_changed
from test_lint_changed import (  # noqa: F401 - pytest fixtures
    FakeRepo,
    _dirty,
    _install_python,
    _isolated_tmp,
    _py_args,
    _run_main,
    repo,
)
import turn_base_sha
import utils

SID = "abcdef12-3456-7890-abcd-ef1234567890"


def _head(repo: FakeRepo) -> str:
    """Return the full SHA of the repo's HEAD.

    Args:
        repo: Repo to inspect.

    Returns:
        str: HEAD's SHA.
    """
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo.root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _tlc_session(repo: FakeRepo, sha: str) -> Path:
    """Write a tlc handoff-session file pinning `sha` for SID.

    Args:
        repo: Repo to write into.
        sha: Turn-base SHA to record.

    Returns:
        Path: The written file.
    """
    body = json.dumps({"slice": {"turn_base_sha": sha}})
    return repo.write(f".tlc/harness/state/handoff-sessions/claude-{SID}.json", body)


def _own_pin(repo: FakeRepo, sha: str) -> None:
    """Write the turn_base_sha.py pin file for SID.

    Args:
        repo: Repo the pin belongs to.
        sha: Turn-base SHA to record.
    """
    pin = utils.tmp_project_dir(str(repo.root), "turn-base-sha")
    (pin / f"{utils.get_session_id_short(SID)}.txt").write_text(sha, encoding="utf-8")


def test_turn_base_sha_prefers_tlc(repo: FakeRepo) -> None:
    _tlc_session(repo, "tlc1234")
    _own_pin(repo, "own5678")

    assert utils.get_turn_base_sha(str(repo.root), SID) == "tlc1234"


def test_turn_base_sha_falls_back_to_own_pin(repo: FakeRepo) -> None:
    _own_pin(repo, "own5678")

    assert utils.get_turn_base_sha(str(repo.root), SID) == "own5678"


def test_turn_base_sha_bad_tlc_falls_back(repo: FakeRepo) -> None:
    repo.write(f".tlc/harness/state/handoff-sessions/claude-{SID}.json", "{bad")
    _own_pin(repo, "own5678")

    assert utils.get_turn_base_sha(str(repo.root), SID) == "own5678"


def test_turn_base_sha_none_without_pins(repo: FakeRepo) -> None:
    assert utils.get_turn_base_sha(str(repo.root), SID) is None


def test_turn_base_sha_none_for_empty_session(repo: FakeRepo) -> None:
    body = json.dumps({"slice": {"turn_base_sha": "x1"}})
    repo.write(utils.tlc_session_path("", "").as_posix(), body)

    assert utils.get_turn_base_sha(str(repo.root), "") is None


def _run_turn_base_hook(
    repo: FakeRepo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> str:
    """Run turn_base_sha.main() with a UserPromptSubmit payload for SID.

    Args:
        repo: Repo used as the project root.
        monkeypatch: pytest monkeypatch.
        capsys: pytest capture fixture.

    Returns:
        str: The hook's stdout.
    """
    payload = json.dumps({"session_id": SID, "cwd": str(repo.root)})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
    with pytest.raises(SystemExit):
        turn_base_sha.main()
    return capsys.readouterr().out


def test_turn_base_hook_pins_own_sha_without_tlc(
    repo: FakeRepo,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = _run_turn_base_hook(repo, monkeypatch, capsys)

    assert json.loads(out)["session_id"] == SID
    assert utils.get_turn_base_sha(str(repo.root), SID) == _head(repo)


def test_turn_base_hook_skips_own_pin_with_tlc(
    repo: FakeRepo,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _tlc_session(repo, "tlc1234")

    _run_turn_base_hook(repo, monkeypatch, capsys)

    pin = utils.tmp_project_dir(str(repo.root), "turn-base-sha")
    assert not (pin / f"{utils.get_session_id_short(SID)}.txt").exists()


def test_session_lints_files_committed_since_base(
    repo: FakeRepo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.write("before.py", "x = 1\n")
    repo.commit("before base")
    _own_pin(repo, _head(repo))
    committed = str(repo.write("committed.py", "x = 1\n").resolve())
    repo.commit("mid-turn commit")
    untracked = str(repo.write("new.py", "x = 1\n").resolve())
    _install_python(repo)
    repo.fake("npx")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    monkeypatch.setattr(sys, "argv", ["lint_changed.py", "--session"])

    assert _run_main(capsys) == (0, "")
    assert _py_args(repo.calls("ruff")) == [sorted([committed, untracked])]


def test_session_without_base_uses_porcelain(
    repo: FakeRepo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.write("committed.py", "x = 1\n")
    repo.commit("no pin")
    dirty = _dirty(repo, "dirty.py")
    _install_python(repo)
    repo.fake("npx")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    monkeypatch.setattr(sys, "argv", ["lint_changed.py", "--session"])

    assert _run_main(capsys) == (0, "")
    assert _py_args(repo.calls("ruff")) == [dirty]


def test_test_changed_session_runs_files_since_base(
    repo: FakeRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    _own_pin(repo, _head(repo))
    repo.write("a.ts", "export const a = 1;\n")
    repo.commit("mid-turn commit")
    repo.fake("jest", dest=repo.root / "node_modules" / ".bin")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    monkeypatch.setattr(sys, "argv", ["test_changed.py", "--session"])

    assert test_changed.main() == 0
    assert repo.calls("jest") == [[*test_changed._RUNNERS["jest"].split(), "a.ts"]]


def _run_with(
    payload: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> tuple[int, str]:
    """Run turn_base_sha.main() with `payload`; return (exit code, stdout).

    Args:
        payload: UserPromptSubmit payload.
        monkeypatch: pytest monkeypatch.
        capsys: pytest capture fixture.

    Returns:
        tuple[int, str]: Exit code and stdout.
    """
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit) as exc:
        turn_base_sha.main()
    return int(exc.value.code or 0), capsys.readouterr().out


SELF_STAT = "1 (py) S " + " ".join(["0"] * 18) + " 1234567 0 0\n"


def _stat_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None
) -> None:
    """Point turn_base_sha at a fake /proc/self/stat; None makes it unreadable.

    Args:
        tmp_path: pytest temp dir.
        monkeypatch: pytest monkeypatch.
        text: File content, or None for a missing file.
    """
    path = tmp_path / "stat"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(turn_base_sha, "SELF_STAT_PATH", str(path))
    monkeypatch.setattr(utils.os, "sysconf", lambda _name: 100)


def test_writes_turn_start_starttime(
    repo: FakeRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    marker = utils.turn_start_marker(str(repo.root), SID)
    marker.write_text("100.00", encoding="utf-8")
    _stat_file(tmp_path, monkeypatch, SELF_STAT)
    payload = {"session_id": SID, "cwd": str(repo.root)}

    code, out = _run_with(payload, monkeypatch, capsys)

    assert marker.read_text(encoding="utf-8") == "12345.67"
    assert out == json.dumps(payload)
    assert code == 0


def test_no_stop_loop_count_write(
    repo: FakeRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _stat_file(tmp_path, monkeypatch, SELF_STAT)

    _run_with({"session_id": SID, "cwd": str(repo.root)}, monkeypatch, capsys)

    assert not (Path(tempfile.gettempdir()) / "stop-loop-count").exists()


def test_unreadable_stat_removes_old_marker(
    repo: FakeRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    marker = utils.turn_start_marker(str(repo.root), SID)
    marker.write_text("100.00", encoding="utf-8")
    _stat_file(tmp_path, monkeypatch, None)
    payload = {"session_id": SID, "cwd": str(repo.root)}

    code, out = _run_with(payload, monkeypatch, capsys)

    assert not marker.exists()
    assert out == json.dumps(payload)
    assert code == 0


def test_empty_session_id_writes_no_marker(
    repo: FakeRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _stat_file(tmp_path, monkeypatch, SELF_STAT)
    payload = {"session_id": "", "cwd": str(repo.root)}

    code, out = _run_with(payload, monkeypatch, capsys)

    namespace = Path(tempfile.gettempdir()) / "turn-start"
    written = [p for p in namespace.rglob("*") if p.is_file()]
    assert not written
    assert out == json.dumps(payload)
    assert code == 0
