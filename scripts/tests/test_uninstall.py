"""Tests for uninstall.sh: rc-file cleanup and missing alias link."""

from pathlib import Path
import shutil
import subprocess

REPO = Path(__file__).resolve().parents[2]


def _run(tmp_path: Path, rc_text: str):
    source, home, bindir = tmp_path / "aipp", tmp_path / "home", tmp_path / "bin"
    for d in (source, home / ".local/bin", bindir):
        d.mkdir(parents=True)
    shutil.copy(REPO / "uninstall.sh", source / "uninstall.sh")
    (home / ".local/bin/aipp").symlink_to(source / "uninstall.sh")
    # why: a real sudo would prompt; this one fails so any sudo call shows up
    fake_sudo = bindir / "sudo"
    fake_sudo.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    fake_sudo.chmod(0o755)
    rc = home / ".zshrc"
    rc.write_text(rc_text.format(src=source, home=home), encoding="utf-8")
    result = subprocess.run(
        ["bash", str(source / "uninstall.sh")],
        env={"HOME": str(home), "PATH": f"{bindir}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    return result, home, rc.read_text(encoding="utf-8")


RC = """alias ll=ls
export CLAUDE_CONFIG_DIR="{home}/.claude"
export PATH="$HOME/.local/bin:$PATH" # aipp
export PATH="${{ASDF_DATA_DIR:-$HOME/.asdf}}/shims:$PATH" # aipp
export AI_PROJECT_ROOT_DIR="{src}"
source {src}/.aipp.alias.zshrc
"""


def test_completes_without_alias_link(tmp_path):
    result, _, _ = _run(tmp_path, RC)
    assert result.returncode == 0, result.stderr
    assert "Uninstall complete." in result.stdout


def test_removes_home_link_without_sudo(tmp_path):
    _, home, _ = _run(tmp_path, RC)
    assert not (home / ".local/bin/aipp").is_symlink()


def test_removes_marked_and_legacy_aipp_lines(tmp_path):
    _, home, text = _run(tmp_path, RC)
    assert text == f'alias ll=ls\nexport CLAUDE_CONFIG_DIR="{home}/.claude"\n'


def test_removes_marked_claude_config_dir_line(tmp_path):
    rc = 'export CLAUDE_CONFIG_DIR="{home}/.claude" # aipp\nalias ll=ls\n'
    _, _, text = _run(tmp_path, rc)
    assert text == "alias ll=ls\n"


INSTALL = (REPO / "install.sh").read_text(encoding="utf-8").splitlines()


def test_every_rc_line_install_adds_carries_marker():
    appends = [
        ln
        for ln in INSTALL
        if ">> ~/.bashrc" in ln or ">> ~/.zshrc" in ln or '>> "$rc"' in ln
    ]
    assert len(appends) == 8
    assert all("# aipp" in ln for ln in appends), appends


def test_install_never_sources_rc_files_from_bash():
    assert not [ln for ln in INSTALL if ln.strip().startswith("source ~/.")]
    assert not [ln for ln in INSTALL if "sudo ln" in ln]
