#!/usr/bin/python3
"""Run tests related to changed files in the working tree; exit 1 if any fail.

Standalone entry for harness `grind.testCommand` / lefthook. Sibling of
lint_changed.py: same changed-file discovery, same `--staged` / `--session` /
`--ignore` flags. JS/TS goes to the local jest or vitest, Python to the pytest
of the project's venv, Go to `go test`. When a language has no runner or no
related test, it says so on stderr and does not fail.
"""

from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).parent))
from go_related_tests import has_go_module, related_packages
from lint_changed import (
    DEFAULT_IGNORE,
    _changed_paths,
    _ignore_globs,
    _is_ignored,
)
from python_related_tests import (
    has_pytest,
    pytest_command,
    related_tests,
)
from utils import minify_json, run_command_cwd, truncate_large_output

MAX_FILES = 50
TIMEOUT_S = 600
_JS_EXTS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
# runner bin in node_modules/.bin -> command prefix; first installed wins.
# why: `related` mode maps changed sources to the tests that import them,
# so only affected tests run.
_RUNNERS = {
    "jest": "--findRelatedTests --passWithNoTests --bail",
    "vitest": "related --run --passWithNoTests",
}

# hazard: git exports these to hooks; tests that call git in a temporary repo
# would write to the index of the commit in progress instead.
_CLEAN_ENV = "env -u GIT_DIR -u GIT_INDEX_FILE -u GIT_WORK_TREE -u GIT_PREFIX"


def _installed_runner(root: str) -> str | None:
    """First of _RUNNERS present in root's node_modules/.bin, else None."""
    return next(
        (r for r in _RUNNERS if (Path(root) / "node_modules" / ".bin" / r).exists()),
        None,
    )


def _notice(reason: str) -> None:
    """Say on stderr that a check ran no test."""
    # why: exit 0 alone reads as "tests passed" in the gate log
    print(
        f"test_changed: no test was run ({reason}); run this project's tests yourself.",
        file=sys.stderr,
    )


def _failure(cmd: str, root: str, tool: str) -> dict:
    """Run cmd; return {tool: output} when it fails, else empty."""
    result = run_command_cwd(f"{_CLEAN_ENV} {cmd}", cwd=root, timeout=TIMEOUT_S)
    if result["success"]:
        return {}
    # why: the main report goes first, so truncation keeps it: stdout for pytest,
    # stderr for jest/vitest and for Go's compile errors.
    first, second = ("output", "error") if tool == "pytest" else ("error", "output")
    output = "\n".join(filter(None, [result[first], result[second]]))
    return {tool: truncate_large_output(output, tool)}


def _js_failures(root: str, files: list[str]) -> dict:
    """Failures of the jest/vitest tests related to changed JS/TS files."""
    runner = _installed_runner(root)
    if runner is None:
        _notice("no jest or vitest in node_modules")
        return {}
    args = shlex.join(files[:MAX_FILES])
    cmd = f"node_modules/.bin/{runner} {_RUNNERS[runner]} {args}"
    return _failure(cmd, root, runner)


def _python_failures(root: str, files: list[str], ignore: list[str]) -> dict:
    """Failures of the pytest tests related to changed Python files."""
    if not has_pytest(root):
        _notice("no pytest in .venv or venv")
        return {}
    tests = related_tests(root, files, ignore)
    if len(tests) > MAX_FILES:
        print(
            f"test_changed: running the {MAX_FILES} closest of {len(tests)} "
            "related Python test files.",
            file=sys.stderr,
        )
    cmd = pytest_command(root, tests[:MAX_FILES])
    if cmd is None:
        _notice("no related Python test found")
        return {}
    return _failure(cmd, root, "pytest")


def _go_failures(root: str, files: list[str]) -> dict:
    """Failures of the Go tests that depend on changed Go files."""
    if not has_go_module(root):
        _notice("no go.mod in the project root, or go not installed")
        return {}
    try:
        packages = related_packages(root, files)
    except RuntimeError as exc:
        _notice(f"go list failed: {exc}")
        return {}
    if not packages:
        _notice("no related Go test found")
        return {}
    return _failure(f"go test {shlex.join(packages)}", root, "go")


def main() -> int:
    """Run tests related to changed files and print failures as JSON.

    Returns:
        int: 1 if any related test fails, else 0.
    """
    argv = sys.argv[1:]
    root = str(Path.cwd())
    if not (_installed_runner(root) or has_pytest(root) or has_go_module(root)):
        _notice(
            "no jest or vitest in node_modules, no pytest in .venv or venv, "
            "no Go module"
        )
        return 0
    ignore = [*DEFAULT_IGNORE, *_ignore_globs(argv)]
    files = sorted(
        p
        for p in _changed_paths(root, argv)
        if (Path(root) / p).is_file() and not _is_ignored(p, ignore)
    )
    js_files = [p for p in files if Path(p).suffix in _JS_EXTS]
    py_files = [p for p in files if Path(p).suffix == ".py"]
    go_files = [p for p in files if Path(p).suffix == ".go"]
    failures: dict = {}
    if js_files:
        failures.update(_js_failures(root, js_files))
    if py_files:
        failures.update(_python_failures(root, py_files, ignore))
    if go_files:
        failures.update(_go_failures(root, go_files))
    if not failures:
        return 0
    print(minify_json(failures))
    return 1


if __name__ == "__main__":
    sys.exit(main())
