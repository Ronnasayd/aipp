"""Tests for scripts/ai-memory-cloud-session.sh."""

import os
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[1] / "ai-memory-cloud-session.sh"


def _setup(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(seed)], check=True)
    (seed / "a.md").write_text("a\n", encoding="utf-8")
    for args in (
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"],
        ["push", "-q", "origin", "HEAD"],
    ):
        subprocess.run(["git", "-C", str(seed), *args], check=True)
    calls = tmp_path / "calls.log"
    fake_bin = tmp_path / "ai-memory"
    # why: fake binary logs its argument and exits, so `serve` never lingers.
    fake_bin.write_text(f'#!/bin/sh\necho "$1" >> "{calls}"\n', encoding="utf-8")
    fake_bin.chmod(0o755)
    return remote, fake_bin, calls


def _run(
    tmp_path: Path, remote: Path, fake_bin: Path, **extra: str
) -> subprocess.CompletedProcess:
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in ("CLAUDE_CODE_REMOTE", "AI_MEMORY_GH_TOKEN", "AI_MEMORY_GITHUB_TOKEN")
    }
    env.update(
        AI_MEMORY_WIKI_DIR=str(tmp_path / "wiki"),
        AI_MEMORY_WIKI_URL=str(remote),
        AI_MEMORY_BIN=str(fake_bin),
        **extra,
    )
    return subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False
    )


def _calls(calls: Path) -> list[str]:
    return calls.read_text(encoding="utf-8").split() if calls.exists() else []


def test_local_session_does_nothing(tmp_path: Path) -> None:
    remote, fake_bin, calls = _setup(tmp_path)
    r = _run(tmp_path, remote, fake_bin, AI_MEMORY_GH_TOKEN="t")
    assert r.returncode == 0
    assert not (tmp_path / "wiki").exists()
    assert _calls(calls) == []


def test_remote_without_token_skips_clone(tmp_path: Path) -> None:
    remote, fake_bin, calls = _setup(tmp_path)
    r = _run(tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true")
    assert r.returncode == 0
    assert not (tmp_path / "wiki").exists()
    assert _calls(calls) == []


def test_remote_with_token_clones_reindexes_and_serves(tmp_path: Path) -> None:
    remote, fake_bin, calls = _setup(tmp_path)
    r = _run(
        tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true", AI_MEMORY_GH_TOKEN="t"
    )
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "wiki" / "a.md").exists()
    subprocess.run(["sleep", "0.3"], check=True)
    assert _calls(calls) == ["reindex", "serve"]


def test_existing_clone_is_reused(tmp_path: Path) -> None:
    remote, fake_bin, _ = _setup(tmp_path)
    _run(tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true", AI_MEMORY_GH_TOKEN="t")
    r = _run(tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "wiki" / "a.md").exists()
