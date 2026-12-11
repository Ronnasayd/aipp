"""Tests for gitignore/taskmaster clean scripts and the host_platform helper."""

from pathlib import Path
import re
import subprocess

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"


def _bash(script: str, local: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPTS / script)],
        env={"PATH": "/usr/bin:/bin", "LOCAL": str(local), "SOURCE": str(REPO)},
        cwd=local,
        capture_output=True,
        text=True,
        check=True,
    )


def _repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def _exclude_lines(local: Path) -> list:
    return (local / ".git/info/exclude").read_text(encoding="utf-8").splitlines()


def test_gitignore_clean_undoes_install(tmp_path):
    local = _repo(tmp_path)
    before = _exclude_lines(local)
    _bash("gitignore.install.sh", local)
    with (local / ".git/info/exclude").open("a", encoding="utf-8") as f:
        f.write(".agentsignore.local\n")
    _bash("gitignore.clean.sh", local)
    assert _exclude_lines(local) == [*before, ".agentsignore.local"]


def _install_excludes(backend: str) -> str:
    # why: replays the install's own git_exclude calls, so a pattern added
    # there without a matching git_unexclude fails the test
    text = (SCRIPTS / f"{backend}.install.sh").read_text(encoding="utf-8")
    header = re.search(r"^DEFAULT_FOLDER=.*$", text, re.M)
    assert header, backend
    calls = re.findall(r"^\s*git_exclude\b(?:[^\n]*\\\n)*[^\n]*", text, re.M)
    return "\n".join([header.group(0), 'DEFAULT_LOCAL_AGENTS="agents"', *calls])


def _shared_unexclude() -> str:
    # why: install.sh unexcludes patterns several backends share on every clean
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    line = re.search(r"^\s*git_unexclude \"\.agents/skills/\*\".*$", text, re.M)
    assert line
    return line.group(0)


BACKENDS = ["claude", "copilot", "gemini", "antigravity", "codex"]


def _exclude_patterns(backend: str) -> set:
    folder = re.search(r'^DEFAULT_FOLDER="?([^"\n]*)', _install_excludes(backend), re.M)
    assert folder, backend
    calls = _install_excludes(backend).split("\n", 2)[2]
    return {
        p.replace("$DEFAULT_FOLDER", folder.group(1))
        for p in re.findall(r'"([^"]+)"', calls)
    }


def test_patterns_shared_by_installs_are_unexcluded_by_install_sh() -> None:
    shared = set(re.findall(r'"([^"]+)"', _shared_unexclude()))
    seen: dict = {}
    for backend in BACKENDS:
        for pattern in _exclude_patterns(backend):
            seen.setdefault(pattern, set()).add(backend)
    dupes = {p for p, owners in seen.items() if len(owners) > 1}
    assert dupes <= shared, dupes - shared


@pytest.mark.parametrize("backend", BACKENDS)
def test_backend_clean_restores_exclude(tmp_path, backend):
    local = _repo(tmp_path / "repo")
    before = _exclude_lines(local)
    subprocess.run(
        [
            "bash",
            "-c",
            f'source "$0"\n{_install_excludes(backend)}',
            str(SCRIPTS / "_git-exclude.sh"),
        ],
        env={"PATH": "/usr/bin:/bin", "LOCAL": str(local)},
        cwd=local,
        check=True,
    )
    assert _exclude_lines(local) != before
    subprocess.run(
        ["bash", str(SCRIPTS / f"{backend}.clean.sh")],
        env={
            "PATH": "/usr/bin:/bin",
            "LOCAL": str(local),
            "SOURCE": str(REPO),
            "HOME": str(tmp_path / "home"),
        },
        cwd=local,
        capture_output=True,
        check=True,
    )
    subprocess.run(
        [
            "bash",
            "-c",
            f'source "$0"\n{_shared_unexclude()}',
            str(SCRIPTS / "_git-exclude.sh"),
        ],
        env={"PATH": "/usr/bin:/bin", "LOCAL": str(local)},
        cwd=local,
        check=True,
    )
    assert _exclude_lines(local) == before


def test_codex_clean_keeps_claude_instructions_excluded(tmp_path):
    local = _repo(tmp_path / "repo")
    subprocess.run(
        [
            "bash",
            "-c",
            f'source "$0"\n{_install_excludes("claude")}\n{_install_excludes("codex")}',
            str(SCRIPTS / "_git-exclude.sh"),
        ],
        env={"PATH": "/usr/bin:/bin", "LOCAL": str(local)},
        cwd=local,
        check=True,
    )
    subprocess.run(
        ["bash", str(SCRIPTS / "codex.clean.sh")],
        env={
            "PATH": "/usr/bin:/bin",
            "LOCAL": str(local),
            "SOURCE": str(REPO),
            "HOME": str(tmp_path / "home"),
        },
        cwd=local,
        capture_output=True,
        check=True,
    )
    assert ".claude/instructions/*" in _exclude_lines(local)


def test_taskmaster_clean_removes_untouched_defaults(tmp_path):
    local = _repo(tmp_path)
    _bash("taskmaster.install.sh", local)
    _bash("taskmaster.clean.sh", local)
    assert not (local / ".taskmaster").exists()
    assert ".taskmaster/state.json" not in _exclude_lines(local)


def test_taskmaster_clean_keeps_user_data(tmp_path):
    local = _repo(tmp_path)
    _bash("taskmaster.install.sh", local)
    tasks = local / ".taskmaster/tasks/tasks.json"
    tasks.write_text('{"tasks": [1]}', encoding="utf-8")
    config = local / ".taskmaster/config.json"
    config.write_text("{}", encoding="utf-8")
    _bash("taskmaster.clean.sh", local)
    assert tasks.read_text(encoding="utf-8") == '{"tasks": [1]}'
    assert config.read_text(encoding="utf-8") == "{}"
    assert not (local / ".taskmaster/state.json").exists()


def _host_platform(tmp_path: Path, kernel: str, machine: str) -> str:
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    uname = bindir / "uname"
    uname.write_text(
        f'#!/bin/sh\n[ "$1" = -s ] && echo {kernel} || echo {machine}\n',
        encoding="utf-8",
    )
    uname.chmod(0o755)
    return subprocess.run(
        [
            "bash",
            "-c",
            'source "$0"; host_platform',
            str(SCRIPTS / "installs/_generic.install.sh"),
        ],
        env={"PATH": f"{bindir}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def test_host_platform_linux_x86(tmp_path):
    assert _host_platform(tmp_path, "Linux", "x86_64") == "linux amd64"


def test_host_platform_linux_arm(tmp_path):
    assert _host_platform(tmp_path, "Linux", "aarch64") == "linux arm64"


def test_host_platform_macos_arm(tmp_path):
    assert _host_platform(tmp_path, "Darwin", "arm64") == "darwin arm64"


def test_bootstrap_uses_host_platform_for_downloads():
    text = (REPO / "install.sh").read_text(encoding="utf-8")
    assert "Linux_x86_64" not in text
    assert "linux-amd64" not in text
    assert "host_platform" in text


def test_claude_clean_removes_only_toolkit_links(tmp_path):
    local = _repo(tmp_path / "repo")
    skills = local / ".claude/skills"
    skills.mkdir(parents=True)
    (skills / "ours").symlink_to(REPO / "skills/sd-lean")
    (skills / "theirs").symlink_to(tmp_path)
    subprocess.run(
        ["bash", str(SCRIPTS / "claude.clean.sh")],
        env={"PATH": "/usr/bin:/bin", "LOCAL": str(local), "SOURCE": str(REPO)},
        cwd=local,
        capture_output=True,
        check=True,
    )
    assert not (skills / "ours").is_symlink()
    assert (skills / "theirs").is_symlink()
