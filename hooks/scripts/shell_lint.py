"""Shell lint checks for the batch orchestrator (lint_changed.py).

Runs shellcheck on shell scripts (.sh, .bash).
- Skips if shellcheck is not installed
- Reports issues as shellcheck's json1 structure

Cross-platform (Windows, macOS, Linux).
"""

from pathlib import Path
import shlex
import shutil
from typing import Any

from utils import (
    LINT_TIMEOUT_S,
    find_project_root,
    get_hooks_logger,
    parse_json_output,
    resolve_lint_files,
    run_command_cwd,
    run_jscpd,
    truncate_large_output,
)

logger = get_hooks_logger("ShellLint")

_SHELL_EXTS = {".sh", ".bash"}


def _exec(bin_: str, args: list[str], cwd: str | None = None) -> dict:
    """Wrapper for tool invocations."""
    return run_command_cwd(shlex.join([bin_, *args]), cwd=cwd, timeout=LINT_TIMEOUT_S)


def _run_shellcheck(resolved: list[Path], project_root: str) -> dict:
    """Run shellcheck once over `resolved`. Returns {success, output, error}."""
    if not shutil.which("shellcheck"):
        logger.debug("shellcheck not installed, skipping %d files", len(resolved))
        return {"success": True, "output": "", "error": "", "installed": False}

    result = _exec(
        "shellcheck", ["--format=json1", *map(str, resolved)], cwd=project_root
    )
    parsed = parse_json_output(
        result.get("output", ""), "ShellLint", "shellcheck", logger
    )
    if not result["success"]:
        logger.warning("shellcheck found issues:\n%s", parsed)
    return {
        "success": result["success"],
        "output": truncate_large_output(parsed, "shellcheck"),
        "error": result.get("error", ""),
        "installed": True,
    }


def maybe_run_shell_lint(
    file_paths: list[str], jscpd: bool = True
) -> dict[str, dict[str, Any] | None]:
    """Run shellcheck and jscpd checks for shell scripts.

    Args:
        file_paths: Paths of the edited files, all under one project root.
        jscpd: Run the duplication check; the batch orchestrator runs it once
            itself and passes False.

    Returns:
        Dict with shellcheck and jscpd results.
    """
    result: dict[str, dict[str, Any] | None] = {"shellcheck": None, "jscpd": None}
    resolved = resolve_lint_files(file_paths, _SHELL_EXTS, logger)
    if not resolved:
        return result

    project_root = find_project_root(str(resolved[0].parent))
    result["shellcheck"] = _run_shellcheck(resolved, project_root)
    if jscpd:
        result["jscpd"] = run_jscpd(resolved, project_root, logger, "ShellLint")
    return result
