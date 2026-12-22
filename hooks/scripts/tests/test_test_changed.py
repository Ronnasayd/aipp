"""Tests for the changed-tests gate entry point."""

from __future__ import annotations

from typing import TYPE_CHECKING

import test_changed

if TYPE_CHECKING:
    from pathlib import Path

    import pytest  # type: ignore[import-not-found]


def test_missing_runner_says_no_test_ran(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Without jest or vitest the gate passes, but never silently.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest output capture fixture.
        tmp_path: project root without node_modules.
    """
    monkeypatch.chdir(tmp_path)

    assert test_changed.main() == 0
    assert "no test was run" in capsys.readouterr().err
