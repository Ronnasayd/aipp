"""Hook loggers write to $HOME/.cache/claude/logs whatever CLAUDE_CONFIG_DIR is."""

# pylint: disable=missing-param-doc,missing-type-doc
# why: test names state intent; pytest fixtures need no param docs

import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).parents[1]


def _env(home: Path) -> dict:
    return {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": "/tmp/other-config"}


def test_get_hooks_logger_default_creates_dir_and_writes(tmp_path: Path) -> None:
    """Default log file is $HOME/.cache/claude/logs/hooks.log, dir created."""
    code = "import utils; utils.get_hooks_logger('T').debug('marker-1')"
    subprocess.run(
        [sys.executable, "-c", code], cwd=SCRIPTS, env=_env(tmp_path), check=True
    )
    log = tmp_path / ".cache" / "claude" / "logs" / "hooks.log"
    assert "marker-1" in log.read_text()


def test_log_hooks_default_files(tmp_path: Path) -> None:
    """log_hooks.py writes hooks-tools.log and, with JSON_COLORIZE, its twin."""
    subprocess.run(
        [sys.executable, str(SCRIPTS / "log_hooks.py")],
        input=json.dumps({"marker": "m2"}),
        text=True,
        env={**_env(tmp_path), "JSON_COLORIZE": "1"},
        check=True,
    )
    logs = tmp_path / ".cache" / "claude" / "logs"
    assert "m2" in (logs / "hooks-tools.log").read_text()
    assert "m2" in (logs / "hooks-tools-colorized.log").read_text()


def test_embedding_daemon_and_watcher_use_hook_logs_dir(tmp_path: Path) -> None:
    """Daemon logger and context watcher resolve under $HOME/.cache/claude/logs."""
    code = (
        "import embedding_daemon as e, checklist_context_watch as c;"
        "e.setup_logger().info('daemon-ok'); print(c.STATUSLINE_PATH)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=SCRIPTS,
        env=_env(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    logs = tmp_path / ".cache" / "claude" / "logs"
    assert "daemon-ok" in (logs / "hooks.log").read_text()
    assert out.strip() == str(logs / "claude_statusline.json")


def test_ext_log_appends_to_external_log(tmp_path: Path) -> None:
    """ext-log.sh passes stdin through and logs it to external.log."""
    script = SCRIPTS.parents[1] / "scripts" / "ext-log.sh"
    out = subprocess.run(
        ["bash", str(script), "Test"],
        input='{"a":1}\n',
        text=True,
        capture_output=True,
        env=_env(tmp_path),
        check=True,
    ).stdout
    assert out == '{"a":1}\n'
    log = tmp_path / ".cache" / "claude" / "logs" / "external.log"
    assert '[Test]: {"a":1}' in log.read_text()
