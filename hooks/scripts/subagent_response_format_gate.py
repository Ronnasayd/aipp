#!/usr/bin/python3
"""SubagentStop hook.

Blocks a subagent from stopping when its final message does not follow the
mandatory response format (hooks/markdown/SUBAGENT-RESPONSE-TEMPLATE.md):
a `status:` field is required, and `reason:` is required whenever status is
not `success`. Advisory-only fields (files_changed/evidence/gateways) are not
enforced here, only the two fields that make the report machine-checkable.
"""

import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).parent))
from utils import (
    bump_loop_count,
    get_by_key,
    get_hooks_logger,
    minify_json,
    project_dir,
    read_loop_count,
)

LOG = get_hooks_logger("SubagentResponseFormatGate")

LOOP_NAMESPACE = "subagent-format-loop-count"
MAX_LOOPS = 5
# why: agents wrap fields in markdown (bullet, bold, code); that is still a valid report
STATUS_RE = re.compile(
    r"^[\s>*`-]*status[\s*`]*:[\s*`]*(success|failure|partial)[\s*`.]*$",
    re.IGNORECASE | re.MULTILINE,
)
REASON_RE = re.compile(
    r"^[\s>*`-]*reason[\s*`]*:[\s*`]*[^\s*`]", re.IGNORECASE | re.MULTILINE
)


def missing_fields(message: str) -> list[str]:
    """Return which mandatory fields are absent from the subagent's final message.

    Args:
        message: the subagent's last assistant message (its final report).

    Returns:
        list[str]: names of missing mandatory fields, empty if the report is valid.
    """
    missing = []
    status_match = STATUS_RE.search(message)
    if not status_match:
        missing.append("status")
    elif status_match.group(1).lower() != "success" and not REASON_RE.search(message):
        missing.append("reason")
    return missing


def main() -> None:
    """Read the hook payload from stdin, block stop if response format is invalid."""
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError) as e:
        LOG.debug("Failed to parse JSON: %s", e)
        sys.exit(0)

    message = get_by_key(payload, "last_assistant_message") or ""
    if not message.strip():
        sys.exit(0)

    agent_type = get_by_key(payload, "agent_type")
    if not agent_type:
        # why: known Claude Code bug fires SubagentStop-registered hooks on the
        # main session too; main-session payloads carry no agent_type
        LOG.debug("No agent_type in payload, treating as main session, skipping")
        sys.exit(0)

    missing = missing_fields(message)
    if not missing:
        sys.exit(0)

    project_root = project_dir(payload)
    agent_id = get_by_key(payload, "agent_id") or agent_type

    loop_count = read_loop_count(project_root, LOOP_NAMESPACE, agent_id) + 1
    if loop_count > MAX_LOOPS:
        LOG.debug("Loop cap hit (%d/%d), letting subagent stop", loop_count, MAX_LOOPS)
        sys.exit(0)
    bump_loop_count(project_root, LOOP_NAMESPACE, agent_id, loop_count)

    reason = (
        "Your final report is missing required field(s): "
        f"{', '.join(missing)}. Re-send your report following the mandatory "
        "response format (status/summary/files_changed/reason/evidence/"
        "gateways/next_steps) from "
        f"{project_root}/.claude/hooks/markdown/SUBAGENT-RESPONSE-TEMPLATE.md. "
        "Only your final message reaches the caller, so repeat verbatim any "
        "deliverable from your previous message (commit message, PR description, "
        "map, etc.) and add the fields around it."
    )
    output = {"decision": "block", "reason": reason}
    LOG.debug("[block] (%d/%d): %s", loop_count, MAX_LOOPS, minify_json(output))
    print(minify_json(output))  # noqa: T201 - hook stdout protocol
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # why: hook must never crash the harness, degrade to no-op
        LOG.debug("Error: %s", exc)
        sys.exit(0)
