#!/usr/bin/python3
"""Pick the pytest tests related to changed Python files, for test_changed.py.

Needs nothing from the target project but pytest in its venv: dependents are
found by reading imports.
"""

import ast
from collections import defaultdict
from fnmatch import fnmatch
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).parent))
from lint_changed import _is_ignored
from python_lint import _venv_tool_bin
from utils import run_command_cwd


def _is_test(path: str) -> bool:
    """Whether pytest collects this file under its default naming."""
    name = Path(path).name
    return fnmatch(name, "test_*.py") or fnmatch(name, "*_test.py")


def _module_parts(path: str) -> tuple[str, ...]:
    """Dotted-name parts of a file; a package is named by its directory."""
    parts = Path(path).with_suffix("").parts
    return parts[:-1] if parts[-1] == "__init__" else parts


def _imported_modules(root: str, path: str) -> set[str]:
    """Dotted names a file may import, parent packages included."""
    try:
        tree = ast.parse((Path(root) / path).read_bytes())
    # why: absurdly nested (generated) code exhausts the parser's stack
    except (OSError, SyntaxError, ValueError, RecursionError, MemoryError):
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            package = Path(path).parent.parts
            anchor = package[: len(package) - node.level + 1] if node.level else ()
            base = ".".join([*anchor, *filter(None, [node.module])])
            names.add(base)
            # why: `from pkg import x` may name a submodule or an attribute
            names.update(f"{base}.{alias.name}".lstrip(".") for alias in node.names)
    return {
        ".".join(parts[:end])
        for parts in (name.split(".") for name in names if name)
        for end in range(1, len(parts) + 1)
    }


def _importers(root: str, files: list[str]) -> dict[str, set[str]]:
    """Map each file to the files importing it."""
    # why: source roots (src/, pythonpath) vary per project, so a file answers
    # to every suffix of its path. Same-named modules may select extra tests,
    # never miss one.
    by_name = defaultdict(set)
    for path in files:
        parts = _module_parts(path)
        for start in range(len(parts)):
            by_name[".".join(parts[start:])].add(path)
    importers = defaultdict(set)
    for path in files:
        for name in _imported_modules(root, path):
            for target in by_name.get(name, ()):
                importers[target].add(path)
    return importers


def related_tests(root: str, changed: list[str], ignore: list[str]) -> list[str]:
    """Test files reached from the changed files, nearest first.

    Args:
        root: Project directory the paths are relative to.
        changed: Changed `.py` paths.
        ignore: Globs of paths left out of the search.

    Returns:
        list[str]: Test paths related by import, by name or by conftest scope.
    """
    listed = run_command_cwd(
        "git -c core.quotePath=false ls-files --cached --others --exclude-standard"
        " -- '*.py'",
        cwd=root,
    )
    files = sorted(
        path
        for path in set(listed["output"].splitlines())
        if (Path(root) / path).is_file() and not _is_ignored(path, ignore)
    )
    importers = _importers(root, files)
    stems = {Path(path).stem for path in changed}
    named = {f"test_{stem}" for stem in stems} | {f"{stem}_test" for stem in stems}
    # invariant: `queue` is ordered by distance, so a capped selection keeps
    # the closest tests; the dict dedupes, which also ends import cycles.
    queue = dict.fromkeys([*changed, *(p for p in files if Path(p).stem in named)])
    pending = list(queue)
    for path in pending:
        reached = set(importers[path])
        if Path(path).name == "conftest.py":
            scope = Path(path).parent
            reached.update(
                p for p in files if _is_test(p) and Path(p).is_relative_to(scope)
            )
        new = sorted(reached - queue.keys())
        queue.update(dict.fromkeys(new))
        pending.extend(new)
    return [path for path in queue if _is_test(path)]


def has_pytest(root: str) -> bool:
    """Whether the project's own venv has pytest.

    Args:
        root: Project directory holding the venv.

    Returns:
        bool: True when `.venv` or `venv` carries a pytest binary.
    """
    # hazard: `uv run --project <toolkit>` puts the toolkit's pytest on PATH;
    # it lacks the project's dependencies, so PATH is never consulted.
    return _venv_tool_bin("pytest", root) is not None


def _has_package(root: str, package: str) -> bool:
    """Whether the venv that provides pytest also holds `package`."""
    pytest_bin = _venv_tool_bin("pytest", root)
    if pytest_bin is None:
        return False
    venv = pytest_bin.parent.parent
    return any(venv.glob(f"lib/python*/site-packages/{package}"))


def pytest_command(root: str, tests: list[str]) -> str | None:
    """Shell command running the related tests with the project's pytest.

    Args:
        root: Project directory holding the venv.
        tests: Selected test files.

    Returns:
        str | None: The command, or None without pytest or anything to run.
    """
    pytest_bin = _venv_tool_bin("pytest", root)
    if pytest_bin is None or not tests:
        return None
    # why: `python -m pytest` also puts the project root on sys.path, which
    # projects without a pythonpath setting rely on.
    args = [str(pytest_bin.with_name("python")), "-m", "pytest", "-q"]
    if _has_package(root, "pytest_cov"):
        # why: a --cov-fail-under in the project's config fails on any subset
        args.append("--no-cov")
    args += ["--", *tests]
    # why: exit code 5 means no test was collected, which is not a failure
    return f"{shlex.join(args)} || [ $? -eq 5 ]"
