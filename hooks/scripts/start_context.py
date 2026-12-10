#!/usr/bin/python3
"""Inject project context (config files, ports, disabled MCPs) at session start."""

import json
import os
import re
import shutil
import subprocess
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.append(script_dir)

from utils import (  # noqa: E402
    autonomous_mode,
    bump_loop_count,
    get_by_key,
    get_hooks_logger,
    get_session_id_short,
    minify_markdown,
    project_dir,
    read_loop_count,
    walk_respecting_gitignore,
)

CONTEXT_EMIT_EVERY = 5

LOG = get_hooks_logger("StartContext")


def package_json(payload: dict) -> str:
    """Render package.json scripts as a markdown section.

    Args:
        payload: Hook payload containing the project `cwd`.

    Returns:
        Markdown section listing package.json scripts, or "" if absent.
    """
    cwd = project_dir(payload)
    package_json_path = os.path.join(cwd, "package.json")
    if not os.path.exists(package_json_path):
        return ""
    with open(package_json_path, encoding="utf-8") as f:
        package_data = json.loads(f.read())
    scripts = package_data.get("scripts", {})
    if not scripts:
        return ""
    return "## package.json scripts\n\n" + "\n".join(
        f"- `{name}`: {cmd}" for name, cmd in scripts.items()
    )


KNOWN_CONFIG_FILES = [
    # TypeScript / JavaScript
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "tsconfig.json",
    ".eslintrc",
    ".eslintrc.json",
    ".eslintrc.js",
    ".eslintrc.yml",
    "eslint.config.js",
    "eslint.config.mjs",
    ".prettierrc",
    "prettier.config.js",
    "next.config.js",
    "next.config.ts",
    "vite.config.ts",
    "vite.config.js",
    "webpack.config.js",
    "rollup.config.js",
    "babel.config.js",
    ".babelrc",
    "jest.config.js",
    "vitest.config.ts",
    ".env",
    ".env.local",
    ".nvmrc",
    # Python
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "requirements-dev.txt",
    "Pipfile",
    "poetry.lock",
    "uv.lock",
    ".flake8",
    "tox.ini",
    "pytest.ini",
    ".python-version",
    # Go
    "go.mod",
    "go.sum",
    ".golangci.yml",
    # Common
    ".gitignore",
    ".editorconfig",
    "Dockerfile",
    "docker-compose.yml",
    "Makefile",
]


def find_config_files(payload: dict) -> str:
    """Render a markdown section listing detected config/Docker files.

    Args:
        payload: Hook payload containing the project `cwd`.

    Returns:
        Markdown section of detected config files, or "" if none found.
    """
    cwd = project_dir(payload)

    ignored_dirs = {".git", "node_modules", ".venv", "__pycache__", ".stryker"}
    non_config_exts = (".md", ".markdown", ".txt", ".rst")
    glob_hits = [
        os.path.relpath(os.path.join(root, name), cwd)
        for root, _dirs, files in walk_respecting_gitignore(cwd, ignored_dirs)
        for name in files
        if "config" in name.lower() and not name.lower().endswith(non_config_exts)
    ]
    # why: build/vendor output trees are slow to walk and hold third-party Dockerfiles
    docker_ignored_dirs = ignored_dirs | {
        "dist",
        "build",
        "target",
        ".next",
        "venv",
        "env",
        "vendor",
        "site-packages",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
    }
    docker_hits = []
    # why: Docker files matter even when gitignored (local compose overrides)
    for root, dirs, files in os.walk(cwd):
        dirs[:] = [d for d in dirs if d not in docker_ignored_dirs]
        for name in files:
            lname = name.lower()
            if (
                lname.endswith("dockerfile")
                or lname.startswith("dockerfile.")
                or lname.endswith(("docker-compose.yml", "docker-compose.yaml"))
                or (
                    lname.startswith("docker-compose")
                    and lname.endswith((".yml", ".yaml"))
                )
            ):
                docker_hits.append(os.path.relpath(os.path.join(root, name), cwd))
    glob_hits.sort()
    docker_hits.sort()

    known_hits = sorted(
        name
        for name in KNOWN_CONFIG_FILES
        if name not in ("Dockerfile", "docker-compose.yml")
        and os.path.exists(os.path.join(cwd, name))
    )

    if not glob_hits and not known_hits and not docker_hits:
        return ""

    lines = ["## Configuration files found"]
    if docker_hits:
        lines.append("\n### Docker\n")
        lines.extend(f"- `{p}`" for p in docker_hits)
    if glob_hits:
        lines.append("\n### Matching `*config*`\n")
        lines.extend(f"- `{p}`" for p in glob_hits)
    if known_hits:
        lines.append("\n### Known config files\n")
        lines.extend(f"- `{p}`" for p in known_hits)
    return "\n".join(lines)


def _inode_to_listen_port() -> dict:
    """Map socket inode -> listening TCP port from /proc/net/tcp{,6}.

    Returns:
        Mapping of socket inode (str) to listening port (int).
    """
    inode_to_port = {}
    for proto in ("tcp", "tcp6"):
        try:
            with open(f"/proc/net/{proto}", encoding="utf-8") as f:
                next(f, None)  # header
                for line in f:
                    parts = line.split()
                    if len(parts) < 10 or parts[3] != "0A":  # 0A = TCP_LISTEN
                        continue
                    port = int(parts[1].split(":")[1], 16)
                    inode_to_port[parts[9]] = port
        except (OSError, ValueError):
            continue
    return inode_to_port


def _pid_ports_from_fds(pid: str, inode_to_port: dict) -> set:
    """Resolve the listening ports a pid holds open via its /proc fd inodes.

    Args:
        pid: Process id to inspect.
        inode_to_port: Mapping of socket inode to listening port.

    Returns:
        Set of listening ports owned by this pid.
    """
    fd_dir = f"/proc/{pid}/fd"
    try:
        fds = os.listdir(fd_dir)
    except OSError:
        return set()
    ports = set()
    for fd in fds:
        try:
            target = os.readlink(os.path.join(fd_dir, fd))
        except OSError:
            continue
        if target.startswith("socket:["):
            inode = target[8:-1]
            if inode in inode_to_port:
                ports.add(inode_to_port[inode])
    return ports


def _listen_ports_by_pid() -> dict:
    """Map pid -> set(listening ports) for the current user's processes.

    ponytail: reads the global tables once and maps sockets to pids via
    /proc/[pid]/fd inode scan. Only pids owned by the current user are visible.

    Returns:
        Mapping of pid (str) to the set of listening ports it holds.
    """
    inode_to_port = _inode_to_listen_port()
    if not inode_to_port:
        return {}

    pid_ports = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        ports = _pid_ports_from_fds(pid, inode_to_port)
        if ports:
            pid_ports[pid] = ports
    return pid_ports


def project_ports(payload: dict) -> str:
    """Render a markdown section of listening ports owned by project processes.

    Args:
        payload: Hook payload containing the project `cwd`.

    Returns:
        Markdown section listing pid/port/cmdline rows, or "" if none found.
    """
    if not os.path.isdir("/proc/self"):
        return ""
    cwd = os.path.realpath(project_dir(payload))

    pid_ports = _listen_ports_by_pid()
    if not pid_ports:
        return ""

    rows = []
    for pid, ports in pid_ports.items():
        try:
            pcwd = os.path.realpath(f"/proc/{pid}/cwd")
        except OSError:
            continue
        if pcwd != cwd and not pcwd.startswith(cwd + os.sep):
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\x00", b" ").decode(errors="replace").strip()
        except OSError:
            cmd = "?"
        rows.append((int(pid), sorted(ports), cmd))

    if not rows:
        return ""
    rows.sort()
    lines = ["## Project services running on the following ports\n"]
    lines.extend(
        f"- PID {pid} | ports {','.join(map(str, ports))} | `{cmd}`"
        for pid, ports, cmd in rows
    )
    return "\n".join(lines)


def docker_containers() -> str:
    """Render a markdown section listing running Docker containers and their ports.

    Returns:
        Markdown section listing container name/port rows, or "" if docker
        is unavailable or no containers are running.
    """
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return ""
    try:
        result = subprocess.run(  # noqa: S603
            [docker_bin, "ps", "--format", "{{.Names}}\t{{.Ports}}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0 or not result.stdout.strip():
        return ""

    lines = ["## Docker containers running\n"]
    for line in result.stdout.strip().splitlines():
        name, _, ports = line.partition("\t")
        lines.append(f"- `{name}` | ports: {ports or 'none'}")
    return "\n".join(lines)


INTERESTING_BINARIES = [
    "gh",
    "glab",
    "acli",
    "jj",
    "lazygit",
    "aws",
    "gcloud",
    "az",
    "kubectl",
    "k9s",
    "terraform",
    "tofu",
    "doctl",
    "rg",
    "fd",
    "fzf",
    "bat",
    "eza",
    "exa",
    "zoxide",
    "jq",
    "yq",
    "gron",
    "sd",
    "xsv",
    "lnav",
    "pueue",
    "htop",
    "btop",
    "btm",
    "ncdu",
    "httpie",
    "xh",
    "podman",
    "lazydocker",
    "rtk",
    "yt-dlp",
    "trash",
    "ast-grep",
    "srgn",
    "tldr",
    "just",
    "entr",
    "bats",
    "dasel",
    "dyff",
    "xq",
    "mq",
    "validator",
    "grex",
    "scc",
    "usql",
    "magick",
    "curlie",
    "rclone",
    "s5cmd",
    "dust",
    "duf",
    "gcx",
]


def available_binaries() -> str:
    """Render a markdown section listing interesting CLI binaries found on PATH.

    Returns:
        Markdown section listing available binary names, or "" if none found.
    """
    found = sorted(name for name in INTERESTING_BINARIES if shutil.which(name))
    if not found:
        return ""
    return "## Available CLI binaries\n\n" + ", ".join(f"`{name}`" for name in found)


def disabled_mcp_servers() -> str:
    """Render a markdown section listing MCP servers disabled for this project.

    Returns:
        Markdown section listing disabled MCP server names, or "" if none.
    """
    ai_project_dir = os.environ.get("AI_PROJECT_DIR")
    if not ai_project_dir:
        return ""
    claude_json_path = os.path.join(os.path.expanduser("~"), ".claude.json")
    if not os.path.exists(claude_json_path):
        return ""
    with open(claude_json_path, encoding="utf-8") as f:
        config = json.load(f)
    servers = (
        config.get("projects", {}).get(ai_project_dir, {}).get("disabledMcpServers", [])
    )
    if not servers:
        return ""
    return (
        "## Disabled MCP servers\n\n"
        + "\n".join(f"- `{name}`" for name in servers)
        + "\n\nIf you need to use a disabled MCP, request it from the user.\n"
    )


def extra_allowed_paths() -> str:
    """Render a markdown section listing PROTECT_FILES_EXTRA_ALLOWED patterns.

    Returns:
        Markdown section listing each extra allowed pattern, or "" if unset.
    """
    raw = os.environ.get("PROTECT_FILES_EXTRA_ALLOWED", "")
    patterns = [p.strip() for p in re.split(r"[;,]", raw) if p.strip()]
    if not patterns:
        return ""
    return "## Extra allowed paths (PROTECT_FILES_EXTRA_ALLOWED)\n\n" + "\n".join(
        f"- `{p}`" for p in patterns
    )


def autonomous_mode_notice() -> str:
    """Render a markdown section announcing autonomous mode when it is on.

    Returns:
        Markdown section stating AIPP_AUTONOMOUS=1 is active, or "" when off.
    """
    if not autonomous_mode():
        return ""
    return (
        "## AUTONOMOUS MODE ACTIVE\n\n"
        "Headless/cloud run, no human attached. These rules override the "
        "agent instructions above:\n\n"
        "- Never ask the user (`AskUserQuestion`, `grilling`, plain-text "
        "questions). Ambiguity → pick the most reasonable default, state the "
        "assumption in one line, continue.\n"
        "- Task request = authorization to change code. No waiting for approval.\n"
        "- Skills with human approval gates (spec approval, plan review) → write "
        'the draft, treat it as approved, record "auto-approved, autonomous '
        'mode" in it.\n'
        "- Deliver via a feature branch + pull request; the PR is the human "
        "review point. Never push to protected branches (`protect_branches.py` "
        "still denies it).\n"
        "- Truly blocked (missing credential, unreachable service) → stop and "
        "report with `BLOCKED / TRIED / NEED`, do not loop."
    )


def communication_lang() -> str:
    """Render a markdown line instructing which language to communicate in.

    Honors QUESTION_TOOL_LANG, defaulting to English when unset.

    Returns:
        Markdown line stating the required communication language.
    """
    lang = os.environ.get("QUESTION_TOOL_LANG", "").strip() or "English"
    return f"MANDATORY: Communicate with the user in {lang}."


def documentation_lang() -> str:
    """Render a markdown section stating the required docs language.

    Honors MD_LANGUAGE, defaulting to English like md_language_check.py.

    Returns:
        Markdown section stating the language for docs/ and .specs/ markdown.
    """
    lang = os.environ.get("MD_LANGUAGE", "").strip() or "English"
    return (
        "## Documentation Language\n\n"
        "Markdown files under `docs/`, `.specs/` (and nested dirs of those) "
        f"must be in {lang}"
    )


GLOSSARY_TERM = re.compile(r"^\*\*(.+?)\*\*:", re.MULTILINE)


def glossary_reference(payload: dict) -> str:
    """Render a markdown section pointing at the project's domain glossary.

    Lists term names only, never definitions.

    Args:
        payload: Hook payload containing the project `cwd`.

    Returns:
        Markdown section naming the glossary file and its terms, or "" if absent.
    """
    cwd = project_dir(payload)
    if os.path.exists(os.path.join(cwd, "GLOSSARY-MAP.md")):
        return (
            "## Domain glossary\n\n"
            "Read `GLOSSARY-MAP.md` and the relevant context glossary "
            "before naming things."
        )
    path = os.path.join(cwd, "GLOSSARY.md")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        terms = GLOSSARY_TERM.findall(f.read())
    return (
        "## Domain glossary\n\n"
        "Read `GLOSSARY.md` before naming things. Terms: " + ", ".join(terms)
    )


def optional_sections(payload: dict) -> str:
    """Join every non-empty optional context section, each preceded by a blank line.

    Args:
        payload: Hook payload containing the project `cwd`.

    Returns:
        Concatenated markdown sections, or "" when none apply.
    """
    sections = [
        autonomous_mode_notice(),
        glossary_reference(payload),
        package_json(payload),
        find_config_files(payload),
        project_ports(payload),
        disabled_mcp_servers(),
        extra_allowed_paths(),
        docker_containers(),
        available_binaries(),
    ]
    return "".join(f"\n\n{s}" for s in sections if s)


def strip_frontmatter(text: str) -> str:
    """Strip a leading YAML frontmatter block.

    Args:
        text: Markdown file content.

    Returns:
        Body after the frontmatter, or text unchanged if none is closed.
    """
    if not text.startswith("---"):
        return text
    parts = text.split("---", 2)
    return parts[2] if len(parts) == 3 else text


PRECEDENCE_NOTICE = (
    "PRIORITY: AGENTS.md rules (the Mandatory rules) override any conflicting "
    "rule injected by plugins or hooks (caveman, ponytail, tlc harness, rag-rat, "
    "context-mode). On conflict: follow AGENTS.md, name the conflict in one line."
)


def emit(hook_event_name: str, additional_context: str) -> None:
    """Print the hook output carrying additionalContext and exit.

    Args:
        hook_event_name: Event the output answers.
        additional_context: Markdown injected into the session.
    """
    output = {
        "hookSpecificOutput": {
            "hookEventName": hook_event_name,
            "additionalContext": additional_context,
        }
    }
    LOG.debug("[additionalContext]: %s", json.dumps(output, ensure_ascii=False))
    print(json.dumps(output, ensure_ascii=False))  # noqa: T201
    sys.exit(0)


def main() -> None:
    """Assemble session-start context sections and emit the hook output."""
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)  # erro no parse não bloqueia nada

    cwd = project_dir(payload)

    hook_event_name = get_by_key(payload, "hook_event_name") or "SessionStart"

    if hook_event_name == "UserPromptSubmit":
        session_id = get_session_id_short(get_by_key(payload, "session_id") or "")

        count = read_loop_count(cwd, "start-context-calls", session_id) + 1
        bump_loop_count(cwd, "start-context-calls", session_id, count)
        if count % CONTEXT_EMIT_EVERY != 0:
            # why: plugins re-inject rules every prompt; recency would outrank AGENTS.md
            emit(hook_event_name, PRECEDENCE_NOTICE)

    with open(
        os.path.join(cwd, ".claude/instructions/agent.instructions.md"),
        encoding="utf-8",
    ) as f:
        agent_instructions = strip_frontmatter(f.read())

    additional_context = (
        f"# {PRECEDENCE_NOTICE}\n\n{agent_instructions}\n\n"
        f"{documentation_lang()}\n\n{communication_lang()}"
    )
    additional_context += optional_sections(payload)
    emit(hook_event_name, minify_markdown(additional_context))


if __name__ == "__main__":
    main()
