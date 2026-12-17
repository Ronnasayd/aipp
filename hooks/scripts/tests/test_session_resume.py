"""Tests for the session-start taskmaster and spec-phase context."""

# pylint: disable=missing-param-doc,missing-return-doc
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

import session_resume as hook

if TYPE_CHECKING:
    from pathlib import Path


def feature(root: Path, name: str, files: dict[str, str], mtime: int) -> None:
    """Create `.specs/features/<name>` holding `files`, all stamped `mtime`."""
    d = root / ".specs" / "features" / name
    d.mkdir(parents=True)
    for f, body in files.items():
        (d / f).write_text(body, encoding="utf-8")
        os.utime(d / f, (mtime, mtime))


def test_nothing_pending_emits_nothing(tmp_path: Path) -> None:
    """Done features and no tasks.json add no section."""
    feature(tmp_path, "done-lean", {"plan.md": "x", "verification.md": "x"}, 1)
    feature(tmp_path, "done-short", {"request.md": "x", "review.md": "x"}, 2)
    assert hook.build_context(str(tmp_path)) is None


def test_phase_per_artifact_set(tmp_path: Path) -> None:
    """Each artifact set maps to its next step."""
    feature(tmp_path, "req", {"request.md": "x"}, 1)
    feature(tmp_path, "unapproved", {"plan.md": "draft"}, 2)
    feature(tmp_path, "approved", {"plan.md": "**Approved**: 2026-01-01"}, 3)
    feature(tmp_path, "checks", {"plan.md": "x", "checks.md": "x"}, 4)
    feature(tmp_path, "spec", {"spec.md": "x", "tasks.md": "x"}, 5)
    root = tmp_path / ".specs" / "features"
    assert "in progress" in (hook.spec_phase(root / "req", {}) or "")
    unapproved = hook.spec_phase(root / "unapproved", {})
    assert unapproved == "plan.md awaits user approval"
    assert "/sd-lean approved" in (hook.spec_phase(root / "approved", {}) or "")
    assert "/sd-lean-execute checks" in (hook.spec_phase(root / "checks", {}) or "")
    assert "/sd-insert-taskmaster spec" in (hook.spec_phase(root / "spec", {}) or "")
    assert hook.spec_phase(root / "spec", {"spec": {}}) is None


def test_specs_newest_first_capped(tmp_path: Path) -> None:
    """Only the MAX_SPECS most recently touched unfinished features show."""
    for i in range(5):
        feature(tmp_path, f"f{i}", {"request.md": "x"}, 100 + i)
    out = hook.specs_section(str(tmp_path), {}) or ""
    names = [line.split("`")[1] for line in out.splitlines()[1:]]
    assert names == ["f4", "f3", "f2"]


def test_taskmaster_and_specs_both_listed(tmp_path: Path) -> None:
    """A pending tag and an unfinished spec appear in one context."""
    tasks = tmp_path / hook.TASKS_PATH
    tasks.parent.mkdir(parents=True)
    tasks.write_text(
        json.dumps({"t": {"tasks": [{"id": 1, "title": "A", "status": "pending"}]}}),
        encoding="utf-8",
    )
    feature(tmp_path, "lean", {"plan.md": "x", "checks.md": "x"}, 1)
    out = hook.build_context(str(tmp_path)) or ""
    assert '`t`: #1 "A"' in out
    assert "/sd-lean-execute lean" in out
