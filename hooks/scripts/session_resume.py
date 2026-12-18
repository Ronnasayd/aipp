#!/usr/bin/python3
"""SessionStart hook: surface next pending taskmaster task and unfinished specs."""

import json
import os
from pathlib import Path
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.append(script_dir)

from utils import get_hooks_logger, project_dir  # noqa: E402

logger = get_hooks_logger("SessionResume")

TASKS_PATH = ".taskmaster/tasks/tasks.json"


def find_next_pending(tasks: list) -> dict | None:
    """Find the first pending task in a list of tasks.

    Args:
        tasks: List of task dictionaries to search.

    Returns:
        dict | None: The first pending task, or None if no pending task found.
    """
    for task in tasks:
        if task.get("status") == "pending":
            return task
    return None


DONE_FILES = ("verification.md", "validation.md", "review.md")
MAX_SPECS = 3
APPROVED = "<approved plan.md>"
# invariant: ordered most-advanced phase first; the first marker present wins.
PHASE_HINTS = (
    ("spec.md", "spec has no taskmaster tag → /sd-insert-taskmaster {name}"),
    ("checks.md", "checks.md frozen → /sd-lean-execute {name}"),
    (
        APPROVED,
        "plan approved → /sd-lean {name} (build) or /sd-lean-planning {name} (checks)",
    ),
    ("plan.md", "plan.md awaits user approval"),
    (
        "request.md",
        "planning in progress → /sd-lean {name} or /sd-lean-planning {name}",
    ),
)


def load_tasks(workspace_root: str) -> dict:
    """Load taskmaster tags, or {} when the file is missing or malformed.

    Args:
        workspace_root: Root directory path of the workspace.

    Returns:
        dict: Tag name to tag data.
    """
    tasks_file = Path(workspace_root) / TASKS_PATH
    try:
        data = json.loads(tasks_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def taskmaster_section(data: dict) -> str | None:
    """List the next pending task of each taskmaster tag.

    Args:
        data: Tag name to tag data, as in tasks.json.

    Returns:
        str | None: Markdown section, or None if no tag has a pending task.
    """
    lines = []
    for tag, tag_data in data.items():
        tasks = tag_data.get("tasks") if isinstance(tag_data, dict) else None
        if not isinstance(tasks, list):
            continue
        next_task = find_next_pending(tasks)
        if next_task is None:
            continue
        lines.append(
            f'- `{tag}`: #{next_task.get("id")} "{next_task.get("title")}"'
            f" (priority: {next_task.get('priority')})"
        )
    if not lines:
        return None
    return "# [SessionStart] Taskmaster — next pending task per tag:\n" + "\n".join(
        lines
    )


def spec_phase(feature_dir: Path, tags: dict) -> str | None:
    """Derive a feature's next step from the files in its spec dir.

    Args:
        feature_dir: A `.specs/features/<feature>` directory.
        tags: Taskmaster tags; a tagged feature is already listed by them.

    Returns:
        str | None: Next-step hint, or None when the feature is done or tracked.
    """
    name = feature_dir.name
    present = {f.name for f in feature_dir.iterdir() if f.is_file()}
    if present.intersection(DONE_FILES) or name in tags:
        return None
    plan = feature_dir / "plan.md"
    if "plan.md" in present and "**Approved**:" in plan.read_text(
        encoding="utf-8", errors="replace"
    ):
        present.add(APPROVED)
    hint = next((h for marker, h in PHASE_HINTS if marker in present), None)
    return hint.format(name=name) if hint else None


def unfinished_specs(workspace_root: str, tags: dict) -> list[tuple[str, str]]:
    """Find unfinished `.specs/features/*` dirs, most recently touched first.

    Args:
        workspace_root: Root directory path of the workspace.
        tags: Taskmaster tags, to skip features they already cover.

    Returns:
        list[tuple[str, str]]: Up to MAX_SPECS (feature name, next-step hint).
    """
    features = Path(workspace_root) / ".specs" / "features"
    if not features.is_dir():
        return []
    dirs = [d for d in features.iterdir() if d.is_dir()]
    dirs.sort(
        key=lambda d: max((f.stat().st_mtime for f in d.iterdir()), default=0),
        reverse=True,
    )
    specs = []
    for d in dirs:
        phase = spec_phase(d, tags)
        if phase:
            specs.append((d.name, phase))
        if len(specs) == MAX_SPECS:
            break
    return specs


def specs_section(workspace_root: str, tags: dict) -> str | None:
    """List unfinished specs as a markdown section.

    Args:
        workspace_root: Root directory path of the workspace.
        tags: Taskmaster tags, to skip features they already cover.

    Returns:
        str | None: Markdown section, or None if every feature is done.
    """
    lines = [f"- `{n}`: {h}" for n, h in unfinished_specs(workspace_root, tags)]
    if not lines:
        return None
    header = "# [SessionStart] Unfinished specs (most recent first):\n"
    return header + "\n".join(lines)


def build_context(workspace_root: str) -> str | None:
    """Build SessionStart context from taskmaster tasks and spec dirs.

    Args:
        workspace_root: Root directory path of the workspace.

    Returns:
        str | None: Formatted markdown context or None if nothing is pending.
    """
    data = load_tasks(workspace_root)
    sections = [taskmaster_section(data), specs_section(workspace_root, data)]
    return "\n\n".join(s for s in sections if s) or None


def main() -> None:
    """Execute hook to surface next pending taskmaster task."""
    # why: the statusline shows the same spec hints; one source keeps both in sync
    if len(sys.argv) == 3 and sys.argv[1] == "--specs":
        root = sys.argv[2]
        for name, hint in unfinished_specs(root, load_tasks(root)):
            sys.stdout.write(f"{name}: {hint}\n")
        return
    try:
        payload = json.load(sys.stdin)
        workspace_root = project_dir(payload)

        context = build_context(workspace_root)
        if context:
            output = {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": context,
                }
            }
            logger.debug("Taskmaster next-task hook produced context.")
            logger.debug(
                "[additionalContext]: %s", json.dumps(output, ensure_ascii=False)
            )
            sys.stdout.write(json.dumps(output, ensure_ascii=False))
        else:
            logger.debug("Taskmaster next-task hook: nothing to report.")

    except json.JSONDecodeError:
        sys.exit(0)
    except Exception:  # pylint: disable=broad-exception-caught
        sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
