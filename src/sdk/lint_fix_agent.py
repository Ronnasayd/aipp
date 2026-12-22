"""Concurrent lint auto-fix script using the Claude Agent SDK.

Runs ESLint with JSON output, groups errors per file, then spawns one
Claude Haiku subagent per file to fix them — capped at 5 concurrent agents.

Usage:
    python lint_fix_agent.py <directory> [--concurrency 5]
        [--eslint-args "--ext .ts,.tsx"]

Example:
    python lint_fix_agent.py ./src
    python lint_fix_agent.py ./src --concurrency 8 --eslint-args "--ext .js,.jsx"
"""
# ruff: noqa: T201
# why: this is a CLI; its output is the progress report

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile

# why: the lintfix alias installs the SDK with `uv run --with`, not the project
from claude_agent_sdk import (  # type: ignore[import-not-found]  # pylint: disable=import-error
    ClaudeAgentOptions,
    ProcessError,
    ResultMessage,
    query,
)

MODEL = "claude-haiku-4-5-20251001"
SETTINGS_PATH = Path.home() / ".claude" / "settings.json"


def run_eslint(directory: Path, eslint_args: str) -> list[dict]:
    """Run ESLint with JSON formatter and return the parsed report.

    Args:
        directory: root directory to lint.
        eslint_args: extra ESLint arguments, space separated.

    Returns:
        list[dict]: one entry per linted file.
    """
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        report_path = Path(tmp.name)

    cmd = [
        "npx",
        "eslint",
        str(directory),
        "--format",
        "json",
        "--output-file",
        str(report_path),
        *eslint_args.split(),
    ]
    print(f"Running: {' '.join(cmd)}", file=sys.stderr)
    # why: a non-zero exit is normal here, ESLint uses 1 for "errors found"
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603

    if not report_path.exists() or report_path.stat().st_size == 0:
        report_path.unlink(missing_ok=True)
        sys.exit(
            f"ESLint wrote no report (exit {result.returncode}):\n"
            f"{(result.stderr or result.stdout)[-2000:]}"
        )

    report = json.loads(report_path.read_text(encoding="utf-8"))
    report_path.unlink(missing_ok=True)
    return report


def files_with_errors(report: list[dict]) -> dict[str, str]:
    """Map file path -> formatted error text, skipping clean files.

    Args:
        report: parsed ESLint JSON report.

    Returns:
        dict[str, str]: file path to one error per line.
    """
    result: dict[str, str] = {}
    for entry in report:
        messages = entry.get("messages", [])
        if not messages:
            continue
        lines = [
            f"line {m.get('line')}:{m.get('column')} "
            f"[{m.get('ruleId')}] {m.get('message')}"
            for m in messages
        ]
        result[entry["filePath"]] = "\n".join(lines)
    return result


async def fix_file(
    semaphore: asyncio.Semaphore, project_root: Path, file_path: str, errors: str
) -> None:
    """Fix one file with one agent and report how the run ended.

    Args:
        semaphore: caps how many agents run at once.
        project_root: working directory of the agent.
        file_path: file to fix.
        errors: formatted ESLint errors of that file.
    """
    async with semaphore:
        print(f"[start] {file_path}")
        try:
            async for message in query(
                prompt=(
                    f"Fix ONLY these ESLint errors in `{file_path}`:\n\n{errors}\n\n"
                    "Do not touch unrelated code. Edit the file directly."
                ),
                options=ClaudeAgentOptions(
                    allowed_tools=["Read", "Edit"],
                    model=MODEL,
                    cwd=str(project_root),
                    settings=str(SETTINGS_PATH),
                ),
            ):
                if isinstance(message, ResultMessage):
                    state = "failed" if message.is_error else "done"
                    print(
                        f"[{state}] {file_path}: {message.result or message.errors}\n"
                        f"  turns={message.num_turns} end={message.terminal_reason} "
                        f"cost_usd={message.total_cost_usd} usage={message.usage}"
                    )
        except ProcessError as exc:
            # why: without this, one failed agent cancels every other file's agent
            print(f"[failed] {file_path}: {exc}", file=sys.stderr)


async def main(directory: str, concurrency: int, eslint_args: str) -> None:
    """Lint a directory and fix every file that has errors.

    Args:
        directory: root directory to lint.
        concurrency: how many agents may run at once.
        eslint_args: extra ESLint arguments, space separated.
    """
    target = Path(directory).resolve()
    report = run_eslint(target, eslint_args)
    targets = files_with_errors(report)

    if not targets:
        print("No lint errors found.")
        return

    print(
        f"Found lint errors in {len(targets)} file(s). "
        f"Fixing with concurrency={concurrency}.\n"
    )

    semaphore = asyncio.Semaphore(concurrency)
    await asyncio.gather(
        *(fix_file(semaphore, target, f, e) for f, e in targets.items())
    )

    print("\nDone.")


def parse_args() -> argparse.Namespace:
    """Parse the command line.

    Returns:
        argparse.Namespace: directory, concurrency and eslint_args.
    """
    parser = argparse.ArgumentParser(
        description=(
            "Run ESLint, then fix reported errors concurrently "
            "with Claude Haiku subagents."
        )
    )
    parser.add_argument("directory", help="Root directory to lint.")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Max concurrent fix agents (default: 5).",
    )
    parser.add_argument(
        "--eslint-args", default="", help='Extra ESLint args, e.g. "--ext .ts,.tsx".'
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main(args.directory, args.concurrency, args.eslint_args))
