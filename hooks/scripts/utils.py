"""Shared helpers for Claude Code hook scripts."""

# pylint: disable=missing-param-doc,missing-return-doc,missing-yield-doc,missing-yield-type-doc
# justified: private hook helpers, docstrings cover intent, not full param/return spec
# pylint: disable=broad-exception-caught,import-outside-toplevel,import-error
# why: tree-sitter parsing walks untrusted source and must degrade gracefully on
# any failure; tree_sitter_language_pack is an optional dep, lazily imported
# pylint: disable=too-many-lines,too-many-nested-blocks,too-many-statements,consider-using-with
# why: shared utility module for hook scripts, grouped by concern rather than
# split into many files; the flagged Popen calls intentionally outlive their
# function (background process / long-lived subprocess handle)

from collections.abc import Callable, Iterator, Mapping
import contextlib
from datetime import datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.request

import numpy as np

# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------


def log(msg: str) -> None:
    """Write msg to stderr (stdout is reserved for hook JSON output)."""
    print(msg, file=sys.stderr)  # noqa: T201


def walk_respecting_gitignore(
    root: str, ignored_dirs: set[str] | None = None
) -> Iterator[tuple[str, list[str], list[str]]]:
    """os.walk(root) that skips .gitignore'd files/dirs (git repos only).

    Falls back to plain os.walk if root isn't a git repo or git is unavailable.
    ignored_dirs: extra dir names to always prune (e.g. {"node_modules"}).
    """
    ignored_dirs = ignored_dirs or set()

    is_repo = run_command(
        f"git -C {shlex.quote(root)} rev-parse --is-inside-work-tree"
    ).get("success")

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ignored_dirs and d != ".git"]

        if not is_repo:
            yield dirpath, dirnames, filenames
            continue

        rel_dirpath = os.path.relpath(dirpath, root)

        def _not_ignored(
            names: list[str], is_dir: bool, rel_dirpath: str = rel_dirpath
        ) -> list[str]:
            if not names:
                return []
            candidates = [
                os.path.join(rel_dirpath, n) if rel_dirpath != "." else n for n in names
            ]
            paths = [c + "/" if is_dir else c for c in candidates]
            result = subprocess.run(  # noqa: S603 - git subcommand, args are literals
                ["git", "-C", root, "check-ignore", "--stdin"],  # noqa: S607
                input="\n".join(paths),
                capture_output=True,
                text=True,
                check=False,
            )
            ignored = set(result.stdout.splitlines())
            return [
                n
                for n, p in zip(names, paths, strict=True)
                if p not in ignored and p.rstrip("/") not in ignored
            ]

        dirnames[:] = _not_ignored(dirnames, is_dir=True)
        filenames = _not_ignored(filenames, is_dir=False)

        yield dirpath, dirnames, filenames


def autonomous_mode() -> bool:
    """Return True when AIPP_AUTONOMOUS=1 (headless agent, no human to ask)."""
    return os.environ.get("AIPP_AUTONOMOUS", "").strip() == "1"


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from a string."""
    ansi_escape = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
    return ansi_escape.sub("", text)


def get_sessions_dir() -> Path:
    """Return the directory where session files are stored."""
    base = Path.cwd()
    return Path(base) / ".sessions"


def get_date_string() -> str:
    """Return today's date as YYYY-MM-DD."""
    return datetime.now().strftime("%Y-%m-%d")


def get_time_string() -> str:
    """Return the current time as HH:MM:SS."""
    return datetime.now().strftime("%H:%M:%S")


def get_session_id_short(session_id: str) -> str:
    """Return a short session identifier from env var or a timestamp fallback."""
    return session_id[:8] if session_id else datetime.now().strftime("%H%M%S")


def get_project_name() -> str:
    """Return the current directory name as the project name."""
    return Path.cwd().name


def ensure_dir(directory: Path) -> None:
    """Create directory (and parents) if it doesn't exist."""
    directory.mkdir(parents=True, exist_ok=True)


def read_file(path: Path) -> str | None:
    """Return path's text content, or None if it can't be read."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def write_file(path: Path, content: str) -> None:
    """Write content to path as UTF-8 text."""
    path.write_text(content, encoding="utf-8")


def run_command(cmd: str) -> dict:
    """Run a shell command and return {success, output}."""
    try:
        result = subprocess.run(  # noqa: S602 - cmd is caller-constructed, not user input
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return {
            "success": result.returncode == 0,
            "output": result.stdout.strip(),
        }
    # why: subprocess.run can raise many exception types; caller wants {success, output}
    except Exception as err:  # pylint: disable=broad-exception-caught
        return {"success": False, "output": str(err)}


def run_command_cwd(cmd: str, cwd: str | None = None, timeout: int = 30) -> dict:
    """Run a shell command with cwd/timeout support.

    Returns {success, output, error}.
    """
    try:
        result = subprocess.run(  # noqa: S602 - cmd is caller-constructed, not user input
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            check=False,
        )
        return {
            "success": result.returncode == 0,
            "output": result.stdout.strip(),
            "error": result.stderr.strip(),
        }
    # why: subprocess.run can raise many exception types; caller wants a result dict
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return {"success": False, "output": "", "error": str(exc)}


def parse_json_output(raw: str, tag: str, source: str, logger: logging.Logger) -> Any:  # noqa: ANN401 - linter output shape varies (dict/list/str)
    """Parse a linter's stdout as JSON, falling back to the raw string on failure."""
    if not raw.strip():
        return raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("[%s] Failed to parse %s JSON output", tag, source)
        return raw


OUTPUT_TRUNCATE_THRESHOLD = int(os.environ.get("OUTPUT_TRUNCATE_THRESHOLD", "2000"))


def truncate_large_output(output: Any, tool: str) -> Any:  # noqa: ANN401 - passthrough str/dict/list
    """Save output to a tmp file and return a preview dict if it's too large.

    If output (as text) exceeds OUTPUT_TRUNCATE_THRESHOLD chars, save the
    full text to /tmp/<tool>-<hash>.output and return a preview dict pointing
    to it; otherwise return output unchanged.
    """
    text = output if isinstance(output, str) else json.dumps(output)
    if len(text) <= OUTPUT_TRUNCATE_THRESHOLD:
        return output

    digest = hashlib.sha1(text.encode()).hexdigest()[:12]  # noqa: S324 - id, not security
    out_path = Path(tempfile.gettempdir()) / f"{tool}-{digest}.output"
    out_path.write_text(text, encoding="utf-8")

    return {
        "truncated": True,
        "preview": text[:OUTPUT_TRUNCATE_THRESHOLD],
        "full_output_path": str(out_path),
        "note": (
            f"Output truncated ({len(text)} chars total). "
            "Read full output at full_output_path if needed."
        ),
    }


def parse_jsonlines_output(
    raw: str, tag: str, source: str, logger: logging.Logger
) -> Any:  # noqa: ANN401 - list of parsed JSON records or raw str fallback
    """Parse a linter's stdout as one JSON object per line (e.g. mypy --output json)."""
    lines = [line for line in raw.splitlines() if line.strip()]
    if not lines:
        return raw
    records = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            logger.warning("[%s] Failed to parse %s JSON line: %s", tag, source, line)
            return raw
    return records


# Duplication below these bars is normal (imports, boilerplate, small guards)
# and reporting it every write is pure noise. Override via env.
JSCPD_THRESHOLD = float(os.environ.get("JSCPD_THRESHOLD", "10"))
JSCPD_MIN_LINES = int(os.environ.get("JSCPD_MIN_LINES", "15"))
# why: a batch of files makes one lint tool run long; the 30 s default of
# run_command_cwd would kill it. Applies to every lint subprocess and jscpd.
LINT_TIMEOUT_S = 300
JSCPD_DEFAULT_IGNORE = ("**/.git/**", "**/unused/**", "**/legacy/**")
# invariant: jscpd's own discovery order; package.json holds it under `jscpd`.
JSCPD_CONFIG_NAMES = (
    ".jscpd.json",
    ".config/jscpd.json",
    ".config/.jscpd.json",
    "package.json",
)


def _load_jscpd_config(
    scan_root: str, logger: logging.Logger, tag: str
) -> tuple[Path | None, dict]:
    """Find and parse the first jscpd config file at the scan root.

    Args:
        scan_root: Directory jscpd scans.
        logger: Logger of the calling module.
        tag: Log prefix.

    Returns:
        tuple: (config path, parsed dict); (None, {}) when absent or invalid.
    """
    for name in JSCPD_CONFIG_NAMES:
        path = Path(scan_root) / name
        text = read_file(path)
        if text is None:
            continue
        try:
            config = json.loads(text)
        except json.JSONDecodeError as exc:
            # why: jscpd skips a broken file and tries the next one; mirror it.
            logger.warning("[%s] Invalid %s, ignored: %s", tag, path, exc)
            continue
        if name == "package.json":
            if not isinstance(config, dict) or "jscpd" not in config:
                continue
            config = config["jscpd"]
        if not isinstance(config, dict):
            logger.warning("[%s] %s is not a JSON object, ignored", tag, path)
            continue
        return path, config
    return None, {}


def _jscpd_config_args(scan_root: str, logger: logging.Logger, tag: str) -> list[str]:
    """Build the jscpd argv (minus --output and path) honoring the scan-root config.

    Args:
        scan_root: Directory jscpd scans.
        logger: Logger of the calling module.
        tag: Log prefix.

    Returns:
        list[str]: `npx jscpd ...` argv.
    """
    config_path, config = _load_jscpd_config(scan_root, logger, tag)
    ignore = list(JSCPD_DEFAULT_IGNORE)
    if isinstance(config.get("ignore"), list):
        ignore += [str(glob) for glob in config["ignore"]]
    elif "ignore" in config:
        logger.warning("[%s] %s: `ignore` is not a list, skipped", tag, config_path)
    args = shlex.split("npx jscpd --no-tips --exit-code 1 --reporters json")
    args += ["--ignore", ",".join(ignore)]
    # why: a CLI flag overrides the config key, so pass it only when the config
    # leaves the key unset (precedence: config > env > default).
    if "threshold" not in config:
        args += ["--threshold", str(JSCPD_THRESHOLD)]
    if "minLines" not in config:
        args += ["--min-lines", str(JSCPD_MIN_LINES)]
    return args


def _rel_to_scan_root(path: Path, scan_root: str) -> str:
    """`path` relative to scan_root; the absolute path when it lies outside it."""
    try:
        return str(path.relative_to(Path(scan_root).resolve()))
    except ValueError:
        return str(path)


def _filter_jscpd_duplicates(
    report: dict, resolved: list[Path], scan_root: str
) -> dict:
    """Keep only duplicate pairs that reference any of `resolved` (either side)."""
    touching = {_rel_to_scan_root(path, scan_root) for path in resolved}

    duplicates = report.get("duplicates", [])
    matched = [
        {
            "firstFile": (
                f"{d['firstFile']['name']}:{d['firstFile']['start']}-{d['firstFile']['end']}"
            ),
            "secondFile": (
                f"{d['secondFile']['name']}:{d['secondFile']['start']}-{d['secondFile']['end']}"
            ),
            "lines": d["lines"],
        }
        for d in duplicates
        if d["firstFile"]["name"] in touching or d["secondFile"]["name"] in touching
    ]
    # why: drop `statistics` (repo-wide totals) and `fragment` (raw code snippet);
    # irrelevant to a changed-files check, the agent reads the file:line pair itself.
    return {"duplicates": matched}


def run_jscpd(
    resolved: list[Path], project_root: str, logger: logging.Logger, tag: str
) -> dict:
    """Run jscpd duplication check via npx over $CLAUDE_PROJECT_DIR.

    Filters the report down to pairs involving any file in `resolved`. Returns
    {success, output, error, installed}.

    Scanning the fixed repo root (not `find_project_root`'s marker-based
    walk-up, which can escape the repo onto an unrelated ancestor config) is
    required to catch cross-file duplication — jscpd only compares fragments
    within the files it is given. Only reports when duplication exceeds
    JSCPD_THRESHOLD percent; below that `output` is empty so the hook stays
    quiet. `output` is the parsed jscpd-report.json (structured duplicates
    list) when available, since agents parse structured data far more
    reliably than the console reporter's text table.

    A `.jscpd.json` (or `.config/jscpd.json`) at the scan root is passed via
    `--config`: its `ignore` is merged into the built-in ignores, and its
    `threshold`/`minLines` win over JSCPD_THRESHOLD/JSCPD_MIN_LINES.
    """
    scan_root = os.environ.get("CLAUDE_PROJECT_DIR", project_root)
    report_dir = tmp_project_dir(project_root, "jscpd-reports") / tag
    ensure_dir(report_dir)
    cmd = shlex.join(
        [
            *_jscpd_config_args(scan_root, logger, tag),
            "--output",
            str(report_dir),
            scan_root,
        ]
    )
    # why: jscpd auto-discovers a config in its cwd; running at the scan root
    # keeps a subproject config from applying only when a per-language hook ran.
    logger.debug("[%s] Executing: %s (cwd=%s)", tag, cmd, scan_root)
    result = run_command_cwd(cmd, cwd=scan_root, timeout=LINT_TIMEOUT_S)
    logger.debug("[%s] jscpd result: success=%s", tag, result["success"])

    report_path = report_dir / "jscpd-report.json"
    output: Any = result.get("output", "")
    report = read_file(report_path)
    if report:
        try:
            output = json.loads(report)
        except json.JSONDecodeError:
            logger.warning("[%s] Failed to parse jscpd report at %s", tag, report_path)

    if isinstance(output, dict) and "duplicates" in output:
        output = _filter_jscpd_duplicates(output, resolved, scan_root)

    no_matches = isinstance(output, dict) and not output.get("duplicates")
    if result["success"] or no_matches:
        return {"success": True, "output": "", "error": "", "installed": True}

    logger.warning("[%s] jscpd found issues in %s:\n%s", tag, resolved, output)
    output = truncate_large_output(output, "jscpd")

    return {
        "success": False,
        "output": output,
        "error": result.get("error", ""),
        "installed": True,
    }


def resolve_lint_files(
    file_paths: list[str], exts: set[str], logger: logging.Logger
) -> list[Path]:
    """Resolve paths, keeping existing files whose suffix is in `exts`.

    Args:
        file_paths: Paths as received from a hook payload or the orchestrator.
        exts: Lowercase suffixes the calling language module lints.
        logger: Logger of the calling module.

    Returns:
        list[Path]: Resolved paths that exist and have a lintable suffix.
    """
    kept: list[Path] = []
    for file_path in file_paths:
        resolved = Path(file_path).resolve()
        if not resolved.exists():
            logger.debug("File %s does not exist, skipping.", resolved)
        elif resolved.suffix.lower() not in exts:
            logger.debug("File %s not lintable here, skipping.", resolved)
        else:
            kept.append(resolved)
    return kept


def run_lint_hook_main(
    tag: str, logger: logging.Logger, maybe_run_lint: Callable[[str | None], dict]
) -> None:
    """Shared PostToolUse hook entrypoint: read stdin, run lint checks, emit output."""
    max_stdin = 1024 * 1024  # 1 MB
    stdin_data = ""
    with contextlib.suppress(OSError):
        stdin_data = sys.stdin.read(max_stdin)

    output_data = stdin_data
    try:
        data = json.loads(stdin_data)
        tool_input = get_by_key(data, "tool_input")
        file_path = get_by_key(tool_input, "file_path") if tool_input else None
        logger.debug("[%s] Received file_path: %s", tag, file_path)
        lint_results = maybe_run_lint(file_path)
        output_data = emit_lint_output(stdin_data, lint_results, logger)
    except (json.JSONDecodeError, AttributeError):
        pass

    sys.stdout.write(output_data)
    sys.exit(0)


def minify_json(data: Any) -> str:  # noqa: ANN401 - any JSON-serializable value
    """Serialize with no extra whitespace (compact separators)."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def recv_line(conn: socket.socket) -> bytes:
    """Read from a unix socket until a trailing newline or EOF.

    Args:
        conn: Connected unix socket to read from.

    Returns:
        The raw bytes read, empty when the peer sent nothing.
    """
    data = b""
    while not data.endswith(b"\n"):
        chunk = conn.recv(4096)
        if not chunk:
            break
        data += chunk
    return data


def recv_json_line(conn: socket.socket) -> dict:
    """Read newline-delimited JSON from a unix socket connection.

    Shared by embedding-daemon clients (skill_activation.py, context7_search.py):
    reads chunks until a trailing newline or EOF, then parses the buffer as JSON.

    Args:
        conn: Connected unix socket to read from.

    Returns:
        dict: The parsed JSON response.
    """
    return json.loads(recv_line(conn).decode())


def get_daemon_socket_path() -> str:
    """Return the per-project unix socket path for the embedding daemon.

    Returns:
        str: Absolute path to the daemon's unix socket.
    """
    return f"/tmp/embedding-daemon-{get_project_name()}.sock"  # noqa: S108 hook temp socket path, per-project isolation


def is_daemon_running(sock_path: str) -> bool:
    """Return True if a socket connection to the daemon succeeds.

    Args:
        sock_path: Path to the daemon's unix socket.

    Returns:
        bool: True if the socket accepts a connection, False otherwise.
    """
    try:
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.connect(sock_path)
        conn.close()
        return True
    except (ConnectionRefusedError, FileNotFoundError, OSError):
        return False


def start_daemon(daemon_script: Path, sock_path: str) -> None:
    """Spawn the embedding daemon as a detached background process.

    Args:
        daemon_script: Path to the daemon script to run.
        sock_path: Path to the daemon's unix socket, used only for logging.
    """
    # why: daemon must outlive this hook process (detached, start_new_session)
    subprocess.Popen(  # noqa: S603 controlled daemon script path via daemon_script arg
        [sys.executable, str(daemon_script)],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    log(f"Daemon started — socket={sock_path}")


def wait_for_daemon(sock_path: str, timeout: int) -> bool:
    """Poll until the daemon socket accepts connections or timeout elapses.

    Args:
        sock_path: Path to the daemon's unix socket.
        timeout: Max seconds to poll before giving up.

    Returns:
        bool: True if the daemon became reachable, False on timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_daemon_running(sock_path):
            return True
        time.sleep(0.2)
    return False


def encode_via_daemon(
    text: str, daemon_script: Path, daemon_start_timeout: int
) -> np.ndarray | None:
    """Request an embedding vector for text from the daemon, starting it if needed.

    Args:
        text: Text to embed.
        daemon_script: Path to the daemon script to run if not already up.
        daemon_start_timeout: Max seconds to wait for the daemon to come up.

    Returns:
        np.ndarray | None: The embedding vector, or None on failure.
    """
    sock_path = get_daemon_socket_path()
    if not is_daemon_running(sock_path):
        log("Daemon not running — starting")
        start_daemon(daemon_script, sock_path)
        if not wait_for_daemon(sock_path, daemon_start_timeout):
            log("Daemon failed to start within timeout")
            return None
    try:
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.connect(sock_path)
        conn.sendall((json.dumps({"text": text}) + "\n").encode())
        response = recv_json_line(conn)
        conn.close()
        if "error" in response:
            log(f"Daemon error: {response['error']}")
            return None
        return np.array(response["vector"], dtype=np.float32)
    except Exception as e:
        log(f"Daemon communication failed: {e}")
        return None


_MULTI_SPACE_RE = re.compile(r" {2,}")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_CELL_RE = re.compile(r"^:?-+:?$")


def minify_markdown(text: str) -> str:
    """Collapse blank-line runs, trailing whitespace, and inner padding in prose.

    Covers table/column alignment and tree-style spacing. LLMs read
    tokens, not columns, so visual alignment costs tokens for nothing.
    Leading indentation is preserved everywhere (meaningful in code).
    """
    lines = text.splitlines()
    out: list[str] = []
    in_code_fence = False
    for raw_line in lines:
        line = raw_line.rstrip()
        if line.lstrip().startswith("```"):
            in_code_fence = not in_code_fence
            out.append(line)
            continue
        if not in_code_fence and _TABLE_ROW_RE.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(_TABLE_SEP_CELL_RE.match(c) for c in cells):
                # Header separator row: alignment markers only, no padding needed.
                cells = [
                    c[0] + "-" + c[-1] if c[0] == ":" or c[-1] == ":" else "-"
                    for c in cells
                ]
            line = "|" + "|".join(cells) + "|"
        else:
            stripped = line.lstrip(" ")
            indent = line[: len(line) - len(stripped)]
            line = indent + _MULTI_SPACE_RE.sub(" ", stripped)
        if line == "" and out and out[-1] == "":
            continue
        out.append(line)
    return "\n".join(out).strip()


def emit_lint_output(
    stdin_data: str, lint_results: dict, logger: logging.Logger
) -> str:
    """Build the hook stdout payload, wrapping lint_results if any check ran."""
    if any(lint_results.values()):
        output = minify_json(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": minify_json(lint_results),
                }
            }
        )
        logger.debug(f"[additionalContext]: {output}")
        return output
    return stdin_data


def escape_regexp(value: str) -> str:
    """Escape value for use as a literal fragment in a regex pattern."""
    return re.escape(value)


# ---------------------------------------------------------------------------
# AST-based code info (tree-sitter)
# ---------------------------------------------------------------------------

_EXT_TO_TS_LANG = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "javascript",
    ".go": "go",
}

_DEF_NODE_TYPES = {
    "function_definition",  # python
    "class_definition",  # python
    "function_declaration",  # ts/js/go
    "class_declaration",  # ts/js
    "type_declaration",  # go (type X struct/interface)
    "method_declaration",  # go
}

_IMPORT_NODE_TYPES = {
    "import_statement",  # python, ts/js
    "import_from_statement",  # python
    "import_declaration",  # go
}

_STRING_NODE_TYPES = {"string", "interpreted_string_literal", "string_fragment"}

_ts_parser_cache: dict[str, Any] = {}


def _get_ts_parser(lang: str) -> Any:  # noqa: ANN401 - tree_sitter.Parser, lazily imported
    if lang in _ts_parser_cache:
        return _ts_parser_cache[lang]
    try:
        from tree_sitter_language_pack import (  # type: ignore[import-not-found]
            get_parser,
        )

        parser = get_parser(lang)
    except Exception:
        parser = None
    _ts_parser_cache[lang] = parser
    return parser


def _collect_defs(node: Any, out: list[str]) -> None:  # noqa: ANN401 - tree_sitter.Node
    if node.type in _DEF_NODE_TYPES:
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            out.append(name_node.text.decode("utf-8", errors="ignore"))
    for child in node.children:
        _collect_defs(child, out)


def _collect_import_strings(node: Any, out: list[str]) -> None:  # noqa: ANN401 - tree_sitter.Node
    if node.type in _STRING_NODE_TYPES and node.type != "string_fragment":
        text = node.text.decode("utf-8", errors="ignore").strip("\"'")
        if text:
            out.append(text)
        return  # don't descend into string internals
    for child in node.children:
        _collect_import_strings(child, out)


def _collect_dotted_names(node: Any, out: list[str]) -> None:  # noqa: ANN401 - tree_sitter.Node
    if node.type == "dotted_name":
        out.append(node.text.decode("utf-8", errors="ignore"))
        return  # don't descend into a dotted_name's own identifier/./ children
    for child in node.children:
        _collect_dotted_names(child, out)


def _collect_imports(node: Any, out: list[str]) -> None:  # noqa: ANN401 - tree_sitter.Node
    if node.type == "import_from_statement":
        # python: from <dotted_name> import ... — first dotted_name is the module
        module = node.child_by_field_name("module_name")
        if module is not None:
            out.append(module.text.decode("utf-8", errors="ignore"))
        return
    if node.type == "import_statement":
        # python: import a, b.c as d — dotted_name may be wrapped in aliased_import
        _collect_dotted_names(node, out)
        _collect_import_strings(node, out)  # ts/js string-based imports
        return
    if node.type == "import_declaration":  # go
        _collect_import_strings(node, out)
        return
    for child in node.children:
        _collect_imports(child, out)


def extract_code_info(content: str, file_path: str) -> dict[str, list[str]]:
    """Extract top-level def/class names and imported module paths via tree-sitter.

    Tolerates partial/invalid syntax (tree-sitter parses incrementally and
    still yields well-formed sibling nodes around an error); returns empty
    lists on unsupported extension or any parse failure.
    """
    empty: dict[str, list[str]] = {"defs": [], "imports": []}

    lang = _EXT_TO_TS_LANG.get(Path(file_path).suffix)
    if not lang or not content.strip():
        return empty

    parser = _get_ts_parser(lang)
    if parser is None:
        return empty

    try:
        tree = parser.parse(content.encode("utf-8", errors="ignore"))
    except Exception:
        return empty

    defs: list[str] = []
    imports: list[str] = []
    try:
        _collect_defs(tree.root_node, defs)
        _collect_imports(tree.root_node, imports)
    except Exception:
        return empty

    return {"defs": _dedupe(defs), "imports": _dedupe(imports)}


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def enclosing_def_name(content: str, file_path: str, offset: int) -> str | None:
    """Name of the innermost def/class node whose byte range contains `offset`."""
    lang = _EXT_TO_TS_LANG.get(Path(file_path).suffix)
    if not lang:
        return None
    parser = _get_ts_parser(lang)
    if parser is None:
        return None

    try:
        tree = parser.parse(content.encode("utf-8", errors="ignore"))
    except Exception:
        return None

    byte_offset = len(content[:offset].encode("utf-8", errors="ignore"))
    node = tree.root_node.descendant_for_byte_range(byte_offset, byte_offset)
    while node is not None:
        if node.type in _DEF_NODE_TYPES:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                return name_node.text.decode("utf-8", errors="ignore")
        node = node.parent
    return None


class _SessionIdFilter(logging.Filter):  # pylint: disable=too-few-public-methods
    """Inject the short Claude Code session id as record.session_id."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.session_id = get_session_id_short(
            os.environ.get("CLAUDE_CODE_SESSION_ID", "")
        )
        return True


# invariant: one log dir for every hook, statusline and alias, independent of
# CLAUDE_CONFIG_DIR (issue #137); shell writers spell the same literal path.
HOOK_LOGS_DIR = Path.home() / ".cache" / "claude" / "logs"


def get_hooks_logger(
    name: str = "Hooks",
    log_file: str = str(HOOK_LOGS_DIR / "hooks.log"),
) -> logging.Logger:
    """Return a DEBUG-level logger writing to log_file."""
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(session_id)s]-[%(levelname)s]-[%(name)s]: %(message)s"
        )
    )
    file_handler.addFilter(_SessionIdFilter())
    logger.addHandler(file_handler)
    return logger


def normalize_key(key: str) -> str:
    """Normalize a key for comparison.

    - camelCase / PascalCase → snake_case
    - remove separadores inconsistentes
    - lower case.
    """
    # camelCase → snake_case
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", key)
    s2 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1)

    # normaliza separadores e case
    return s2.replace("-", "_").lower()


def get_by_key(data: Mapping[str, Any], target_key: str) -> Any | None:  # noqa: ANN401 - value shape varies with source key
    """Busca valor independente do formato da chave.

    Ex:
        tool_input, toolInput, ToolInput, TOOL_INPUT → todos equivalentes.
    """
    target_norm = normalize_key(target_key)

    for k, v in data.items():
        if normalize_key(k) == target_norm:
            return v

    return None


def project_dir(payload: Mapping[str, Any]) -> str:
    """Root dir for hook logic (config/index scans, rag-rat calls, etc).

    Prefer $CLAUDE_PROJECT_DIR over payload cwd: the agent can `cd` mid-session,
    changing cwd, while CLAUDE_PROJECT_DIR stays pinned to the project root.
    """
    return os.environ.get("CLAUDE_PROJECT_DIR") or get_by_key(payload, "cwd") or "."


def is_within_project(file_path: str, payload: Mapping[str, Any]) -> bool:
    """True if `file_path` resolves inside the project root (see `project_dir`)."""
    root = project_dir(payload)
    if root == ".":
        return False
    try:
        Path(file_path).resolve().relative_to(Path(root).resolve())
    except ValueError:
        return False
    return True


def load_md_write_target(logger: logging.Logger) -> tuple[dict, str] | None:
    """Read a PreToolUse write/edit payload from stdin, gated to in-project .md writes.

    Returns (payload, file_path), or None if stdin isn't valid JSON, the target
    isn't a .md file, or it falls outside the project root.
    """
    try:
        payload = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, EOFError) as e:
        logger.debug("Failed to parse JSON: %s", e)
        return None

    tool_input = get_by_key(payload, "tool_input") or {}
    file_path = get_by_key(tool_input, "file_path") or ""

    if not file_path.endswith(".md"):
        return None
    if not is_within_project(file_path, payload):
        return None
    return payload, file_path


MAX_QUERY_TEXT_CHARS = 250


def extract_query_text(payload: Mapping[str, Any]) -> str | None:
    """Return text to embed/search for, truncated to MAX_QUERY_TEXT_CHARS.

    Comes from either a UserPromptSubmit payload ("prompt") or a
    PostToolUse payload for AskUserQuestion (question + selected
    answers from "tool_response").
    """
    prompt = get_by_key(payload, "prompt")
    if prompt:
        return prompt[:MAX_QUERY_TEXT_CHARS]

    tool_name = get_by_key(payload, "tool_name")
    if tool_name != "AskUserQuestion":
        return None

    tool_response = get_by_key(payload, "tool_response") or {}
    answers = get_by_key(tool_response, "answers") or {}
    if not answers:
        return None

    text = " ".join(f"{q} {a}" for q, a in answers.items())
    return text[:MAX_QUERY_TEXT_CHARS]


def read_hook_query_text(log: logging.Logger) -> str | None:
    """Parse the hook's stdin JSON and return its query text, or None."""
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError) as e:
        log.debug("Failed to parse stdin JSON: %s", e)
        return None
    return extract_query_text(payload)


# ---------------------------------------------------------------------------
# Inlined resolver helpers (ported from resolve_formatter.js)
# ---------------------------------------------------------------------------
# Module-level caches (mirrors the JS per-process Maps)
_project_root_cache: dict[str, str] = {}
_formatter_cache: dict[str, str | None] = {}
_bin_cache: dict[str, dict | None] = {}
_BIOME_CONFIGS = ["biome.json", "biome.jsonc"]

_PRETTIER_CONFIGS = [
    ".prettierrc",
    ".prettierrc.json",
    ".prettierrc.js",
    ".prettierrc.cjs",
    ".prettierrc.mjs",
    ".prettierrc.yml",
    ".prettierrc.yaml",
    ".prettierrc.toml",
    "prettier.config.js",
    "prettier.config.cjs",
    "prettier.config.mjs",
]
_PROJECT_ROOT_MARKERS = [
    "package.json",
    "pyproject.toml",
    "setup.py",
    "go.mod",
    ".git",
    *_BIOME_CONFIGS,
    *_PRETTIER_CONFIGS,
]
_WIN_CMD_SHIMS = {
    "npx": "npx.cmd",
    "pnpm": "pnpm.cmd",
    "yarn": "yarn.cmd",
    "bunx": "bunx.cmd",
}
_FORMATTER_PACKAGES = {
    "biome": {"bin_name": "biome", "pkg_name": "@biomejs/biome"},
    "prettier": {"bin_name": "prettier", "pkg_name": "prettier"},
}


def find_project_root(start_dir: str) -> str:
    """Walk up from start_dir to the nearest directory with a project-root marker.

    A marker is package.json or a formatter config. Returns start_dir as a
    fallback when no marker exists above it.
    """
    if start_dir in _project_root_cache:
        return _project_root_cache[start_dir]

    directory = Path(start_dir).resolve()
    while True:
        for marker in _PROJECT_ROOT_MARKERS:
            if (directory / marker).exists():
                _project_root_cache[start_dir] = str(directory)
                return str(directory)
        parent = directory.parent
        if parent == directory:
            break
        directory = parent

    _project_root_cache[start_dir] = start_dir
    return start_dir


def jest_installed(project_root: str) -> bool:
    """Check if jest binary exists in project's node_modules."""
    return (Path(project_root) / "node_modules" / ".bin" / "jest").exists()


def tmp_project_dir(project_root: str, namespace: str) -> Path:
    """Per-project scratch dir under the OS tmp dir, keyed by project path hash."""
    key = hashlib.sha1(project_root.encode()).hexdigest()[:12]  # noqa: S324 - id, not security
    tmp_dir = Path(tempfile.gettempdir()) / namespace / key
    tmp_dir.mkdir(parents=True, exist_ok=True)
    return tmp_dir


def tlc_session_path(project_root: str, session_id: str) -> Path:
    """Path of the tlc harness handoff-session file for a Claude Code session."""
    return (
        Path(project_root)
        / ".tlc/harness/state/handoff-sessions"
        / f"claude-{session_id}.json"
    )


def get_turn_base_sha(project_root: str, session_id: str) -> str | None:
    """SHA HEAD had when the session's current turn started, else None.

    Prefers the tlc harness handoff-session file; falls back to the pin
    written by turn_base_sha.py when tlc is not in use.
    """
    if not session_id:
        return None
    tlc_path = tlc_session_path(project_root, session_id)
    try:
        sha = json.loads(tlc_path.read_text(encoding="utf-8"))["slice"]["turn_base_sha"]
        if sha:
            return str(sha)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    pin = (
        tmp_project_dir(project_root, "turn-base-sha")
        / f"{get_session_id_short(session_id)}.txt"
    )
    try:
        return pin.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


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


def turn_start_marker(project_root: str, session_id: str) -> Path:
    """Per-session file holding the turn's start time (turn_base_sha.py).

    The value is the starttime of the UserPromptSubmit hook process, read the
    same way as listener start times (parse_starttime), so both sides use one
    kernel clock even where LXCFS virtualizes /proc/uptime.
    """
    return (
        tmp_project_dir(project_root, "turn-start")
        / f"{get_session_id_short(session_id)}.txt"
    )


def _inode_to_listen_port() -> dict[str, int]:
    """Map socket inode -> listening TCP port from /proc/net/tcp{,6}."""
    inode_to_port = {}
    for proto in ("tcp", "tcp6"):
        try:
            with open(f"/proc/net/{proto}", encoding="utf-8") as f:
                next(f, None)  # why: first line is the column header
                for line in f:
                    parts = line.split()
                    # invariant: state 0A is TCP_LISTEN
                    if len(parts) < 10 or parts[3] != "0A":
                        continue
                    port = int(parts[1].split(":")[1], 16)
                    inode_to_port[parts[9]] = port
        except (OSError, ValueError):
            continue
    return inode_to_port


def _pid_listen_inodes(pid: str, inode_to_port: Mapping[str, int]) -> set[str]:
    """Listening socket inodes a pid holds open, read from /proc/<pid>/fd."""
    fd_dir = f"/proc/{pid}/fd"
    try:
        fds = os.listdir(fd_dir)
    except OSError:
        return set()
    inodes = set()
    for fd in fds:
        try:
            target = os.readlink(os.path.join(fd_dir, fd))
        except OSError:
            continue
        if target.startswith("socket:[") and target[8:-1] in inode_to_port:
            inodes.add(target[8:-1])
    return inodes


def _pid_ports_from_fds(pid: str, inode_to_port: Mapping[str, int]) -> set[int]:
    """Listening ports a pid holds open via its /proc fd inodes."""
    return {inode_to_port[i] for i in _pid_listen_inodes(pid, inode_to_port)}


def _proc_pids() -> list[str]:
    """Numeric entries of /proc."""
    return [p for p in os.listdir("/proc") if p.isdigit()]


def _listen_ports_by_pid() -> dict[str, set[int]]:
    """Map pid -> listening ports for every pid visible to the current user.

    ponytail: reads the global tables once and maps sockets to pids via a
    /proc/[pid]/fd inode scan. Only pids owned by the current user are visible.
    """
    inode_to_port = _inode_to_listen_port()
    if not inode_to_port:
        return {}
    by_pid = {p: _pid_ports_from_fds(p, inode_to_port) for p in _proc_pids()}
    return {p: ports for p, ports in by_pid.items() if ports}


def listen_inodes_by_pid() -> dict[str, set[str]]:
    """Map pid -> listening socket inodes it holds, for every visible pid, any cwd."""
    if not os.path.isdir("/proc/self"):
        return {}
    inode_to_port = _inode_to_listen_port()
    if not inode_to_port:
        return {}
    by_pid = {p: _pid_listen_inodes(p, inode_to_port) for p in _proc_pids()}
    return {p: inodes for p, inodes in by_pid.items() if inodes}


def _pid_cwd(pid: str) -> str:
    """Resolved working directory of a pid."""
    return os.path.realpath(f"/proc/{pid}/cwd")


def _pid_cmdline(pid: str) -> str:
    """Command line of a pid, args joined by spaces, "?" when unreadable."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\x00", b" ").decode(errors="replace").strip()
    except OSError:
        return "?"


def project_listeners(root: str) -> list[tuple[int, list[int], str]]:
    """(pid, sorted ports, cmdline) of TCP listeners whose cwd is `root` or under it.

    Sorted by pid. Empty when /proc is unavailable (non-Linux).
    """
    if not os.path.isdir("/proc/self"):
        return []
    real_root = os.path.realpath(root)
    rows = []
    for pid, ports in _listen_ports_by_pid().items():
        try:
            pcwd = _pid_cwd(pid)
        except OSError:
            continue
        if pcwd != real_root and not pcwd.startswith(real_root + os.sep):
            continue
        rows.append((int(pid), sorted(ports), _pid_cmdline(pid)))
    rows.sort()
    return rows


def read_loop_count(project_root: str, namespace: str, key: str) -> int:
    """Current stop-loop count for key under namespace, 0 if absent/invalid."""
    path = tmp_project_dir(project_root, namespace) / f"{key}.txt"
    if not path.exists():
        return 0
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except ValueError:
        return 0


def bump_loop_count(project_root: str, namespace: str, key: str, count: int) -> None:
    """Persist the incremented stop-loop count for key under namespace."""
    path = tmp_project_dir(project_root, namespace) / f"{key}.txt"
    path.write_text(str(count), encoding="utf-8")


def _coverage_pct(covered: int, total: int) -> float:
    if total == 0:
        return 100
    return round((covered / total) * 10000) / 100


def _coverage_line_hits(file_coverage: dict) -> dict:
    """Collapse statement hits onto their starting line (istanbul's 'lines' metric)."""
    statement_map = file_coverage.get("statementMap", {})
    statement_hits = file_coverage.get("s", {})
    line_hits: dict[int, int] = {}
    for stmt_id, loc in statement_map.items():
        line = loc["start"]["line"]
        hits = statement_hits.get(stmt_id, 0)
        line_hits[line] = max(line_hits.get(line, 0), hits)
    return line_hits


def _coverage_file_summary(file_coverage: dict) -> dict:
    line_hits = _coverage_line_hits(file_coverage)
    lines_total = len(line_hits)
    lines_covered = sum(1 for hits in line_hits.values() if hits > 0)

    statement_hits = file_coverage.get("s", {})
    statements_total = len(statement_hits)
    statements_covered = sum(1 for hits in statement_hits.values() if hits > 0)

    fn_hits = file_coverage.get("f", {})
    functions_total = len(fn_hits)
    functions_covered = sum(1 for hits in fn_hits.values() if hits > 0)

    branch_hits = file_coverage.get("b", {})
    branches_total = sum(len(counts) for counts in branch_hits.values())
    branches_covered = sum(
        sum(1 for hit in counts if hit > 0) for counts in branch_hits.values()
    )

    return {
        "lines": {
            "total": lines_total,
            "covered": lines_covered,
            "skipped": 0,
            "pct": _coverage_pct(lines_covered, lines_total),
        },
        "statements": {
            "total": statements_total,
            "covered": statements_covered,
            "skipped": 0,
            "pct": _coverage_pct(statements_covered, statements_total),
        },
        "functions": {
            "total": functions_total,
            "covered": functions_covered,
            "skipped": 0,
            "pct": _coverage_pct(functions_covered, functions_total),
        },
        "branches": {
            "total": branches_total,
            "covered": branches_covered,
            "skipped": 0,
            "pct": _coverage_pct(branches_covered, branches_total),
        },
    }


def build_coverage_summary(merged_final: dict) -> dict:
    """Compute Istanbul coverage-summary.json shape from a coverage-final.json dict."""
    summary = {}
    totals = {
        "lines": [0, 0],
        "statements": [0, 0],
        "functions": [0, 0],
        "branches": [0, 0],
    }
    for file_path, file_coverage in merged_final.items():
        file_summary = _coverage_file_summary(file_coverage)
        summary[file_path] = file_summary
        for metric, (total, covered) in totals.items():
            totals[metric] = [
                total + file_summary[metric]["total"],
                covered + file_summary[metric]["covered"],
            ]

    summary["total"] = {
        metric: {
            "total": total,
            "covered": covered,
            "skipped": 0,
            "pct": _coverage_pct(covered, total),
        }
        for metric, (total, covered) in totals.items()
    }
    return summary


def find_last_coverage_dir(project_root: str) -> str:
    """Return existing coverage dir if present, else default 'coverage'."""
    default_dir = Path(project_root) / "coverage"
    if default_dir.exists():
        return str(default_dir)
    for candidate in Path(project_root).glob("**/coverage-final.json"):
        return str(candidate.parent)
    return str(default_dir)


def spawn_background(cmd: str, cwd: str, log_path: Path) -> None:
    """Detach a shell command so it survives after the calling process exits."""
    with open(log_path, "ab") as log_file:
        subprocess.Popen(  # noqa: S603
            ["nohup", "bash", "-c", cmd],  # noqa: S607 - nohup resolved via PATH
            cwd=cwd,
            stdout=log_file,
            stderr=log_file,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )


def lock_path_for(tmp_dir: Path, rel_path: str) -> Path:
    """Lockfile path for a given project-relative file, under tmp_dir/locks."""
    key = hashlib.sha1(rel_path.encode()).hexdigest()[:16]  # noqa: S324 - id, not security
    return tmp_dir / "locks" / f"{key}.lock"


def acquire_lock(lock_file: Path) -> bool:
    """Create lock_file if absent or its owning PID is dead.

    Returns True if acquired.
    """
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    if lock_file.exists():
        try:
            pid = int(lock_file.read_text().strip())
            os.kill(pid, 0)
            return False  # owner still alive
        except (ValueError, OSError):
            pass  # stale lock, PID dead or unreadable
    lock_file.write_text(str(os.getpid()))
    return True


def release_lock(lock_file: Path) -> None:
    """Remove lock_file, ignoring errors if it's already gone."""
    with contextlib.suppress(OSError):
        lock_file.unlink()


def detect_formatter(project_root: str, logger: logging.Logger) -> str | None:
    """Detect the formatter configured in the project.

    Biome takes priority over Prettier. Returns 'biome', 'prettier', or None.
    """
    if project_root in _formatter_cache:
        cached = _formatter_cache[project_root]
        logger.debug("[detect_formatter] Cache hit for %s: %s", project_root, cached)
        return cached

    root = Path(project_root)
    logger.debug(
        "[detect_formatter] Detecting formatter for %s with root %s", project_root, root
    )

    # Biome config files take top priority
    for cfg in _BIOME_CONFIGS:
        if (root / cfg).exists():
            _formatter_cache[project_root] = "biome"
            logger.debug(
                "[detect_formatter] Detected Biome config for %s: %s", project_root, cfg
            )
            return "biome"

    # package.json "prettier" key before standalone config files
    pkg_path = root / "package.json"
    logger.debug("[detect_formatter] Checking for package.json at %s", pkg_path)
    if pkg_path.exists():
        try:
            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            if "prettier" in pkg:
                _formatter_cache[project_root] = "prettier"
                logger.debug(
                    "[detect_formatter] Detected Prettier config in package.json"
                    " for %s",
                    project_root,
                )
                return "prettier"
        except (json.JSONDecodeError, OSError):
            pass  # Malformed package.json — continue to file-based detection

    for cfg in _PRETTIER_CONFIGS:
        if (root / cfg).exists():
            _formatter_cache[project_root] = "prettier"
            logger.debug(
                "[detect_formatter] Detected Prettier config file for %s: %s",
                project_root,
                cfg,
            )
            return "prettier"

    _formatter_cache[project_root] = None
    logger.debug("[detect_formatter] No formatter detected for %s", project_root)
    return None


def _get_runner_from_package_manager(project_root: str) -> dict:
    """Resolve the runner binary and prefix args for the configured package manager.

    Respects the CLAUDE_PACKAGE_MANAGER env var; falls back to npx.
    """
    is_win = sys.platform == "win32"

    # Honour explicit override first, then inspect package.json packageManager
    exec_cmd = os.environ.get("CLAUDE_PACKAGE_MANAGER", "").strip()
    if not exec_cmd:
        pkg_path = Path(project_root) / "package.json"
        if pkg_path.exists():
            try:
                pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
                pm_field = pkg.get("packageManager", "")  # e.g. "pnpm@9.0.0"
                if pm_field:
                    pm_name = pm_field.split("@")[0].strip()
                    exec_cmd = {
                        "pnpm": "pnpm dlx",
                        "yarn": "yarn dlx",
                        "bun": "bunx",
                    }.get(pm_name, "npx")
            except (json.JSONDecodeError, OSError):
                pass

    if not exec_cmd:
        exec_cmd = "npx"

    parts = exec_cmd.split()
    raw_bin = parts[0] if parts else "npx"
    prefix = parts[1:] if len(parts) > 1 else []

    bin_ = _WIN_CMD_SHIMS.get(raw_bin, raw_bin) if is_win else raw_bin
    return {"bin": bin_, "prefix": prefix}


def resolve_formatter_bin(
    project_root: str, formatter: str, logger: logging.Logger
) -> dict | None:
    """Resolve the formatter binary, preferring node_modules/.bin over the exec command.

    Returns {"bin": str, "prefix": list[str]} or None.
    """
    cache_key = f"{project_root}:{formatter}"
    if cache_key in _bin_cache:
        cached = _bin_cache[cache_key]
        logger.debug("[resolve_formatter_bin] Cache hit for %s: %s", cache_key, cached)
        return cached

    pkg = _FORMATTER_PACKAGES.get(formatter)
    if not pkg:
        logger.debug(
            "[resolve_formatter_bin] No package info for formatter '%s'", formatter
        )
        _bin_cache[cache_key] = None
        return None

    is_win = sys.platform == "win32"
    bin_name = pkg["bin_name"] + (".cmd" if is_win else "")
    local_bin = Path(project_root) / "node_modules" / ".bin" / bin_name

    if local_bin.exists():
        result = {"bin": str(local_bin), "prefix": []}
        _bin_cache[cache_key] = result
        logger.debug(
            "[resolve_formatter_bin] Found local binary for %s at %s",
            formatter,
            local_bin,
        )
        return result

    runner = _get_runner_from_package_manager(project_root)
    result = {"bin": runner["bin"], "prefix": [*runner["prefix"], pkg["pkg_name"]]}
    _bin_cache[cache_key] = result
    logger.debug(
        "[resolve_formatter_bin] Using package manager runner for %s: %s",
        formatter,
        result,
    )
    return result


# ---------------------------------------------------------------------------
# rag-rat MCP (raw JSON-RPC over stdio)
# ---------------------------------------------------------------------------


def is_rag_rat_available(cwd: str) -> bool:
    """Return True if the rag-rat binary and a rag-rat.toml exist for cwd."""
    return shutil.which("rag-rat") is not None and (Path(cwd) / "rag-rat.toml").exists()


def _mcp_stdio_send(proc: subprocess.Popen, msg: dict) -> None:
    """Write one JSON-RPC message to proc's stdin, newline-terminated."""
    assert proc.stdin is not None  # noqa: S101 - invariant: proc opened with stdin=PIPE
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()


def _mcp_stdio_recv(proc: subprocess.Popen, timeout: int, server_label: str) -> dict:
    """Read and parse one JSON-RPC response line from proc's stdout."""
    import select

    assert proc.stdout is not None  # noqa: S101 - invariant: proc opened with stdout=PIPE
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    if not ready:
        raise TimeoutError(f"no response from {server_label}")
    line = proc.stdout.readline()
    if not line:
        stderr = proc.stderr.read()[:500] if proc.stderr else ""
        raise EOFError(f"{server_label} closed: {stderr}")
    return json.loads(line)


# why: mirrors call_rag_rat_tool's params plus command/client_name for backend reuse
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def _call_mcp_tool_stdio(
    command: list[str],
    client_name: str,
    tool_name: str,
    arguments: dict,
    cwd: str,
    logger: logging.Logger,
    timeout: int = 15,
) -> str | None:
    """Call one MCP tool via a throwaway stdio subprocess.

    Shared by `call_rag_rat_tool` and `call_cbm_tool`: both servers speak
    plain MCP JSON-RPC over stdio, so only the spawn command and client name
    differ. Returns the first content block's text, or None on any failure.
    """
    server_label = command[0]
    try:
        proc = subprocess.Popen(  # noqa: S603 - args resolved via PATH by design
            command,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
    except OSError as e:
        logger.warning(f"Failed to spawn {server_label}: {e}")
        return None

    try:
        _mcp_stdio_send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": client_name, "version": "0.0.1"},
                },
            },
        )
        _mcp_stdio_recv(proc, timeout, server_label)

        _mcp_stdio_send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})

        _mcp_stdio_send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            },
        )
        resp = _mcp_stdio_recv(proc, timeout, server_label)
    except (TimeoutError, EOFError, json.JSONDecodeError) as e:
        logger.warning(f"{server_label} {tool_name} call failed: {e}")
        return None
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()

    if "error" in resp:
        logger.debug(f"{server_label} {tool_name} error: {resp['error']}")
        return None
    content = resp.get("result", {}).get("content", [])
    return content[0]["text"] if content else None


def call_rag_rat_tool(
    tool_name: str,
    arguments: dict,
    cwd: str,
    logger: logging.Logger,
    timeout: int = 15,
) -> str | None:
    """Call one rag-rat MCP tool via a throwaway `rag-rat mcp` subprocess.

    Returns the first content block's text, or None on any failure.
    """
    return _call_mcp_tool_stdio(
        ["rag-rat", "mcp"], "hooks", tool_name, arguments, cwd, logger, timeout
    )


# ---------------------------------------------------------------------------
# codebase-memory-mcp (raw JSON-RPC over stdio) — language fallback for repos
# or file extensions rag-rat has no target_bindings for. See rag-rat.toml.
# ---------------------------------------------------------------------------

RAG_RAT_LANGS = {".py", ".md"}  # mirrors rag-rat.toml [target_bindings]

_cbm_project_cache: dict[str, str | None] = {}


def is_cbm_available(cwd: str) -> bool:  # noqa: ARG001 - cwd kept for symmetry with is_rag_rat_available
    """Return True if the codebase-memory-mcp binary is on PATH."""
    return shutil.which("codebase-memory-mcp") is not None


def call_cbm_tool(
    tool_name: str,
    arguments: dict,
    cwd: str,
    logger: logging.Logger,
    timeout: int = 15,
) -> str | None:
    """Call one codebase-memory-mcp tool via a throwaway subprocess.

    Returns the first content block's text, or None on any failure.
    """
    return _call_mcp_tool_stdio(
        ["codebase-memory-mcp"], "hooks", tool_name, arguments, cwd, logger, timeout
    )


def resolve_cbm_project(cwd: str, logger: logging.Logger) -> str | None:
    """Resolve the codebase-memory-mcp project name indexed for `cwd`.

    Project names are assigned at index time (see scripts/claude.install.sh)
    and don't necessarily match the repo's directory name, so this matches
    `list_projects`' `root_path` against `cwd` instead of guessing. Cached
    per-process (per cwd) since it doesn't change within one hook run.
    """
    resolved = str(Path(cwd).resolve())
    if resolved in _cbm_project_cache:
        return _cbm_project_cache[resolved]

    text = call_cbm_tool("list_projects", {"format": "json"}, cwd, logger)
    name = None
    if text:
        try:
            projects = json.loads(text).get("projects") or []
        except json.JSONDecodeError:
            projects = []
        for project in projects:
            if str(Path(project.get("root_path", "")).resolve()) == resolved:
                name = project.get("name")
                break

    _cbm_project_cache[resolved] = name
    return name


def pick_repo_intel_backend(file_path: str, cwd: str) -> str | None:
    """Pick which repo-intelligence MCP backend to query for `file_path`.

    rag-rat is authoritative for languages it has target_bindings for in
    this repo (python, markdown); codebase-memory-mcp (162 languages via
    tree-sitter) is the fallback for everything else. Returns "rag-rat",
    "cbm", or None if neither is available.
    """
    ext = Path(file_path).suffix.lower()
    if ext in RAG_RAT_LANGS and is_rag_rat_available(cwd):
        return "rag-rat"
    if is_cbm_available(cwd):
        return "cbm"
    return None


def rgb_to_ansi(r: int, g: int, b: int) -> str:
    """Return the ANSI 24-bit foreground color escape sequence for r,g,b."""
    return f"\033[38;2;{r};{g};{b}m"


_JSON_KEY_COLOR = "\033[36m"
_JSON_VALUE_COLOR = "\033[32m"
_JSON_RESET = "\033[0m"


def colorize_json(payload: Any, indent: int = 0) -> str:  # noqa: ANN401 - any JSON value
    """Dump JSON with ANSI-colored keys and values (recursive, no regex)."""
    pad = "  " * indent
    child_pad = "  " * (indent + 1)

    if isinstance(payload, dict):
        if not payload:
            return "{}"
        items = []
        for key, value in payload.items():
            key_str = f"{_JSON_KEY_COLOR}{json.dumps(key)}{_JSON_RESET}"
            value_str = colorize_json(value, indent + 1)
            items.append(f"{child_pad}{key_str}: {value_str}")
        return "{\n" + ",\n".join(items) + "\n" + pad + "}"

    if isinstance(payload, list):
        if not payload:
            return "[]"
        items = [f"{child_pad}{colorize_json(v, indent + 1)}" for v in payload]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"

    return f"{_JSON_VALUE_COLOR}{json.dumps(payload)}{_JSON_RESET}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def detect_skill(text: str) -> str | None:
    """Return skill name referenced in text via /skill-name, if any."""
    match = re.search(r"(?<!\S)/([a-zA-Z0-9_-]+)(?!\S)", text)
    return match.group(1) if match else None


_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*\n?", re.DOTALL)


def resolve_command_text(text: str, project_dir: Path) -> str | None:
    """Resolve a /command invocation to its embeddable body, or None.

    If text matches commands/<name>.md, returns the file's body
    (frontmatter stripped) as embeddable text. Else None.

    Raw slash-command tokens (e.g. "/create-commit.prompt") embed poorly —
    they read as a filename, not the instruction the command actually runs —
    so callers should embed the resolved body instead of the raw prompt.
    """
    match = re.match(r"(?<!\S)/([a-zA-Z0-9_.-]+)(?!\S)", text)
    if not match:
        return None
    name = match.group(1)
    commands_dir = project_dir / "commands"
    for candidate in (commands_dir / f"{name}.md", commands_dir / f"{name}"):
        if candidate.is_file():
            content = read_file(candidate)
            if content is None:
                return None
            return _FRONTMATTER_RE.sub("", content, count=1).strip() or None
    return None


# find's -exec ... ; terminator uses a bare/escaped semicolon that is NOT a
# shell command separator — splitting there truncates the -exec argument list
# (and any protected target inside it), silently defeating a targets scan.
EXEC_TERMINATOR_RE = re.compile(r"(-exec\b(?:(?!\\;|;).)*?)(\\;|;)", re.DOTALL)


def strip_heredocs(command: str) -> str:
    """Strip heredoc bodies, leaving just the <<DELIM marker.

    Prevents heredoc content lines (which may legitimately mention protected
    filenames as text, e.g. a doc example) from being treated as sub-commands
    once split_on_operators() cuts on newlines.
    """
    lines = command.split("\n")
    result = []
    heredoc_delim = None
    i = 0

    while i < len(lines):
        if heredoc_delim is not None:
            if lines[i].strip() == heredoc_delim:
                heredoc_delim = None
            i += 1
            continue

        m = re.search(r"<<-?\s*['\"]?(\w+)['\"]?", lines[i])
        if m:
            heredoc_delim = m.group(1)

        result.append(lines[i])
        i += 1

    return "\n".join(result)


def _demo_truncate_large_output() -> None:
    """Self-check for truncate_large_output. Run: python3 utils.py."""
    small = "ok"
    assert truncate_large_output(small, "demo") == small  # noqa: S101 - self-check, not prod code

    big = "x" * (OUTPUT_TRUNCATE_THRESHOLD + 1)
    result = truncate_large_output(big, "demo")
    assert isinstance(result, dict) and result["truncated"] is True  # noqa: S101
    saved = Path(result["full_output_path"])
    assert saved.read_text(encoding="utf-8") == big  # noqa: S101
    saved.unlink()


def split_on_operators(command: str, protect_exec: bool = False) -> list[str]:
    """Split a shell command string on &&, ||, ;, |, and newlines.

    Quote- and $()-depth-aware (a `;` inside a quoted string or a subshell is
    not a split point), unlike a plain regex split. Heredoc bodies are stripped
    and backslash-newline continuations collapsed before parsing.

    protect_exec=True additionally shields `find -exec ... ;` terminators from
    being treated as command separators.
    """
    if protect_exec:
        # \x00 sentinel: never appears in shell text, safe stand-in for the
        # protected ';' until restored at the end.
        command = EXEC_TERMINATOR_RE.sub(lambda m: m.group(1) + "\x00", command)
    command = strip_heredocs(command)
    command = command.replace("\\\n", " ")

    segments = []
    current = []
    i = 0
    in_single_quote = False
    in_double_quote = False
    paren_depth = 0

    while i < len(command):
        ch = command[i]

        # Backslash escaping (not inside single quotes, where \ is literal)
        if ch == "\\" and not in_single_quote and i + 1 < len(command):
            current.append(ch)
            current.append(command[i + 1])
            i += 2
            continue

        if ch == "'" and not in_double_quote and paren_depth == 0:
            in_single_quote = not in_single_quote
            current.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single_quote and paren_depth == 0:
            in_double_quote = not in_double_quote
            current.append(ch)
            i += 1
            continue

        if in_single_quote or in_double_quote:
            current.append(ch)
            i += 1
            continue

        # $() subshell depth — consume $( as a single token
        if ch == "$" and i + 1 < len(command) and command[i + 1] == "(":
            paren_depth += 1
            current.append("$")
            current.append("(")
            i += 2
            continue
        if ch == "(" and paren_depth > 0:
            paren_depth += 1
            current.append(ch)
            i += 1
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            current.append(ch)
            i += 1
            continue

        if paren_depth > 0:
            current.append(ch)
            i += 1
            continue

        # Split on operators at top level
        if ch == "&" and i + 1 < len(command) and command[i + 1] == "&":
            segments.append("".join(current))
            current = []
            i += 2
            continue
        if ch == "|" and i + 1 < len(command) and command[i + 1] == "|":
            segments.append("".join(current))
            current = []
            i += 2
            continue
        if ch in (";", "|", "\n"):
            segments.append("".join(current))
            current = []
            i += 1
            continue

        current.append(ch)
        i += 1

    segments.append("".join(current))
    return [s.replace("\x00", ";").strip() for s in segments if s.strip()]


# why: hooks run under a short timeout that also pays for interpreter startup.
DECISION_TIMEOUT_SECONDS = 5
CLEF_API_URL = (
    "https://api.cloudflare.com/client/v4/accounts/{account}"
    "/ai/run/@cf/cloudflare/{model}"
)


def _decide_with_clef(state: Any, questions: dict[str, Any]) -> dict[str, Any]:  # noqa: ANN401 - any JSON value
    """Answer typed questions through Cloudflare's hosted Clef models."""
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not account or not token:
        return {"error": "Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN"}
    model = os.environ.get("CLEF_MODEL", "").strip().lower() or "clef"
    request = urllib.request.Request(  # noqa: S310 - fixed https URL
        CLEF_API_URL.format(account=account, model=model),
        data=json.dumps(
            {"model": model, "state": state, "questions": questions}
        ).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            # why: Cloudflare's edge may reject the default Python-urllib agent.
            "User-Agent": "aipp-hooks",
        },
    )
    try:
        with urllib.request.urlopen(  # noqa: S310 - fixed https URL
            request, timeout=DECISION_TIMEOUT_SECONDS
        ) as response:
            body = json.load(response)
    except (OSError, ValueError) as e:
        return {"error": str(e).replace(token, "[redacted]")}
    if body.get("success") is not True:
        return {"error": str(body.get("errors")).replace(token, "[redacted]")}
    return body.get("result") or {}


DECISION_BACKENDS: dict[str, Callable[[Any, dict[str, Any]], dict[str, Any]]] = {
    "clef": _decide_with_clef,
}
DECISION_CACHE_DIR = Path.home() / ".cache" / "decision-cache"
DECISION_CACHE_TTL_SECONDS = 30 * 24 * 60 * 60


def decide(state: Any, questions: dict[str, Any]) -> dict[str, Any]:  # noqa: ANN401 - any JSON value
    """Ask typed questions about a state using the configured backend.

    Backends live in DECISION_BACKENDS, DECISION_BACKEND selects one, and every
    backend honors this same contract, so callers never change.

    Args:
        state: context the questions are about (text, object or list).
        questions: map of question id to ``{"type": "choice"|"score"|"noul", ...}``.

    Returns:
        dict: ``{"answers": {id: answer}, ...}`` or ``{"error": message}``.
            It never raises, because a hook must survive a failing backend.
    """
    name = os.environ.get("DECISION_BACKEND", "").strip().lower() or "clef"
    backend = DECISION_BACKENDS.get(name)
    if backend is None:
        return {"error": f"Unknown decision backend {name!r}"}
    try:
        return backend(state, questions)
    except Exception as e:
        return {"error": f"Decision backend {name!r} failed: {e}"}


def hashed_cache_path(cache_dir: Path, key: str) -> Path:
    """Map an arbitrary key to a JSON cache file under cache_dir."""
    digest = hashlib.sha1(key.encode()).hexdigest()  # noqa: S324 - cache key, not security
    return cache_dir / f"{digest}.json"


def read_cached_json(path: Path, ttl_seconds: float) -> Any:  # noqa: ANN401 - any JSON value
    """Return the JSON stored at path, or None when missing, expired or corrupt."""
    try:
        if time.time() - path.stat().st_mtime > ttl_seconds:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_cached_json(path: Path, value: Any) -> None:  # noqa: ANN401 - any JSON value
    """Store value at path as JSON, ignoring filesystem failures."""
    # why: a cache that cannot be written must never cost a hook its result.
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")


def _decision_cache_path(state: Any, question_id: str, instructions: str) -> Path:  # noqa: ANN401 - any JSON value
    """Locate the cached answer for everything that shapes a decision."""
    key = json.dumps(
        [
            os.environ.get("DECISION_BACKEND", ""),
            os.environ.get("CLEF_MODEL", ""),
            question_id,
            instructions,
            state,
        ],
        default=str,
    )
    # invariant: only a hash reaches the disk, so prompts are never persisted.
    return DECISION_CACHE_DIR / f"{hashlib.sha256(key.encode()).hexdigest()}.json"


def decide_yes(
    state: Any,  # noqa: ANN401 - any JSON value
    question_id: str,
    instructions: str,
    threshold: float = 0.5,
) -> bool:
    """Ask one yes/no question about a state, failing open.

    Answers are cached on disk, so a repeated state costs no backend call.
    Failures are not: the next attempt must reach the backend again.

    Args:
        state: context the question is about.
        question_id: id of the question in the backend's answer.
        instructions: the statement the backend judges.
        threshold: lowest probability that counts as yes.

    Returns:
        bool: the decision, or True when no decision is available, so an
            unconfigured or failing backend leaves the hook's plain behavior.
    """
    log = get_hooks_logger("Decision")
    cache_path = _decision_cache_path(state, question_id, instructions)
    cached = read_cached_json(cache_path, DECISION_CACHE_TTL_SECONDS)
    if cached is not None:
        log.debug("%s: cached noul=%s threshold=%s", question_id, cached, threshold)
        return cached >= threshold
    question = {"type": "noul", "instructions": instructions}
    started = time.monotonic()
    result = decide(state, {question_id: question})
    elapsed = time.monotonic() - started
    noul = result.get("answers", {}).get(question_id, {}).get("noul")
    if noul is None:
        log.debug("%s: unavailable after %.2fs: %s", question_id, elapsed, result)
        return True
    log.debug(
        "%s: noul=%s threshold=%s elapsed=%.2fs", question_id, noul, threshold, elapsed
    )
    write_cached_json(cache_path, noul)
    return noul >= threshold


def emit_additional_context(event: str, context: str, logger: logging.Logger) -> None:
    """Print the hook output that injects context for an event.

    Args:
        event: hook event name.
        context: text to inject.
        logger: the calling hook's logger.
    """
    output = {
        "hookSpecificOutput": {"hookEventName": event, "additionalContext": context}
    }
    text = json.dumps(output, ensure_ascii=False)
    logger.debug("[additionalContext]: %s", text)
    print(text)  # noqa: T201 - hook stdout protocol


def emit_pretooluse_decision(
    decision: str, reason: str, logger: logging.Logger
) -> None:
    """Print a PreToolUse permission decision (allow, ask or deny).

    Args:
        decision: permissionDecision value.
        reason: permissionDecisionReason shown to the agent or user.
        logger: the calling hook's logger.
    """
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }
    text = json.dumps(output, ensure_ascii=False)
    logger.debug("[%s]: %s", decision, text)
    print(text)  # noqa: T201 - hook stdout protocol


if __name__ == "__main__":
    _demo_truncate_large_output()
