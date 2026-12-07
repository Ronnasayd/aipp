#!/usr/bin/env python3
"""Mirror the Claude Code hooks in claude/settings.json into a project Codex hooks.json.

Usage:
    claude_hooks_to_codex.py <settings.json> <project_dir> <aipp_root> [autonomous]

Writes <project_dir>/.codex/hooks.json (read by Codex for trusted projects) and
<project_dir>/.codex/hooks.env, which every hook command sources first.
"""

import json
from pathlib import Path
import shlex
import sys

# why: Codex's hooks schema has a fixed event set; Claude-only events never fire there.
CODEX_EVENTS = {
    "PreToolUse",
    "PermissionRequest",
    "PostToolUse",
    "PreCompact",
    "PostCompact",
    "SessionStart",
    "SessionEnd",
    "UserPromptSubmit",
    "SubagentStart",
    "SubagentStop",
    "Stop",
}


def build_env(settings: dict, project: Path, root: Path, autonomous: bool) -> dict:
    """Return the env Claude Code gives hooks: settings env, then project-local env.

    Args:
        settings: Parsed claude/settings.json.
        project: Project root that receives the Codex files.
        root: aipp checkout, exported as AI_PROJECT_ROOT_DIR.
        autonomous: Whether `aipp --auto` set AIPP_AUTONOMOUS.

    Returns:
        Variable name to value, ready to write as hooks.env.
    """
    env = dict(settings.get("env") or {})
    local = project / ".claude" / "settings.local.json"
    if local.is_file():
        env.update(json.loads(local.read_text(encoding="utf-8")).get("env") or {})
    # why: Claude Code exports these to hooks; Codex does not, and the scripts use them.
    env["CLAUDE_PROJECT_DIR"] = str(project)
    env["AI_PROJECT_ROOT_DIR"] = str(root)
    env.setdefault("PROTECT_FILES_EXTRA_ALLOWED", "")
    if autonomous:
        env["AIPP_AUTONOMOUS"] = "1"
    else:
        env.pop("AIPP_AUTONOMOUS", None)
    return env


def wrap(prefix: str, adapter: str, event: str, command: str) -> str:
    """Return command run through the adapter, with hooks.env loaded first.

    Args:
        prefix: Shell snippet that exports hooks.env.
        adapter: Quoted path to codex_hook_adapter.py.
        event: Codex hook event name.
        command: Original Claude hook command.

    Returns:
        The Codex hook command line.
    """
    # why: Codex rejects Claude-style stdout (see codex_hook_adapter.py).
    # hazard: the newline before ')' keeps a trailing '# comment' from eating it.
    return (
        f"{prefix}out=$({command}\n); rc=$?; "
        f"printf '%s' \"$out\" | python3 {adapter} {event}; exit $rc"
    )


def build_hooks(settings: dict, env_file: Path, root: Path) -> dict:
    """Keep the Codex-supported events and wrap each command for Codex.

    Args:
        settings: Parsed claude/settings.json.
        env_file: hooks.env path every command sources first.
        root: aipp checkout holding scripts/codex_hook_adapter.py.

    Returns:
        The Codex hooks.json document.
    """
    prefix = f"set -a; . {shlex.quote(str(env_file))}; set +a; "
    adapter = shlex.quote(str(root / "scripts" / "codex_hook_adapter.py"))
    hooks = {}
    for event, groups in (settings.get("hooks") or {}).items():
        if event not in CODEX_EVENTS:
            continue
        hooks[event] = [
            {
                **group,
                "hooks": [
                    {**h, "command": wrap(prefix, adapter, event, h["command"])}
                    for h in group.get("hooks", [])
                    if h.get("type") == "command"
                ],
            }
            for group in groups
        ]
    return {"hooks": hooks}


def main() -> None:
    """Write <project>/.codex/hooks.json and hooks.env from argv."""
    settings_path, project, root = (Path(a) for a in sys.argv[1:4])
    autonomous = len(sys.argv) > 4 and sys.argv[4] == "1"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    out_dir = project / ".codex"
    out_dir.mkdir(parents=True, exist_ok=True)
    env_file = out_dir / "hooks.env"
    env = build_env(settings, project, root, autonomous)
    env_file.write_text(
        "".join(f"{k}={shlex.quote(str(v))}\n" for k, v in sorted(env.items())),
        encoding="utf-8",
    )
    (out_dir / "hooks.json").write_text(
        json.dumps(build_hooks(settings, env_file, root), indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"✓ Codex hooks synced to {out_dir / 'hooks.json'}")  # noqa: T201


if __name__ == "__main__":
    main()
