"""Tests for the ESLint auto-fix script, with the Agent SDK stubbed."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import subprocess
import sys
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

SCRIPT = Path(__file__).parents[2] / "src/sdk/lint_fix_agent.py"


class ProcessError(Exception):
    """Stand-in for the SDK's error class."""


class ResultMessage(SimpleNamespace):  # pylint: disable=too-few-public-methods
    """Stand-in for the SDK's final message."""


def result(**fields: Any) -> ResultMessage:
    """Build a final message.

    Args:
        fields: fields to override.

    Returns:
        ResultMessage: a successful result unless overridden.
    """
    base = {
        "is_error": False,
        "result": "fixed",
        "errors": None,
        "num_turns": 3,
        "terminal_reason": "completed",
        "total_cost_usd": 0.01,
        "usage": {"output_tokens": 7},
    }
    return ResultMessage(**{**base, **fields})


@pytest.fixture(name="agent")
def fixture_agent(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Import the script against a stub claude_agent_sdk.

    Args:
        monkeypatch: pytest monkeypatch fixture.

    Returns:
        ModuleType: the loaded script.
    """
    sdk = ModuleType("claude_agent_sdk")
    sdk.__dict__.update(
        ClaudeAgentOptions=SimpleNamespace,
        ProcessError=ProcessError,
        ResultMessage=ResultMessage,
        query=None,
    )
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", sdk)
    spec = importlib.util.spec_from_file_location("lint_fix_agent", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fix(agent: ModuleType, *names: str) -> None:
    """Run fix_file for every name concurrently, as main() does.

    Args:
        agent: the loaded script.
        names: file paths to fix.
    """

    async def run() -> None:
        gate = asyncio.Semaphore(5)
        await asyncio.gather(
            *(agent.fix_file(gate, Path("/p"), name, "line 1") for name in names)
        )

    asyncio.run(run())


def test_eslint_crash_is_not_a_clean_run(
    agent: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No report means ESLint failed, not that there are no errors.

    Args:
        agent: the loaded script.
        monkeypatch: pytest monkeypatch fixture.
        tmp_path: directory to lint.
    """
    crash = subprocess.CompletedProcess([], 2, "", "config not found")
    monkeypatch.setattr(agent.subprocess, "run", lambda *_a, **_k: crash)

    with pytest.raises(SystemExit, match="config not found"):
        agent.run_eslint(tmp_path, "")


def test_result_reports_outcome_and_usage(
    agent: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An error result reads as failed, and every result logs its usage.

    Args:
        agent: the loaded script.
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest stdout capture fixture.
    """

    async def query(prompt: str, **_kwargs: object) -> AsyncIterator[ResultMessage]:
        """Fail for bad.ts, succeed otherwise.

        Args:
            prompt: prompt sent to the agent.
            _kwargs: SDK options, ignored.

        Yields:
            ResultMessage: the final message.
        """
        bad = "bad.ts" in prompt
        yield result(is_error=bad, result=None if bad else "fixed", errors=["boom"])

    monkeypatch.setattr(agent, "query", query)
    fix(agent, "good.ts", "bad.ts")

    out = capsys.readouterr().out
    assert "[done] good.ts: fixed" in out
    assert "[failed] bad.ts: ['boom']" in out
    assert "output_tokens" in out


def test_one_crashed_agent_does_not_stop_the_others(
    agent: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A process failure is reported for its file only.

    Args:
        agent: the loaded script.
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest stdout capture fixture.
    """

    async def query(prompt: str, **_kwargs: object) -> AsyncIterator[ResultMessage]:
        """Crash for bad.ts, succeed otherwise.

        Args:
            prompt: prompt sent to the agent.
            _kwargs: SDK options, ignored.

        Yields:
            ResultMessage: the final message.

        Raises:
            ProcessError: for bad.ts.
        """
        if "bad.ts" in prompt:
            raise ProcessError("cli died")
        await asyncio.sleep(0.01)
        yield result()

    monkeypatch.setattr(agent, "query", query)
    fix(agent, "bad.ts", "good.ts")

    captured = capsys.readouterr()
    assert "[failed] bad.ts: cli died" in captured.err
    assert "[done] good.ts" in captured.out
