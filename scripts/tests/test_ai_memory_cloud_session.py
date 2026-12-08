"""Tests for scripts/ai-memory-cloud-session.sh."""

import os
from pathlib import Path
import subprocess
import time

SCRIPT = Path(__file__).resolve().parents[1] / "ai-memory-cloud-session.sh"


def _push(seed: Path, name: str) -> None:
    (seed / name).write_text("x\n", encoding="utf-8")
    for args in (
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", name],
        ["push", "-q", "origin", "HEAD"],
    ):
        subprocess.run(["git", "-C", str(seed), *args], check=True)


def _setup(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(seed)], check=True)
    _push(seed, "a.md")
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
    # why: serve runs in the background; poll instead of a fixed sleep.
    deadline = time.monotonic() + 5
    while _calls(calls) != ["reindex", "serve"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert _calls(calls) == ["reindex", "serve"]


def test_existing_clone_is_reused_without_token(tmp_path: Path) -> None:
    remote, fake_bin, _ = _setup(tmp_path)
    _run(tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true", AI_MEMORY_GH_TOKEN="t")
    r = _run(tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true")
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "wiki" / "a.md").exists()


def test_existing_clone_is_updated_with_token(tmp_path: Path) -> None:
    remote, fake_bin, _ = _setup(tmp_path)
    _run(tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true", AI_MEMORY_GH_TOKEN="t")
    _push(tmp_path / "seed", "b.md")
    r = _run(
        tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true", AI_MEMORY_GH_TOKEN="t"
    )
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "wiki" / "b.md").exists()


def test_init_wiki_without_origin_is_replaced_by_clone(tmp_path: Path) -> None:
    remote, fake_bin, _ = _setup(tmp_path)
    init_wiki = tmp_path / "wiki"
    subprocess.run(["git", "init", "-q", str(init_wiki)], check=True)
    r = _run(
        tmp_path, remote, fake_bin, CLAUDE_CODE_REMOTE="true", AI_MEMORY_GH_TOKEN="t"
    )
    assert r.returncode == 0, r.stderr
    assert (init_wiki / "a.md").exists()
    assert len(list(tmp_path.glob("wiki.init-*"))) == 1
