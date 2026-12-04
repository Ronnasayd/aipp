"""Run every case of hooks/scripts/tests/evals/*.json as one pytest test.

The JSON files stay the declarative source of the cases;
hooks/scripts/tests/evals/eval.py holds the runners. This module only feeds
them to pytest, so CI and the harness gate run them.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

if TYPE_CHECKING:
    from types import ModuleType

EVALS_DIR = Path(__file__).resolve().parent / "evals"


def _load_runner() -> ModuleType:
    """Import evals/eval.py under a name that does not shadow `eval`.

    Returns:
        ModuleType: the loaded runner module.
    """
    spec = importlib.util.spec_from_file_location("hook_eval", EVALS_DIR / "eval.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RUNNER = _load_runner()


def _cases() -> list:
    """Collect one pytest param per eval case.

    Returns:
        list: pytest params of (eval file, case), ids `<file>::<case name>`.
    """
    params = []
    for eval_path in sorted(EVALS_DIR.glob("*.json")):
        spec = json.loads(eval_path.read_text(encoding="utf-8"))
        for case in spec["cases"]:
            params.append(
                pytest.param(eval_path, case, id=f"{eval_path.stem}::{case['name']}")
            )
    return params


@pytest.mark.parametrize(("eval_path", "case"), _cases())
def test_hook_eval_case(
    eval_path: Path,
    case: dict,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The hook named by the eval file behaves as the case expects.

    Args:
        eval_path: Eval JSON file holding the case.
        case: Eval case spec.
        tmp_path: pytest temporary directory, used as the fake HOME.
        monkeypatch: pytest monkeypatch fixture.
    """
    # why: hooks read ~/.claude, ~/.ssh and caches; a fake HOME keeps the
    # result independent of the machine and away from the user's real files.
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # why: .claude/ is written by the installer and is not in git, so CI has
    # none of it; cases that read it list the paths in "requires".
    root = RUNNER.REPO_ROOT
    missing = [p for p in case.get("requires", []) if not (root / p).exists()]
    if missing:
        pytest.skip(f"installer artifacts missing: {', '.join(missing)}")
    # why: the user's PROTECT_FILES_* allowlists would change protect_files
    # verdicts; cases that need one set it through their "env" field.
    env = {k: v for k, v in RUNNER.ENV.items() if not k.startswith("PROTECT_FILES_")}
    # why: hooks like smart_approve read $CLAUDE_CONFIG_DIR/settings.json; the
    # tracked claude/ dir is what the installer links there, and CI has it.
    monkeypatch.setattr(
        RUNNER,
        "ENV",
        {**env, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(root / "claude")},
    )

    spec = json.loads(eval_path.read_text(encoding="utf-8"))
    hook_path = RUNNER.HOOKS_DIR / spec["hook"]
    assert hook_path.exists(), f"hook not found: {hook_path}"

    ok, msg = RUNNER.RUNNERS[spec.get("mode", "exit_code")](hook_path, case)
    assert ok, msg
