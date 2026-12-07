#!/usr/bin/env python3
"""Mirror a Claude Code .mcp.json into a project-scoped Codex config.

Usage: mcp_json_to_codex.py <path/to/.mcp.json> <project_dir>

Writes a managed block of [mcp_servers.*] tables to <project_dir>/.codex/config.toml,
which Codex loads for trusted projects. Content outside the block is kept.
"""

import json
import os
from pathlib import Path
import re
import sys

BEGIN = "# >>> aipp mcp (generated from .mcp.json; edits are overwritten) >>>"
END = "# <<< aipp mcp <<<"
PLACEHOLDER = "add-value-to-env-vars"
# why: uvx/npx fetch packages on first launch; Codex's 10s startup default kills them.
STDIO_STARTUP_TIMEOUT_SEC = 60
ENV_REF = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")
TABLE = re.compile(r'^\[mcp_servers\.(?:"([^"]+)"|([\w-]+))\]\s*$')
ENABLED = re.compile(r"^\s*enabled\s*=")


def codex_id(name: str) -> str:
    """Codex server id for a Claude server name (":" is not valid in a bare key).

    Args:
        name: Claude server name, e.g. "aipp:github".

    Returns:
        The id used in [mcp_servers.<id>], e.g. "aipp_github".
    """
    return name.replace(":", "_")


def claude_json_path() -> Path:
    """Path of Claude Code's .claude.json (per-project state, disabledMcpServers).

    Returns:
        $CLAUDE_CONFIG_DIR/.claude.json when set, else ~/.claude.json.
    """
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    return (
        Path(config_dir) / ".claude.json"
        if config_dir
        else Path.home() / ".claude.json"
    )


def claude_disabled(project: Path) -> set:
    """Return the servers Claude has disabled for project in .claude.json.

    Args:
        project: Project root, as keyed in .claude.json "projects".

    Returns:
        Claude server names; empty when the file or project entry is missing.
    """
    path = claude_json_path()
    if not path.is_file():
        return set()
    projects = json.loads(path.read_text(encoding="utf-8")).get("projects", {})
    return set(projects.get(str(project), {}).get("disabledMcpServers") or [])


def disable_tables(text: str, ids: set) -> str:
    """Set enabled = false in each [mcp_servers.<id>] table of text with id in ids.

    Args:
        text: Codex config.toml content.
        ids: Codex server ids to disable.

    Returns:
        The content with one enabled = false per matching table.
    """
    out, current = [], None
    for line in text.splitlines(keepends=True):
        if line.startswith("["):
            match = TABLE.match(line)
            current = (match[1] or match[2]) if match else None
            out.append(line if line.endswith("\n") else line + "\n")
            if current in ids:
                out.append("enabled = false\n")
        elif not (current in ids and ENABLED.match(line)):
            out.append(line)
    return "".join(out)


def expand(value: str) -> str:
    """Expand ${VAR} and ${VAR:-default} the way Claude Code does for .mcp.json.

    Args:
        value: String that may hold ${VAR} references.

    Returns:
        The string with references replaced from the environment.
    """
    return ENV_REF.sub(lambda m: os.environ.get(m[1]) or (m[2] or ""), value)


def read_enabled_filter(project: Path) -> tuple[set | None, set]:
    """Return (enabled allowlist or None, disabled set) from project Claude settings.

    Args:
        project: Project root holding .claude/settings*.json.

    Returns:
        Tuple of the enabledMcpjsonServers set (None when unset) and the
        disabledMcpjsonServers set.
    """
    enabled, disabled = None, set()
    for name in ("settings.json", "settings.local.json"):
        path = project / ".claude" / name
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("enabledMcpjsonServers"):
            enabled = set(data["enabledMcpjsonServers"])
        disabled |= set(data.get("disabledMcpjsonServers") or [])
    return enabled, disabled


def toml_str(value: str) -> str:
    """TOML basic string; JSON string escapes are valid TOML escapes.

    Args:
        value: Raw string.

    Returns:
        The quoted TOML string.
    """
    return json.dumps(value, ensure_ascii=False)


def toml_map(values: dict) -> str:
    """Inline TOML table of strings.

    Args:
        values: String keys and values.

    Returns:
        The inline table, e.g. { "A" = "b" }.
    """
    return (
        "{ "
        + ", ".join(f"{toml_str(k)} = {toml_str(v)}" for k, v in values.items())
        + " }"
    )


def render_server(name: str, spec: dict, disabled: bool = False) -> str:
    """Render one Claude server spec as a Codex [mcp_servers.<id>] table.

    Args:
        name: Claude server name.
        spec: Server entry from .mcp.json.
        disabled: Write enabled = false even when the server can launch.

    Returns:
        The TOML table text.
    """
    args = [expand(a) for a in spec.get("args", [])]
    env = {k: expand(v) for k, v in spec.get("env", {}).items()}
    headers = {k: expand(v) for k, v in spec.get("headers", {}).items()}
    lines = [f"[mcp_servers.{toml_str(codex_id(name))}]"]
    if "url" in spec:
        lines.append(f"url = {toml_str(expand(spec['url']))}")
        if headers:
            lines.append(f"http_headers = {toml_map(headers)}")
    else:
        lines.append(f"command = {toml_str(expand(spec['command']))}")
        lines.append(f"args = [{', '.join(toml_str(a) for a in args)}]")
        if env:
            lines.append(f"env = {toml_map(env)}")
        lines.append(f"startup_timeout_sec = {STDIO_STARTUP_TIMEOUT_SEC}")
    if disabled or is_unlaunchable(args, headers):
        lines.append("enabled = false")
    return "\n".join(lines)


def is_unlaunchable(args: list, headers: dict) -> bool:
    """True when launch must fail: an unset var in args/headers or a missing file arg.

    invariant: an unset var only in env stays enabled — Claude runs such servers and
    some work degraded (figma-console's desktop bridge needs no token).

    Args:
        args: Expanded command arguments.
        headers: Expanded HTTP headers.

    Returns:
        True when the server cannot start as configured.
    """
    if any(PLACEHOLDER in v for v in [*args, *headers.values()]):
        return True
    return any(a.startswith("/") and not Path(a).exists() for a in args)


def build_block(servers: dict, project: Path) -> str:
    """Render the managed block for every server Claude would load in this project.

    Args:
        servers: The "mcpServers" map from .mcp.json.
        project: Project root.

    Returns:
        The managed block, BEGIN and END markers included.
    """
    enabled, disabled = read_enabled_filter(project)
    # why: Claude's per-project toggle (disable-mcps-default.py) must survive a re-sync.
    toggled_off = claude_disabled(project)
    tables = [
        render_server(name, spec, name in toggled_off)
        for name, spec in servers.items()
        if name not in disabled and (enabled is None or name in enabled)
    ]
    return "\n\n".join([BEGIN, *tables, END]) + "\n"


def write_config(out: Path, block: str) -> None:
    """Replace the managed block in out (or append it), keeping user content.

    Args:
        out: Path of the Codex config.toml.
        block: Managed block from build_block.
    """
    current = out.read_text(encoding="utf-8") if out.exists() else ""
    pattern = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)
    if pattern.search(current):
        text = pattern.sub(lambda _: block, current)
    else:
        text = (
            current + ("\n" if current and not current.endswith("\n") else "") + block
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    # why: expanded env/headers may carry tokens.
    out.chmod(0o600)


def main() -> None:
    """Convert argv[1] (.mcp.json) into argv[2]/.codex/config.toml."""
    mcp_json, project = Path(sys.argv[1]), Path(sys.argv[2])
    servers = json.loads(mcp_json.read_text(encoding="utf-8")).get("mcpServers", {})
    out = project / ".codex" / "config.toml"
    write_config(out, build_block(servers, project))
    sys.stdout.write(f"✓ Codex MCP servers synced to {out}\n")


if __name__ == "__main__":
    main()
