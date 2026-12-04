"""Tests for scripts/doctor.sh (aipp --doctor)."""

import json
from pathlib import Path
import shutil
import subprocess

DOCTOR = Path(__file__).parents[1] / "doctor.sh"
TOOLS = [
    "uv",
    "git",
    "claude",
    "jq",
    "serena",
    "rtk",
    "rag-rat",
    "codebase-memory-mcp",
    "bat",
    "fzf",
    "shellcheck",
    "lefthook",
    "ai-memory",
    "tlc",
]


def _stub(bindir, name, body="echo 1.0"):
    f = bindir / name
    f.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    f.chmod(0o755)


def _link_project(proj, source):
    """Make proj look like a project linked by `aipp --claude`."""
    claude = proj / ".claude"
    (claude / "skills").mkdir(parents=True, exist_ok=True)
    (claude / "hooks").mkdir(exist_ok=True)
    (claude / "skills/index.yaml").symlink_to(source / "skills/index.yaml")
    (claude / "hooks/scripts").symlink_to(source / "hooks/scripts")
    (proj / ".mcp.json").symlink_to(source / "claude/.mcp.json")
    (proj / "lefthook.yml").write_text("pre-commit:\n", encoding="utf-8")
    env = {"CLAUDE_PROJECT_DIR": str(proj), "AI_PROJECT_ROOT_DIR": str(source)}
    (claude / "settings.local.json").write_text(
        json.dumps({"env": env}), encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    hook = proj / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nlefthook run pre-commit\n", encoding="utf-8")


def _healthy(tmp_path):
    """Build a fake HOME + aipp SOURCE where every check passes."""
    home, source, bindir = tmp_path / "home", tmp_path / "aipp", tmp_path / "bin"
    for d in (
        home / ".local/bin",
        source / ".venv",
        source / "skills",
        source / "hooks/scripts",
        source / "claude/dev-mods/mod-a",
        bindir,
        home / ".claude/plugins",
        home / ".claude/dev-mods",
    ):
        d.mkdir(parents=True)
    (source / "install.sh").write_text("", encoding="utf-8")
    (source / ".aipp.alias.zshrc").write_text("", encoding="utf-8")
    (source / "skills/index.yaml").write_text("", encoding="utf-8")
    (source / "claude/.mcp.json").write_text("{}", encoding="utf-8")
    (home / ".local/bin/aipp").symlink_to(source / "install.sh")
    (home / ".aipp.alias.zshrc").symlink_to(source / ".aipp.alias.zshrc")
    names = ("rag-rat@rag-rat", "caveman@caveman", "ponytail@ponytail")
    (home / ".claude/plugins/installed_plugins.json").write_text(
        json.dumps({"plugins": {k: [] for k in names}}), encoding="utf-8"
    )
    (source / "claude/settings.json").write_text(
        json.dumps({"enabledPlugins": dict.fromkeys(names, True)}), encoding="utf-8"
    )
    (home / ".claude/settings.json").symlink_to(source / "claude/settings.json")
    (home / ".claude/dev-mods/mod-a").symlink_to(source / "claude/dev-mods/mod-a")
    for t in TOOLS:
        _stub(bindir, t)
    _stub(bindir, "node", "echo v24.1.0")
    # why: jq and git stubs must behave for real; link the system binaries instead
    for real in ("jq", "git"):
        (bindir / real).unlink()
        (bindir / real).symlink_to(shutil.which(real))
    _link_project(tmp_path, source)
    env = {
        "HOME": str(home),
        "PATH": f"{bindir}:{home}/.local/bin:/usr/bin:/bin",
        "AI_PROJECT_ROOT_DIR": str(source),
        "CLAUDE_CONFIG_DIR": str(home / ".claude"),
    }
    return source, bindir, env


def _run(source, env, cwd):
    return subprocess.run(
        ["bash", str(DOCTOR), str(source)],
        env=env,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_healthy_system_exits_zero(tmp_path):
    source, _, env = _healthy(tmp_path)
    r = _run(source, env, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[fail]" not in r.stdout
    assert "[warn]" not in r.stdout


def test_missing_required_tool_fails(tmp_path):
    source, bindir, env = _healthy(tmp_path)
    (bindir / "uv").unlink()
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] uv" in r.stdout


def test_missing_optional_tool_only_warns(tmp_path):
    source, bindir, env = _healthy(tmp_path)
    (bindir / "codebase-memory-mcp").unlink()
    r = _run(source, env, tmp_path)
    assert r.returncode == 0
    assert "[warn] codebase-memory-mcp" in r.stdout


def test_shellcheck_is_checked(tmp_path):
    # why: /usr/bin is on the test PATH; a missing stub would hit host shellcheck
    source, _, env = _healthy(tmp_path)
    r = _run(source, env, tmp_path)
    assert "[ok]   shellcheck" in r.stdout


def test_old_node_warns(tmp_path):
    source, bindir, env = _healthy(tmp_path)
    _stub(bindir, "node", "echo v20.0.0")
    r = _run(source, env, tmp_path)
    assert "[warn] node" in r.stdout


def test_aipp_symlink_wrong_target_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    link = Path(env["HOME"]) / ".local/bin/aipp"
    link.unlink()
    link.symlink_to(tmp_path / "elsewhere.sh")
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] aipp symlink" in r.stdout


def test_missing_venv_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    (source / ".venv").rmdir()
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] venv" in r.stdout


def test_env_mismatch_and_missing_plugin_warn(tmp_path):
    source, _, env = _healthy(tmp_path)
    env["AI_PROJECT_ROOT_DIR"] = "/nope"
    (Path(env["HOME"]) / ".claude/plugins/installed_plugins.json").write_text(
        json.dumps({"plugins": {}}), encoding="utf-8"
    )
    r = _run(source, env, tmp_path)
    assert r.returncode == 0
    assert "[warn] AI_PROJECT_ROOT_DIR" in r.stdout
    assert "[warn] plugin caveman@caveman" in r.stdout


def test_broken_symlink_in_project_claude_dir_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    (tmp_path / ".claude/broken").symlink_to(tmp_path / "gone")
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] broken symlink" in r.stdout


def test_project_settings_root_mismatch_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    settings = tmp_path / ".claude/settings.local.json"
    data = {
        "env": {"CLAUDE_PROJECT_DIR": str(tmp_path), "AI_PROJECT_ROOT_DIR": "/nope"}
    }
    settings.write_text(json.dumps(data), encoding="utf-8")
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] settings.local.json AI_PROJECT_ROOT_DIR" in r.stdout


def test_project_settings_moved_project_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    settings = tmp_path / ".claude/settings.local.json"
    data = {"env": {"CLAUDE_PROJECT_DIR": "/old", "AI_PROJECT_ROOT_DIR": str(source)}}
    settings.write_text(json.dumps(data), encoding="utf-8")
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] settings.local.json CLAUDE_PROJECT_DIR" in r.stdout


def test_project_settings_missing_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    (tmp_path / ".claude/settings.local.json").unlink()
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] settings.local.json" in r.stdout


def test_missing_project_link_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    (tmp_path / ".claude/skills/index.yaml").unlink()
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] missing .claude/skills/index.yaml" in r.stdout


def test_invalid_mcp_json_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    (tmp_path / ".mcp.json").unlink()
    (tmp_path / ".mcp.json").write_text("{broken", encoding="utf-8")
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] .mcp.json is not valid JSON" in r.stdout


def test_global_settings_not_linked_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    link = Path(env["HOME"]) / ".claude/settings.json"
    link.unlink()
    link.write_text("{}", encoding="utf-8")
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert f"[fail] {env['HOME']}/.claude/settings.json" in r.stdout


def test_dev_mod_not_linked_fails(tmp_path):
    source, _, env = _healthy(tmp_path)
    (Path(env["HOME"]) / ".claude/dev-mods/mod-a").unlink()
    r = _run(source, env, tmp_path)
    assert r.returncode == 1
    assert "[fail] dev-mod mod-a" in r.stdout


def test_installed_but_disabled_plugin_warns(tmp_path):
    source, _, env = _healthy(tmp_path)
    settings = source / "claude/settings.json"
    settings.write_text(
        json.dumps({"enabledPlugins": {"caveman@caveman": False}}), encoding="utf-8"
    )
    r = _run(source, env, tmp_path)
    assert r.returncode == 0
    assert "[warn] plugin caveman@caveman not enabled" in r.stdout


def test_lefthook_not_installed_in_git_hooks_warns(tmp_path):
    source, _, env = _healthy(tmp_path)
    (tmp_path / ".git/hooks/pre-commit").unlink()
    r = _run(source, env, tmp_path)
    assert r.returncode == 0
    assert "[warn] git hooks not installed" in r.stdout
