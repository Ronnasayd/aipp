#!/usr/bin/python3
"""UserPromptSubmit / PostToolUse / Stop hook.

Enforce a skill's RULES.md: activate it when the skill is invoked, record the
proofs observed in tool calls, and block the Stop while a rule of the current
stage has no proof.
"""

from __future__ import annotations

import contextlib
import fcntl
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import sys
from typing import TYPE_CHECKING

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from utils import (
    extract_query_text,
    get_by_key,
    get_hooks_logger,
    minify_json,
    split_on_operators,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

LOG = get_hooks_logger("SkillRules")

UV_RUN_VALUE_FLAGS = {
    "--with",
    "--python",
    "-p",
    "--project",
    "--directory",
    "--package",
    "--env-file",
}
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MAX_BLOCKS = 2
# why: agents wrap the line in markdown (bullet, bold, code) and may put two
# skips on one line; the reason never runs past the line or the next skip
SKIP_RE = re.compile(
    r"RULE_SKIP:[*`\s]*([A-Za-z0-9_-]+)[*`]*[^\S\n]*(?:—|\u2013|:|-)"
    r"[^\S\n]*(.*?)(?=[^\S\n]*(?:[-*]\s*)?RULE_SKIP:|$)",
    re.MULTILINE,
)
BLOCKED_RE = re.compile(r"^[\s#*>-]*BLOCKED\b", re.MULTILINE)
SLASH_RE = re.compile(r"(?<![\w/.])/([A-Za-z0-9_][A-Za-z0-9_:-]*)")
# why: outside /tmp and the project, so protect_files blocks agent writes and
# the agent cannot forge proofs by editing the state
STATE_DIR = Path.home() / ".cache" / "claude" / "skill-rules"
ASSIGN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
PROOF_RE = re.compile(r"^(skill|command|subagent|file|tool|mcp)\((.+)\)$")
SKIP_SYNTAX = (
    "Waive a skippable rule with RULE_SKIP: <id> — <reason> in your final message"
)


class RulesError(ValueError):
    """RULES.md cannot be used."""


def state_path(session_id: str) -> Path:
    """Per-session state file.

    Args:
        session_id: Claude Code session id.

    Returns:
        Path: the session's state file under STATE_DIR.
    """
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id) or "nosession"
    return STATE_DIR / f"skill-rules-{safe}.json"


def prompt_skills(text: str) -> list[str]:
    """Every /name in a prompt, in order; paths like /a/b are not names.

    Args:
        text: the user prompt.

    Returns:
        list[str]: candidate skill names.
    """
    return [m.group(1).rstrip(":") for m in SLASH_RE.finditer(text)]


def find_rules(skill: str) -> Path | None:
    """Locate a skill's RULES.md, full name first, then the part after the last ':'.

    Args:
        skill: name as the Skill tool or a slash command gives it.

    Returns:
        Path | None: the RULES.md path, or None when the skill has none.
    """
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")) / ".claude" / "skills"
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
    for item in require:
        for proof in _alternatives(item):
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
    "bash",
    "sh",
    "zsh",
    "time",
    "nice",
    "exec",
    "npx",
    "bunx",
    "pnpx",
    "yarn",
    # why: shell keywords that start a command inside if/while/for bodies
    "if",
    "then",
    "else",
    "elif",
    "do",
    "while",
    "until",
    "!",
    "{",
}
_PYTHONS = {"python", "python3", "py"}
_PYTHON_VALUE_FLAGS = {"-X", "-W", "-Q"}
_RUNNER_VALUE_FLAGS = {"-p", "--package"}
_PKG_EXEC = {("npm", "exec"), ("npm", "x"), ("pnpm", "exec"), ("pnpm", "dlx")}
_PKG_EXEC |= {("yarn", "exec"), ("yarn", "dlx")}
# why: git/make-style global flags whose value would read as the subcommand
GLOBAL_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
SHELLS = {"bash", "sh", "zsh"}


def _program_words(segment: str) -> list[str]:
    """Words of a shell segment starting at the program it runs, wrappers skipped."""
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    i = 0
    while i < len(words):
        word = words[i]
        prev = words[i - 1] if i else ""
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if word in _PYTHONS:
            i = _skip_python_flags(words, i + 1)
        elif (word, nxt) in _PKG_EXEC:
            i = _skip_flags(words, i + 2, _RUNNER_VALUE_FLAGS)
        elif word in _WRAPPERS or ASSIGN_RE.fullmatch(word) or word == "--":
            i = _skip_flags(words, i + 1, _RUNNER_VALUE_FLAGS)
        elif word == "proxy" and prev == "rtk":
            i += 1
        elif word == "env":
            i = _skip_flags(words, i + 1, {"-u", "--unset"})
        elif word == "timeout":
            i = _skip_flags(words, i + 1, {"-s", "--signal", "-k", "--kill-after"}) + 1
        elif word == "uv" and nxt == "run":
            i = _skip_flags(words, i + 2, UV_RUN_VALUE_FLAGS)
        else:
            break
    return words[i:]


def _skip_python_flags(words: list[str], i: int) -> int:
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in _PYTHON_VALUE_FLAGS else 1
    return i


def _skip_flags(words: list[str], i: int, takes_value: set[str]) -> int:
    while i < len(words) and words[i].startswith("-") and words[i] != "--":
        i += 2 if words[i] in takes_value else 1
    return i


def _word_matches(pattern: str, word: str) -> bool:
    if word == pattern or word.startswith(f"@{pattern}/"):
        return True
    return "/" not in pattern and Path(word).name == pattern


def _subshells(segment: str) -> Iterator[str]:
    """Bodies of the top-level $( ... ) in a segment."""
    depth, start = 0, 0
    i = 0
    while i < len(segment):
        if segment.startswith("$(", i):
            if depth == 0:
                start = i + 2
            depth += 1
            i += 2
            continue
        if segment[i] == "(" and depth:
            depth += 1
        elif segment[i] == ")" and depth:
            depth -= 1
            if depth == 0:
                yield segment[start:i]
        i += 1


def shell_segments(command: str) -> Iterator[str]:
    """Simple commands of a shell string, entering (..), $(..) and bash -c.

    Args:
        command: the Bash tool's command string.

    Yields:
        str: one simple command per segment, nested ones included.
    """
    for raw in split_on_operators(command):
        segment = raw.strip().lstrip("(")
        while segment.endswith(")") and segment.count(")") > segment.count("("):
            segment = segment[:-1].rstrip()
        for body in _subshells(segment):
            yield from shell_segments(body)
        yield segment
        try:
            words = shlex.split(segment)
        except ValueError:
            continue
        for i, word in enumerate(words[:-2]):
            flag = words[i + 1]
            if Path(word).name in SHELLS and re.fullmatch(r"-[a-z]*c", flag):
                yield from shell_segments(words[i + 2])
                break


def command_matches(pattern: str, command: str) -> bool:
    """Whether a Bash command ran the program the pattern names.

    Args:
        pattern: proof argument, e.g. ``validate_plan.py`` or ``git commit``.
        command: the Bash tool's command string.

    Returns:
        bool: True when some segment runs the pattern's program followed, after
        its global flags, by the pattern's other words in a row.
    """
    wanted = pattern.split()
    for segment in shell_segments(command):
        words = _program_words(segment)
        if not words or {"--help", "-h", "--dry-run"} & set(words):
            continue
        if not _word_matches(wanted[0], words[0]):
            continue
        rest = words[_skip_flags(words, 1, GLOBAL_VALUE_FLAGS) :]
        if len(rest) >= len(wanted) - 1 and all(
            _word_matches(w, x) for w, x in zip(wanted[1:], rest, strict=False)
        ):
            return True
    return False


def _alternatives(item: str) -> list[str]:
    return [p.strip() for p in item.split(" | ")]


def item_matches(item: str, payload: dict) -> bool:
    """Whether a require item (alternatives joined by ' | ') matches a tool call.

    Args:
        item: e.g. ``mcp(playwright) | command(playwright)``.
        payload: the PostToolUse hook payload.

    Returns:
        bool: True when any alternative is satisfied.
    """
    return any(proof_matches(p, payload) for p in _alternatives(item))


def proof_matches(proof: str, payload: dict) -> bool:
    """Whether one PostToolUse or SubagentStop payload satisfies one proof.

    Args:
        proof: e.g. ``command(check_proofs.py)``.
        payload: the hook payload.

    Returns:
        bool: True when the event is evidence for the proof.
    """
    kind, arg = PROOF_RE.match(proof).groups()  # type: ignore[union-attr]
    return MATCHERS[kind](arg, payload)


def _tool(payload: dict) -> tuple[str, dict]:
    tool_input = payload.get("tool_input")
    return str(payload.get("tool_name") or ""), (
        tool_input if isinstance(tool_input, dict) else {}
    )


def _match_command(arg: str, payload: dict) -> bool:
    tool, tool_input = _tool(payload)
    if tool != "Bash" or tool_input.get("run_in_background"):
        return False
    return command_matches(arg, str(tool_input.get("command", "")))


def _match_skill(arg: str, payload: dict) -> bool:
    tool, tool_input = _tool(payload)
    name = str(tool_input.get("skill", "")) if tool == "Skill" else ""
    return bool(name) and arg in {name, name.rsplit(":", 1)[-1]}


def _match_subagent(arg: str, payload: dict) -> bool:
    # why: the Agent tool call fires at launch (background agents too); only
    # SubagentStop says the agent ran, and its declared type cannot be renamed
    return (
        payload.get("hook_event_name") == "SubagentStop"
        and payload.get("agent_type") == arg
    )


def _match_file(arg: str, payload: dict) -> bool:
    tool, tool_input = _tool(payload)
    if tool == "Bash":
        cwd = str(payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or "")
        targets = shell_write_targets(str(tool_input.get("command", "")))
        return any(_path_matches(arg, os.path.join(cwd, t)) for t in targets)
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    return tool in EDIT_TOOLS and _path_matches(arg, str(path))


def _match_tool(arg: str, payload: dict) -> bool:
    return _tool(payload)[0] == arg


def _match_mcp(arg: str, payload: dict) -> bool:
    tool, tool_input = _tool(payload)
    server, _, wanted = arg.partition("/")
    parts = tool.split("__")
    if len(parts) < 3 or parts[0] != "mcp":
        return False
    if parts[1] == server or parts[1].endswith(f"_{server}"):
        return not wanted or parts[-1] == wanted
    # why: behind mcp-manager every backend shares one tool name; server is an arg
    if parts[-1] == "call_tool" and tool_input.get("server") == server:
        return not wanted or tool_input.get("tool_name") == wanted
    if parts[-1] == "execute_code" and not wanted:
        return _code_calls(server, str(tool_input.get("code", "")))
    return False


def _code_calls(server: str, code: str) -> bool:
    module = re.escape(server.replace("-", "_"))
    quoted = re.escape(server)
    return bool(
        re.search(rf"call_mcp_tool\(\s*['\"]{quoted}['\"]", code)
        or re.search(rf"from\s+servers\s+import\s+[^\n]*\b{module}\b", code)
        or re.search(rf"\bservers\.{module}\b", code)
    )


MATCHERS = {
    "mcp": _match_mcp,
    "command": _match_command,
    "skill": _match_skill,
    "subagent": _match_subagent,
    "file": _match_file,
    "tool": _match_tool,
}

REDIRECT_RE = re.compile(r"^\d?>>?(.*)$")


def shell_write_targets(command: str) -> list[str]:
    """Files a shell command writes through >, >> or tee.

    Args:
        command: the Bash tool's command string.

    Returns:
        list[str]: target paths as written in the command.
    """
    targets = []
    for segment in shell_segments(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            continue
        targets += [t for i in range(len(words)) if (t := _redirect_target(words, i))]
        if words and Path(words[0]).name == "tee":
            targets += [w for w in words[1:] if not w.startswith("-")]
    return targets


def _redirect_target(words: list[str], i: int) -> str:
    """File that word i redirects output to, or "" (fd dups like 2>&1 excluded)."""
    match = REDIRECT_RE.match(words[i])
    if not match:
        return ""
    target = match.group(1) or (words[i + 1] if i + 1 < len(words) else "")
    return "" if target.startswith("&") else target


def _path_matches(glob: str, path: str) -> bool:
    """Match per path segment, so ``*`` never crosses ``/``.

    A relative glob is anchored at the path's end: ``./x``, an absolute path in
    the project, or one in a worktree elsewhere all match the same glob.
    """
    if not path:
        return False
    want = Path(os.path.normpath(glob)).parts
    have = Path(os.path.normpath(path)).parts
    if os.path.isabs(glob):
        tail = have
    else:
        tail = have[-len(want) :] if len(have) >= len(want) else ()
    return len(tail) == len(want) and all(
        fnmatch.fnmatchcase(h, w) for h, w in zip(tail, want, strict=True)
    )


@contextlib.contextmanager
def locked(path: Path) -> Iterator[Path]:
    """Hold an exclusive lock around one read-modify-write of the session state.

    Args:
        path: session state path; the lock file sits beside it.

    Yields:
        Path: the same state path.
    """
    with Path(f"{path}.lock").open("a", encoding="utf-8") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield path


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(path: Path, state: dict) -> None:
    path.write_text(json.dumps(state), encoding="utf-8")


def _proven(state: dict, proof: str, stage: int) -> bool:
    # invariant: a proof counts for stage k only if seen once k could open
    return state.get("seen", {}).get(proof, -1) >= stage


def _missing(state: dict, rule: dict, stage: int) -> str:
    return ", ".join(
        p + (f", seen before stage {stage + 1}" if p in state["proofs"] else "")
        for p in rule["require"]
        if not _proven(state, p, stage)
    )


def _rule_line(rule: dict) -> str:
    return f"- {rule['id']}: {rule['step']}"


def activate(state_file: Path, skill: str) -> str | None:
    """Activate a skill's rules, parking the active skill's progress.

    Args:
        state_file: session state path.
        skill: skill name as invoked.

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
    key = str(rules_path)
    with locked(state_file) as lock:
        state = _load(lock)
        if state.get("rules_path") == key:
            return None
        parked = state.pop("parked", {})
        if _active(state):
            parked[state["rules_path"]] = state
        new = parked.pop(key, None)
        resumed = bool(new and new.get("stages") == stages)
        if not resumed:
            new = {
                "skill": skill,
                "rules_path": key,
                "stages": stages,
                "stage": 0,
                "proofs": [],
                "skips": {},
                "reminded": [],
            }
        new["parked"] = parked
        new["blocks"] = 0
        _save(lock, new)
    stage = new["stage"]
    lines = [
        f"Skill {skill} rules ({rules_path}), "
        f"{'resumed at ' if resumed else ''}stage {stage + 1} of {len(stages)}:",
        *(
            _rule_line(r) + (" (skippable)" if r["skippable"] else "")
            for r in stages[stage]
        ),
        SKIP_SYNTAX,
    ]
    return "\n".join(lines)


def _active(state: dict) -> bool:
    return bool(state.get("stages"))


def record_proofs(state_file: Path, payload: dict) -> None:
    """Store every active proof this tool call satisfies.

    Args:
        state_file: session state path.
        payload: PostToolUse payload.
    """
    with locked(state_file) as lock:
        state = _load(lock)
        if not _active(state):
            return
        matched = {
            p
            for stage in state["stages"]
            for rule in stage
            for p in rule["require"]
            if item_matches(p, payload)
        }
        if not matched:
            return
        if not matched <= set(state["proofs"]):
            state["blocks"] = 0
        state["proofs"] = sorted({*state["proofs"], *matched})
        # invariant: a proof opens stage k only if seen while k was current, or
        # after the stage before k was fully proven (this call's proofs included)
        seen = state.setdefault("seen", {})
        for opens in (state["stage"], state["stage"] + 1):
            if opens > state["stage"] and pending_rules(state, state["stage"]):
                break
            for proof in matched:
                seen[proof] = max(seen.get(proof, -1), opens)
        _save(lock, state)


def pending_rules(state: dict, stage: int) -> list[dict]:
    """Rules of a stage with an unmatched proof and no skip.

    Args:
        state: session state.
        stage: stage index.

    Returns:
        list[dict]: the pending rules.
    """
    return [
        r
        for r in state["stages"][stage]
        if r["require"]
        and r["id"] not in state["skips"]
        and not all(_proven(state, p, stage) for p in r["require"])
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
    for rule_id, raw in SKIP_RE.findall(message):
        reason = raw.strip().strip("*`").strip()
        rule = rules.get(rule_id)
        if rule and rule["skippable"] and reason:
            state["skips"][rule_id] = reason
        elif rule:
            refused.append(rule_id)
    return refused


def stage_started(state: dict, stage: int) -> bool:
    """Whether any rule of a stage has a proof seen once it could open it.

    A RULE_SKIP alone does not start a stage: written at the pause, it would
    turn the pause into a block.

    Args:
        state: session state.
        stage: stage index.

    Returns:
        bool: True when the agent already worked on that stage.
    """
    return any(
        _proven(state, p, stage) for r in state["stages"][stage] for p in r["require"]
    )


def _reminders(state: dict, stage: int) -> list[dict]:
    return [r for r in state["stages"][stage] if not r["require"]]


def _block_reason(state: dict, pending: list[dict], refused: list[str]) -> str:
    stage = state["stage"]
    lines = [f"Skill {state['skill']} rules not done ({state['rules_path']}):"]
    lines += [f"{_rule_line(r)} (needs {_missing(state, r, stage)})" for r in pending]
    lines += [f"{rule_id} is not skippable" for rule_id in refused]
    reminders = _reminders(state, state["stage"])
    if reminders:
        lines += ["Reminders:", *map(_rule_line, reminders)]
    skippable = [r["id"] for r in pending if r["skippable"]]
    if skippable:
        lines.append(f"Skippable: {', '.join(skippable)}. {SKIP_SYNTAX}")
    return "\n".join(lines)


def _finish(lock: Path, state: dict, out: dict | None = None) -> dict | None:
    parked = state.get("parked") or {}
    if parked:
        # why: the skill active before this one resumes where it was
        restored = parked.pop(next(reversed(parked)))
        _save(lock, {**restored, "parked": parked, "blocks": 0})
        return out
    # hazard: unlinking the .lock while held lets two waiters lock different inodes
    lock.unlink(missing_ok=True)
    return out


def evaluate_stage(lock: Path, state: dict, refused: list[str]) -> dict | None:
    """Decide the Stop for the current stage, advancing past started ones.

    Args:
        lock: held state lock.
        state: session state.
        refused: RULE_SKIP ids that were not skippable.

    Returns:
        dict | None: hook output, or None to let the stop through.
    """
    while True:
        stage = state["stage"]
        if stage and not stage_started(state, stage):
            # why: the pause holds until the agent works on the next stage
            _save(lock, state)
            return None
        pending = pending_rules(state, stage)
        if pending:
            count = state.get("blocks", 0) + 1
            if count > MAX_BLOCKS:
                names = ", ".join(r["id"] for r in pending)
                msg = (
                    f"Skill {state['skill']} rules left undone: {names}; rules cleared."
                )
                return _finish(lock, state, {"systemMessage": msg})
            state["blocks"] = count
            state["reminded"] = sorted({*state["reminded"], stage})
            _save(lock, state)
            return {
                "decision": "block",
                "reason": _block_reason(state, pending, refused),
            }
        if _reminders(state, stage) and stage not in state["reminded"]:
            state["reminded"].append(stage)
            _save(lock, state)
            lines = [
                "Reminders before you stop:",
                *map(_rule_line, _reminders(state, stage)),
            ]
            return {"decision": "block", "reason": "\n".join(lines)}
        if stage == len(state["stages"]) - 1:
            return _finish(lock, state)
        state["stage"] = stage + 1
        state["blocks"] = 0


def on_stop(state_file: Path, payload: dict) -> dict | None:
    """Decide the Stop.

    Args:
        state_file: session state path.
        payload: Stop payload.

    Returns:
        dict | None: hook output, or None to let the stop through silently.
    """
    message = str(get_by_key(payload, "last_assistant_message") or "")
    with locked(state_file) as lock:
        state = _load(lock)
        if not _active(state) or BLOCKED_RE.search(message):
            return None
        refused = record_skips(state, message)
        return evaluate_stage(lock, state, refused)


def on_prompt(state_file: Path, text: str) -> str | None:
    """Activate the first /skill with a RULES.md; a new turn zeroes the cap.

    Args:
        state_file: session state path.
        text: the user prompt.

    Returns:
        str | None: additionalContext to emit, or None.
    """
    for skill in prompt_skills(text):
        if find_rules(skill):
            context = activate(state_file, skill)
            if context is not None:
                return context
            # why: re-sending the active skill is still a new user turn
            break
    if state_file.exists():
        with locked(state_file) as lock:
            state = _load(lock)
            if _active(state) and state.get("blocks"):
                state["blocks"] = 0
                _save(lock, state)
    return None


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
        context = on_prompt(state_file, extract_query_text(payload) or "")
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
            context = activate(state_file, skill) if skill else None
        record_proofs(state_file, payload)
        if context:
            out = {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": context,
                }
            }
    elif event == "SubagentStop":
        record_proofs(state_file, payload)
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
