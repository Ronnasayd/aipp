"""Tests for scripts/claude_hooks_to_codex.py (Claude hooks -> Codex hooks.json)."""

import json
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).parents[1] / "claude_hooks_to_codex.py"

SETTINGS = {
    "env": {"MD_LANGUAGE": "English", "QUOTED": "it's"},
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Bash",
                "hooks": [
                    {"type": "command", "command": "echo $MD_LANGUAGE", "timeout": 5}
                ],
            }
        ],
        "Notification": [{"hooks": [{"type": "command", "command": "echo n"}]}],
    },
}


def _run(tmp_path, autonomous="0", local_env=None):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps(SETTINGS), encoding="utf-8")
    project = tmp_path / "proj"
    if local_env is not None:
        (project / ".claude").mkdir(parents=True)
        (project / ".claude" / "settings.local.json").write_text(
            json.dumps({"env": local_env}), encoding="utf-8"
        )
    subprocess.run(
        [sys.executable, str(SCRIPT), str(settings), str(project), "/aipp", autonomous],
        check=True,
        capture_output=True,
    )
    hooks = json.loads((project / ".codex" / "hooks.json").read_text(encoding="utf-8"))
    return project, hooks


def test_keeps_only_codex_events_and_hook_fields(tmp_path):
    _, hooks = _run(tmp_path)
    assert list(hooks["hooks"]) == ["PreToolUse"]
    group = hooks["hooks"]["PreToolUse"][0]
    assert group["matcher"] == "Bash"
    assert group["hooks"][0]["timeout"] == 5
    command = group["hooks"][0]["command"]
    assert "out=$(echo $MD_LANGUAGE\n)" in command
    assert "codex_hook_adapter.py PreToolUse; exit $rc" in command


def test_command_sees_settings_and_project_env(tmp_path):
    project, hooks = _run(
        tmp_path, autonomous="1", local_env={"AIPP_AUTONOMOUS": "1", "X": "y"}
    )
    command = hooks["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    probe = command.split("out=$(")[0] + (
        'echo "$MD_LANGUAGE|$QUOTED|$CLAUDE_PROJECT_DIR|'
        '$AI_PROJECT_ROOT_DIR|$X|$AIPP_AUTONOMOUS"'
    )
    out = subprocess.run(
        ["sh", "-c", probe], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == f"English|it's|{project}|/aipp|y|1"


def test_non_autonomous_drops_local_autonomous_flag(tmp_path):
    project, _ = _run(tmp_path, local_env={"AIPP_AUTONOMOUS": "1"})
    assert "AIPP_AUTONOMOUS" not in (project / ".codex" / "hooks.env").read_text()


def test_wrapped_command_keeps_exit_code_and_fits_stdout(tmp_path):
    settings = tmp_path / "settings.json"
    deny = '{"hookSpecificOutput": {"hookEventName": "Stop", "x": 1}}'
    settings.write_text(
        json.dumps(
            {
                "hooks": {
                    "Stop": [
                        {
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": f"echo plain; echo '{deny}' >&2; exit 2",
                                }
                            ]
                        }
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    project = tmp_path / "proj"
    root = Path(__file__).parents[2]
    subprocess.run(
        [sys.executable, str(SCRIPT), str(settings), str(project), str(root)],
        check=True,
        capture_output=True,
    )
    hooks = json.loads((project / ".codex" / "hooks.json").read_text())
    command = hooks["hooks"]["Stop"][0]["hooks"][0]["command"]
    out = subprocess.run(
        ["sh", "-c", command], capture_output=True, text=True, check=False
    )
    assert out.returncode == 2
    assert out.stdout == ""
    assert "hookEventName" in out.stderr
