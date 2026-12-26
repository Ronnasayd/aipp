#!/usr/bin/python3
"""Lint every changed file in the working tree; exit 1 if any fails.

Standalone entry for harness `grind.lintCommand`: no hook payload on stdin,
no loop counter (the harness owns it). `--session` reads the turn-base SHA
via utils.get_turn_base_sha.
"""

from collections.abc import Callable
from fnmatch import fnmatch
import os
from pathlib import Path
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).parent))
from golang_lint import maybe_run_golang_lint
from md_path_refs_check import lost_refs
from php_lint import maybe_run_php_lint
from python_lint import maybe_run_python_lint
from shell_lint import maybe_run_shell_lint
from typescript_lint import maybe_run_typescript_lint
from utils import (
    find_project_root,
    get_hooks_logger,
    get_turn_base_sha,
    minify_json,
    run_command_cwd,
    run_jscpd,
)

logger = get_hooks_logger("LintChanged")
# why: git escapes non-ASCII paths by default, and an escaped path matches no file.
_GIT = "git -c core.quotePath=false"
# Always skipped; `--ignore GLOB` adds to these.
DEFAULT_IGNORE = (
    "legacy/**",
    "node_modules/**",
    "vendor/**",
)
_LINT_DISPATCH: dict[str, Callable[..., dict]] = {
    ".py": maybe_run_python_lint,
    ".ts": maybe_run_typescript_lint,
    ".tsx": maybe_run_typescript_lint,
    ".go": maybe_run_golang_lint,
    ".php": maybe_run_php_lint,
    ".sh": maybe_run_shell_lint,
    ".bash": maybe_run_shell_lint,
}


def _porcelain_paths(project_root: str) -> set[str]:
    """Paths from `git status --porcelain`, relative to project_root."""
    result = run_command_cwd(f"{_GIT} status --porcelain", cwd=project_root)
    if not result["success"]:
        return set()
    paths = set()
    for line in result["output"].splitlines():
        if len(line) < 4:
            continue
        # invariant: porcelain lines are "XY path" (renames "XY old -> new").
        # hazard: run_command_cwd strips output, so a first line " M path"
        # arrives as "M path" with no separator at index 2.
        entry = line[3:] if line[2] == " " else line[2:]
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1]
        paths.add(entry.strip('"'))
    return paths


def _staged_paths(project_root: str) -> set[str]:
    """Paths staged for commit (added/copied/modified), relative to project_root."""
    result = run_command_cwd(
        f"{_GIT} diff --cached --name-only --diff-filter=ACM", cwd=project_root
    )
    if not result["success"]:
        return set()
    return {line.strip() for line in result["output"].splitlines() if line.strip()}


def _session_paths(project_root: str) -> set[str] | None:
    """Paths changed since the turn-base SHA (commits, worktree, untracked).

    Session id comes from $CLAUDE_CODE_SESSION_ID. Returns None when no
    turn-base SHA is pinned, so the caller can fall back to porcelain.
    """
    base = get_turn_base_sha(project_root, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))
    if not base:
        return None
    return _paths_since(project_root, base)


def _paths_since(project_root: str, base: str) -> set[str] | None:
    """Paths changed since `base` (commits, worktree, untracked).

    Returns None when `git diff` fails (e.g. unknown ref).
    """
    diff = run_command_cwd(
        f"{_GIT} diff --name-only --diff-filter=d {shlex.quote(base)}", cwd=project_root
    )
    if not diff["success"]:
        return None
    untracked = run_command_cwd(
        f"{_GIT} ls-files --others --exclude-standard", cwd=project_root
    )
    lines = diff["output"].splitlines() + untracked["output"].splitlines()
    return {line.strip() for line in lines if line.strip()}


def _git_text(project_root: str, spec: str) -> str:
    """Blob text for a `git show` spec (`REV:./path`), empty when absent."""
    result = subprocess.run(  # noqa: S603 - git subcommand, spec is an argument
        ["git", "show", spec],  # noqa: S607
        cwd=project_root,
        capture_output=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return result.stdout if result.returncode == 0 else ""


def _md_failures(project_root: str, files: list[str], argv: list[str]) -> dict:
    """Lost references each changed markdown adds over its base revision.

    Base is the `--base` ref, the turn-base SHA for `--session`, else HEAD.
    With `--staged` the
    staged blob is checked, since that is what the commit records.

    Args:
        project_root: Directory the changed paths are relative to.
        files: Changed `.md` paths relative to `project_root`.
        argv: CLI args carrying the selection flag.

    Returns:
        dict: `{"md_path_refs": result}` when any markdown fails, else empty.
    """
    base = _base_ref(argv) or "HEAD"
    if "--session" in argv:
        session_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
        base = get_turn_base_sha(project_root, session_id) or "HEAD"
    root = Path(project_root)
    problems = []
    for rel_path in files:
        if "--staged" in argv:
            text = _git_text(project_root, f":./{rel_path}")
        elif (root / rel_path).is_file():
            text = (root / rel_path).read_text(errors="ignore")
        else:
            continue
        lost = lost_refs(
            root, rel_path, text, _git_text(project_root, f"{base}:./{rel_path}")
        )
        if lost:
            problems.append(f"{rel_path} references files that are not pushed:")
            problems.extend(lost)
    if not problems:
        return {}
    return {
        "md_path_refs": {"success": False, "output": "\n".join(problems), "error": ""}
    }


def _base_ref(argv: list[str]) -> str | None:
    """Value of `--base REF` / `--base=REF`, or None when absent."""
    for i, arg in enumerate(argv):
        if arg == "--base":
            return argv[i + 1] if i + 1 < len(argv) else ""
        if arg.startswith("--base="):
            return arg.split("=", 1)[1]
    return None


def _changed_paths(project_root: str, argv: list[str]) -> set[str]:
    """Changed paths per selection flag: --base, --staged, --session, else porcelain."""
    base = _base_ref(argv)
    if base is not None:
        # why: a clean checkout has no dirty files, so only a diff against the PR base
        # finds what the PR changed; an empty or unknown ref must fail, not
        # lint nothing.
        if not base:
            raise SystemExit("lint_changed: --base needs a non-empty ref")
        paths = _paths_since(project_root, base)
        if paths is None:
            raise SystemExit(f"lint_changed: cannot diff against --base {base}")
        return paths
    if "--staged" in argv:
        return _staged_paths(project_root)
    if "--session" in argv:
        paths = _session_paths(project_root)
        if paths is not None:
            return paths
    return _porcelain_paths(project_root)


def _ignore_globs(argv: list[str]) -> list[str]:
    """Collect globs from repeatable `--ignore GLOB` / `--ignore=GLOB` args."""
    globs = []
    for i, arg in enumerate(argv):
        if arg == "--ignore" and i + 1 < len(argv):
            globs.append(argv[i + 1])
        elif arg.startswith("--ignore="):
            globs.append(arg.split("=", 1)[1])
    return globs


def _is_ignored(rel_path: str, globs: list[str]) -> bool:
    """Match rel_path to any glob; the leading "/" lets `**/dir/**` hit root dirs."""
    return any(fnmatch(rel_path, g) or fnmatch("/" + rel_path, g) for g in globs)


def _groups(
    project_root: str, files: list[str]
) -> dict[tuple[Callable[..., dict], str], list[str]]:
    """Group existing changed files by (lint dispatcher, project root).

    Args:
        project_root: Directory the changed paths are relative to.
        files: Changed paths relative to `project_root`.

    Returns:
        dict: (dispatcher, project root) -> absolute paths, in `files` order.
    """
    groups: dict[tuple[Callable[..., dict], str], list[str]] = {}
    for rel_path in files:
        path = Path(project_root) / rel_path
        # why: a deleted file has nothing to lint, and find_project_root must
        # never be asked about a directory that no longer exists.
        if not path.exists():
            continue
        key = (_LINT_DISPATCH[path.suffix], find_project_root(str(path.parent)))
        groups.setdefault(key, []).append(str(path))
    return groups


def _lint_failures(project_root: str, files: list[str]) -> dict:
    """Lint changed files in one batch per (language, project root).

    Args:
        project_root: Directory the changed paths are relative to.
        files: Changed paths relative to `project_root`.

    Returns:
        dict: `{tool: result}` when one project root has failures, else
        `{relative_root: {tool: result}}`; a jscpd failure is always keyed
        `jscpd` at the top level. Empty when everything passes.
    """
    groups = _groups(project_root, files)
    by_root: dict[str, dict[str, dict]] = {}
    for (maybe_run_lint, group_root), paths in groups.items():
        results = maybe_run_lint(paths, jscpd=False)
        by_root.setdefault(group_root, {}).update(
            {
                tool: res
                for tool, res in results.items()
                if res and not res.get("success", True)
            }
        )
    failed_roots = {root: tools for root, tools in by_root.items() if tools}

    failures: dict = {}
    if len(failed_roots) == 1:
        failures.update(next(iter(failed_roots.values())))
    else:
        failures.update(
            {os.path.relpath(root, project_root): t for root, t in failed_roots.items()}
        )

    changed = [Path(path).resolve() for paths in groups.values() for path in paths]
    if changed:
        jscpd = run_jscpd(changed, project_root, logger, "LintChanged")
        if not jscpd.get("success", True):
            failures["jscpd"] = jscpd
    return failures


def main() -> int:
    """Lint changed files under cwd and print failures as JSON.

    With `--staged` (lefthook pre-commit) only files staged for the commit are
    linted; with `--session` (tlc grind) every file changed since the turn-base
    SHA, including mid-turn commits; otherwise every file dirty in the working
    tree. `--base REF` (PR-base diff) lints every file changed since REF. Repeatable
    `--ignore GLOB` skips matching paths (e.g. `--ignore '**/unused/**'`).

    Returns:
        int: 1 if any file fails lint, else 0.
    """
    root = str(Path.cwd())
    changed = _changed_paths(root, sys.argv[1:])
    ignore = [*DEFAULT_IGNORE, *_ignore_globs(sys.argv[1:])]
    files = sorted(
        p
        for p in changed
        if Path(p).suffix in _LINT_DISPATCH and not _is_ignored(p, ignore)
    )
    failures = _lint_failures(root, files)
    md_files = sorted(
        p for p in changed if p.endswith(".md") and not _is_ignored(p, ignore)
    )
    failures.update(_md_failures(root, md_files, sys.argv[1:]))
    if failures:
        print(minify_json(failures))  # noqa: T201 - CLI output
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
