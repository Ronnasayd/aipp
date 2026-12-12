#!/usr/bin/python3
"""UserPromptSubmit / PostToolUse / Stop hook.

Enforce a skill's RULES.md: activate it when the skill is invoked, record the
proofs observed in tool calls, and block the Stop while a rule of the current
stage has no proof.
"""

from __future__ import annotations

import fcntl
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from utils import (
    bump_loop_count,
    detect_skill,
    extract_query_text,
    get_by_key,
    get_hooks_logger,
    get_session_id_short,
    minify_json,
    project_dir,
    read_loop_count,
    split_on_operators,
)

LOG = get_hooks_logger("SkillRules")

LOOP_NAMESPACE = "skill-rules-loop"
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MAX_BLOCKS = 2
SKIP_RE = re.compile(
    r"^\s*RULE_SKIP:\s*([A-Za-z0-9_-]+)\s*(?:—|:|\s-)\s*(\S.*)$", re.MULTILINE
)
BLOCKED_RE = re.compile(r"^[\s#*-]*BLOCKED\b", re.MULTILINE | re.IGNORECASE)
ASSIGN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
PROOF_RE = re.compile(r"^(skill|command|subagent|file|tool)\((.+)\)$")
SKIP_SYNTAX = (
    "Waive a skippable rule with RULE_SKIP: <id> — <reason> in your final message"
)


class RulesError(ValueError):
    """RULES.md cannot be used."""


def skills_root() -> Path:
    """Directory holding the installed skills.

    Returns:
        Path: $CLAUDE_PROJECT_DIR/.claude/skills, or .claude/skills relative to cwd.
    """
    base = os.environ.get("CLAUDE_PROJECT_DIR")
    return (Path(base) if base else Path()) / ".claude" / "skills"


def state_path(session_id: str) -> Path:
    """Per-session state file.

    Args:
        session_id: Claude Code session id.

    Returns:
        Path: the session's state file under the OS temp dir.
    """
    return (
        Path(tempfile.gettempdir())
        / f"skill-rules-{get_session_id_short(session_id)}.json"
    )


def find_rules(skill: str) -> Path | None:
    """Locate a skill's RULES.md, full name first, then the part after the last ':'.

    Args:
        skill: name as the Skill tool or a slash command gives it.

    Returns:
        Path | None: the RULES.md path, or None when the skill has none.
    """
    root = skills_root()
    for name in dict.fromkeys((skill, skill.rsplit(":", 1)[-1])):
        candidate = root / name / "RULES.md"
        if candidate.is_file():
            return candidate
    return None


def parse_rules(text: str) -> list[list[dict]]:
    """Parse RULES.md frontmatter into stages of rules.

    Args:
        text: the whole RULES.md content.

    Returns:
        list[list[dict]]: stages in order; each rule has id, require, skippable, step.

    Raises:
        RulesError: on any shape the format does not allow.
    """
    match = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", text, re.DOTALL)
    if not match:
        raise RulesError("no frontmatter")
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        raise RulesError(f"invalid YAML: {exc}") from exc
    entries = data.get("rules") if isinstance(data, dict) else None
    if not entries:
        raise RulesError("no rules")
    stages: list[list[dict]] = [[]]
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict) or ("id" in entry) == ("pause" in entry):
            raise RulesError(f"entry needs exactly one of id or pause: {entry!r}")
        if "pause" in entry:
            if not stages[-1]:
                raise RulesError("pause must sit between two stages")
            stages.append([])
            continue
        stages[-1].append(_parse_rule(entry, seen))
    if not stages[-1]:
        raise RulesError("pause must sit between two stages")
    return stages


def _parse_rule(entry: dict, seen: set[str]) -> dict:
    rule_id = entry["id"]
    if not isinstance(rule_id, str) or not rule_id:
        raise RulesError(f"invalid id: {rule_id!r}")
    if rule_id in seen:
        raise RulesError(f"duplicate id {rule_id}")
    seen.add(rule_id)
    require = entry.get("require", [])
    if not isinstance(require, list) or not all(isinstance(p, str) for p in require):
        raise RulesError(f"{rule_id}: require must be a list of strings")
    for proof in require:
        if not PROOF_RE.match(proof):
            raise RulesError(f"unknown proof {proof}")
    skippable = entry.get("skippable", False)
    if not isinstance(skippable, bool):
        raise RulesError(f"{rule_id}: skippable must be a boolean")
    return {
        "id": rule_id,
        "require": require,
        "skippable": skippable,
        "step": str(entry.get("step", "")),
    }


_WRAPPERS = {
    "rtk",
    "uvx",
    "python",
    "python3",
    "py",
    "bash",
    "sh",
    "time",
    "nice",
    "exec",
    "npx",
}


def _program_words(segment: str) -> list[str]:
    """Words of a shell segment starting at the program it runs, wrappers skipped."""
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    i = 0
    while i < len(words):
        word = words[i]
        after_rtk = word == "proxy" and i > 0 and words[i - 1] == "rtk"
        if word in _WRAPPERS or ASSIGN_RE.fullmatch(word) or after_rtk:
            i += 1
        elif word == "env":
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] in {"-u", "--unset"} else 1
        elif word == "timeout":
            i += 2
        elif word == "uv" and i + 1 < len(words) and words[i + 1] == "run":
            i += 2
            while i < len(words) and words[i].startswith("-"):
                i += 1
        else:
            break
    return words[i:]


def _word_matches(pattern: str, word: str) -> bool:
    return word == pattern or ("/" not in pattern and Path(word).name == pattern)


def command_matches(pattern: str, command: str) -> bool:
    """Whether a Bash command ran the program the pattern names.

    Args:
        pattern: proof argument, e.g. ``validate_plan.py`` or ``git commit``.
        command: the Bash tool's command string.

    Returns:
        bool: True when some segment runs the pattern's program with its words in order.
    """
    wanted = pattern.split()
    for segment in split_on_operators(command):
        words = _program_words(segment)
        if not words or "--help" in words or "-h" in words:
            continue
        if not _word_matches(wanted[0], words[0]):
            continue
        rest = iter(words[1:])
        if all(any(_word_matches(w, x) for x in rest) for w in wanted[1:]):
            return True
    return False


def proof_matches(proof: str, payload: dict) -> bool:
    """Whether one PostToolUse payload satisfies one proof.

    Args:
        proof: e.g. ``command(check_proofs.py)``.
        payload: the PostToolUse hook payload.

    Returns:
        bool: True when the tool call is evidence for the proof.
    """
    match = PROOF_RE.match(proof)
    if not match:
        return False
    kind, arg = match.groups()
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    return MATCHERS[kind](arg, tool, tool_input)


def _match_command(arg: str, tool: str, tool_input: dict) -> bool:
    if tool != "Bash" or tool_input.get("run_in_background"):
        return False
    return command_matches(arg, str(tool_input.get("command", "")))


def _match_skill(arg: str, tool: str, tool_input: dict) -> bool:
    name = str(tool_input.get("skill", "")) if tool == "Skill" else ""
    return bool(name) and arg in {name, name.rsplit(":", 1)[-1]}


def _match_subagent(arg: str, tool: str, tool_input: dict) -> bool:
    return tool == "Agent" and tool_input.get("subagent_type") == arg


def _match_file(arg: str, tool: str, tool_input: dict) -> bool:
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    return tool in EDIT_TOOLS and _path_matches(arg, str(path))


def _match_tool(arg: str, tool: str, _tool_input: dict) -> bool:
    return tool == arg


MATCHERS = {
    "command": _match_command,
    "skill": _match_skill,
    "subagent": _match_subagent,
    "file": _match_file,
    "tool": _match_tool,
}


def _path_matches(glob: str, path: str) -> bool:
    if not path:
        return False
    root = os.environ.get("CLAUDE_PROJECT_DIR") or ""
    candidates = [path]
    if root and path.startswith(root.rstrip("/") + "/"):
        candidates.append(path[len(root.rstrip("/")) + 1 :])
    return any(fnmatch.fnmatchcase(c, glob) for c in candidates)


class Locked:
    """Exclusive lock around one read-modify-write of the session state."""

    def __init__(self, path: Path) -> None:
        """Remember the state path; the lock file sits beside it."""
        self.path = path
        self._fd: Any = None

    def __enter__(self) -> Locked:
        """Take the exclusive lock."""
        self._fd = Path(f"{self.path}.lock").open("a", encoding="utf-8")
        fcntl.flock(self._fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *_exc: object) -> None:
        """Release the lock."""
        fcntl.flock(self._fd, fcntl.LOCK_UN)
        self._fd.close()

    def load(self) -> dict:
        """Read the state.

        Returns:
            dict: current state, {} when absent or unreadable.
        """
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def save(self, state: dict) -> None:
        """Persist state.

        Args:
            state: the whole session state.
        """
        self.path.write_text(json.dumps(state), encoding="utf-8")

    def clear(self) -> None:
        """Delete the state file."""
        self.path.unlink(missing_ok=True)


def _missing(rule: dict, proofs: set[str]) -> str:
    return ", ".join(p for p in rule["require"] if p not in proofs)


def _rule_line(rule: dict) -> str:
    return f"- {rule['id']}: {rule['step']}"


def activate(state_file: Path, skill: str, payload: dict) -> str | None:
    """Activate a skill's rules.

    Args:
        state_file: session state path.
        skill: skill name as invoked.
        payload: hook payload (for the project root).

    Returns:
        str | None: additionalContext to emit, or None.
    """
    rules_path = find_rules(skill)
    if not rules_path:
        return None
    try:
        stages = parse_rules(rules_path.read_text(encoding="utf-8"))
    except RulesError as exc:
        return f"{rules_path} is invalid and was not activated: {exc}"
    with Locked(state_file) as lock:
        state = lock.load()
        if state.get("rules_path") == str(rules_path):
            return None
        lock.save(
            {
                "skill": skill,
                "rules_path": str(rules_path),
                "stages": stages,
                "stage": 0,
                "proofs": [],
                "skips": {},
                "reminded": [],
            }
        )
    reset_count(payload)
    lines = [
        f"Skill {skill} rules ({rules_path}), stage 1 of {len(stages)}:",
        *(
            _rule_line(r) + (" (skippable)" if r["skippable"] else "")
            for r in stages[0]
        ),
        SKIP_SYNTAX,
    ]
    return "\n".join(lines)


def reset_count(payload: dict) -> None:
    """Zero the Stop retry count for this session.

    Args:
        payload: hook payload.
    """
    bump_loop_count(project_dir(payload), LOOP_NAMESPACE, _count_key(payload), 0)


def _count_key(payload: dict) -> str:
    return get_session_id_short(get_by_key(payload, "session_id") or "")


def record_proofs(state_file: Path, payload: dict) -> None:
    """Store every active proof this tool call satisfies.

    Args:
        state_file: session state path.
        payload: PostToolUse payload.
    """
    with Locked(state_file) as lock:
        state = lock.load()
        if not state:
            return
        proofs = set(state["proofs"])
        for stage in state["stages"]:
            for rule in stage:
                proofs.update(p for p in rule["require"] if proof_matches(p, payload))
        if proofs != set(state["proofs"]):
            state["proofs"] = sorted(proofs)
            lock.save(state)


def pending_rules(state: dict, stage: int) -> list[dict]:
    """Rules of a stage with an unmatched proof and no skip.

    Args:
        state: session state.
        stage: stage index.

    Returns:
        list[dict]: the pending rules.
    """
    proofs = set(state["proofs"])
    return [
        r
        for r in state["stages"][stage]
        if r["require"]
        and r["id"] not in state["skips"]
        and not set(r["require"]) <= proofs
    ]


def record_skips(state: dict, message: str) -> list[str]:
    """Record RULE_SKIP lines for skippable rules.

    Args:
        state: session state, updated in place.
        message: the agent's last message.

    Returns:
        list[str]: ids named in RULE_SKIP lines that are not skippable.
    """
    rules = {r["id"]: r for stage in state["stages"] for r in stage}
    refused = []
    for rule_id, reason in SKIP_RE.findall(message):
        rule = rules.get(rule_id)
        if rule and rule["skippable"]:
            state["skips"][rule_id] = reason.strip()
        elif rule:
            refused.append(rule_id)
    return refused


def stage_started(state: dict, stage: int) -> bool:
    """Whether any rule of a stage already has a proof or a skip.

    Args:
        state: session state.
        stage: stage index.

    Returns:
        bool: True when the agent already worked on that stage.
    """
    proofs = set(state["proofs"])
    return any(
        r["id"] in state["skips"] or proofs & set(r["require"])
        for r in state["stages"][stage]
    )


def _reminders(state: dict, stage: int) -> list[dict]:
    return [r for r in state["stages"][stage] if not r["require"]]


def _block_reason(state: dict, pending: list[dict], refused: list[str]) -> str:
    proofs = set(state["proofs"])
    lines = [f"Skill {state['skill']} rules not done ({state['rules_path']}):"]
    lines += [f"{_rule_line(r)} (needs {_missing(r, proofs)})" for r in pending]
    lines += [f"{rule_id} is not skippable" for rule_id in refused]
    reminders = _reminders(state, state["stage"])
    if reminders:
        lines += ["Reminders:", *map(_rule_line, reminders)]
    skippable = [r["id"] for r in pending if r["skippable"]]
    if skippable:
        lines.append(f"Skippable: {', '.join(skippable)}. {SKIP_SYNTAX}")
    return "\n".join(lines)


def _finish(lock: Locked, payload: dict, out: dict | None = None) -> dict | None:
    lock.clear()
    reset_count(payload)
    return out


def evaluate_stage(
    lock: Locked, state: dict, payload: dict, refused: list[str]
) -> dict | None:
    """Decide the Stop for the current stage, advancing past started ones.

    Args:
        lock: held state lock.
        state: session state.
        payload: Stop payload.
        refused: RULE_SKIP ids that were not skippable.

    Returns:
        dict | None: hook output, or None to let the stop through.
    """
    while True:
        stage = state["stage"]
        pending = pending_rules(state, stage)
        if pending:
            root, key = project_dir(payload), _count_key(payload)
            count = read_loop_count(root, LOOP_NAMESPACE, key) + 1
            if count > MAX_BLOCKS:
                names = ", ".join(r["id"] for r in pending)
                msg = (
                    f"Skill {state['skill']} rules left undone: {names}; rules cleared."
                )
                return _finish(lock, payload, {"systemMessage": msg})
            bump_loop_count(root, LOOP_NAMESPACE, key, count)
            state["reminded"] = sorted({*state["reminded"], stage})
            lock.save(state)
            return {
                "decision": "block",
                "reason": _block_reason(state, pending, refused),
            }
        if _reminders(state, stage) and stage not in state["reminded"]:
            state["reminded"].append(stage)
            lock.save(state)
            lines = [
                "Reminders before you stop:",
                *map(_rule_line, _reminders(state, stage)),
            ]
            return {"decision": "block", "reason": "\n".join(lines)}
        if stage == len(state["stages"]) - 1:
            return _finish(lock, payload)
        state["stage"] = stage + 1
        reset_count(payload)
        if not stage_started(state, stage + 1):
            lock.save(state)
            return None


def on_stop(state_file: Path, payload: dict) -> dict | None:
    """Decide the Stop.

    Args:
        state_file: session state path.
        payload: Stop payload.

    Returns:
        dict | None: hook output, or None to let the stop through silently.
    """
    message = str(get_by_key(payload, "last_assistant_message") or "")
    with Locked(state_file) as lock:
        state = lock.load()
        if not state:
            return None
        state.setdefault("reminded", [])
        refused = record_skips(state, message)
        if BLOCKED_RE.search(message):
            lock.save(state)
            return None
        return evaluate_stage(lock, state, payload, refused)


def main() -> None:
    """Dispatch on the hook event."""
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError):
        sys.exit(0)
    if not isinstance(payload, dict) or "turn_id" in payload:
        # why: only Codex sends turn_id; rules are validated for Claude Code alone
        sys.exit(0)
    event = payload.get("hook_event_name") or ""
    state_file = state_path(get_by_key(payload, "session_id") or "")
    out: dict | None = None
    if event == "UserPromptSubmit":
        skill = detect_skill(extract_query_text(payload) or "")
        context = activate(state_file, skill, payload) if skill else None
        if context:
            out = {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": context,
                }
            }
    elif event == "PostToolUse":
        context = None
        if payload.get("tool_name") == "Skill" and not payload.get("agent_id"):
            skill = str((payload.get("tool_input") or {}).get("skill", ""))
            context = activate(state_file, skill, payload) if skill else None
        record_proofs(state_file, payload)
        if context:
            out = {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": context,
                }
            }
    elif event == "Stop":
        out = on_stop(state_file, payload)
    if out:
        LOG.debug("[%s] %s", event, minify_json(out))
        print(json.dumps(out, ensure_ascii=False))  # noqa: T201 - hook stdout protocol
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        # why: hook must never crash the harness, degrade to no-op
        LOG.debug("Error: %s", exc)
        sys.exit(0)
