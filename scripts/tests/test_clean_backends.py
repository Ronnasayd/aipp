"""Tests for gitignore/taskmaster clean scripts and the host_platform helper."""

from pathlib import Path
import subprocess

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
