"""Regression tests for smart_approve.decide ask handling."""

# pylint: disable=missing-param-doc,missing-return-doc
# why: test names and docstrings state intent; pytest params need no param docs

from __future__ import annotations

import io
import json
import sys
from typing import TYPE_CHECKING

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import smart_approve
from smart_approve import _merge_custom_permissions, decide

if TYPE_CHECKING:
    from pathlib import Path

SETTINGS = {"permissions": {"ask": ["Bash(curl:*)", "Bash(git push:*)"]}}


@pytest.fixture(autouse=True)
def interactive_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test interactive, whatever the runner's environment holds."""
    monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)


@pytest.mark.parametrize(
    "command",
    [
        "curl https://x && git push origin feature/x",
        "git push origin feature/x && curl https://x",
    ],
)
def test_immune_ask_wins_over_earlier_ask_in_bypass(command: str) -> None:
    """A bypass-immune ask sub-command must prompt regardless of its position."""
    assert decide(command, SETTINGS, bypass_permissions=True)[0] == "ask"


def test_non_immune_ask_promoted_in_bypass() -> None:
    """Asks that are not bypass-immune still become allow in bypass mode."""
    assert decide("curl https://x", SETTINGS, bypass_permissions=True)[0] == "allow"


def test_immune_ask_promoted_when_autonomous(monkeypatch: pytest.MonkeyPatch) -> None:
    """AIPP_AUTONOMOUS=1 lifts bypass immunity so git push needs no human."""
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    assert (
        decide("git push origin feature/x", SETTINGS, bypass_permissions=True)[0]
        == "allow"
    )


@pytest.mark.parametrize("command", ["git push origin feature/x", "curl https://x"])
def test_autonomous_promotes_ask_without_bypass(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    """Cloud sessions run in auto mode, not bypass; nobody can answer a prompt."""
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    assert decide(command, SETTINGS)[0] == "allow"


def test_autonomous_still_honors_deny(monkeypatch: pytest.MonkeyPatch) -> None:
    """Autonomous mode promotes asks only; deny rules keep blocking."""
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    settings = {"permissions": {"deny": ["Bash(rm -rf:*)"]}}
    assert decide("rm -rf /tmp/x", settings)[0] == "deny"


def test_interactive_asks_without_bypass() -> None:
    """Without bypass or autonomous mode an ask pattern still prompts."""
    assert decide("curl https://x", SETTINGS)[0] == "ask"


def test_git_push_asks_from_builtin_permissions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """git push is an ask rule even when no settings file lists it."""
    monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)
    merged = _merge_custom_permissions({})
    assert (
        decide("git push origin feature/x", merged, bypass_permissions=True)[0] == "ask"
    )


@pytest.mark.parametrize(("env", "expected"), [(None, "deny"), ("1", None)])
def test_git_rebase_denied_only_when_interactive(
    monkeypatch: pytest.MonkeyPatch, env: str | None, expected: str | None
) -> None:
    """git rebase is denied interactively and allowed through in autonomous mode."""
    if env is None:
        monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)
    else:
        monkeypatch.setenv("AIPP_AUTONOMOUS", env)
    merged = _merge_custom_permissions({})
    assert (
        decide("git rebase origin/master", merged, bypass_permissions=True)[0]
        == expected
    )


ALLOW_SETTINGS = {
    "permissions": {
        "allow": ["Bash(ls:*)"],
        "ask": ["Bash(curl:*)", "Bash(git push:*)"],
    }
}


@pytest.mark.parametrize("command", ["ls -la", "curl https://x"])
def test_interactive_auto_mode_defers_to_classifier(command: str) -> None:
    """Interactive auto mode: allow/ask stay silent so the classifier decides."""
    assert decide(command, ALLOW_SETTINGS, auto_mode=True) == (None, None)


def test_interactive_auto_mode_keeps_git_push_ask() -> None:
    """git push is bypass-immune and keeps prompting in interactive auto mode."""
    assert decide("ls && git push", ALLOW_SETTINGS, auto_mode=True)[0] == "ask"


def test_interactive_auto_mode_still_denies() -> None:
    """Deny is never deferred to the classifier."""
    settings = {"permissions": {"deny": ["Bash(git restore:*)"]}}
    assert decide("git restore .", settings, auto_mode=True)[0] == "deny"


@pytest.mark.parametrize("command", ["ls -la", "curl https://x", "git push origin x"])
def test_autonomous_auto_mode_unchanged(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    """AIPP_AUTONOMOUS=1 keeps auto-approving in auto mode; no human to answer."""
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    assert decide(command, ALLOW_SETTINGS, auto_mode=True)[0] == "allow"


@pytest.mark.parametrize(("env", "expected"), [(None, None), ("1", "allow")])
def test_broad_allow_only_when_autonomous(
    monkeypatch: pytest.MonkeyPatch, env: str | None, expected: str | None
) -> None:
    """Broad prefixes (sed, env, timeout...) auto-approve only in autonomous mode."""
    if env is not None:
        monkeypatch.setenv("AIPP_AUTONOMOUS", env)
    merged = _merge_custom_permissions({})
    assert decide("sed -i s/a/b/ f", merged)[0] == expected


@pytest.mark.parametrize(("mode", "expected"), [("auto", ""), ("default", "allow")])
def test_main_reads_permission_mode_from_payload(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    mode: str,
    expected: str,
) -> None:
    """main() must pass payload permission_mode through to decide()."""
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"permissions": {"allow": ["Bash(ls:*)"]}}))
    monkeypatch.setenv("CLAUDE_SETTINGS_PATH", str(settings))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    payload = {
        "tool_name": "Bash",
        "permission_mode": mode,
        "tool_input": {"command": "ls -la"},
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    smart_approve.main()
    out = capsys.readouterr().out.strip()
    got = json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else ""
    assert got == expected
