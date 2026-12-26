"""End-to-end tests for the Python side of test_changed.py, on throwaway repos."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import python_related_tests
import test_changed

if TYPE_CHECKING:
    from pathlib import Path

PASSING = "def test_ok():\n    assert True\n"
FAILING = "def test_bad():\n    assert False, 'boom'\n"


@pytest.fixture(name="repo")
def _repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Git repo, set as cwd, whose .venv is the environment running this test.

    Args:
        tmp_path: per-test temporary directory.
        monkeypatch: pytest monkeypatch fixture.

    Returns:
        Path: the repository root.
    """
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".gitignore").write_text(".venv\n__pycache__\n.pytest_cache\n")
    (root / ".venv").symlink_to(sys.prefix)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["test_changed.py"])
    return root


def _commit(root: Path) -> None:
    """Commit everything, so only later edits count as changed.

    Args:
        root: Repository directory.
    """
    identity = ["-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", *identity, "commit", "-qm", "x"], cwd=root, check=True)


def _write(root: Path, files: dict[str, str]) -> None:
    """Create files under root and stage them, so git lists each one by path.

    Args:
        root: Repository directory.
        files: Relative path to content.
    """
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)


def test_failing_related_test_blocks(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failure in a test importing the changed file exits 1 and is printed.

    Args:
        repo: throwaway repository.
        capsys: pytest output capture fixture.
    """
    _write(repo, {"mod.py": "X = 1\n", "test_a.py": "import mod\n" + FAILING})

    assert test_changed.main() == 1
    assert "boom" in json.dumps(json.loads(capsys.readouterr().out)["pytest"])


def test_passing_related_test_is_silent(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Related tests that pass exit 0 with no output.

    Args:
        repo: throwaway repository.
        capsys: pytest output capture fixture.
    """
    _write(repo, {"mod.py": "X = 1\n", "test_a.py": "import mod\n" + PASSING})

    assert test_changed.main() == 0
    assert capsys.readouterr() == ("", "")


def test_no_related_test_is_reported(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A change no test reaches passes, but says that nothing ran.

    Args:
        repo: throwaway repository.
        capsys: pytest output capture fixture.
    """
    _write(repo, {"mod.py": "X = 1\n"})

    assert test_changed.main() == 0
    assert "no related Python test" in capsys.readouterr().err


def test_file_without_collected_tests_passes(repo: Path) -> None:
    """Pytest's "no tests collected" exit code is not a failure.

    Args:
        repo: throwaway repository.
    """
    _write(repo, {"test_empty.py": "X = 1\n"})

    assert test_changed.main() == 0


def test_project_without_pytest_never_uses_the_one_on_path(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the project's own venv counts: PATH may hold the toolkit's pytest.

    Args:
        repo: throwaway repository.
        capsys: pytest output capture fixture.
    """
    (repo / ".venv").unlink()
    _write(repo, {"test_a.py": FAILING})

    assert test_changed.main() == 0
    assert "no pytest" in capsys.readouterr().err


def test_git_hook_environment_does_not_reach_tests(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git's hook variables would point the tests' own git calls at this repo.

    Args:
        repo: throwaway repository.
        monkeypatch: pytest monkeypatch fixture.
    """
    body = "import os\ndef test_env():\n    assert 'GIT_INDEX_FILE' not in os.environ\n"
    _write(repo, {"test_env.py": body})
    monkeypatch.setenv("GIT_INDEX_FILE", str(repo / ".git" / "index"))

    assert test_changed.main() == 0


def test_accented_file_name_is_not_skipped(repo: Path) -> None:
    """Git quotes non-ASCII paths by default, which would hide the file.

    Args:
        repo: throwaway repository.
    """
    _write(repo, {"test_ação.py": FAILING})

    assert test_changed.main() == 1


def test_stderr_noise_does_not_hide_the_failure(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pytest reports on stdout; anything on stderr is secondary.

    Args:
        repo: throwaway repository.
        capsys: pytest output capture fixture.
    """
    noise = (
        "import sys\ndef pytest_unconfigure():\n    print('noise', file=sys.stderr)\n"
    )
    _write(repo, {"conftest.py": noise, "test_a.py": FAILING})

    assert test_changed.main() == 1
    report = capsys.readouterr().out
    assert report.index("boom") < report.index("noise")


def test_selection_over_the_cap_keeps_the_closest_and_says_so(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The farther test is dropped, never silently.

    Args:
        repo: throwaway repository.
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest output capture fixture.
    """
    monkeypatch.setattr(test_changed, "MAX_FILES", 1)
    near = "import a\n" + PASSING
    _write(repo, {"a.py": "", "b.py": "import a\n", "test_z.py": near})
    _commit(repo)
    (repo / "a.py").write_text("X = 1\n")
    assert test_changed.main() == 0
    assert capsys.readouterr().err == ""

    _write(repo, {"test_far.py": "import b\n" + FAILING})
    _commit(repo)
    (repo / "a.py").write_text("X = 2\n")
    assert test_changed.main() == 0
    assert "1 closest of 2" in capsys.readouterr().err


def test_js_files_go_to_the_js_runner_up_to_the_cap(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A mixed project still runs jest, and its failure blocks.

    Args:
        repo: throwaway repository.
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest output capture fixture.
    """
    monkeypatch.setattr(test_changed, "MAX_FILES", 1)
    _write(repo, {"a.ts": "", "b.ts": "", "test_a.py": PASSING})
    jest = repo / "node_modules" / ".bin" / "jest"
    jest.parent.mkdir(parents=True)
    jest.write_text('#!/bin/sh\necho "ran $*" >&2\nexit 1\n')
    jest.chmod(0o755)

    assert test_changed.main() == 1
    output = json.loads(capsys.readouterr().out)
    assert output.keys() == {"jest"}
    assert "a.ts" in output["jest"]
    assert "b.ts" not in output["jest"]


@pytest.mark.parametrize("has_cov", [True, False])
def test_coverage_threshold_never_applies_to_a_subset(
    repo: Path, *, has_cov: bool
) -> None:
    """--no-cov is passed only where pytest-cov exists to understand it.

    Args:
        repo: throwaway repository.
        has_cov: whether the venv holds pytest-cov.
    """
    (repo / ".venv").unlink()
    (repo / ".venv/bin").mkdir(parents=True)
    (repo / ".venv/bin/pytest").touch()
    if has_cov:
        (repo / ".venv/lib/python3.12/site-packages/pytest_cov").mkdir(parents=True)

    command = python_related_tests.pytest_command(str(repo), ["test_a.py"])

    assert command is not None
    assert "test_a.py" in command
    assert ("--no-cov" in command) == has_cov


@pytest.mark.parametrize(
    ("files", "changed", "expected"),
    [
        pytest.param(
            {"a.py": "", "b.py": "import a", "test_b.py": "import b"},
            "a.py",
            ["test_b.py"],
            id="indirect",
        ),
        pytest.param(
            {"src/app/a.py": "", "tests/test_x.py": "from app import a"},
            "src/app/a.py",
            ["tests/test_x.py"],
            id="src-layout-from-package",
        ),
        pytest.param(
            {
                "app/a.py": "",
                "app/__init__.py": "from .a import f",
                "test_x.py": "import app",
            },
            "app/a.py",
            ["test_x.py"],
            id="relative-reexport",
        ),
        pytest.param(
            {"app/a.py": "", "app/sub/b.py": "from .. import a", "test_x.py": ""},
            "app/a.py",
            [],
            id="unrelated-test-left-out",
        ),
        pytest.param(
            {"app/a.py": "", "app/sub/test_b.py": "from ..a import f"},
            "app/a.py",
            ["app/sub/test_b.py"],
            id="parent-relative",
        ),
        pytest.param(
            {"x/a.py": "", "y/a.py": "", "test_x.py": "import x.a"},
            "y/a.py",
            [],
            id="same-name-other-package",
        ),
        pytest.param(
            {"run.py": "", "tests/test_run.py": "import subprocess"},
            "run.py",
            ["tests/test_run.py"],
            id="by-name",
        ),
        pytest.param(
            {"t/conftest.py": "", "t/d/test_x.py": "", "test_y.py": ""},
            "t/conftest.py",
            ["t/d/test_x.py"],
            id="conftest-covers-its-directory",
        ),
        pytest.param(
            {"a.py": "", "t/conftest.py": "import a", "t/test_x.py": ""},
            "a.py",
            ["t/test_x.py"],
            id="through-conftest",
        ),
        pytest.param(
            {"a.py": "", "broken.py": "def (", "a_test.py": "import a"},
            "a.py",
            ["a_test.py"],
            id="unparsable-file-skipped",
        ),
        pytest.param(
            {"a.py": "import b", "b.py": "import a", "test_x.py": "import b"},
            "a.py",
            ["test_x.py"],
            id="import-cycle",
        ),
        pytest.param(
            {"a.py": "", "legacy/test_x.py": "import a"},
            "a.py",
            [],
            id="ignored-directory",
        ),
        pytest.param(
            {"x/a.py": "", "y/a.py": "", "y/test_b.py": "from .a import f"},
            "x/a.py",
            [],
            id="relative-import-stays-in-package",
        ),
        pytest.param(
            {"app/__init__.py": "", "app/b.py": "", "test_x.py": "import app.b"},
            "app/__init__.py",
            ["test_x.py"],
            id="parent-package-init",
        ),
        pytest.param(
            {
                "a.py": "",
                "deep.py": "x=" + "-" * 200000 + "1",
                "chain.py": "a" + ".b" * 50000,
                "test_x.py": "import a",
            },
            "a.py",
            ["test_x.py"],
            id="too-deeply-nested-file-skipped",
        ),
    ],
)
def test_related_tests(
    repo: Path, files: dict[str, str], changed: str, expected: list[str]
) -> None:
    """The selection follows imports, names and conftest scope.

    Args:
        repo: throwaway repository.
        files: repository content.
        changed: the changed path.
        expected: test files that must be selected.
    """
    _write(repo, files)

    ignore = ["legacy/**"]
    assert python_related_tests.related_tests(str(repo), [changed], ignore) == expected
