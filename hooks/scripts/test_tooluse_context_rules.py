"""Tests for tooluse_context_rules: autonomous-mode AskUserQuestion denial."""

from __future__ import annotations

import io
import json
import sys

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import tooluse_context_rules as rules


def run_hook(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    payload: dict,
) -> dict | None:
    """Run main() with payload on stdin and return the parsed stdout JSON.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest capture fixture.
        payload: hook payload fed on stdin.

    Returns:
        dict | None: parsed hook output, or None when the hook printed nothing.
    """
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        rules.main()
    out = capsys.readouterr().out.strip()
    return json.loads(out) if out else None


def ask_payload(permission_mode: str = "default") -> dict:
    """Build a PreToolUse payload for AskUserQuestion.

    Args:
        permission_mode: session permission mode.

    Returns:
        dict: hook payload.
    """
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "AskUserQuestion",
        "permission_mode": permission_mode,
        "tool_input": {"questions": []},
    }


def test_autonomous_denies_ask_user_question(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """AIPP_AUTONOMOUS=1 denies AskUserQuestion and reinforces the mode.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest capture fixture.
    """
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    out = run_hook(monkeypatch, capsys, ask_payload())
    assert out is not None
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse"
    assert hso["permissionDecision"] == "deny"
    assert "AUTONOMOUS" in hso["permissionDecisionReason"]
    assert "AUTONOMOUS" in hso["additionalContext"]


def test_autonomous_deny_wins_over_plan_mode_rule(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Plan-mode grilling hint still rides along, but the call is denied.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest capture fixture.
    """
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    out = run_hook(monkeypatch, capsys, ask_payload("plan"))
    assert out is not None
    hso = out["hookSpecificOutput"]
    assert hso["permissionDecision"] == "deny"
    assert "grilling" in hso["additionalContext"]


def test_interactive_ask_user_question_not_denied(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without AIPP_AUTONOMOUS the hook stays silent for AskUserQuestion.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest capture fixture.
    """
    monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)
    assert run_hook(monkeypatch, capsys, ask_payload()) is None


def test_interactive_plan_mode_only_adds_context(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Plan-mode rule injects context without any permission decision.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest capture fixture.
    """
    monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)
    out = run_hook(monkeypatch, capsys, ask_payload("plan"))
    assert out is not None
    hso = out["hookSpecificOutput"]
    assert "permissionDecision" not in hso
    assert "grilling" in hso["additionalContext"]


def test_autonomous_other_tools_untouched(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Autonomous mode does not deny tools other than AskUserQuestion.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest capture fixture.
    """
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    payload = {**ask_payload(), "tool_name": "Bash"}
    assert run_hook(monkeypatch, capsys, payload) is None
