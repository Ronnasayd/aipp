"""Tests for scripts/toggle-mcps.py."""

import json
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).parents[1] / "toggle-mcps.py"


def run(claude: Path, *names: str) -> subprocess.CompletedProcess:
    """Run the script against a temp config.

    Args:
        claude: path of the temp .claude.json.
        names: servers to toggle.

    Returns:
        Completed process.
    """
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--config", str(claude), *names],
        capture_output=True,
        text=True,
        check=False,
    )


def test_toggle_round_trip(tmp_path: Path) -> None:
    """Off moves the entry to the stash, on brings it back unchanged.

    Args:
        tmp_path: pytest temporary directory.
    """
    claude = tmp_path / ".claude.json"
    stash = tmp_path / ".claude.mcp-disabled.json"
    server = {"type": "http", "url": "u", "headers": {"Authorization": "x"}}
    claude.write_text(json.dumps({"mcpServers": {"a": server, "b": {}}, "k": 1}))

    assert run(claude, "a").returncode == 0
    assert "a" not in json.loads(claude.read_text())["mcpServers"]
    assert json.loads(stash.read_text()) == {"a": server}
    assert oct(stash.stat().st_mode & 0o777) == "0o600"
    assert "off a" in run(claude).stdout

    assert run(claude, "a").returncode == 0
    config = json.loads(claude.read_text())
    assert config["mcpServers"]["a"] == server
    assert config["k"] == 1
    assert json.loads(stash.read_text()) == {}

    assert run(claude, "nope").returncode == 1


def test_all_switches_every_server_together(tmp_path: Path) -> None:
    """--all turns everything off while any is on, then everything back on.

    Args:
        tmp_path: pytest temporary directory.
    """
    claude = tmp_path / ".claude.json"
    stash = tmp_path / ".claude.mcp-disabled.json"
    claude.write_text(json.dumps({"mcpServers": {"a": {}}}))
    stash.write_text(json.dumps({"b": {}}))

    assert run(claude, "--all").returncode == 0
    assert json.loads(claude.read_text())["mcpServers"] == {}
    assert set(json.loads(stash.read_text())) == {"a", "b"}

    assert run(claude, "--all").returncode == 0
    assert set(json.loads(claude.read_text())["mcpServers"]) == {"a", "b"}
    assert json.loads(stash.read_text()) == {}
