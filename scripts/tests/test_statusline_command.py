"""Tests for the disabled MCP and next-task lines of statusline-command.sh."""

import json
import os
from pathlib import Path
import re
import subprocess
import time
import uuid

import pytest

SCRIPT = Path(__file__).parents[1] / "statusline-command.sh"
LABEL = "mcp"


def run_statusline(
    tmp_path: Path,
    projects: dict,
    tasks: dict | None = None,
    extra: dict | None = None,
    script: Path = SCRIPT,
) -> str:
    """Run the script against a fake config dir.

    Args:
        tmp_path: Directory that holds the fake config and serves as cwd.
        projects: Value of the `projects` key in the fake .claude.json.
        tasks: Content of the fake .taskmaster/tasks/tasks.json, if any.
        extra: Keys merged into the JSON payload sent to the script.
        script: Statusline script to run.

    Returns:
        The stdout of the script.
    """
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / ".claude.json").write_text(json.dumps({"projects": projects}))
    if tasks is not None:
        tasks_file = tmp_path / ".taskmaster" / "tasks" / "tasks.json"
        tasks_file.parent.mkdir(parents=True)
        tasks_file.write_text(json.dumps(tasks))
    payload = {
        "workspace": {"current_dir": "/proj/a", "project_dir": "/proj/a"},
        **(extra or {}),
    }
    result = subprocess.run(
        ["bash", str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={
            **os.environ,
            "CLAUDE_CONFIG_DIR": str(config_dir),
            "CLAUDE_PROJECT_DIR": str(tmp_path),
            # why: keeps the statusline dump out of the real log dir
            "HOME": str(tmp_path / "home"),
        },
        check=True,
    )
    return result.stdout


def test_dumps_input_to_hook_logs_dir(tmp_path):
    """The raw statusline payload lands in $HOME/.cache/claude/logs.

    Args:
        tmp_path (Path): Directory used as cwd and as the fake HOME parent.
    """
    run_statusline(tmp_path, {})
    dump = tmp_path / "home" / ".cache" / "claude" / "logs" / "claude_statusline.json"
    assert json.loads(dump.read_text())["workspace"]["project_dir"] == "/proj/a"
    assert not (tmp_path / "config" / "logs").exists()


def test_shows_only_total_for_current_project(tmp_path):
    projects = {"/proj/a": {"disabledMcpServers": ["aipp:sqlite", "claude.ai Gmail"]}}
    output = run_statusline(tmp_path, projects)
    assert f"{LABEL}(2)" in output
    assert "aipp:sqlite" not in output


def test_ignores_other_projects(tmp_path):
    projects = {
        "/proj/a": {"disabledMcpServers": ["aipp:sqlite"]},
        "/proj/b": {"disabledMcpServers": ["aipp:github", "aipp:notion"]},
    }
    assert f"{LABEL}(1)" in run_statusline(tmp_path, projects)


def test_omits_line_when_nothing_disabled(tmp_path):
    projects = {"/proj/a": {"disabledMcpServers": []}, "/proj/b": {}}
    assert LABEL not in run_statusline(tmp_path, projects)


def test_omits_line_when_project_is_unknown(tmp_path):
    assert LABEL not in run_statusline(tmp_path, {})


def test_next_task_line_shows_total_tasks_of_each_tag(tmp_path):
    tasks = {
        "feat-a": {
            "tasks": [
                {"id": 1, "title": "done one", "status": "done"},
                {"id": 2, "title": "next one", "status": "pending"},
                {"id": 3, "title": "later one", "status": "pending"},
            ]
        },
        "feat-b": {"tasks": [{"id": 7, "title": "only one", "status": "pending"}]},
    }
    output = run_statusline(tmp_path, {}, tasks)
    assert "feat-a(3): #2 next one" in output
    assert "feat-b(1): #7 only one" in output


def test_next_task_line_omits_tag_without_pending_tasks(tmp_path):
    tasks = {"feat-a": {"tasks": [{"id": 1, "title": "t", "status": "done"}]}}
    assert "feat-a" not in run_statusline(tmp_path, {}, tasks)


SESSION = {
    "model": {"id": "claude-opus-5-5", "display_name": "Opus 5.5"},
    "effort": {"level": "high"},
}


def run_served(tmp_path: Path, content: dict | None) -> str:
    """Run the script with a served file for a fresh session.

    Args:
        tmp_path: Directory that holds the fake config and serves as cwd.
        content: JSON written to the served file; None leaves it absent.

    Returns:
        The stdout of the script.
    """
    session_id = str(uuid.uuid4())
    # why: the script reads a fixed /tmp path, so tmp_path cannot hold this file
    path = Path(f"/tmp/claude-served-{session_id}.json")
    if content is not None:
        path.write_text(json.dumps(content), encoding="utf-8")
    try:
        extra = {**SESSION, "session_id": session_id}
        return run_statusline(tmp_path, {}, extra=extra)
    finally:
        path.unlink(missing_ok=True)


def test_served_line_shows_model_and_effort_when_effort_differs(tmp_path):
    output = run_served(tmp_path, {"model": "claude-opus-5-5", "effort": "low"})
    assert "claude-opus-5-5" in output
    assert "▰▱▱▱▱ low" in output


def test_served_line_shows_model_and_effort_when_model_differs(tmp_path):
    output = run_served(tmp_path, {"model": "haiku", "effort": "high"})
    assert "haiku" in output
    assert output.count("▰▰▰▱▱ high") == 2


def test_served_line_shows_model_alone_when_file_has_no_effort(tmp_path):
    output = run_served(tmp_path, {"model": "haiku"})
    assert "haiku" in output
    assert output.count("▰▰▰▱▱ high") == 1


def test_served_line_omitted_when_both_match_session(tmp_path):
    output = run_served(tmp_path, {"model": "claude-opus-5-5", "effort": "high"})
    assert "claude-opus-5-5" not in output
    assert output.count("▰▰▰▱▱ high") == 1


def test_served_line_omitted_after_turn_without_effort(tmp_path):
    assert "claude-opus-5-5" not in run_served(tmp_path, {"model": "claude-opus-5-5"})


def test_served_line_omitted_without_file(tmp_path):
    assert "claude-opus-5-5" not in run_served(tmp_path, None)


def test_served_line_prefixes_skill_name(tmp_path):
    output = run_served(tmp_path, {"skill": "probe", "model": "haiku", "effort": "low"})
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    assert re.search(r"probe\(haiku \S+ ▰▱▱▱▱ low\)", plain)


def test_served_line_appends_skill_tokens(tmp_path):
    output = run_served(
        tmp_path, {"skill": "probe", "model": "haiku", "effort": "low", "tokens": 12345}
    )
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    assert re.search(r"probe\(haiku \S+ ▰▱▱▱▱ low\) · 12k tok", plain)


def test_served_line_omits_tokens_when_absent(tmp_path):
    output = run_served(tmp_path, {"skill": "probe", "model": "haiku", "effort": "low"})
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    assert re.search(r"probe\(haiku \S+ ▰▱▱▱▱ low\)$", plain, re.M)


def test_served_line_marks_forked_skill_even_on_session_model(tmp_path):
    output = run_served(
        tmp_path,
        {"skill": "probe", "model": "claude-opus-5-5", "effort": "high", "fork": True},
    )
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    assert re.search(r" probe\(claude-opus-5-5 \S+ ▰▰▰▱▱ high\)", plain)


def test_pace_shows_equivalent_time_in_hours_and_minutes(tmp_path):
    # why: 3h left = 120 min elapsed; 10% used = 30 min -> 90 min under (1% = 3 min)
    resets_at = int(time.time()) + 3 * 3600
    rate_limits = {
        "five_hour": {"used_percentage": 10, "resets_at": resets_at},
        "seven_day": {"used_percentage": 5},
    }
    output = run_statusline(tmp_path, {}, extra={"rate_limits": rate_limits})
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    assert re.search(r"-\d+\.\d% - 01:30\)", plain)


def run_with_pr_marker(tmp_path: Path, marker_text: str | None) -> str:
    """Run the script for a unique project name, with or without its PR marker.

    Args:
        tmp_path: Directory that holds the fake config and serves as cwd.
        marker_text: Content of the /tmp PR review marker; None skips it.

    Returns:
        The stdout of the script.
    """
    name = f"proj-{uuid.uuid4().hex[:8]}"
    # why: the script reads a fixed /tmp path, so tmp_path cannot hold this file
    marker = Path(f"/tmp/pr-review-{name}.md")
    if marker_text is not None:
        marker.write_text(marker_text, encoding="utf-8")
    try:
        workspace = {"current_dir": f"/x/{name}", "project_dir": f"/x/{name}"}
        return run_statusline(tmp_path, {}, extra={"workspace": workspace})
    finally:
        marker.unlink(missing_ok=True)


def test_pr_review_badge_shown_when_marker_exists(tmp_path):
    out = run_with_pr_marker(
        tmp_path, "## Open PR review\n\nPR #81 (a → b): https://github.com/o/r/pull/81"
    )
    assert "PR #81 review" in out
    assert "https://github.com/o/r/pull/81" in out


def test_pr_review_badge_absent_without_marker(tmp_path):
    assert " review" not in run_with_pr_marker(tmp_path, None)


def test_cost_shows_max_single_request_cost(tmp_path):
    session = f"test-{uuid.uuid4()}"
    plain = ""
    # why: deltas are 0.5, 1.0, 0.2 -> max 1.0 must survive the smaller last request
    for i, total in enumerate((0.5, 1.5, 1.7)):
        extra = {"session_id": session, "cost": {"total_cost_usd": total}}
        run_dir = tmp_path / str(i)
        run_dir.mkdir()
        plain = re.sub(r"\x1b\[[0-9;]*m", "", run_statusline(run_dir, {}, extra=extra))
    Path(f"/tmp/claude-statusline-cost-{session}").unlink(missing_ok=True)
    assert "($1.700 / +$0.200 / " in plain
    assert "\u22a4$1.000 / ↓3)" in plain


def test_tok_shows_last_call_uncached_tokens_with_mean_and_max(tmp_path):
    session = f"test-{uuid.uuid4()}"
    # why: per-call totals (input + cache_creation + output) are 2000, 8000, 500,
    # so mean 3500 and max 8000; the repeated last payload is a re-render with no new
    # API call and the all-zero first render comes before any call, so neither counts
    calls = [
        (0, 0, 0, 0),
        (100, 1400, 0, 500),
        (50, 0, 20000, 7950),
        (10, 290, 30000, 200),
        (10, 290, 30000, 200),
    ]
    plain = ""
    for i, (fresh, created, read, out) in enumerate(calls):
        usage = {
            "input_tokens": fresh,
            "cache_creation_input_tokens": created,
            "cache_read_input_tokens": read,
            "output_tokens": out,
        }
        extra = {"session_id": session, "context_window": {"current_usage": usage}}
        run_dir = tmp_path / str(i)
        run_dir.mkdir()
        plain = re.sub(r"\x1b\[[0-9;]*m", "", run_statusline(run_dir, {}, extra=extra))
    Path(f"/tmp/claude-statusline-tok-{session}").unlink(missing_ok=True)
    assert (
        "tok(\N{DOWNWARDS ARROW}300 \N{UPWARDS ARROW}200"
        " / \N{GREEK SMALL LETTER MU}3k / \N{DOWN TACK}8k)" in plain
    )


def test_duration_shown_on_first_line(tmp_path):
    output = run_statusline(tmp_path, {}, extra={"cost": {"total_duration_ms": 6000}})
    lines = re.sub(r"\x1b\[[0-9;]*m", "", output).splitlines()
    assert "00:06" in lines[0]
    assert "00:06" not in "\n".join(lines[1:])


def test_cache_ttl_shown_on_first_line_after_duration(tmp_path):
    extra = {
        "cost": {"total_duration_ms": 6000},
        "prompt_cache": {"warm": True, "expires_at": int(time.time()) + 290},
    }
    output = run_statusline(tmp_path, {}, extra=extra)
    lines = re.sub(r"\x1b\[[0-9;]*m", "", output).splitlines()
    assert re.search(r"00:06.*\d:\d\d", lines[0])
    assert not re.search(r"\b\d:\d\d\b", "\n".join(lines[1:]))


def run_with_fake_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: str, stale: bool = False
) -> tuple[str, Path, str]:
    """Run the script with a fake `ai-memory` binary first on PATH.

    Args:
        tmp_path: Directory that holds the fake config and serves as cwd.
        monkeypatch: Pytest fixture used to prepend the fake binary dir and set TMPDIR.
        script: Bash body of the fake `ai-memory` binary.
        stale: Pre-create the report file, as a previous render would have.

    Returns:
        The stdout, the pending-proposals file path, and that file's text.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "ai-memory"
    fake.write_text(f"#!/bin/bash\n{script}\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    tmpdir = tmp_path / "tmp"
    tmpdir.mkdir(exist_ok=True)
    monkeypatch.setenv("TMPDIR", str(tmpdir))
    name = f"proj-{uuid.uuid4().hex[:8]}"
    workspace = {"current_dir": f"/x/{name}", "project_dir": f"/x/{name}"}
    if stale:
        stale_dir = tmpdir / "ai-memory-pending.stale0"
        stale_dir.mkdir(mode=0o700)
        (stale_dir / f"{name}.md").write_text("stale", encoding="utf-8")
    output = run_statusline(tmp_path, {}, extra={"workspace": workspace})
    reports = list(tmpdir.glob(f"ai-memory-pending.*/{name}.md"))
    report = reports[0] if reports else tmpdir / f"{name}.md"
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    return output, report, text


PENDING_JSON = json.dumps(
    [
        {
            "id": "id-1",
            "status": "pending",
            "operation": "create",
            "target_path": "gotchas/a.md",
            "kind": "gotcha",
            "title": "Title A",
            "confidence": 0.82,
        },
        {
            "id": "id-2",
            "status": "pending",
            "operation": "update",
            "target_path": "decisions/b.md",
            "kind": "decision",
            "title": "Title B",
            "confidence": 0.5,
        },
    ]
)


def test_memory_pending_badge_links_to_report(tmp_path, monkeypatch):
    out, report, text = run_with_fake_memory(
        tmp_path, monkeypatch, f"echo '{PENDING_JSON}'"
    )
    assert "mem(2)" in out
    assert f"file://{report}" in out
    for expected in (
        "id-1",
        "gotchas/a.md",
        "Title B",
        "ai-memory pending-writes show <id>",
        "ai-memory pending-writes diff <id>",
        "ai-memory pending-writes approve <id>",
        "ai-memory pending-writes reject <id>",
    ):
        assert expected in text


def test_memory_pending_badge_absent_when_no_proposals(tmp_path, monkeypatch):
    out, _, text = run_with_fake_memory(tmp_path, monkeypatch, "echo '[]'", stale=True)
    assert "mem(" not in out
    assert text == ""


def test_memory_pending_badge_absent_when_cli_fails(tmp_path, monkeypatch):
    out, _, _ = run_with_fake_memory(tmp_path, monkeypatch, "exit 1")
    assert "mem(" not in out


def test_memory_pending_badge_absent_when_cli_returns_error_object(
    tmp_path, monkeypatch
):
    out, _, _ = run_with_fake_memory(tmp_path, monkeypatch, """echo '{"error":"x"}'""")
    assert "mem(" not in out


def test_memory_report_lives_in_private_dir(tmp_path, monkeypatch):
    _, report, _ = run_with_fake_memory(tmp_path, monkeypatch, f"echo '{PENDING_JSON}'")
    assert report.parent.parent == tmp_path / "tmp"
    assert report.parent.name.startswith("ai-memory-pending.")
    assert report.parent.stat().st_mode & 0o777 == 0o700


def test_memory_report_dir_reused_across_renders(tmp_path, monkeypatch):
    _, report, _ = run_with_fake_memory(tmp_path, monkeypatch, f"echo '{PENDING_JSON}'")
    workspace = {"current_dir": "/x/again", "project_dir": "/x/again"}
    run_statusline(tmp_path / "again", {}, extra={"workspace": workspace})
    dirs = list((tmp_path / "tmp").glob("ai-memory-pending.*"))
    assert dirs == [report.parent]


def test_memory_report_skips_dir_not_private(tmp_path, monkeypatch):
    open_dir = tmp_path / "tmp" / "ai-memory-pending.open00"
    open_dir.mkdir(parents=True)
    open_dir.chmod(0o755)
    _, report, _ = run_with_fake_memory(tmp_path, monkeypatch, f"echo '{PENDING_JSON}'")
    assert report.exists()
    assert report.parent != open_dir


def run_with_tags(tmp_path: Path, local_tag: str | None, remote_tag: str) -> str:
    """Run a copy of the script inside a fake repo tagged `local_tag`.

    Args:
        tmp_path: Directory that holds the fake repo and config.
        local_tag: Tag created on the fake repo's only commit; None leaves it untagged.
        remote_tag: Value pre-seeded into the remote-tag cache.

    Returns:
        The stdout of the script.
    """
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    for name in ("statusline-command.sh", "statusline-theme.sh"):
        (repo / "scripts" / name).write_text((SCRIPT.parent / name).read_text())
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    if local_tag:
        subprocess.run([*git, "tag", local_tag], check=True)
    # why: a fresh cache skips the background ls-remote, so no network is touched
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "aipp-remote-tag").write_text(remote_tag + "\n")
    return run_statusline(
        tmp_path, {}, script=repo / "scripts" / "statusline-command.sh"
    )


@pytest.mark.parametrize(
    ("local", "remote", "shown"),
    [
        ("v3.6.0", "v3.10.0", True),
        ("v3.6.0", "v3.6.0", False),
        ("v3.6.0", "v3.5.9", False),
    ],
)
def test_update_available_line(tmp_path, local, remote, shown):
    out = run_with_tags(tmp_path, local, remote)
    assert (f"update available: {local} → {remote}" in out) is shown


@pytest.mark.parametrize(
    ("local", "remote"),
    [
        (None, "v3.10.0"),
        ("v3.6.0", ""),
        ("v3.6.0", r"v9.9.9 \e]8;;https://attacker.invalid\e\\"),
    ],
)
def test_update_available_hidden_without_valid_tags(tmp_path, local, remote):
    out = run_with_tags(tmp_path, local, remote)
    assert "update available" not in out
    assert "attacker.invalid" not in out


def test_payload_badges(tmp_path):
    """New payload fields render: api share, modes, root folder and 7d pace; no diff.

    Args:
        tmp_path (Path): Directory used as cwd, project dir and fake HOME parent.
    """
    week_mid = int(time.time()) + 302400
    output = run_statusline(
        tmp_path,
        {},
        extra={
            "cwd": str(tmp_path / "sub" / "dir"),
            "fast_mode": True,
            "thinking": {"enabled": False},
            "output_style": {"name": "Explanatory"},
            "cost": {
                "total_duration_ms": 100000,
                "total_api_duration_ms": 25000,
                "total_lines_added": 42,
                "total_lines_removed": 7,
            },
            "rate_limits": {
                "five_hour": {"used_percentage": 10},
                "seven_day": {"used_percentage": 54, "resets_at": week_mid},
            },
        },
    )
    plain = re.sub(r"\x1b\[[0-9;]*m", "", output)
    assert f"{tmp_path.name}/sub" not in plain and tmp_path.name in plain
    assert "(api 25%)" in plain
    assert "+42/-7" not in plain
    assert "fast" in plain and "no-think" in plain and "Explanatory" in plain
    assert "/ +4.0%)" in plain


def test_spec_line_shows_unfinished_spec_hint(tmp_path):
    spec = tmp_path / ".specs" / "features" / "feat-x"
    spec.mkdir(parents=True)
    (spec / "plan.md").write_text("draft", encoding="utf-8")
    done = tmp_path / ".specs" / "features" / "feat-done"
    done.mkdir()
    (done / "review.md").write_text("x", encoding="utf-8")
    plain = re.sub(r"\x1b\[[0-9;]*m", "", run_statusline(tmp_path, {}))
    assert "feat-x: plan.md awaits user approval" in plain
    assert "feat-done" not in plain


@pytest.mark.parametrize("inside_orig, expected", [(True, "ON"), (False, "OFF")])
def test_caveman_flag_symlink_follows_ccd_original_dir(
    tmp_path, monkeypatch, inside_orig, expected
):
    """A ccd-style symlinked flag counts only when it resolves into the original dir.

    Args:
        tmp_path (Path): Directory used as cwd and fake config parent.
        monkeypatch (pytest.MonkeyPatch): Sets CLAUDE_CONFIG_DIR_ORIG.
        inside_orig (bool): Whether the link target lives in the original dir.
        expected (str): ON/OFF state expected in the tools log.
    """
    orig = tmp_path / "orig"
    target_dir = orig if inside_orig else tmp_path / "elsewhere"
    target_dir.mkdir()
    (target_dir / ".caveman-active").write_text("full\n")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / ".caveman-active").symlink_to(target_dir / ".caveman-active")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR_ORIG", str(orig))
    run_statusline(tmp_path, {})
    log = (tmp_path / "home/.cache/claude/logs/tools.log").read_text()
    assert f"caveman    : {expected}" in log
