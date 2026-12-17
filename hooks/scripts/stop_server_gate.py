#!/usr/bin/python3
"""Stop hook: block the first stop of a turn while a new TCP listener runs.

A listener counts when its resolved cwd is the project root or under it, it
started at or after the turn-start marker written by turn_base_sha.py, and none
of its listening sockets is shared with a process that started before the
marker (a reloader child of a server kept from an earlier turn). Blocking
deletes the marker, so the next stop of the same turn passes. Any failure
passes silently.
"""

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from utils import (
    get_by_key,
    get_hooks_logger,
    listen_inodes_by_pid,
    project_dir,
    project_listeners,
    turn_start_marker,
)

LOG = get_hooks_logger("StopServerGate")

# invariant: index 19 of the fields after "<pid> (<comm>) " is field 22, starttime.
STARTTIME_INDEX = 19


def parse_starttime(stat: str) -> float:
    """Start time in seconds since boot from a /proc/<pid>/stat line.

    Args:
        stat: Full content of /proc/<pid>/stat.

    Returns:
        float: Field 22 (starttime) divided by SC_CLK_TCK.
    """
    ticks = int(stat[stat.rindex(")") + 2 :].split()[STARTTIME_INDEX])
    return ticks / os.sysconf("SC_CLK_TCK")


def _pid_start(pid: str) -> float:
    """Start time of a pid in seconds since boot.

    Args:
        pid: Process id.

    Returns:
        float: Seconds since boot when the process started.
    """
    with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
        return parse_starttime(f.read())


def _cached_start(pid: str, cache: dict[str, float | None]) -> float | None:
    """Start time of a pid, memoized in `cache`; None when it cannot be read.

    Args:
        pid: Process id.
        cache: Start times already read this scan.

    Returns:
        float | None: Seconds since boot, or None when the process is gone.
    """
    if pid not in cache:
        try:
            cache[pid] = _pid_start(pid)
        except (OSError, ValueError, IndexError):
            # why: the process exited mid-scan; it cannot be judged, so skip it
            cache[pid] = None
    return cache[pid]


def new_listeners(root: str, marker: float) -> list[tuple[int, list[int], str]]:
    """Project listeners started at or after `marker`, minus reloader children.

    Args:
        root: Project root.
        marker: Turn start, in seconds since boot.

    Returns:
        list[tuple[int, list[int], str]]: (pid, ports, cmdline) rows to report.
    """
    cache: dict[str, float | None] = {}
    rows = [
        r
        for r in project_listeners(root)
        if (s := _cached_start(str(r[0]), cache)) is not None and s >= marker
    ]
    if not rows:
        return []
    by_pid = listen_inodes_by_pid()
    old_inodes = {
        inode
        for pid, inodes in by_pid.items()
        if (s := _cached_start(pid, cache)) is not None and s < marker
        for inode in inodes
    }
    return [r for r in rows if not by_pid.get(str(r[0]), set()) & old_inodes]


def block_reason(rows: list[tuple[int, list[int], str]]) -> str:
    """Reason text: one line per listener, then what the agent must do.

    Args:
        rows: (pid, ports, cmdline) of the listeners to report.

    Returns:
        str: The block reason shown to the agent.
    """
    lines = [
        "TCP listeners started this turn are still running in the project:",
        *(
            f"PID {pid} | ports {','.join(map(str, ports))} | {cmd}"
            for pid, ports, cmd in sorted(rows)
        ),
        "",
        "Stop only the processes you started: `kill <pid>`, "
        "`tmux kill-session -t <name>` or `screen -S <name> -X quit`. "
        "If one must keep running, say why in your reply.",
    ]
    return "\n".join(lines)


def _gate(stdin_data: str) -> None:
    payload = json.loads(stdin_data)
    session_id = get_by_key(payload, "session_id") or ""
    if not session_id:
        return
    root = project_dir(payload)
    marker = turn_start_marker(root, session_id)
    try:
        start = float(marker.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        LOG.debug("No usable turn-start marker at %s", marker)
        return
    rows = new_listeners(root, start)
    if not rows:
        return
    marker.unlink(missing_ok=True)
    sys.stdout.write(json.dumps({"decision": "block", "reason": block_reason(rows)}))


def main() -> None:
    """Read the Stop payload from stdin; print a block decision or nothing."""
    try:
        _gate(sys.stdin.read())
    except Exception as exc:  # pylint: disable=broad-exception-caught
        LOG.debug("Error: %s", exc)


if __name__ == "__main__":
    main()
    sys.exit(0)
