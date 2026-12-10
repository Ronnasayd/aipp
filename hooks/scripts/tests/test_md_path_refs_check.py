"""Regression suite for the markdown lost-reference check."""

# pylint: disable=missing-param-doc,missing-return-doc,redefined-outer-name
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from typing import TYPE_CHECKING

import lint_changed
import md_path_refs_check as hook
import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repo with a tracked file, an ignored dir and an excluded file."""
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("x = 1\n")
    (root / "build").mkdir()
    (root / "build" / "out.js").write_text("")
    (root / "notes.txt").write_text("")
    (root / ".gitignore").write_text("build/\n")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / ".git" / "info" / "exclude").write_text("notes.txt\n")
    return root


@pytest.fixture
def run_hook(repo: Path) -> Callable[[dict], str | None]:
    """Check a write as new text over old text; return the problems or None."""

    def run(tool_input: dict) -> str | None:
        rel = os.path.relpath(tool_input["file_path"], repo)
        old = tool_input.get("old_string", "")
        if "content" in tool_input:
            path = repo / rel
            old = path.read_text() if path.is_file() else ""
        new = tool_input.get("content", tool_input.get("new_string", ""))
        problems = hook.lost_refs(repo, rel, new, old)
        return "\n".join(problems) if problems else None

    return run


def _write(repo: Path, rel: str, content: str) -> dict:
    return {"file_path": str(repo / rel), "content": content}


def test_existing_pushed_refs_pass(repo: Path, run_hook: Callable) -> None:
    """Links and root-relative inline code to pushed files stay silent."""
    content = "See [app](src/app.py) and `src/app.py:1` and [up](../repo/src/app.py)."
    assert run_hook(_write(repo, "README.md", content)) is None


def test_missing_ignored_excluded_and_outside_refs_are_denied(
    repo: Path, run_hook: Callable
) -> None:
    """Every lost reference is listed with its reason."""
    outside = repo.parent / "elsewhere" / "file.md"
    outside.parent.mkdir()
    outside.write_text("")
    content = f"[a](src/missing.py) `build/out.js` [n](notes.txt) [o]({outside})"
    reason = run_hook(_write(repo, "README.md", content))
    assert reason is not None
    assert "`src/missing.py`: does not exist" in reason
    assert "`build/out.js`: ignored by .gitignore:1 (build/)" in reason
    assert "`notes.txt`: ignored by .git/info/exclude:1 (notes.txt)" in reason
    assert "elsewhere/file.md`: outside the repository" in reason


def test_outside_repo_is_denied_even_if_it_exists(
    repo: Path, run_hook: Callable
) -> None:
    """A file outside the repo is never pushed, so existing on disk is no excuse."""
    outside = repo.parent / "local.md"
    outside.write_text("")
    reason = run_hook(_write(repo, "README.md", f"[l]({outside})"))
    assert reason is not None
    assert "outside the repository" in reason


def test_outside_paths_that_are_not_files_pass(repo: Path, run_hook: Callable) -> None:
    """URL routes and missing outside paths are not file references."""
    content = (
        "`/v1/models/image` `/orders/:orderId/items` "
        f"[d]({repo.parent}/missing/file.md) `{repo.parent}`"
    )
    assert run_hook(_write(repo, "README.md", content)) is None


def test_non_paths_are_ignored(repo: Path, run_hook: Callable) -> None:
    """URLs, anchors, placeholders, slash commands and packages are skipped."""
    content = (
        "[w](https://x.io/a) [h](#top) `<proj>/src/x.ts` `/hooks` "
        "`@scope/pkg` `origin/main` `src/*.py`\n"
    )
    assert run_hook(_write(repo, "README.md", content)) is None


def test_refs_inside_fenced_blocks_are_checked(repo: Path, run_hook: Callable) -> None:
    """A new ref in a fenced block is still a lost ref."""
    content = "```\n[c](src/missing.py)\n```\n"
    reason = run_hook(_write(repo, "README.md", content))
    assert reason is not None
    assert "`src/missing.py`: does not exist" in reason


def test_only_new_refs_are_checked_on_edit(repo: Path, run_hook: Callable) -> None:
    """A lost reference already in the base text is debt and does not block."""
    edit = {
        "file_path": str(repo / "README.md"),
        "old_string": "[a](src/missing.py)",
        "new_string": "[a](src/missing.py) more text",
    }
    assert run_hook(edit) is None
    edit["new_string"] = "[a](src/missing.py) [b](src/gone.py)"
    reason = run_hook(edit)
    assert reason is not None
    assert "src/gone.py" in reason
    assert "src/missing.py" not in reason


def test_overwrite_only_checks_refs_not_already_on_disk(
    repo: Path, run_hook: Callable
) -> None:
    """Write over an existing file ignores references it already had."""
    (repo / "README.md").write_text("[a](src/missing.py)\n")
    assert run_hook(_write(repo, "README.md", "[a](src/missing.py) new")) is None


def test_planning_dirs_and_ignored_markdown_are_skipped(
    repo: Path, run_hook: Callable
) -> None:
    """Plans cite future files; ignored markdown is never pushed."""
    lost = "[a](src/missing.py)"
    assert run_hook(_write(repo, ".specs/features/x/spec.md", lost)) is None
    assert run_hook(_write(repo, "docs/plans/p.md", lost)) is None
    assert run_hook(_write(repo, "build/notes.md", lost)) is None


def _main(repo: Path, monkeypatch: pytest.MonkeyPatch, *flags: str) -> tuple[int, dict]:
    """Run lint_changed.main() in repo; return exit code and parsed failures."""
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["lint_changed.py", *flags])
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    code = lint_changed.main()
    return code, json.loads(out.getvalue() or "{}")


def test_lint_changed_reports_only_refs_added_since_head(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Debt committed at HEAD passes; a ref added in the worktree fails."""
    (repo / "README.md").write_text("[a](src/missing.py)\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    assert _main(repo, monkeypatch) == (0, {})
    (repo / "README.md").write_text("[a](src/missing.py) [b](src/gone.py)\n")
    code, failures = _main(repo, monkeypatch)
    assert code == 1
    output = failures["md_path_refs"]["output"]
    assert "`src/gone.py`: does not exist" in output
    assert "src/missing.py" not in output


def test_lint_changed_skips_ignore_globs(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--ignore drops matching markdown before the reference check."""
    (repo / "notes").mkdir()
    (repo / "notes" / "README.md").write_text("[b](src/gone.py)\n")
    assert _main(repo, monkeypatch, "--ignore", "notes/**") == (0, {})


@pytest.mark.parametrize(
    "staged", [b"[b](src/gone.py)\n", b"caf\xe9 [b](src/gone.py)\n"]
)
def test_lint_changed_staged_checks_the_staged_blob(
    repo: Path, monkeypatch: pytest.MonkeyPatch, staged: bytes
) -> None:
    """--staged judges the staged blob, even when it is not valid UTF-8."""
    (repo / "README.md").write_bytes(staged)
    _git(repo, "add", "README.md")
    (repo / "README.md").write_text("clean\n")
    code, failures = _main(repo, monkeypatch, "--staged")
    assert code == 1
    assert "src/gone.py" in failures["md_path_refs"]["output"]
