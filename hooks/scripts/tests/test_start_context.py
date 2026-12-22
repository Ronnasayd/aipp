"""Tests for the session-start glossary reference."""

# pylint: disable=missing-param-doc,missing-return-doc
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import start_context
import utils

GLOSSARY = """# Ctx

## Language

**Role agent**:
An agent with one job.
_Avoid_: Persona

**Dev-mod**:
An interface extension.
"""


@pytest.fixture(autouse=True)
def payload_cwd_is_project_root(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop the real session's root from overriding the test's tmp cwd."""
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)


def test_no_glossary_emits_nothing(tmp_path: Path) -> None:
    """A repo without a glossary adds no section."""
    assert start_context.glossary_reference({"cwd": str(tmp_path)}) == ""


def test_glossary_lists_path_and_term_names_only(tmp_path: Path) -> None:
    """The section names the file and its terms, without definitions."""
    (tmp_path / "GLOSSARY.md").write_text(GLOSSARY, encoding="utf-8")

    text = start_context.glossary_reference({"cwd": str(tmp_path)})

    assert "`GLOSSARY.md`" in text
    assert "Role agent, Dev-mod" in text
    assert "An agent with one job" not in text


def test_glossary_map_wins_over_root_glossary(tmp_path: Path) -> None:
    """A multi-context repo points at the map instead of one glossary."""
    (tmp_path / "GLOSSARY.md").write_text(GLOSSARY, encoding="utf-8")
    (tmp_path / "GLOSSARY-MAP.md").write_text("# Glossary Map\n", encoding="utf-8")

    text = start_context.glossary_reference({"cwd": str(tmp_path)})

    assert "`GLOSSARY-MAP.md`" in text
    assert "Role agent" not in text


def test_extra_allowed_unset_emits_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """No PROTECT_FILES_EXTRA_ALLOWED adds no section."""
    monkeypatch.delenv("PROTECT_FILES_EXTRA_ALLOWED", raising=False)
    assert start_context.extra_allowed_paths() == ""


def test_extra_allowed_blank_emits_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """A blank value (installer default) adds no section."""
    monkeypatch.setenv("PROTECT_FILES_EXTRA_ALLOWED", " ; , ")
    assert start_context.extra_allowed_paths() == ""


def test_extra_allowed_lists_each_pattern(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each comma/semicolon-separated entry is listed."""
    monkeypatch.setenv("PROTECT_FILES_EXTRA_ALLOWED", "/tmp/a, ~/b/**:r;/c")
    section = start_context.extra_allowed_paths()
    assert "PROTECT_FILES_EXTRA_ALLOWED" in section
    for entry in ("`/tmp/a`", "`~/b/**:r`", "`/c`"):
        assert entry in section


def test_extra_allowed_included_in_optional_sections(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The section reaches the hook's additionalContext."""
    monkeypatch.setenv("PROTECT_FILES_EXTRA_ALLOWED", "/tmp/xyz")
    assert "`/tmp/xyz`" in start_context.optional_sections({"cwd": str(tmp_path)})


@pytest.mark.parametrize("value", [None, "0", "true"])
def test_autonomous_section_absent_unless_exactly_one(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    """Only AIPP_AUTONOMOUS=1 reports autonomous mode; anything else is silent."""
    if value is None:
        monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)
    else:
        monkeypatch.setenv("AIPP_AUTONOMOUS", value)
    assert start_context.autonomous_mode_notice() == ""


def test_autonomous_section_in_optional_sections(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """AIPP_AUTONOMOUS=1 adds the autonomous-mode notice to session context."""
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    sections = start_context.optional_sections({"cwd": str(tmp_path)})
    assert "AUTONOMOUS MODE ACTIVE" in sections


def test_autonomous_section_carries_full_mode_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Autonomous rules live only in the notice, so it must carry all of them."""
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    notice = start_context.autonomous_mode_notice()
    for rule in (
        "Never ask the user",
        "Task request = authorization to change code",
        "auto-approved, autonomous mode",
        "feature branch + pull request",
        "protect_branches.py",
        "BLOCKED / TRIED / NEED",
    ):
        assert rule in notice


def test_agent_instructions_have_no_autonomous_section() -> None:
    """Interactive sessions must not see autonomous-mode rules at all."""
    instructions = Path(__file__).resolve().parents[3] / "instructions"
    text = (instructions / "agent.instructions.md").read_text(encoding="utf-8")
    assert "AIPP_AUTONOMOUS" not in text


def test_strip_frontmatter_drops_leading_frontmatter() -> None:
    """Frontmatter is removed; body keeps its own --- separators."""
    text = "---\ndescription: x\n---\nbody\n\n---\n\nmore"
    assert start_context.strip_frontmatter(text) == "\nbody\n\n---\n\nmore"


@pytest.mark.parametrize(
    "text",
    ["intro\n\n---\n\nrest", "a\n---\nb\n---\nc", "---\nunclosed"],
)
def test_strip_frontmatter_keeps_text_without_frontmatter(text: str) -> None:
    """Horizontal rules or an unclosed block must not cut the text."""
    assert start_context.strip_frontmatter(text) == text


def test_main_emits_instructions_without_frontmatter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """SessionStart context carries the instruction body, not its frontmatter."""
    instructions = tmp_path / ".claude/instructions"
    instructions.mkdir(parents=True)
    (instructions / "agent.instructions.md").write_text(
        "---\ndescription: hidden-meta\n---\n# Rules\n\nkeep-this-body\n",
        encoding="utf-8",
    )
    payload = {"cwd": str(tmp_path), "hook_event_name": "SessionStart"}
    monkeypatch.setattr("sys.argv", ["start_context.py", "--rules"])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))

    try:
        start_context.main()
    except SystemExit:
        pass

    output = json.loads(capsys.readouterr().out)
    context = output["hookSpecificOutput"]["additionalContext"]
    assert "keep-this-body" in context
    assert "hidden-meta" not in context


def run_main(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    event: str,
    *args: str,
) -> str:
    """Run main() on a tmp project and return its additionalContext."""
    instructions = tmp_path / ".claude/instructions"
    instructions.mkdir(parents=True, exist_ok=True)
    (instructions / "agent.instructions.md").write_text(
        "# Rules\n\nrule-body\n", encoding="utf-8"
    )
    monkeypatch.setattr(start_context, "optional_sections", lambda _payload: "")
    payload = {"cwd": str(tmp_path), "hook_event_name": event, "session_id": "s1"}
    monkeypatch.setattr("sys.argv", ["start_context.py", *args])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    try:
        start_context.main()
    except SystemExit:
        pass
    return json.loads(capsys.readouterr().out)["hookSpecificOutput"][
        "additionalContext"
    ]


def test_session_start_puts_precedence_before_rules(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """AGENTS.md precedence is stated before the rules it ranks."""
    context = run_main(monkeypatch, tmp_path, capsys, "SessionStart", "--rules")
    assert "AGENTS.md" in context
    assert context.index("override") < context.index("rule-body")


def test_prompt_submit_off_cycle_emits_only_precedence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """Off-cycle prompts re-assert precedence without repeating the rules."""
    monkeypatch.setattr(start_context, "read_loop_count", lambda *_a: 0)
    monkeypatch.setattr(start_context, "bump_loop_count", lambda *_a: None)
    context = run_main(monkeypatch, tmp_path, capsys, "UserPromptSubmit")
    assert context == start_context.PRECEDENCE_NOTICE
    assert "AGENTS.md rules" in context and "override" in context


def test_docker_files_with_any_prefix_found_in_any_subfolder(tmp_path: Path) -> None:
    """Prefixed Dockerfiles and compose files are listed from nested folders."""
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    for name in (
        "api.Dockerfile",
        "Dockerfile",
        "Dockerfile.dev",
        "dev.docker-compose.yml",
        "prod-docker-compose.yaml",
        "docker-compose.override.yml",
        "docker-compose.json",
        "notadockerfile.txt",
    ):
        (nested / name).write_text("", encoding="utf-8")

    text = start_context.find_config_files({"cwd": str(tmp_path)})

    for name in (
        "api.Dockerfile",
        "Dockerfile",
        "Dockerfile.dev",
        "dev.docker-compose.yml",
        "prod-docker-compose.yaml",
        "docker-compose.override.yml",
    ):
        assert f"`a/b/{name}`" in text
    assert "docker-compose.json" not in text
    assert "notadockerfile.txt" not in text


def test_docker_files_listed_even_when_gitignored(tmp_path: Path) -> None:
    """Gitignored Docker files still show; gitignored config files do not."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text(
        "ignored/\nlocal.Dockerfile\nsecret.config.json\n", encoding="utf-8"
    )
    (tmp_path / "ignored").mkdir()
    (tmp_path / "ignored" / "docker-compose.yml").write_text("", encoding="utf-8")
    (tmp_path / "local.Dockerfile").write_text("", encoding="utf-8")
    (tmp_path / "secret.config.json").write_text("", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "Dockerfile").write_text("", encoding="utf-8")

    text = start_context.find_config_files({"cwd": str(tmp_path)})

    assert "`ignored/docker-compose.yml`" in text
    assert "`local.Dockerfile`" in text
    assert "secret.config.json" not in text
    assert "node_modules" not in text


@pytest.mark.parametrize(
    "heavy_dir", ["dist", "build", "target", ".next", "venv", "env", "vendor"]
)
def test_docker_walk_skips_build_and_vendor_dirs(
    tmp_path: Path, heavy_dir: str
) -> None:
    """Build/vendor trees are not scanned for Docker files."""
    (tmp_path / heavy_dir / "pkg").mkdir(parents=True)
    (tmp_path / heavy_dir / "pkg" / "Dockerfile").write_text("", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("", encoding="utf-8")

    text = start_context.find_config_files({"cwd": str(tmp_path)})

    assert "`Dockerfile`" in text
    assert heavy_dir not in text


def test_project_ports_rendering_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Project listeners render as header, blank line, rows sorted by pid."""
    real_root = os.path.realpath(tmp_path)
    monkeypatch.setattr(
        utils, "_listen_ports_by_pid", lambda: {"20": {8080}, "10": {3001, 3000}}
    )
    monkeypatch.setattr(utils, "_pid_cwd", lambda _pid: real_root)
    monkeypatch.setattr(utils, "_pid_cmdline", lambda pid: f"cmd{pid}")

    assert start_context.project_ports({"cwd": str(tmp_path)}) == (
        "## Project services running on the following ports\n\n"
        "- PID 10 | ports 3000,3001 | `cmd10`\n"
        "- PID 20 | ports 8080 | `cmd20`"
    )


def test_config_glob_lists_root_files_only(tmp_path: Path) -> None:
    """`*config*` matches only files at the project root, not nested ones."""
    (tmp_path / "app.config.json").write_text("", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "nested.config.json").write_text("", encoding="utf-8")

    text = start_context.find_config_files({"cwd": str(tmp_path)})

    assert "`app.config.json`" in text
    assert "nested.config.json" not in text


HOOK_OUTPUT_LIMIT = 10_000
REPO_ROOT = Path(__file__).resolve().parents[3]


def run_hook(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    cwd: Path,
    *args: str,
    event: str = "SessionStart",
) -> str:
    """Run main() with CLI args and return its additionalContext, "" if silent."""
    payload = {"cwd": str(cwd), "hook_event_name": event, "session_id": "s1"}
    monkeypatch.setattr("sys.argv", ["start_context.py", *args])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit) as exit_info:
        start_context.main()
    assert not exit_info.value.code
    out = capsys.readouterr().out
    return (
        json.loads(out)["hookSpecificOutput"]["additionalContext"]
        if out.strip()
        else ""
    )


def write_project(
    root: Path, claude_md: str | None, agents_md: str | None, rules: str = "rule-body"
) -> None:
    """Create a linked project with the given instruction files."""
    instructions = root / ".claude/instructions"
    instructions.mkdir(parents=True)
    (instructions / "agent.instructions.md").write_text(
        f"---\ndescription: x\n---\n\n## Mandatory rules\n\n{rules}\n",
        encoding="utf-8",
    )
    for name, text in (("CLAUDE.md", claude_md), ("AGENTS.md", agents_md)):
        if text is not None:
            (root / name).write_text(text, encoding="utf-8")


AGENTS_WITH_RULES = "# Project\n\n## Mandatory rules\n\nrule-body\n"


@pytest.mark.parametrize(
    ("files", "sent"),
    [
        (("# I\n\n@AGENTS.md\n", AGENTS_WITH_RULES), False),
        (("# I\n\n@./AGENTS.md\n", AGENTS_WITH_RULES), False),
        ((None, AGENTS_WITH_RULES), True),
        (("Read [`AGENTS.md`](AGENTS.md).\n", AGENTS_WITH_RULES), True),
        (("Use `@AGENTS.md` here\n", AGENTS_WITH_RULES), True),
        (("```\n@AGENTS.md\n```\n", AGENTS_WITH_RULES), True),
        (("@AGENTS.md.bak\n", AGENTS_WITH_RULES), True),
        (("mail me@AGENTS.md\n", AGENTS_WITH_RULES), True),
        (("@AGENTS.md\n", "# Project only\n"), True),
        (("@AGENTS.md\n", None), True),
    ],
)
def test_rules_hook_sends_rules_only_when_claude_md_does_not_load_them(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    files: tuple[str | None, str | None],
    sent: bool,
) -> None:
    """A CLAUDE.md that imports the rules silences the hook; any other sends them."""
    write_project(tmp_path, *files)
    context = run_hook(monkeypatch, capsys, tmp_path, "--rules")
    assert ("rule-body" in context) is sent
    assert bool(context) is sent


def test_rules_hook_is_silent_without_instructions_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """A project that disabled agent.instructions.md gets no rules and no error."""
    assert run_hook(monkeypatch, capsys, tmp_path, "--rules") == ""


def test_context_hook_never_carries_the_rules(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """Rules and project context use separate outputs, so each has its own limit."""
    write_project(tmp_path, None, None)
    monkeypatch.setattr(start_context, "optional_sections", lambda _p: "\n\nextra")
    context = run_hook(monkeypatch, capsys, tmp_path)
    assert "rule-body" not in context
    assert context.startswith(f"# {start_context.PRECEDENCE_NOTICE}")
    assert "MANDATORY: Communicate" in context and "extra" in context


def test_prompt_submit_resends_rules_on_cycle_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """The rules hook counts prompts on its own and repeats every fifth one."""
    write_project(tmp_path, None, None)
    counts: dict[str, int] = {}
    monkeypatch.setattr(
        start_context, "read_loop_count", lambda _c, name, _s: counts.get(name, 0)
    )
    monkeypatch.setattr(
        start_context,
        "bump_loop_count",
        lambda _c, name, _s, count: counts.update({name: count}),
    )
    monkeypatch.setattr(start_context, "optional_sections", lambda _p: "")
    sent = []
    for _ in range(5):
        run_hook(monkeypatch, capsys, tmp_path, event="UserPromptSubmit")
        sent.append(
            run_hook(monkeypatch, capsys, tmp_path, "--rules", event="UserPromptSubmit")
        )
    assert [bool(s) for s in sent] == [False, False, False, False, True]
    assert "rule-body" in sent[-1]
    assert counts == {"start-context-calls": 5, "start-context-rules-calls": 5}


@pytest.mark.parametrize("args", [("--rules",), ()])
def test_hook_output_fits_claude_code_limit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    args: tuple[str, ...],
) -> None:
    """Over 10,000 characters Claude Code keeps only a 2,000-character preview."""
    instructions = tmp_path / ".claude/instructions"
    instructions.mkdir(parents=True)
    source = REPO_ROOT / "instructions/agent.instructions.md"
    (instructions / source.name).write_text(
        source.read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    context = run_hook(monkeypatch, capsys, tmp_path, *args)
    assert context
    assert len(context) <= HOOK_OUTPUT_LIMIT, (
        f"{len(context)} characters: shorten instructions/agent.instructions.md "
        "or the start_context.py sections"
    )


def test_settings_register_both_outputs_on_both_events() -> None:
    """Each event runs the context output and the rules output."""
    settings = json.loads((REPO_ROOT / "claude/settings.json").read_text("utf-8"))
    for event in ("SessionStart", "UserPromptSubmit"):
        commands = [
            hook["command"]
            for group in settings["hooks"][event]
            for hook in group["hooks"]
            if "start_context.py" in hook["command"]
        ]
        assert sorted(c.endswith(" --rules") for c in commands) == [False, True]
