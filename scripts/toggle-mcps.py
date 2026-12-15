#!/usr/bin/env python3
"""Toggle the user-scope mcpServers of $CLAUDE_CONFIG_DIR/.claude.json on and off.

Claude Code has no "disabled" flag for user-scope servers, so a disabled server is
moved into a sibling stash file (.claude.mcp-disabled.json) and moved back on enable.

Usage:
    toggle-mcps.py              print every server with its state (on/off)
    toggle-mcps.py NAME [...]   toggle the named servers
    toggle-mcps.py --all        any server on: all off; else all on
The fzf picker lives in the `tmcp` shell function (.aipp.alias.zshrc).
"""

import argparse
import json
import os
from pathlib import Path
import sys

from mcp_json_to_codex import claude_json_path


def load(path: Path) -> dict:
    """Read a JSON file.

    Args:
        path: file to read.

    Returns:
        Parsed object, or {} when the file does not exist.
    """
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def save(path: Path, data: dict) -> None:
    """Write JSON with mode 0600.

    Args:
        path: file to write.
        data: object to serialize.
    """
    # why: entries carry auth tokens, the stash must be as private as .claude.json
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def main() -> int:
    """Run the CLI.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", help="servers to toggle")
    parser.add_argument("--all", action="store_true", help="toggle every server")
    parser.add_argument("--config", default=str(claude_json_path()))
    args = parser.parse_args()

    config_path = Path(args.config)
    stash_path = config_path.with_name(".claude.mcp-disabled.json")
    config, stash = load(config_path), load(stash_path)
    enabled = config.setdefault("mcpServers", {})
    lines = [f"on  {n}" for n in sorted(enabled)] + [f"off {n}" for n in sorted(stash)]

    if args.all:
        args.names = list(enabled) or list(stash)
    if not args.names:
        sys.stdout.write("\n".join(lines) + "\n")
        return 0

    for name in args.names:
        if name in enabled:
            stash[name] = enabled.pop(name)
            sys.stdout.write(f"off {name}\n")
        elif name in stash:
            enabled[name] = stash.pop(name)
            sys.stdout.write(f"on  {name}\n")
        else:
            sys.stderr.write(f"unknown server: {name}\n")
            return 1
    # hazard: stash first, a crash between writes duplicates a server, never loses it
    save(stash_path, stash)
    save(config_path, config)
    sys.stdout.write("restart Claude Code to apply\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
