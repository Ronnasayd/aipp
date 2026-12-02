#!/usr/bin/python3
"""Generic hook: inject additionalContext when a rule's `match(payload)` returns True.

Each rule gets the full raw hook payload, so matching logic isn't limited to
a fixed set of fields (event/tool_name/tool_input/...) — add whatever check
you need directly in the rule's `match` lambda/function.
"""

from collections.abc import Callable, Generator
import json
from os import path
import re
import sys
from typing import NotRequired, TypedDict

script_dir = path.dirname(path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.append(script_dir)
from utils import (  # noqa: E402
    autonomous_mode,
    get_by_key,
    get_hooks_logger,
    minify_markdown,
)

LOG = get_hooks_logger("ToolUseContextRules")

AUTONOMOUS_ASK_DENIED = (
    "AUTONOMOUS MODE ACTIVE (AIPP_AUTONOMOUS=1): no human is attached, so "
    "AskUserQuestion is denied. Do not ask the user in any form (tools, "
    "grilling, plain-text questions). Pick the most reasonable default, state "
    "the assumption in one line, and continue. Truly blocked (missing "
    "credential, unreachable service) -> stop and report BLOCKED / TRIED / NEED."
)


class Rule(TypedDict):
    """A context rule: inject additionalContext (and optionally deny) on match."""

    name: str
    match: Callable[[dict], bool]
    additionalContext: str
    deny: NotRequired[bool]


def read_file(filepath: str) -> str:
    """Read file contents.

    Args:
        filepath: Path to file to read.

    Returns:
        str: File contents.
    """
    with open(filepath, encoding="utf-8") as f:
        return f.read()


def iter_string_values(value: str | dict | list) -> Generator[str, None, None]:
    """Recursively yield string values from nested structures.

    Args:
        value: Value to extract strings from (str, dict, or list).

    Yields:
        str: String values found in value or nested dicts/lists.
    """
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from iter_string_values(v)
    elif isinstance(value, list):
        for v in value:
            yield from iter_string_values(v)


def tool_input_matches(payload: dict, pattern: re.Pattern) -> bool:
    """Check if pattern matches any string in tool_input.

    Args:
        payload: Hook payload dict.
        pattern: Compiled regex pattern to search for.

    Returns:
        bool: True if pattern matches any string value in tool_input.
    """
    tool_input = get_by_key(payload, "tool_input") or {}
    return any(pattern.search(v) for v in iter_string_values(tool_input))


# invariant: one matched `deny` rule denies the whole call; Claude Code honors
# permissionDecision only on PreToolUse, so `deny` rules must match only there.
RULES: list[Rule] = [
    {
        "name": "autonomous-mode-deny-ask-user-question",
        "match": lambda payload: (
            autonomous_mode()
            and get_by_key(payload, "hook_event_name") == "PreToolUse"
            and get_by_key(payload, "tool_name") == "AskUserQuestion"
        ),
        "deny": True,
        "additionalContext": AUTONOMOUS_ASK_DENIED,
    },
    {
        "name": "plan-mode-ask-user-question-grilling",
        "match": lambda payload: (
            get_by_key(payload, "hook_event_name") == "PreToolUse"
            and (
                get_by_key(payload, "tool_name") == "AskUserQuestion"
                or get_by_key(payload, "tool_name") == "UserPromptSubmit"
            )
            and get_by_key(payload, "permission_mode") == "plan"
        ),
        "additionalContext": (
            "use the skill `grilling` for Grill the user relentlessly about "
            "a plan or design. Use when the user wants to stress-test a plan "
            "before building, or uses any 'grill' trigger phrases."
        ),
    },
]


def main() -> None:
    """Entry point: inject additionalContext based on matching rules."""
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError) as e:
        LOG.debug("Failed to parse JSON: %s", e)
        sys.exit(0)

    hook_event_name = get_by_key(payload, "hook_event_name")
    tool_name = get_by_key(payload, "tool_name")
    if not tool_name or not hook_event_name:
        sys.exit(0)

    matched = [rule for rule in RULES if rule["match"](payload)]
    if not matched:
        sys.exit(0)

    contexts = [rule["additionalContext"] for rule in matched]
    LOG.debug("Matched rules: %s", [r["name"] for r in matched])

    hook_output = {
        "hookEventName": hook_event_name,
        "additionalContext": minify_markdown("\n\n".join(contexts)),
    }
    denials = [rule["additionalContext"] for rule in matched if rule.get("deny")]
    if denials:
        hook_output["permissionDecision"] = "deny"
        hook_output["permissionDecisionReason"] = " ".join(denials)
    output = {"hookSpecificOutput": hook_output}
    output_json = json.dumps(output, ensure_ascii=False)
    LOG.debug("[additionalContext]: %s", output_json)
    sys.stdout.write(output_json + "\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
