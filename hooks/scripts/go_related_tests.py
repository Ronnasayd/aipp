#!/usr/bin/python3
"""Pick the Go packages whose tests depend on changed files, for test_changed.py."""

from pathlib import Path
import shlex
import shutil
import sys

sys.path.insert(0, str(Path(__file__).parent))
from utils import run_command_cwd

# why: a first run may download the module's dependencies
_LIST_TIMEOUT_S = 120
_LIST_FORMAT = '{{.ImportPath}}|{{.Dir}}|{{join .Deps ","}}'


def has_go_module(root: str) -> bool:
    """Whether root is a Go module and the go command is available.

    Args:
        root: Project directory.

    Returns:
        bool: True when Go tests can run from root.
    """
    return (Path(root) / "go.mod").is_file() and shutil.which("go") is not None


def related_packages(root: str, changed: list[str]) -> list[str]:
    """Packages whose test binary contains a package holding a changed file.

    Args:
        root: Module directory the paths are relative to.
        changed: Changed `.go` paths.

    Returns:
        list[str]: Import paths, in `go list` order.

    Raises:
        RuntimeError: go cannot list the module's packages.
    """
    # why: -test lists each test binary as "<package>.test" with every
    # transitive dependency; -e keeps going when a package does not compile.
    listed = run_command_cwd(
        shlex.join(["go", "list", "-e", "-test", "-f", _LIST_FORMAT, "./..."]),
        cwd=root,
        timeout=_LIST_TIMEOUT_S,
    )
    if not listed["success"]:
        raise RuntimeError(listed["error"])
    changed_dirs = {(Path(root) / path).resolve().parent for path in changed}
    touched = set()
    binaries = {}
    for line in listed["output"].splitlines():
        name, rest = line.split("|", 1)
        directory, deps = rest.rsplit("|", 1)
        package = name.removesuffix(".test")
        if package != name:
            binaries[package] = set(deps.split(","))
        elif Path(directory).resolve() in changed_dirs:
            # why: a package rebuilt for a test is listed, and depended on, as
            # "pkg [pkg.test]"; it shares the directory, so both names match.
            touched.add(name)
    return [package for package, deps in binaries.items() if deps & touched]
