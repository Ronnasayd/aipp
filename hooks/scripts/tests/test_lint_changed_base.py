"""Tests for lint_changed.py `--base REF`, the PR-base diff path-selection mode."""

# pylint: disable=protected-access
# why: the selection helpers are private; testing them avoids running linters

from __future__ import annotations

import os
import subprocess
from typing import TYPE_CHECKING

import lint_changed
import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

if TYPE_CHECKING:
    from pathlib import Path

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}


def _git(root: Path, *args: str) -> str:
    """Run git in root and return stripped stdout.

    Args:
        root: Repository directory.
        *args: git arguments.

    Returns:
        str: Command stdout without surrounding whitespace.
    """
    return subprocess.run(
        ["git", *args],
        cwd=root,
        env=GIT_ENV,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _commit(root: Path, files: dict[str, str]) -> str:
    """Write files, commit them, and return the new HEAD SHA.

    Args:
        root: Repository directory.
        files: Relative path to file content.

    Returns:
        str: SHA of the new commit.
    """
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "snapshot")
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Empty git repo with one base commit.

    Args:
        tmp_path: pytest temp dir.

    Returns:
        Path: Repository root.
    """
    _git(tmp_path, "init", "-q")
    _commit(tmp_path, {"docs/keep.md": "ok\n"})
    return tmp_path


def test_base_flag_selects_files_changed_since_ref(repo: Path) -> None:
    """`--base REF` lints files changed since REF even on a clean tree.

    Args:
        repo: Temp git repo.
    """
    base = _commit(repo, {"old.py": "x = 1\n"})
    _commit(repo, {"new.py": "y = 2\n"})
    root = str(repo)
    assert lint_changed._changed_paths(root, ["--base", base]) == {"new.py"}
    assert lint_changed._changed_paths(root, [f"--base={base}"]) == {"new.py"}
    assert lint_changed._changed_paths(root, []) == set()


def test_base_flag_md_check_compares_against_base(repo: Path) -> None:
    """With `--base`, a markdown ref added since REF is checked.

    Args:
        repo: Temp git repo.
    """
    base = _git(repo, "rev-parse", "HEAD")
    _commit(repo, {"docs/guide.md": "See [x](docs/missing.md).\n"})
    failures = lint_changed._md_failures(str(repo), ["docs/guide.md"], ["--base", base])
    assert "md_path_refs" in failures


def test_base_flag_unknown_ref_fails_loudly(repo: Path) -> None:
    """An unknown `--base` ref must fail loudly instead of linting nothing.

    Args:
        repo: Temp git repo.
    """
    with pytest.raises(SystemExit, match="cannot diff"):
        lint_changed._changed_paths(str(repo), ["--base", "no-such-ref"])


@pytest.mark.parametrize("argv", [["--base", ""], ["--base="], ["--base"]])
def test_base_flag_empty_ref_fails_loudly(repo: Path, argv: list[str]) -> None:
    """An empty `--base` value must fail loudly, not fall back to porcelain.

    Args:
        repo: Temp git repo.
        argv: Flag spelling with an empty ref.
    """
    with pytest.raises(SystemExit, match="non-empty ref"):
        lint_changed._changed_paths(str(repo), argv)
