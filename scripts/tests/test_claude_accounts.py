"""Tests for scripts/claude.accounts.sh `save` mode (sync token to other config)."""

import json
import os
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).parents[1] / "claude.accounts.sh"
EMAIL = "second@example.com"


def _live_dir(tmp_path, refresh_token="fresh-rt"):
    live = tmp_path / "live"
    live.mkdir()
    (live / ".claude.json").write_text(
        json.dumps({"oauthAccount": {"emailAddress": EMAIL}}), encoding="utf-8"
    )
    (live / ".credentials.json").write_text(
        json.dumps({"claudeAiOauth": {"refreshToken": refresh_token}}), encoding="utf-8"
    )
    return live


def _target_dir(tmp_path):
    target = tmp_path / "target"
    (target / "accounts").mkdir(parents=True)
    (target / "accounts" / f"{EMAIL}.json").write_text(
        json.dumps({"claudeAiOauth": {"refreshToken": "stale-rt"}}), encoding="utf-8"
    )
    (target / ".credentials.json").write_text(
        json.dumps({"claudeAiOauth": {"refreshToken": "other"}}), encoding="utf-8"
    )
    return target


def _save(live, *args):
    return subprocess.run(
        ["bash", str(SCRIPT), "save", *map(str, args)],
        env={**os.environ, "CLAUDE_CONFIG_DIR": str(live)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_save_overwrites_stale_snapshot_in_target_accounts(tmp_path):
    live, target = _live_dir(tmp_path), _target_dir(tmp_path)
    result = _save(live, target)
    assert result.returncode == 0, result.stderr
    saved_file = target / "accounts" / f"{EMAIL}.json"
    saved = json.loads(saved_file.read_text())
    assert saved["claudeAiOauth"]["refreshToken"] == "fresh-rt"
    assert saved["oauthAccount"]["emailAddress"] == EMAIL
    assert saved_file.stat().st_mode & 0o777 == 0o600


def test_save_does_not_touch_target_live_credentials(tmp_path):
    live, target = _live_dir(tmp_path), _target_dir(tmp_path)
    before = (target / ".credentials.json").read_text()
    assert _save(live, target).returncode == 0
    assert (target / ".credentials.json").read_text() == before


def test_save_does_not_write_into_live_accounts(tmp_path):
    live, target = _live_dir(tmp_path), _target_dir(tmp_path)
    assert _save(live, target).returncode == 0
    assert not (live / "accounts").exists()


def test_save_without_target_fails(tmp_path):
    result = _save(_live_dir(tmp_path))
    assert result.returncode != 0
    assert "target config dir required" in result.stderr


def test_save_missing_target_dir_fails(tmp_path):
    result = _save(_live_dir(tmp_path), tmp_path / "nope")
    assert result.returncode != 0
    assert "target config dir not found" in result.stderr


def test_save_creates_accounts_dir_in_target(tmp_path):
    live, target = _live_dir(tmp_path), tmp_path / "bare"
    target.mkdir()
    assert _save(live, target).returncode == 0
    assert (target / "accounts" / f"{EMAIL}.json").exists()
