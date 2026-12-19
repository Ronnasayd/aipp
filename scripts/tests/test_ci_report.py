"""Unit tests for scripts/ci_report.py (ci-report/v1 writer for the Claude review)."""

import json
from pathlib import Path
import subprocess
import sys

import ci_report

SCRIPT_PATH = Path(__file__).parents[1] / "ci_report.py"

LOG_FAILED = """..F.E.s
=========================== short test summary info ============================
FAILED hooks/scripts/test_a.py::test_bad - AssertionError: assert 1 == 2
ERROR scripts/test_b.py::test_setup - fixture exploded
ERROR scripts/test_c.py
1 failed, 3 passed, 1 skipped, 2 errors in 0.31s
"""


def _write(tmp_path, log=LOG_FAILED):
    (tmp_path / "pytest.log").write_text(log, encoding="utf-8")


def _outcomes(sync, pytest_, lint=""):
    return {"sync": sync, "pytest": pytest_, "lint": lint}


def test_failed_run_lists_failures_and_errors(tmp_path):
    _write(tmp_path)
    report = ci_report.build_report("abc123", _outcomes("success", "failure"), tmp_path)

    assert report["schema"] == "ci-report/v1"
    assert report["commit"] == "abc123"
    sync, tests, _lint = report["checks"]
    assert sync == {"name": "uv-sync", "kind": "build", "status": "passed"}
    assert tests["name"] == "pytest"
    assert tests["kind"] == "test"
    assert tests["status"] == "failed"
    assert tests["summary"] == "1 failed, 3 passed, 1 skipped, 2 errors in 0.31s"
    assert tests["errors"] == [
        {
            "file": "hooks/scripts/test_a.py",
            "rule": "test_bad",
            "message": "AssertionError: assert 1 == 2",
        },
        {
            "file": "scripts/test_b.py",
            "rule": "test_setup",
            "message": "fixture exploded",
        },
        {"file": "scripts/test_c.py", "rule": "", "message": "ERROR"},
    ]
    assert tests["log_excerpt"] == LOG_FAILED.strip()


def test_outcomes_map_to_report_statuses(tmp_path):
    _write(tmp_path)
    assert ci_report.map_status("success") == "passed"
    assert ci_report.map_status("failure") == "failed"
    assert ci_report.map_status("cancelled") == "cancelled"
    assert ci_report.map_status("skipped") == "skipped"
    assert ci_report.map_status("") == "skipped"

    report = ci_report.build_report("abc", _outcomes("failure", "skipped"), tmp_path)
    assert [c["status"] for c in report["checks"]] == ["failed", "skipped", "skipped"]


def test_missing_log_still_gives_valid_check(tmp_path):
    report = ci_report.build_report("abc", _outcomes("success", "failure"), tmp_path)
    tests = report["checks"][1]
    assert tests["status"] == "failed"
    assert not tests["errors"]
    assert "summary" not in tests
    assert "log_excerpt" not in tests


def test_log_without_counts_has_no_summary_and_keeps_the_tail(tmp_path):
    _write(tmp_path, log="HEAD" + "y" * 10_000 + "TAIL")

    report = ci_report.build_report("abc", _outcomes("success", "failure"), tmp_path)
    tests = report["checks"][1]

    assert "summary" not in tests
    assert not tests["errors"]
    assert tests["log_excerpt"].endswith("TAIL")


def test_summary_is_the_last_timed_counts_line(tmp_path):
    _write(tmp_path, log="1 failed in 1.0s\n4 passed in 2.5s\n3 passed items\n")

    report = ci_report.build_report("abc", _outcomes("success", "success"), tmp_path)

    assert report["checks"][1]["summary"] == "4 passed in 2.5s"


def test_report_stays_under_size_limit(tmp_path):
    lines = "".join(f"FAILED f.py::t{i} - {'x' * 2000}\n" for i in range(500))
    _write(tmp_path, log=lines + "y" * 100_000)

    report = ci_report.build_report("abc", _outcomes("success", "failure"), tmp_path)

    tests = report["checks"][1]
    assert len(tests["errors"]) == ci_report.MAX_ERRORS
    assert len(tests["errors"][0]["message"]) == ci_report.MAX_MESSAGE
    assert len(tests["log_excerpt"]) == ci_report.MAX_LOG
    assert len(json.dumps(report).encode()) <= 51200


def test_cli_writes_report_from_env(tmp_path):
    _write(tmp_path)
    env = {
        "HEAD_SHA": "deadbeef",
        "SYNC_OUTCOME": "success",
        "PYTEST_OUTCOME": "success",
        "LINT_OUTCOME": "failure",
        "PATH": "/usr/bin:/bin",
    }
    subprocess.run(
        [sys.executable, str(SCRIPT_PATH)], cwd=tmp_path, env=env, check=True
    )

    report = json.loads((tmp_path / "ci-report.json").read_text(encoding="utf-8"))
    assert report["commit"] == "deadbeef"
    assert [c["status"] for c in report["checks"]] == ["passed", "passed", "failed"]


def test_lint_check_carries_its_log_tail(tmp_path):
    (tmp_path / "lint.log").write_text("HEAD" + "z" * 10_000 + "LINT_TAIL", "utf-8")
    report = ci_report.build_report(
        "abc", _outcomes("success", "success", "failure"), tmp_path
    )
    lint = report["checks"][2]
    assert lint["name"] == "lint"
    assert lint["kind"] == "lint"
    assert lint["status"] == "failed"
    assert lint["log_excerpt"].endswith("LINT_TAIL")
    assert len(lint["log_excerpt"]) <= ci_report.MAX_LOG


def test_lint_check_without_log_has_no_excerpt(tmp_path):
    report = ci_report.build_report("abc", _outcomes("success", "success"), tmp_path)
    assert "log_excerpt" not in report["checks"][2]
