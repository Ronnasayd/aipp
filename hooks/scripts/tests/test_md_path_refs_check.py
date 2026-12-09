"""Regression suite for the markdown lost-reference hook."""

# pylint: disable=missing-param-doc,missing-return-doc,redefined-outer-name
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import io
import json
import subprocess
import sys
from typing import TYPE_CHECKING

import md_path_refs_check as hook
import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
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
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    return root


@pytest.fixture
def run_hook(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[[dict], dict | None]:
    """Feed main() a tool_input payload; return the decision or None."""

    def run(tool_input: dict) -> dict | None:
        payload = {"tool_input": tool_input}
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        with pytest.raises(SystemExit) as exit_info:
            hook.main()
        assert exit_info.value.code == 0
        out = capsys.readouterr().out
        return json.loads(out)["hookSpecificOutput"] if out else None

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
    decision = run_hook(_write(repo, "README.md", content))
    assert decision is not None
    assert decision["permissionDecision"] == "deny"
    reason = decision["permissionDecisionReason"]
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
    decision = run_hook(_write(repo, "README.md", f"[l]({outside})"))
    assert decision is not None
    assert "outside the repository" in decision["permissionDecisionReason"]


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
    """Write and Edit agree: a new ref in a fenced block is still a lost ref."""
    content = "```\n[c](src/missing.py)\n```\n"
    decision = run_hook(_write(repo, "README.md", content))
    assert decision is not None
    assert "`src/missing.py`: does not exist" in decision["permissionDecisionReason"]


def test_only_new_refs_are_checked_on_edit(repo: Path, run_hook: Callable) -> None:
    """A lost reference already in old_string is debt and does not block."""
    edit = {
        "file_path": str(repo / "README.md"),
        "old_string": "[a](src/missing.py)",
        "new_string": "[a](src/missing.py) more text",
    }
    assert run_hook(edit) is None
    edit["new_string"] = "[a](src/missing.py) [b](src/gone.py)"
    decision = run_hook(edit)
    assert decision is not None
    assert "src/gone.py" in decision["permissionDecisionReason"]
    assert "src/missing.py" not in decision["permissionDecisionReason"]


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
