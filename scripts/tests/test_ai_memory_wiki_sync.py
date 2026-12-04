"""Tests for scripts/ai-memory-wiki-sync.sh."""

import os
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[1] / "ai-memory-wiki-sync.sh"
COMMIT_MESSAGE = "update ai-memory wiki"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _setup(tmp_path: Path) -> tuple[Path, Path]:
    remote, wiki = tmp_path / "remote.git", tmp_path / "wiki"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(wiki)], check=True)
    _git(wiki, "config", "user.name", "t")
    _git(wiki, "config", "user.email", "t@t")
    (wiki / "a.md").write_text("a\n", encoding="utf-8")
    _git(wiki, "add", "-A")
    _git(wiki, "commit", "-qm", "init")
    _git(wiki, "push", "-qu", "origin", "HEAD")
    return remote, wiki


def _run(wiki: Path, sync: str | None = "1") -> subprocess.CompletedProcess:
    env = {**os.environ, "AI_MEMORY_WIKI_DIR": str(wiki)}
    env.pop("AI_MEMORY_WIKI_SYNC", None)
    if sync is not None:
        env["AI_MEMORY_WIKI_SYNC"] = sync
    return subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False
    )


def test_new_file_is_committed_and_pushed(tmp_path: Path) -> None:
    remote, wiki = _setup(tmp_path)
    (wiki / "b.md").write_text("b\n", encoding="utf-8")
    r = _run(wiki)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _git(remote, "log", "-1", "--format=%s") == COMMIT_MESSAGE
    assert "b.md" in _git(remote, "ls-tree", "--name-only", "HEAD")


def test_unpushed_commit_is_pushed(tmp_path: Path) -> None:
    remote, wiki = _setup(tmp_path)
    (wiki / "c.md").write_text("c\n", encoding="utf-8")
    _git(wiki, "add", "-A")
    _git(wiki, "commit", "-qm", "local only")
    _run(wiki)
    assert _git(remote, "log", "-1", "--format=%s") == "local only"


def test_clean_wiki_creates_no_commit(tmp_path: Path) -> None:
    remote, wiki = _setup(tmp_path)
    r = _run(wiki)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _git(remote, "rev-list", "--count", "HEAD") == "1"
    assert _git(wiki, "rev-list", "--count", "HEAD") == "1"


def test_missing_wiki_dir_exits_cleanly(tmp_path: Path) -> None:
    r = _run(tmp_path / "nope")
    assert r.returncode == 0, r.stdout + r.stderr


def test_push_skipped_without_opt_in(tmp_path: Path) -> None:
    for sync in (None, "0"):
        remote, wiki = _setup(tmp_path / str(sync))
        (wiki / "b.md").write_text("b\n", encoding="utf-8")
        r = _run(wiki, sync=sync)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "AI_MEMORY_WIKI_SYNC" in r.stdout
        assert _git(wiki, "log", "-1", "--format=%s") == COMMIT_MESSAGE
        assert _git(remote, "rev-list", "--count", "HEAD") == "1"
