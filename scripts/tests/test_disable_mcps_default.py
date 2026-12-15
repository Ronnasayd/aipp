"""Tests for scripts/disable-mcps-default.py (Claude and Codex)."""

import json
import subprocess
import sys
import tomllib
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "disable-mcps-default.py"


def test_disables_in_claude_json_and_codex_config(tmp_path: Path) -> None:
    """Every project gets the defaults in .claude.json and in .codex/config.toml.

    Args:
        tmp_path: pytest temporary directory.
    """
    with_codex, without_codex = tmp_path / "a", tmp_path / "b"
    (with_codex / ".codex").mkdir(parents=True)
    without_codex.mkdir()
    toml = with_codex / ".codex" / "config.toml"
    toml.write_text(
        '[mcp_servers."aipp_burp"]\ncommand = "b"\n\n'
        '[mcp_servers."aipp_context7"]\ncommand = "g"\n'
    )
    toml.chmod(0o600)
    claude = tmp_path / ".claude.json"
    claude.write_text(
        json.dumps({"projects": {str(with_codex): {}, str(without_codex): {}}})
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(claude)],
        capture_output=True,
        text=True,
        check=True,
    )
    projects = json.loads(claude.read_text())["projects"]
    assert "aipp:burp" in projects[str(with_codex)]["disabledMcpServers"]
    assert "aipp:burp" in projects[str(without_codex)]["disabledMcpServers"]
    servers = tomllib.loads(toml.read_text())["mcp_servers"]
    assert servers["aipp_burp"]["enabled"] is False
    assert "enabled" not in servers["aipp_context7"]
    assert oct(toml.stat().st_mode & 0o777) == "0o600"
    assert "1 codex" in result.stdout
