"""Installers must run cleanly in a fresh project: no AGENTS.md, no git repo."""

import json
from pathlib import Path
import re
import subprocess

import pytest

SCRIPTS = Path(__file__).parents[1]
INSTALLERS = ["claude.install.sh", "gemini.install.sh", "antigravity.install.sh"]


def _function(script: str, name: str) -> str:
    text = (SCRIPTS / script).read_text(encoding="utf-8")
    match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.M | re.S)
    assert match, f"{name} not found in {script}"
    return match.group(0)


HELPERS = "_install-helpers.sh"


@pytest.mark.parametrize("script", INSTALLERS)
def test_installers_source_shared_helpers(script):
    text = (SCRIPTS / script).read_text(encoding="utf-8")
    assert f'source "$(dirname "${{BASH_SOURCE[0]}}")/{HELPERS}"' in text
    assert "replace_between() {" not in text
    assert "extract_applyto() {" not in text


def test_extract_applyto_reads_frontmatter(tmp_path):
    rule = tmp_path / "rule.md"
    rule.write_text('---\napplyTo: "**/*.py"\n---\nbody\n', encoding="utf-8")
    code = _function(HELPERS, "extract_applyto") + 'extract_applyto "$1"'
    result = subprocess.run(
        ["bash", "-c", code, "_", str(rule)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.stdout == "**/*.py\n"


def test_replace_between_creates_missing_file(tmp_path):
    target = tmp_path / "AGENTS.md"
    code = _function(HELPERS, "replace_between")
    code += 'replace_between "<A>" "<B>" "body" "$1"'
    result = subprocess.run(
        ["bash", "-c", code, "_", str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert target.read_text(encoding="utf-8") == "\n<A>\nbody\n<B>\n"


def _lefthook_block() -> str:
    text = (SCRIPTS / "claude.install.sh").read_text(encoding="utf-8")
    start = text.index('if ! git -C "$LOCAL" rev-parse')
    return text[start : text.index('git_exclude "lefthook.yml"')]


def test_lefthook_install_skipped_outside_git(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "lefthook"
    fake.write_text("#!/bin/sh\necho CALLED\nexit 128\n", encoding="utf-8")
    fake.chmod(0o755)
    local = tmp_path / "proj"
    local.mkdir()
    result = subprocess.run(
        ["bash", "-c", _lefthook_block()],
        env={"PATH": f"{bin_dir}:/usr/bin:/bin", "LOCAL": str(local)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert "CALLED" not in result.stdout
    assert result.returncode == 0


def test_lefthook_install_preserves_hooks_without_mapfile(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "lefthook"
    fake.write_text("#!/bin/sh\necho CALLED\n", encoding="utf-8")
    fake.chmod(0o755)
    source = tmp_path / "src"
    (source / "lefthook" / "scripts").mkdir(parents=True)
    stub = source / "lefthook" / "scripts" / "legacy_hooks.sh"
    stub.write_text('echo "PRESERVE $*"\n', encoding="utf-8")
    local = tmp_path / "proj"
    local.mkdir()
    subprocess.run(["git", "init", "-q", str(local)], check=True)
    config = (SCRIPTS.parent / "lefthook" / "lefthook.yml").read_text(encoding="utf-8")
    (local / "lefthook.yml").write_text(config, encoding="utf-8")
    # why: macOS /bin/bash is 3.2, which has no mapfile builtin
    result = subprocess.run(
        ["bash", "-c", "enable -n mapfile\n" + _lefthook_block()],
        env={
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "LOCAL": str(local),
            "SOURCE": str(source),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    hooks = (
        "pre-commit commit-msg post-commit post-checkout"
        " post-merge post-rewrite pre-push"
    )
    assert f"PRESERVE preserve {hooks}" in result.stdout
    assert "CALLED" in result.stdout


def _harness_block() -> str:
    text = (SCRIPTS / "claude.install.sh").read_text(encoding="utf-8")
    start = text.index('mkdir -p "$LOCAL/.tlc/harness"')
    return text[start : text.index('git_exclude ".tlc/"')]


def test_harness_ship_gate_generated_from_project(tmp_path):
    local = tmp_path / "proj"
    for name in ("src", "docs", ".git", "node_modules"):
        (local / name).mkdir(parents=True)
    result = subprocess.run(
        ["bash", "-c", _harness_block()],
        env={
            "PATH": "/usr/bin:/bin",
            "LOCAL": str(local),
            "SOURCE": str(SCRIPTS.parent),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    config = json.loads(
        (local / ".tlc/harness/config.json").read_text(encoding="utf-8")
    )
    assert config["shipGate"]["runtimePathPrefixes"] == config["codePaths"]
    assert sorted(config["codePaths"]) == [".tlc", "docs", "src"]
    assert config["shipGate"]["evidenceDir"] == f"{local}/.tlc/evidence"
    assert config["shipGate"]["enabled"] is True


def _run_helper(name: str, call: str, env: dict[str, str]) -> None:
    code = _function(HELPERS, name) + call
    result = subprocess.run(
        ["bash", "-c", code],
        env={"PATH": "/usr/bin:/bin", **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_reset_dir_replaces_symlink_with_empty_dir(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "keep.md").write_text("x", encoding="utf-8")
    link = tmp_path / "instructions"
    link.symlink_to(real)
    _run_helper("reset_dir", 'reset_dir "$D"', {"D": str(link)})
    assert link.is_dir() and not link.is_symlink()
    assert not list(link.iterdir())
    assert (real / "keep.md").exists()


def test_link_skills_relinks_toolkit_skills_only(tmp_path):
    source = tmp_path / "src"
    (source / "skills" / "group" / "alpha").mkdir(parents=True)
    (source / "skills" / "group" / "alpha" / "SKILL.md").write_text("a", "utf-8")
    (source / "skills" / "index.yaml").write_text("i", encoding="utf-8")
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "stale").symlink_to(source / "skills" / "gone")
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (dest / "mine").symlink_to(foreign)
    _run_helper(
        "link_skills", 'link_skills "$DEST"', {"SOURCE": str(source), "DEST": str(dest)}
    )
    assert not (dest / "stale").is_symlink()
    assert (dest / "mine").resolve() == foreign
    assert (dest / "alpha").resolve() == source / "skills" / "group" / "alpha"
    assert (dest / "index.yaml").resolve() == source / "skills" / "index.yaml"


def test_write_agents_pointer_points_to_agents_md(tmp_path):
    target = tmp_path / "GEMINI.md"
    _run_helper("write_agents_pointer", 'write_agents_pointer "$T"', {"T": str(target)})
    text = target.read_text(encoding="utf-8")
    assert text.startswith("# Instructions\n")
    assert "Always Read and follow [`AGENTS.md`](AGENTS.md)." in text


def test_replace_between_replaces_existing_block(tmp_path):
    target = tmp_path / "AGENTS.md"
    target.write_text("top\n<A>\nold\n<B>\nbottom\n", encoding="utf-8")
    _run_helper(
        "replace_between",
        'replace_between "<A>" "<B>" "new" "$T"',
        {"T": str(target)},
    )
    assert target.read_text(encoding="utf-8") == "top\n<A>\nnew\n<B>\nbottom\n"
