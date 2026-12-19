#!/usr/bin/env python3
"""Set default disabledMcpServers for every project, in Claude and in Codex.

Writes disabledMcpServers into .claude.json and enabled = false into each project's
.codex/config.toml (when present). mcp_json_to_codex.py reads the same Claude list,
so a later `aipp --codex` keeps them disabled.
"""

import argparse
import json
from pathlib import Path
import sys

from mcp_json_to_codex import claude_json_path, codex_id, disable_tables

disabled_mcp_servers = [
    "aipp:burp",
    "aipp:atlassian",
    "aipp:github",
    "aipp:keycloak",
    "aipp:omniroute",
    "aipp:google-workspace",
    "aipp:audacity",
    "aipp:figma",
    "aipp:expo",
    "aipp:figma-console",
    "aipp:notion",
    "aipp:ssh-mcp",
    "aipp:sqlite",
    "aipp:postgresql",
    "aipp:mysql",
    "aipp:mongodb",
    "aipp:gcloud",
    "plugin:rag-rat:rag-rat",
    "plugin:claude-platform:docs",
    "easel",
]

parser = argparse.ArgumentParser()
parser.add_argument(
    "config_path",
    nargs="?",
    default=str(claude_json_path()),
    help="path to claude config json (default: $CLAUDE_CONFIG_DIR/.claude.json)",
)
args = parser.parse_args()
config_path = Path(args.config_path)

with open(config_path, encoding="utf-8") as f:
    config = json.load(f)

projects = config.get("projects", {})
for project_path in projects:
    projects[project_path]["disabledMcpServers"] = disabled_mcp_servers

with open(config_path, "w", encoding="utf-8") as f:
    json.dump(config, f, indent=4)

codex_ids = {codex_id(name) for name in disabled_mcp_servers}
codex_configs = [
    Path(project_path) / ".codex" / "config.toml"
    for project_path in projects
    if (Path(project_path) / ".codex" / "config.toml").is_file()
]
for codex_config in codex_configs:
    text = codex_config.read_text(encoding="utf-8")
    codex_config.write_text(disable_tables(text, codex_ids), encoding="utf-8")

sys.stdout.write(
    f"disabled {len(disabled_mcp_servers)} mcp servers for {len(projects)} projects"
    f" ({len(codex_configs)} codex)\n"
)
