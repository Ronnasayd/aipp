#!/usr/bin/python3
"""UserPromptSubmit hook.

Pins the turn's starting commit SHA to a per-session file, so the Stop-time
lint gate can diff against a fixed point even if the agent commits mid-turn
(diffing live HEAD against itself always shows nothing after a commit).
Skipped when the tlc harness already records it for this session; read it
back with utils.get_turn_base_sha.

Also writes the turn-start marker (utils.turn_start_marker): this hook
process's own starttime from /proc/self/stat, read by stop_server_gate.py to
tell listeners started this turn from older ones.
"""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from utils import (
    get_by_key,
    get_hooks_logger,
    get_session_id_short,
    parse_starttime,
    project_dir,
    run_command_cwd,
    tlc_session_path,
    tmp_project_dir,
    turn_start_marker,
)

LOG = get_hooks_logger("TurnBaseSha")

SELF_STAT_PATH = "/proc/self/stat"


def _pin_head(project_root: str, session_id: str) -> None:
    """Write HEAD's SHA to this session's turn-base-sha pin file."""
    result = run_command_cwd("git rev-parse HEAD", cwd=project_root)
    if not (result["success"] and result["output"]):
        LOG.debug("git rev-parse HEAD failed, skipping SHA pin: %s", result)
        return
    sha_path = (
        tmp_project_dir(project_root, "turn-base-sha")
        / f"{get_session_id_short(session_id)}.txt"
    )
    sha_path.write_text(result["output"], encoding="utf-8")
    LOG.debug("Pinned turn-base SHA %s to %s", result["output"], sha_path)


def _mark_turn_start(project_root: str, session_id: str) -> None:
    """Replace this session's turn-start marker with this process's starttime."""
    marker = turn_start_marker(project_root, session_id)
    # hazard: a stale marker would make earlier turns' servers look new
    marker.unlink(missing_ok=True)
    try:
        start = parse_starttime(Path(SELF_STAT_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError, IndexError) as exc:
        LOG.debug("Cannot read %s, no turn-start marker: %s", SELF_STAT_PATH, exc)
        return
    marker.write_text(f"{start}", encoding="utf-8")


def main() -> None:
    """Read the hook payload from stdin, pin HEAD's SHA, pass stdin through."""
    stdin_data = sys.stdin.read()

    try:
        payload = json.loads(stdin_data)
    except (json.JSONDecodeError, EOFError) as e:
        LOG.debug("Failed to parse JSON: %s", e)
        sys.stdout.write(stdin_data)
        sys.exit(0)

    project_root = project_dir(payload)
    session_id = get_by_key(payload, "session_id") or ""

    if tlc_session_path(project_root, session_id).exists():
        LOG.debug("tlc session file present, skipping own SHA pin")
    else:
        _pin_head(project_root, session_id)

    if session_id:
        _mark_turn_start(project_root, session_id)

    sys.stdout.write(stdin_data)
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        LOG.debug("Error: %s", exc)
        sys.exit(0)
