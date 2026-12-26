"""End-to-end tests for the Go side of test_changed.py, on a throwaway module."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

import go_related_tests
import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import test_changed

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    shutil.which("go") is None, reason="needs the go toolchain"
)

TEST = 'package {0}\n\nimport "testing"\n\nfunc Test(t *testing.T) {{ {1} }}\n'
# invariant: `b` imports `a`; `c` imports it only from an external test package, and
# `far` reaches it through `b`; `alone` is unrelated and always fails.
MODULE = {
    "go.mod": "module ex.com/m\n\ngo 1.19\n",
    "a/a.go": "package a\n\nconst X = 1\n",
    "b/b.go": 'package b\n\nimport "ex.com/m/a"\n\nfunc F() int { return a.X }\n',
    "b/b_test.go": TEST.format("b", 'if F() != 1 { t.Fatal("boom") }'),
    "c/c.go": "package c\n",
    "c/c_test.go": (
        'package c_test\n\nimport (\n\t"testing"\n\n\t"ex.com/m/a"\n)\n\n'
        "func Test(t *testing.T) { _ = a.X }\n"
    ),
    "far/far.go": 'package far\n\nimport _ "ex.com/m/b"\n',
    "far/far_test.go": TEST.format("far", ""),
    "alone/alone.go": "package alone\n",
    "alone/alone_test.go": TEST.format("alone", 't.Fatal("unrelated")'),
    "untested/untested.go": "package untested\n",
}


@pytest.fixture(name="module")
def _module(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Committed Go module, set as cwd, so only later edits count as changed.

    Args:
        tmp_path: per-test temporary directory.
        monkeypatch: pytest monkeypatch fixture.

    Returns:
        Path: the module root.
    """
    # why: "|" also separates the fields read from go list
    root = tmp_path / "mod|ule é"
    for rel, text in MODULE.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    for args in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
    ):
        subprocess.run(["git", *args], cwd=root, check=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["test_changed.py"])
    return root


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        (["a/a.go"], ["b", "c", "far"]),
        (["b/b_test.go"], ["b", "far"]),
        (["c/c.go"], ["c"]),
        (["untested/untested.go"], []),
        (["nowhere/x.go"], []),
    ],
)
def test_packages_whose_tests_depend_on_the_change(
    module: Path, changed: list[str], expected: list[str]
) -> None:
    """Direct, indirect and test-only imports count; other packages do not.

    Args:
        module: throwaway Go module.
        changed: changed paths.
        expected: package names whose tests must run.
    """
    packages = go_related_tests.related_packages(str(module), changed)

    assert packages == [f"ex.com/m/{name}" for name in expected]


def test_broken_dependent_blocks(
    module: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A constant changed in one package fails the test of its importer.

    Args:
        module: throwaway Go module.
        capsys: pytest output capture fixture.
    """
    (module / "a/a.go").write_text("package a\n\nconst X = 2\n")

    assert test_changed.main() == 1
    output = json.loads(capsys.readouterr().out)["go"]
    assert "boom" in output
    assert "unrelated" not in output


def test_compile_error_is_shown(
    module: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Go reports it on stderr while stdout only says "build failed".

    Args:
        module: throwaway Go module.
        capsys: pytest output capture fixture.
    """
    (module / "a/a.go").write_text("package a\n\nconst X = \n")

    assert test_changed.main() == 1
    output = json.loads(capsys.readouterr().out)["go"]
    assert "syntax error" in output
    assert "build failed" in output


def test_unparsable_package_does_not_stop_the_selection(module: Path) -> None:
    """A broken file elsewhere must not hide the tests of the changed one.

    Args:
        module: throwaway Go module.
    """
    (module / "untested/untested.go").write_text("nonsense")

    packages = go_related_tests.related_packages(str(module), ["c/c.go"])

    assert packages == ["ex.com/m/c"]


def test_passing_change_is_silent(
    module: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Related tests that pass exit 0 with no output.

    Args:
        module: throwaway Go module.
        capsys: pytest output capture fixture.
    """
    (module / "a/a.go").write_text("package a\n\nconst X = 1 + 0\n")

    assert test_changed.main() == 0
    assert capsys.readouterr() == ("", "")


def test_no_related_test_is_reported(
    module: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A package nobody tests passes, but says that nothing ran.

    Args:
        module: throwaway Go module.
        capsys: pytest output capture fixture.
    """
    (module / "untested/untested.go").write_text("package untested\n\nvar X = 1\n")

    assert test_changed.main() == 0
    assert "no related Go test" in capsys.readouterr().err


def test_unusable_module_is_reported(
    module: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """When go cannot list packages, the reason reaches the gate log.

    Args:
        module: throwaway Go module.
        capsys: pytest output capture fixture.
    """
    (module / "go.mod").write_text("nonsense\n")
    (module / "a/a.go").write_text("package a\n\nconst X = 2\n")

    assert test_changed.main() == 0
    assert "go list failed" in capsys.readouterr().err


def test_go_files_without_a_root_module_are_reported(
    module: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without go.mod at the root nothing runs, and the log says why.

    Args:
        module: throwaway Go module.
        capsys: pytest output capture fixture.
    """
    (module / "go.mod").unlink()
    (module / ".venv/bin").mkdir(parents=True)
    (module / ".venv/bin/pytest").touch()
    (module / "a/a.go").write_text("package a\n\nconst X = 2\n")

    assert test_changed.main() == 0
    assert "no go.mod" in capsys.readouterr().err
