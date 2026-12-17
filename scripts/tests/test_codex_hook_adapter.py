"""Tests for scripts/codex_hook_adapter.py (Claude hook stdout -> Codex schema)."""

import json

import codex_hook_adapter as adapter


def _fit(event, payload):
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    out = adapter.fit_output(event, raw)
    return json.loads(out) if out else None


def test_pre_tool_use_allow_without_updated_input_is_dropped():
    out = _fit(
        "PreToolUse",
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
                "permissionDecisionReason": "safe",
            }
        },
    )
    assert out is None


def test_pre_tool_use_deny_keeps_reason_and_ask_is_dropped():
    deny = _fit("PreToolUse", {"hookSpecificOutput": {"permissionDecision": "deny"}})
    assert deny["hookSpecificOutput"] == {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": adapter.DEFAULT_REASON,
    }
    ask = _fit(
        "PreToolUse",
        {
            "hookSpecificOutput": {
                "permissionDecision": "ask",
                "additionalContext": "ctx",
            }
        },
    )
    assert ask["hookSpecificOutput"] == {
        "hookEventName": "PreToolUse",
        "additionalContext": "ctx",
    }


def test_plain_text_becomes_context_only_for_context_events():
    out = _fit("UserPromptSubmit", "remember this")
    assert out == {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "remember this",
        }
    }
    assert _fit("Stop", "some log line") is None


def test_unknown_fields_and_specific_output_are_stripped():
    out = _fit(
        "Stop",
        {
            "decision": "block",
            "hookSpecificOutput": {"hookEventName": "Stop"},
            "extra": 1,
            "systemMessage": "m",
        },
    )
    assert out == {
        "decision": "block",
        "reason": adapter.DEFAULT_REASON,
        "systemMessage": "m",
    }
    assert _fit("SessionEnd", {"decision": "approve", "reason": "x"}) is None
    assert _fit("PostToolUse", "[]") is None


def test_stop_block_keeps_hook_reason_verbatim():
    reason = "PID 1 | ports 80 | x\nkill <pid>"
    out = _fit("Stop", {"decision": "block", "reason": reason})
    assert out == {"decision": "block", "reason": reason}
