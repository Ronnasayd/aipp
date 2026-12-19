"""Write ci-report.json (ci-report/v1) for the Claude PR review.

Format: https://github.com/Ronnasayd/claude-pr-review#ci-report-optional
Reads pytest.log and lint.log from the working directory, outcomes and the PR
head SHA from the environment.
"""

import json
import os
from pathlib import Path
import re

# invariant: limits keep the report under the reviewer's 51200-byte cap.
MAX_ERRORS = 15
MAX_MESSAGE = 500
MAX_LOG = 3000

STATUS_BY_OUTCOME = {
    "success": "passed",
    "failure": "failed",
    "cancelled": "cancelled",
    "skipped": "skipped",
}

# why: pytest's default -rfE short summary prints one "FAILED|ERROR path[::test] - msg"
# line per problem, so the log alone carries the errors without an extra format.
PROBLEM_LINE = re.compile(
    r"^(?P<kind>FAILED|ERROR) (?P<path>[^\s:]+)(?:::(?P<test>\S+))?(?: - (?P<msg>.*))?$"
)
COUNTS_LINE = re.compile(r"^\d+ (passed|failed|errors?|skipped)\b.* in [\d.]+s")


def map_status(outcome: str) -> str:
    """Map a GitHub Actions step outcome to a ci-report/v1 status.

    Args:
        outcome: Step outcome (success, failure, cancelled, skipped or empty).

    Returns:
        The ci-report/v1 status.
    """
    return STATUS_BY_OUTCOME.get(outcome, "skipped")


def read_test_errors(lines: list[str]) -> list[dict[str, str]]:
    """List the short-summary FAILED/ERROR lines as ci-report/v1 errors.

    Args:
        lines: Lines of the pytest log.

    Returns:
        Up to MAX_ERRORS error objects with file, rule and message.
    """
    errors = []
    for line in lines:
        match = PROBLEM_LINE.match(line)
        if match is None:
            continue
        errors.append(
            {
                "file": match["path"],
                "rule": match["test"] or "",
                "message": (match["msg"] or match["kind"])[:MAX_MESSAGE],
            }
        )
    return errors[:MAX_ERRORS]


def find_summary(lines: list[str]) -> str | None:
    """Return pytest's final counts line, if the log has one.

    Args:
        lines: Lines of the pytest log.

    Returns:
        The last counts line, or None when pytest did not print one.
    """
    counts = [line for line in lines if COUNTS_LINE.match(line)]
    return counts[-1] if counts else None


def build_pytest_check(outcome: str, workdir: Path) -> dict[str, object]:
    """Build the pytest check from pytest.log in workdir.

    Args:
        outcome: Outcome of the pytest step.
        workdir: Directory holding pytest.log.

    Returns:
        The ci-report/v1 check for the test run.
    """
    check: dict[str, object] = {
        "name": "pytest",
        "kind": "test",
        "status": map_status(outcome),
        "errors": [],
    }
    log = workdir / "pytest.log"
    if not log.is_file():
        return check
    text = log.read_text(encoding="utf-8", errors="replace").strip()
    lines = text.splitlines()
    check["errors"] = read_test_errors(lines)
    summary = find_summary(lines)
    if summary is not None:
        check["summary"] = summary
    check["log_excerpt"] = text[-MAX_LOG:]
    return check


def build_lint_check(outcome: str, workdir: Path) -> dict[str, object]:
    """Build the lint check from lint.log in workdir.

    Args:
        outcome: Outcome of the lint step (empty when it did not run).
        workdir: Directory holding lint.log.

    Returns:
        The ci-report/v1 check for lint_changed.py.
    """
    check: dict[str, object] = {
        "name": "lint",
        "kind": "lint",
        "status": map_status(outcome),
    }
    log = workdir / "lint.log"
    if log.is_file():
        text = log.read_text(encoding="utf-8", errors="replace").strip()
        check["log_excerpt"] = text[-MAX_LOG:]
    return check


def build_report(head_sha: str, outcomes: dict[str, str], workdir: Path) -> dict:
    """Build the ci-report/v1 document for the given step outcomes.

    Args:
        head_sha: PR head commit the report describes.
        outcomes: Step outcomes keyed by "sync", "pytest" and "lint".
        workdir: Directory holding pytest.log and lint.log.

    Returns:
        The ci-report/v1 document.
    """
    return {
        "schema": "ci-report/v1",
        "commit": head_sha,
        "checks": [
            {
                "name": "uv-sync",
                "kind": "build",
                "status": map_status(outcomes["sync"]),
            },
            build_pytest_check(outcomes["pytest"], Path(workdir)),
            build_lint_check(outcomes.get("lint", ""), Path(workdir)),
        ],
    }


def main() -> None:
    """Write ci-report.json in the working directory from env values."""
    outcomes = {
        "sync": os.environ.get("SYNC_OUTCOME", ""),
        "pytest": os.environ.get("PYTEST_OUTCOME", ""),
        "lint": os.environ.get("LINT_OUTCOME", ""),
    }
    report = build_report(os.environ["HEAD_SHA"], outcomes, Path.cwd())
    Path("ci-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
