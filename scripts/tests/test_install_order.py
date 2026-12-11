"""Tests for install.sh ordering on a project's first install."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]


def _write_exec(path: Path, body: str) -> None:
    path.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
    path.chmod(0o755)


def _fake_source(tmp_path: Path) -> Path:
    """Copy install.sh and the real settings CLI; stub the claude backend."""
    source = tmp_path / "aipp"
    (source / "scripts").mkdir(parents=True, exist_ok=True)
    (source / "claude").mkdir(exist_ok=True)
    (source / "hooks/scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / "install.sh", source / "install.sh")
    for name in ("_git-exclude.sh", "aipp_settings.py"):
        shutil.copy(REPO / "scripts" / name, source / "scripts" / name)
    (source / "claude/aipp-default-settings.json").write_text(
        json.dumps({"skills": {}, "agents": {}, "instructions": {"x.md": True}}),
        encoding="utf-8",
    )
    # why: the real claude.install.sh reads aipp-settings.json at this point
    _write_exec(
        source / "scripts/claude.install.sh",
        'if [ -f "$CLAUDE_CONFIG_DIR/aipp-settings.json" ]; then '
        "echo SETTINGS_PRESENT; else echo SETTINGS_MISSING; fi",
    )
    return source


def _run_first_install(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    source = _fake_source(tmp_path)
    home, bindir, project = tmp_path / "home", tmp_path / "bin", tmp_path / "proj"
    for d in (home / ".local/bin", bindir, project):
        d.mkdir(parents=True, exist_ok=True)
    link = home / ".local/bin/aipp"
    if not link.is_symlink():
        link.symlink_to(source / "install.sh")
    # why: strip uv's flags and run the script with this interpreter (has pyyaml)
    _write_exec(
        bindir / "uv",
        'while [ "$1" != python3 ]; do shift; done; shift; exec '
        f'"{sys.executable}" "$@"',
    )
    env = {
        "HOME": str(home),
        "PATH": f"{bindir}:/usr/bin:/bin",
        "CLAUDE_CONFIG_DIR": str(home / ".claude"),
        "TMPDIR": str(tmp_path),
    }
    return subprocess.run(
        ["bash", str(home / ".local/bin/aipp"), *(args or ("--claude",))],
        env=env,
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )


def test_settings_exist_before_backend_install(tmp_path: Path) -> None:
    r = _run_first_install(tmp_path)
    assert "SETTINGS_PRESENT" in r.stdout, r.stdout + r.stderr


def test_settings_seeded_for_project_on_first_install(tmp_path: Path) -> None:
    _run_first_install(tmp_path)
    data = json.loads(
        (tmp_path / "home/.claude/aipp-settings.json").read_text(encoding="utf-8")
    )
    entry = data["projects"][str(tmp_path / "proj")]
    assert entry["instructions"] == {"x.md": True}


def test_ai_memory_marker_created_for_project(tmp_path: Path) -> None:
    _run_first_install(tmp_path)
    assert (tmp_path / "proj/.ai-memory.toml").is_file()


def test_ai_memory_marker_not_overwritten(tmp_path: Path) -> None:
    marker = tmp_path / "proj/.ai-memory.toml"
    marker.parent.mkdir(parents=True)
    marker.write_text('project = "custom"\n', encoding="utf-8")
    _run_first_install(tmp_path)
    assert marker.read_text(encoding="utf-8") == 'project = "custom"\n'


def test_ai_memory_marker_git_excluded(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    _run_first_install(tmp_path)
    exclude = (project / ".git/info/exclude").read_text(encoding="utf-8")
    assert ".ai-memory.toml" in exclude.splitlines()


def test_clean_unexcludes_shared_entries(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    exclude = project / ".git/info/exclude"
    before = exclude.read_text(encoding="utf-8")
    _run_first_install(tmp_path)
    assert exclude.read_text(encoding="utf-8") != before
    _run_first_install(tmp_path, "--clean", "--claude")
    assert exclude.read_text(encoding="utf-8") == before


def test_claude_install_starts_wiki_sync(tmp_path: Path) -> None:
    flag = tmp_path / "sync-ran"
    source = tmp_path / "aipp"
    (source / "scripts").mkdir(parents=True)
    _write_exec(
        source / "scripts/ai-memory-wiki-sync.sh",
        f'echo synced; echo oops >&2; touch "{flag}"',
    )
    log = tmp_path / "ai-memory-wiki-sync.log"
    log.write_text("previous run\n", encoding="utf-8")
    result = _run_first_install(tmp_path)
    assert f"(log: {log}) [ok]" in result.stdout
    # why: the sync runs in the background, so give it a moment to finish
    for _ in range(50):
        if flag.exists():
            break
        time.sleep(0.1)
    assert flag.exists()
    assert log.read_text(encoding="utf-8") == "synced\noops\n"


def test_all_plus_backend_runs_each_backend_once(tmp_path: Path) -> None:
    r = _run_first_install(tmp_path, "--all", "--claude")
    assert r.stdout.count("Running claude install...") == 1, r.stdout


def test_backend_before_all_still_runs_once(tmp_path: Path) -> None:
    r = _run_first_install(tmp_path, "--claude", "--all")
    assert r.stdout.count("Running claude install...") == 1, r.stdout


def test_help_lists_antigravity_and_no_reinstall_claim(tmp_path: Path) -> None:
    r = _run_first_install(tmp_path, "--help")
    assert "--antigravity" in r.stdout
    assert "Clean and reinstall" not in r.stdout


def _run_bootstrap(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    """First-ever run: no ~/.local/bin/aipp link yet, `claude` not on PATH."""
    source = _fake_source(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    return subprocess.run(
        ["bash", "install.sh", *args],
        env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
        cwd=source,
        capture_output=True,
        text=True,
        check=False,
    )


def test_bootstrap_stops_when_prerequisite_missing(tmp_path: Path) -> None:
    r = _run_bootstrap(tmp_path)
    assert r.returncode != 0
    assert "missing required command: claude" in r.stderr
    assert not (tmp_path / "home/.local/bin/aipp").exists()


def test_bootstrap_warns_that_flags_are_ignored(tmp_path: Path) -> None:
    r = _run_bootstrap(tmp_path, "--claude")
    assert "ignored on first install" in r.stderr
