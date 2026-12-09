"""Scan-root jscpd config resolution: which default flags the gate still passes."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sys

HOOKS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOKS_DIR))

import utils  # noqa: E402

# pylint: disable=protected-access

LOG = logging.getLogger("test_jscpd_config")
BUILTIN_IGNORE = "**/.git/**,**/unused/**,**/legacy/**"


def argv_flags(argv: list[str]) -> dict[str, str | None]:
    """Return the `--flag value` map of a jscpd argv.

    Args:
        argv: jscpd command line.

    Returns:
        dict: {flag: value or None}.
    """
    flags: dict[str, str | None] = {}
    for i, arg in enumerate(argv):
        if arg.startswith("--"):
            nxt = argv[i + 1] if i + 1 < len(argv) else None
            flags[arg] = None if nxt is None or nxt.startswith("--") else nxt
    return flags


def _flags(root: Path) -> dict[str, str | None]:
    return argv_flags(utils._jscpd_config_args(str(root), LOG, "T"))


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_dot_config(tmp_path: Path) -> None:
    _write(tmp_path, ".config/jscpd.json", json.dumps({"minLines": 3, "ignore": "g"}))

    flags = _flags(tmp_path)

    assert "--min-lines" not in flags
    # why: a non-list `ignore` is skipped, built-in ignores still apply
    assert flags["--ignore"] == BUILTIN_IGNORE


def test_bad_config(tmp_path: Path) -> None:
    _write(tmp_path, ".jscpd.json", "{not json")

    flags = _flags(tmp_path)

    assert "--config" not in flags
    assert flags["--ignore"] == BUILTIN_IGNORE
    assert flags["--threshold"] == str(utils.JSCPD_THRESHOLD)


def test_bad_config_falls_through(tmp_path: Path) -> None:
    _write(tmp_path, ".jscpd.json", "{not json")
    _write(tmp_path, ".config/jscpd.json", json.dumps({"threshold": 0}))

    assert "--threshold" not in _flags(tmp_path)


def test_package_json(tmp_path: Path) -> None:
    _write(
        tmp_path, "package.json", json.dumps({"name": "x", "jscpd": {"minLines": 3}})
    )

    flags = _flags(tmp_path)

    assert "--min-lines" not in flags
    assert flags["--threshold"] == str(utils.JSCPD_THRESHOLD)


def test_package_json_without_key(tmp_path: Path) -> None:
    _write(tmp_path, "package.json", json.dumps({"name": "x", "minLines": 3}))

    assert _flags(tmp_path)["--min-lines"] == str(utils.JSCPD_MIN_LINES)
