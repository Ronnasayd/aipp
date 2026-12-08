#!/usr/bin/env python3
"""Fit a Claude Code hook's stdout to the Codex hook output schema.

Usage: <hook command> | codex_hook_adapter.py <HookEvent>

Codex parses hook stdout with deny_unknown_fields per event and rejects shapes
Claude accepts (plain text, permissionDecision allow/ask). The caller keeps the
hook's exit code and stderr; this filter only rewrites stdout.
"""

import json
import sys

UNIVERSAL = {"continue", "stopReason", "suppressOutput", "systemMessage"}
# invariant: mirrors codex-rs/hooks/schema/generated/*.command.output.schema.json.
TOP_LEVEL = {
    "PreToolUse": {"decision", "reason"},
    "PostToolUse": {"decision", "reason"},
    "UserPromptSubmit": {"decision", "reason"},
    "Stop": {"decision", "reason"},
    "SubagentStop": {"decision", "reason"},
}
DECISIONS = {"PreToolUse": {"approve", "block"}}
SPECIFIC = {
    "PreToolUse": {
        "additionalContext",
        "permissionDecision",
        "permissionDecisionReason",
        "updatedInput",
    },
    "PostToolUse": {"additionalContext"},
    "SessionStart": {"additionalContext"},
    "SubagentStart": {"additionalContext"},
    "UserPromptSubmit": {"additionalContext"},
    "PermissionRequest": {"decision"},
}
# why: Claude adds plain stdout of these events to the model context; Codex needs JSON.
CONTEXT_EVENTS = {"SessionStart", "SubagentStart", "UserPromptSubmit"}
DEFAULT_REASON = "Blocked by hook."


def fit_pre_tool_use(specific: dict) -> dict:
    """Keep only the PreToolUse permission shapes Codex supports.

    Args:
        specific: hookSpecificOutput already filtered to the allowed keys.

    Returns:
        The same dict without allow-without-updatedInput, ask, or a bare reason.
    """
    decision = specific.get("permissionDecision")
    keep = decision == "deny" or (decision == "allow" and "updatedInput" in specific)
    if not keep:
        # why: Codex rejects these; without them it uses its normal approval.
        specific.pop("permissionDecision", None)
        specific.pop("permissionDecisionReason", None)
        specific.pop("updatedInput", None)
    elif (
        decision == "deny"
        and not str(specific.get("permissionDecisionReason") or "").strip()
    ):
        specific["permissionDecisionReason"] = DEFAULT_REASON
    return specific


def fit_output(event: str, stdout: str) -> str:
    """Rewrite a Claude-style hook stdout into what Codex accepts for event.

    Args:
        event: Codex hook event name, e.g. "PreToolUse".
        stdout: Raw stdout of the Claude hook command.

    Returns:
        JSON text valid for the event's Codex output schema, or "" for no output.
    """
    text = stdout.strip()
    if not text:
        return ""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        if event not in CONTEXT_EVENTS:
            return ""
        data = {"hookSpecificOutput": {"additionalContext": text}}
    if not isinstance(data, dict):
        return ""
    out = {
        k: v for k, v in data.items() if k in UNIVERSAL | TOP_LEVEL.get(event, set())
    }
    if "decision" in out and out["decision"] not in DECISIONS.get(event, {"block"}):
        del out["decision"]
    if out.get("decision") == "block" and not str(out.get("reason") or "").strip():
        out["reason"] = DEFAULT_REASON
    if "decision" not in out:
        out.pop("reason", None)
    specific = data.get("hookSpecificOutput")
    if event in SPECIFIC and isinstance(specific, dict):
        specific = {k: v for k, v in specific.items() if k in SPECIFIC[event]}
        if event == "PreToolUse":
            specific = fit_pre_tool_use(specific)
        if specific:
            out["hookSpecificOutput"] = {"hookEventName": event, **specific}
    return json.dumps(out) if out else ""


def main() -> None:
    """Read a hook's stdout on stdin and print it fitted for the argv[1] event."""
    sys.stdout.write(fit_output(sys.argv[1], sys.stdin.read()))


if __name__ == "__main__":
    main()
