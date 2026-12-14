"""Tests for the per-skill rules hook (skill_rules.py)."""

# pylint: disable=missing-param-doc,missing-return-doc,missing-type-doc,missing-any-param-doc
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import io
import json
from pathlib import Path
import re
import tempfile

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import skill_rules

SID = "sess-1234-abcd"

EXEC_RULES = """---
rules:
  - id: validate-checks
    require: ["command(validate_checks.py)"]
    step: "Validate feature"
  - id: gate
    require: ["command(validate_verification.py)"]
    step: "Gate"
---

Body text.
"""


@pytest.fixture(name="project")
def project_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A project with installed skills, temp dir isolated per test."""
    root = tmp_path / "proj"
    (root / ".claude" / "skills").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    monkeypatch.setattr(skill_rules, "STATE_DIR", tmp_path / "state")
    add_skill(root, "sd-lean-execute", EXEC_RULES)
    return root


def add_skill(root: Path, name: str, text: str) -> Path:
    """Install a RULES.md for a skill."""
    path = root / ".claude" / "skills" / name / "RULES.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    payload: dict,
) -> dict:
    """Run the hook in-process; return its parsed stdout, {} when silent."""
    payload = {"session_id": SID, **payload}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        skill_rules.main()
    out = capsys.readouterr().out.strip()
    return json.loads(out) if out else {}


def skill_call(skill: str, agent_id: str | None = None) -> dict:
    """PostToolUse payload of a Skill tool call."""
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Skill",
        "tool_input": {"skill": skill},
    }
    if agent_id:
        payload["agent_id"] = agent_id
    return payload


def bash(command: str, **extra: object) -> dict:
    """PostToolUse payload of a Bash call."""
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command, **extra},
    }


STOP = {"hook_event_name": "Stop", "last_assistant_message": "done"}


def state() -> dict:
    """Current session state, {} when absent."""
    path = skill_rules.state_path(SID)
    return json.loads(path.read_text()) if path.exists() else {}


def test_skill_call_activates_and_lists_rules(monkeypatch, capsys, project) -> None:
    """Criteria 1, 1a: activation sets stage 0 and summarises the rules."""
    out = run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    assert state()["skill"] == "sd-lean-execute"
    assert state()["stage"] == 0 and state()["proofs"] == []
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "- validate-checks: Validate feature" in context
    assert "RULE_SKIP: <id> — <reason>" in context
    assert str(project / ".claude/skills/sd-lean-execute/RULES.md") in context


def test_skill_without_rules_leaves_state(monkeypatch, capsys, project) -> None:
    """Criterion 1: a skill with no RULES.md changes nothing."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    assert run(monkeypatch, capsys, skill_call("caveman:caveman")) == {}
    assert state()["skill"] == "sd-lean-execute"


def test_prefixed_skill_looks_up_full_name_then_suffix(
    monkeypatch, capsys, project
) -> None:
    """Criterion 1: full dir name first, then the part after ':'."""
    add_skill(project, "tech-leads-club:tlc-implement", EXEC_RULES)
    run(monkeypatch, capsys, skill_call("tech-leads-club:tlc-implement"))
    assert state()["rules_path"].endswith("tech-leads-club:tlc-implement/RULES.md")
    add_skill(project, "ponytail-review", EXEC_RULES)
    run(monkeypatch, capsys, skill_call("ponytail:ponytail-review"))
    assert state()["rules_path"].endswith("/ponytail-review/RULES.md")


def test_same_skill_reactivated_keeps_state(monkeypatch, capsys, project) -> None:
    """Criterion 2: re-invoking the active skill keeps its proofs."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(monkeypatch, capsys, bash("python3 validate_checks.py x"))
    assert run(monkeypatch, capsys, skill_call("sd-lean-execute")) == {}
    assert state()["proofs"] == ["command(validate_checks.py)"]


def test_typed_slash_command_activates(monkeypatch, capsys, project) -> None:
    """Criterion 3: /skill in the prompt activates; plain text does not."""
    run(
        monkeypatch,
        capsys,
        {"hook_event_name": "UserPromptSubmit", "prompt": "aprovado"},
    )
    assert state() == {}
    prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "/sd-lean-execute foo"}
    out = run(monkeypatch, capsys, prompt)
    assert state()["skill"] == "sd-lean-execute"
    assert out["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"


def test_subagent_skill_call_does_not_activate(monkeypatch, capsys, project) -> None:
    """Criterion 4: a Skill call with agent_id leaves the active skill alone."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute", agent_id="a1"))
    assert state() == {}


@pytest.mark.parametrize(
    ("pattern", "command", "proven"),
    [
        ("validate_checks.py", "uv run skills/x/scripts/validate_checks.py feat", True),
        (
            "validate_checks.py",
            'env -u T python3 ".claude/skills/a:b/scripts/validate_checks.py" f',
            True,
        ),
        ("validate_checks.py", "rtk proxy grep -n x skills/validate_checks.py", False),
        (
            "validate_checks.py",
            "sed -n 1,40p skills/x/scripts/validate_checks.py",
            False,
        ),
        ("validate_checks.py", "for f in validate_checks.py; do ls $f; done", False),
        ("validate_checks.py", "cat validate_checks.py.bak", False),
        ("check_proofs.py", "echo x && python3 ./check_proofs.py", True),
        ("check_commit.py", "python3 s/check_commit.py --help", False),
        ("git commit", "rtk git commit -m x", True),
        ("git commit", "git status", False),
        ("pytest", "uv run --frozen pytest -q", True),
        ("check_proofs.py", "cat <<EOF\ncheck_proofs.py\nEOF", False),
        ("check_proofs.py", "timeout 60 bash scripts/check_proofs.py", True),
    ],
)
def test_command_matching(pattern: str, command: str, proven: bool) -> None:
    """Criterion 5: the program run must be the pattern's, wrappers skipped."""
    assert skill_rules.command_matches(pattern, command) is proven


def test_background_bash_proves_nothing() -> None:
    """Criterion 5: run_in_background has no exit code yet."""
    payload = bash("python3 validate_checks.py", run_in_background=True)
    assert not skill_rules.proof_matches("command(validate_checks.py)", payload)


def test_settings_never_register_on_failure() -> None:
    """Criteria 6, 11: registered on prompt, tool use and stop; never on failure."""
    settings = json.loads(
        (Path(__file__).parents[3] / "claude/settings.json").read_text()
    )
    hooks = settings["hooks"]

    def count(event: str) -> int:
        return sum(
            "skill_rules.py" in h["command"]
            for g in hooks.get(event, [])
            for h in g["hooks"]
        )

    events = ("UserPromptSubmit", "PostToolUse", "SubagentStop", "Stop")
    assert [count(e) for e in events] == [1, 1, 1, 1]
    assert count("PostToolUseFailure") == 0
    assert not any("checklist_context_watch" in json.dumps(g) for g in hooks.values())


def test_stop_blocks_with_pending_rules(monkeypatch, capsys, project) -> None:
    """Criterion 7: the block reason lists each pending rule and the file."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(monkeypatch, capsys, bash("python3 validate_checks.py feat"))
    out = run(monkeypatch, capsys, STOP)
    assert out["decision"] == "block"
    assert "- gate: Gate (needs command(validate_verification.py))" in out["reason"]
    assert "validate-checks" not in out["reason"]
    assert str(project / ".claude/skills/sd-lean-execute/RULES.md") in out["reason"]


def test_stop_allows_and_clears_when_done(monkeypatch, capsys, project) -> None:
    """Criterion 8: last stage proven → silent stop, state deleted."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(
        monkeypatch,
        capsys,
        bash("python3 validate_checks.py && python3 validate_verification.py"),
    )
    assert run(monkeypatch, capsys, STOP) == {}
    assert state() == {}


def test_no_active_skill_is_silent(monkeypatch, capsys, project) -> None:
    """Criterion 9: nothing active → nothing printed, no state written."""
    assert run(monkeypatch, capsys, bash("python3 validate_checks.py")) == {}
    assert run(monkeypatch, capsys, STOP) == {}
    assert state() == {}


def test_codex_payload_is_ignored(monkeypatch, capsys, project) -> None:
    """Criterion 9a: turn_id (Codex) → no-op."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    assert run(monkeypatch, capsys, {**STOP, "turn_id": "t1"}) == {}
    assert state()["skill"] == "sd-lean-execute"


def test_sd_lean_execute_rules_file() -> None:
    """Criterion 10: the shipped RULES.md parses with the four command/skill rules."""
    text = (Path(__file__).parents[3] / "skills/sd-lean-execute/RULES.md").read_text()
    stages = skill_rules.parse_rules(text)
    rules = {r["id"]: r["require"] for r in stages[0]}
    assert rules["validate-checks"] == ["command(validate_checks.py)"]
    assert rules["implement"] == ["skill(tlc-implement)"]
    assert rules["proofs"] == ["command(check_proofs.py)"]
    assert rules["gate"] == ["command(validate_verification.py)"]


@pytest.mark.parametrize(
    ("proof", "payload", "proven"),
    [
        ("skill(ponytail-review)", skill_call("ponytail:ponytail-review"), True),
        ("skill(ponytail-review)", skill_call("ponytail-review-x"), False),
        ("skill(tlc-implement)", skill_call("tlc-implement"), True),
        (
            "subagent(reviewer-specialist)",
            {"hook_event_name": "SubagentStop", "agent_type": "reviewer-specialist"},
            True,
        ),
        (
            "subagent(reviewer-specialist)",
            {"tool_name": "Agent", "tool_input": {"subagent_type": "general-purpose"}},
            False,
        ),
        ("tool(AskUserQuestion)", {"tool_name": "AskUserQuestion"}, True),
        ("tool(AskUserQuestion)", {"tool_name": "Bash"}, False),
    ],
)
def test_proof_kinds(proof: str, payload: dict, proven: bool) -> None:
    """Criteria 12, 13, 15: skill suffix, subagent type, tool name."""
    assert skill_rules.proof_matches(proof, payload) is proven


@pytest.mark.parametrize(
    ("tool", "key", "rel", "proven"),
    [
        ("Write", "file_path", ".specs/features/x/review.md", True),
        ("Edit", "file_path", "docs/review.md", False),
        ("MultiEdit", "file_path", ".specs/features/a/b/review.md", False),
        ("Write", "file_path", ".specs/features/x/review/review.md", False),
        ("NotebookEdit", "notebook_path", ".specs/features/x/review.md", True),
        ("Read", "file_path", ".specs/features/x/review.md", False),
    ],
)
def test_file_proof(project: Path, tool: str, key: str, rel: str, proven: bool) -> None:
    """Criterion 14: relative or absolute glob match on edit tools only."""
    payload = {"tool_name": tool, "tool_input": {key: str(project / rel)}}
    assert (
        skill_rules.proof_matches("file(.specs/features/*/review.md)", payload)
        is proven
    )
    assert skill_rules.proof_matches(f"file({project}/{rel})", payload) is (
        tool != "Read"
    )


def test_subagent_evidence_counts(monkeypatch, capsys, project) -> None:
    """Criterion 16: a proof from a subagent's tool call counts."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    sub = {
        **bash("python3 validate_checks.py && validate_verification.py"),
        "agent_id": "a1",
    }
    run(monkeypatch, capsys, sub)
    assert run(monkeypatch, capsys, STOP) == {}


def test_concurrent_writers_keep_every_proof(project: Path) -> None:
    """Criterion 17: parallel PostToolUse runs lose no proof; no state, no write."""
    import multiprocessing  # pylint: disable=import-outside-toplevel

    path = skill_rules.state_path(SID)
    skill_rules.record_proofs(path, bash("python3 validate_checks.py"))
    assert not path.exists()
    stages = [
        [
            {
                "id": f"r{i}",
                "require": [f"command(s{i}.py)"],
                "skippable": False,
                "step": "",
            }
            for i in range(8)
        ]
    ]
    path.write_text(
        json.dumps(
            {
                "skill": "x",
                "rules_path": "x",
                "stages": stages,
                "stage": 0,
                "proofs": [],
                "skips": {},
            }
        )
    )
    procs = [
        multiprocessing.Process(
            target=skill_rules.record_proofs, args=(path, bash(f"python3 s{i}.py"))
        )
        for i in range(8)
    ]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join()
    assert len(json.loads(path.read_text())["proofs"]) == 8


STAGED_RULES = """---
rules:
  - id: plan
    require: ["command(validate_plan.py)"]
    skippable: true
    step: "Plan"
  - pause: plan approval
  - id: build
    require: ["command(git commit)"]
    step: "Build"
  - id: docs
    require: ["skill(generate-docs)"]
    skippable: true
    step: "Docs"
  - id: memory
    step: "Memory"
---
"""


def stop(message: str = "done") -> dict:
    """Stop payload with a final message."""
    return {"hook_event_name": "Stop", "last_assistant_message": message}


@pytest.fixture(name="staged")
def staged_fixture(monkeypatch, capsys, project) -> Path:
    """A two-stage skill, activated."""
    add_skill(project, "sd-lean", STAGED_RULES)
    run(monkeypatch, capsys, skill_call("sd-lean"))
    return project


def test_pause_allows_stop_and_advances(monkeypatch, capsys, staged) -> None:
    """Criteria 18, 19: stage 0 proven, stage 1 untouched → allow at the pause."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    assert run(monkeypatch, capsys, stop()) == {}
    assert state()["stage"] == 1
    run(monkeypatch, capsys, skill_call("generate-docs"))
    out = run(monkeypatch, capsys, stop())
    assert (
        "- build: Build" in out["reason"]
        and "plan" not in out["reason"].split("\n", 1)[1]
    )


def test_stage_zero_blocks_without_later_rules(monkeypatch, capsys, staged) -> None:
    """Criterion 19: only the current stage is required."""
    out = run(monkeypatch, capsys, stop())
    assert "- plan: Plan" in out["reason"] and "build" not in out["reason"]


def test_past_the_pause_is_checked_in_same_stop(monkeypatch, capsys, staged) -> None:
    """Criterion 18: next stage already has a proof → keep checking it."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f && git commit -m x"))
    out = run(monkeypatch, capsys, stop())
    assert state()["stage"] == 1
    assert "- docs: Docs (needs skill(generate-docs))" in out["reason"]
    assert "Reminders:\n- memory: Memory" in out["reason"]
    assert "Skippable: docs." in out["reason"]


def test_reminders_block_once_then_clear(monkeypatch, capsys, staged) -> None:
    """Criteria 20, 8: proven stage with unshown reminders blocks once."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f && git commit -m x"))
    run(monkeypatch, capsys, skill_call("generate-docs"))
    out = run(monkeypatch, capsys, stop())
    assert out["reason"] == "Reminders before you stop:\n- memory: Memory"
    assert run(monkeypatch, capsys, stop()) == {}
    assert state() == {}


def test_rule_skip_on_skippable_only(monkeypatch, capsys, staged) -> None:
    """Criterion 21: skippable waived; non-skippable refused; empty reason ignored."""
    assert run(monkeypatch, capsys, stop("RULE_SKIP: plan — resume")) == {}
    assert state()["skips"] == {"plan": "resume"}
    run(monkeypatch, capsys, bash("git commit -m x"))
    out = run(monkeypatch, capsys, stop("RULE_SKIP: build - nope\nRULE_SKIP: docs —"))
    assert "build is not skippable" in out["reason"]
    assert "docs" in state()["stages"][1][1]["id"] and "docs" not in state()["skips"]


@pytest.mark.parametrize(
    ("message", "allowed"),
    [
        ("BLOCKED / TRIED / NEED\nx", True),
        ("**BLOCKED**: x\nTRIED: y\nNEED: z", True),
        ("- blocked on y", False),
        ("## Blocked", False),
        ("> **BLOCKED** / TRIED / NEED", True),
        ("this is not BLOCKED here", False),
    ],
)
def test_blocked_line_allows_and_keeps(
    monkeypatch, capsys, staged, message, allowed
) -> None:
    """Criterion 22: a line starting BLOCKED lets the stop through, state kept."""
    out = run(monkeypatch, capsys, stop(message))
    assert (out == {}) is allowed
    assert state()["stage"] == 0


def test_cap_warns_and_clears(monkeypatch, capsys, staged) -> None:
    """Criteria 23, 24: 2 blocks, then systemMessage; BLOCKED does not count."""
    assert run(monkeypatch, capsys, stop())["decision"] == "block"
    run(monkeypatch, capsys, stop("BLOCKED / TRIED / NEED"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"
    out = run(monkeypatch, capsys, stop())
    assert "plan" in out["systemMessage"]
    assert state() == {}


def test_count_resets_on_advance_and_activation(monkeypatch, capsys, staged) -> None:
    """Criterion 24: advancing a stage or activating another skill zeroes the count."""
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, stop("RULE_SKIP: plan — resume"))
    assert state()["stage"] == 1
    run(monkeypatch, capsys, skill_call("generate-docs"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"
    assert run(monkeypatch, capsys, stop())["decision"] == "block"
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"


REPO = Path(__file__).parents[3]


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("no frontmatter", "no frontmatter"),
        ("---\nrules: [\n---\n", "invalid YAML"),
        ("---\nrules: []\n---\n", "no rules"),
        ("---\nother: 1\n---\n", "no rules"),
        ("---\nrules:\n  - step: x\n---\n", "exactly one of id or pause"),
        ("---\nrules:\n  - id: a\n    pause: p\n---\n", "exactly one of id or pause"),
        ("---\nrules:\n  - id: a\n  - id: a\n---\n", "duplicate id a"),
        ("---\nrules:\n  - id: a\n    require: x\n---\n", "require must be a list"),
        ("---\nrules:\n  - id: a\n    skippable: 'yes'\n---\n", "skippable must be"),
        ("---\nrules:\n  - pause: p\n  - id: a\n---\n", "pause must sit"),
        ("---\nrules:\n  - id: a\n  - pause: p\n---\n", "pause must sit"),
        (
            "---\nrules:\n  - id: a\n  - pause: p\n  - pause: q\n  - id: b\n---\n",
            "pause",
        ),
        (
            '---\nrules:\n  - id: a\n    require: ["gate(lint)"]\n---\n',
            "unknown proof gate(lint)",
        ),
    ],
)
def test_parse_errors(text: str, error: str) -> None:
    """Criterion 25: every malformed shape is rejected with its reason."""
    with pytest.raises(skill_rules.RulesError, match=re.escape(error)):
        skill_rules.parse_rules(text)


def test_invalid_rules_keep_previous_state(monkeypatch, capsys, project) -> None:
    """Criterion 25: invalid file → not activated, previous state kept."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    bad = add_skill(
        project, "broken", '---\nrules:\n  - id: a\n    require: ["gate(x)"]\n---\n'
    )
    out = run(monkeypatch, capsys, skill_call("broken"))
    context = out["hookSpecificOutput"]["additionalContext"]
    assert str(bad) in context and "unknown proof gate(x)" in context
    assert state()["skill"] == "sd-lean-execute"


UI_GATE = ["mcp(playwright) | mcp(chrome-devtools) | command(playwright)"]
MEMORY = [
    "skill(ai-memory-durable-pages) | command(ai-memory write-page)"
    " | mcp(ai-memory/memory_write_page)"
]

SHIPPED = {
    "sd-lean": (
        2,
        {"build": ["command(git commit)"], "ui-gate": UI_GATE, "memory": MEMORY},
    ),
    "sd-lean-planning": (2, {"checks": ["command(validate_checks.py)"]}),
    "sd-planning": (3, {"spec-review": ["skill(sd-review-spec)"]}),
    "sd-execute": (1, {"implement": ["command(git commit)"], "taskmaster-sync": []}),
    "sd-lean-execute": (1, {"quality": ["skill(ponytail-review)"], "memory": MEMORY}),
}


@pytest.mark.parametrize("skill", sorted(SHIPPED))
def test_shipped_rules(skill: str) -> None:
    """Criterion 26: each RULES.md parses; paused skills' stage 0 is skippable."""
    text = (REPO / "skills" / skill / "RULES.md").read_text(encoding="utf-8")
    stages = skill_rules.parse_rules(text)
    n_stages, expected = SHIPPED[skill]
    assert len(stages) == n_stages
    rules = {r["id"]: r["require"] for stage in stages for r in stage}
    for rule_id, require in expected.items():
        assert rules[rule_id] == require
    if n_stages > 1:
        assert all(r["skippable"] for r in stages[0])
    assert not text.split("---", 2)[2].strip(), (
        "frontmatter only; SKILL.md holds the detail"
    )


def test_checklists_gone_and_manifest_lists_rules() -> None:
    """Criterion 27: no CHECKLIST.md left; manifest lists RULES.md."""
    assert not list((REPO / "skills").glob("*/CHECKLIST.md"))
    assert not (REPO / "hooks/scripts/checklist_context_watch.py").exists()
    manifest = json.loads((REPO / "skills/manifest.json").read_text(encoding="utf-8"))
    for skill in SHIPPED:
        assert "RULES.md" in manifest[skill]["files"]
        assert "CHECKLIST.md" not in manifest[skill]["files"]


def test_empty_skip_reason_does_not_swallow_next_line(
    monkeypatch, capsys, staged
) -> None:
    """Review F1: an empty RULE_SKIP reason never eats the following line."""
    run(monkeypatch, capsys, stop("RULE_SKIP: request —\nRULE_SKIP: plan — short path"))
    assert "request" not in state()["skips"]
    assert state()["stage"] == 1


def test_commit_before_stage_done_does_not_open_next(
    monkeypatch, capsys, staged
) -> None:
    """Review F2: a commit while stage 0 is pending is not the build starting."""
    run(monkeypatch, capsys, bash("git commit -m 'docs: adr'"))
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    assert run(monkeypatch, capsys, stop()) == {}
    assert state()["stage"] == 1


def test_commit_after_stage_done_opens_next(monkeypatch, capsys, staged) -> None:
    """Review F2: a commit after stage 0 is proven means the agent passed the pause."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    run(monkeypatch, capsys, bash("git commit -m 'feat: s1'"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"
    assert state()["stage"] == 1


def test_pending_block_marks_reminders_shown(monkeypatch, capsys, staged) -> None:
    """Criterion 7: reminders listed in a pending block are not re-blocked later."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f && git commit -m x"))
    assert "Reminders:" in run(monkeypatch, capsys, stop())["reason"]
    run(monkeypatch, capsys, skill_call("generate-docs"))
    assert run(monkeypatch, capsys, stop()) == {}


def test_reminder_block_outside_the_cap(monkeypatch, capsys, staged) -> None:
    """Criterion 20: the reminder block does not use up a retry."""
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, bash("python3 validate_plan.py f && git commit -m x"))
    run(monkeypatch, capsys, skill_call("generate-docs"))
    assert run(monkeypatch, capsys, stop())["reason"].startswith("Reminders before")
    assert run(monkeypatch, capsys, stop()) == {}


def test_activation_marks_skippable(monkeypatch, capsys, project) -> None:
    """Criterion 1a: skippable rules are marked in the summary."""
    add_skill(project, "sd-lean", STAGED_RULES)
    out = run(monkeypatch, capsys, skill_call("sd-lean"))
    assert "- plan: Plan (skippable)" in out["hookSpecificOutput"]["additionalContext"]


def test_finish_resets_count(monkeypatch, capsys, project) -> None:
    """Criterion 8: finishing zeroes the count, so a new run gets its 2 blocks."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(monkeypatch, capsys, stop())
    cmd = "python3 validate_checks.py && python3 validate_verification.py"
    run(monkeypatch, capsys, bash(cmd))
    assert run(monkeypatch, capsys, stop()) == {}
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"
    assert run(monkeypatch, capsys, stop())["decision"] == "block"


def test_slash_token_without_rules_is_ignored(monkeypatch, capsys, project) -> None:
    """Criterion 3: the first /token has no RULES.md → nothing activates."""
    prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "see /tmp then /sd-lean"}
    run(monkeypatch, capsys, prompt)
    assert state() == {}


@pytest.mark.parametrize(
    ("pattern", "command", "proven"),
    [
        ("git commit", "git commit -m x", True),
        ("git commit", "commit git", False),
        ("pytest", "timeout -s KILL 60 pytest -q", True),
        ("pytest", "uv run --with httpx pytest", True),
        ("pytest", "python -m pytest -q", True),
    ],
)
def test_command_word_order_and_wrapper_flags(pattern, command, proven) -> None:
    """Criterion 5 and review F4: order enforced; wrapper flags with values skipped."""
    assert skill_rules.command_matches(pattern, command) is proven


@pytest.mark.parametrize(
    ("tool", "tool_input", "proven"),
    [
        ("mcp__playwright__browser_navigate", {}, True),
        ("mcp__aipp_playwright__browser_click", {}, True),
        ("mcp__plugin_x_playwright__browser_click", {}, True),
        ("mcp__aipp_mcp-manager__call_tool", {"server": "playwright"}, True),
        ("mcp__aipp_mcp-manager__call_tool", {"server": "serena"}, False),
        ("mcp__notplaywright__x", {}, False),
        ("Bash", {"command": "playwright"}, False),
    ],
)
def test_mcp_proof(tool: str, tool_input: dict, proven: bool) -> None:
    """mcp(<server>): direct MCP tool name, or mcp-manager call_tool on that server."""
    payload = {"tool_name": tool, "tool_input": tool_input}
    assert skill_rules.proof_matches("mcp(playwright)", payload) is proven


@pytest.mark.parametrize(
    ("payload", "proven"),
    [
        (bash("npx playwright test"), True),
        ({"tool_name": "mcp__playwright__browser_snapshot", "tool_input": {}}, True),
        ({"tool_name": "mcp__chrome-devtools__take_snapshot", "tool_input": {}}, True),
        (bash("npm test"), False),
    ],
)
def test_alternatives_any_proves(payload: dict, proven: bool) -> None:
    """A require item with ' | ' is met by any one alternative."""
    assert skill_rules.item_matches(UI_GATE[0], payload) is proven


def test_alternative_item_counts_as_one_proof(monkeypatch, capsys, project) -> None:
    """The whole item is stored as proven, so the rule passes."""
    add_skill(
        project,
        "ui",
        f"---\nrules:\n  - id: ui\n    require: {json.dumps(UI_GATE)}\n---\n",
    )
    run(monkeypatch, capsys, skill_call("ui"))
    run(monkeypatch, capsys, bash("npx playwright test"))
    assert run(monkeypatch, capsys, STOP) == {}


def test_unknown_alternative_is_rejected() -> None:
    """Every alternative must be a known proof."""
    text = '---\nrules:\n  - id: a\n    require: ["tool(X) | gate(y)"]\n---\n'
    with pytest.raises(
        skill_rules.RulesError, match=re.escape("unknown proof gate(y)")
    ):
        skill_rules.parse_rules(text)


def prompt(text: str = "hi") -> dict:
    """UserPromptSubmit payload."""
    return {"hook_event_name": "UserPromptSubmit", "prompt": text}


def test_proof_from_earlier_stage_does_not_count(monkeypatch, capsys, staged) -> None:
    """Issue 155 bug 1: a commit seen before the pause does not prove build."""
    run(monkeypatch, capsys, bash("git commit -m 'docs: adr'"))
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    assert run(monkeypatch, capsys, stop()) == {}
    run(monkeypatch, capsys, skill_call("generate-docs"))
    out = run(monkeypatch, capsys, stop())
    assert (
        "- build: Build (needs command(git commit), seen before stage 2)"
        in (out["reason"])
    )


def test_pause_holds_until_next_stage_has_a_proof(monkeypatch, capsys, staged) -> None:
    """Issue 155 bug 2: talk after the plan never blocks or burns the cap."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    for _ in range(4):
        assert run(monkeypatch, capsys, stop()) == {}
    assert state()["stage"] == 1


def test_skip_of_next_stage_does_not_end_pause(monkeypatch, capsys, staged) -> None:
    """Issue 155 bug 2: a RULE_SKIP alone does not start the next stage."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    assert run(monkeypatch, capsys, stop("RULE_SKIP: docs — none")) == {}
    assert run(monkeypatch, capsys, stop()) == {}


def test_user_prompt_resets_the_cap(monkeypatch, capsys, staged) -> None:
    """Issue 155: blocks from an earlier turn do not count against this one."""
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, prompt())
    assert run(monkeypatch, capsys, stop())["decision"] == "block"


def test_active_skill_prompt_resets_the_cap(monkeypatch, capsys, staged) -> None:
    """PR 156 review: /skill re-sent while active is still a new turn."""
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, prompt("/sd-lean keep going"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"


def test_new_proof_resets_the_cap(monkeypatch, capsys, project) -> None:
    """Issue 155: progress between blocks gives back the retries."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, stop())
    run(monkeypatch, capsys, bash("python3 validate_checks.py"))
    assert run(monkeypatch, capsys, stop())["decision"] == "block"


def test_blocked_message_records_no_skip(monkeypatch, capsys, staged) -> None:
    """Issue 155: a BLOCKED stop does not also waive rules."""
    run(monkeypatch, capsys, stop("BLOCKED / TRIED / NEED\nRULE_SKIP: plan — x"))
    assert state()["skips"] == {}


def test_subagent_stop_records_proof(monkeypatch, capsys, project) -> None:
    """Issue 155: the hook records proofs on SubagentStop."""
    add_skill(
        project,
        "sub",
        '---\nrules:\n  - id: r\n    require: ["subagent(reviewer)"]\n---\n',
    )
    run(monkeypatch, capsys, skill_call("sub"))
    run(
        monkeypatch,
        capsys,
        {"hook_event_name": "SubagentStop", "agent_type": "reviewer"},
    )
    assert run(monkeypatch, capsys, STOP) == {}


def test_state_lives_outside_tmp_with_full_session_id() -> None:
    """Issue 155: /tmp is writable by the agent; the state is not kept there."""
    path = skill_rules.state_path("../abcdefgh-1234-x")
    assert path.parent == skill_rules.STATE_DIR
    assert path.name == "skill-rules-.._abcdefgh-1234-x.json".replace("..", "__")


def test_finish_leaves_no_files(monkeypatch, capsys, project) -> None:
    """Issue 155: finishing removes the state; the empty lock file stays."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(
        monkeypatch,
        capsys,
        bash("python3 validate_checks.py && python3 validate_verification.py"),
    )
    assert run(monkeypatch, capsys, STOP) == {}
    assert [p.suffix for p in skill_rules.STATE_DIR.iterdir()] == [".lock"]


def test_other_skill_parks_progress(monkeypatch, capsys, staged) -> None:
    """Issue 155: /sd-lean-execute then /sd-lean resume keeps sd-lean's stage."""
    run(monkeypatch, capsys, bash("python3 validate_plan.py f"))
    run(monkeypatch, capsys, stop())
    assert state()["stage"] == 1
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    assert state()["skill"] == "sd-lean-execute"
    out = run(monkeypatch, capsys, prompt("/sd-lean resume"))
    assert "stage 2 of 2" in out["hookSpecificOutput"]["additionalContext"]
    assert state()["skill"] == "sd-lean" and state()["stage"] == 1
    assert "command(validate_plan.py)" in state()["proofs"]


def test_finish_restores_parked_skill(monkeypatch, capsys, staged) -> None:
    """Issue 155: a parked skill survives the other one finishing."""
    run(monkeypatch, capsys, skill_call("sd-lean-execute"))
    run(
        monkeypatch,
        capsys,
        bash("python3 validate_checks.py && python3 validate_verification.py"),
    )
    assert run(monkeypatch, capsys, STOP) == {}
    assert state()["skill"] == "sd-lean"


@pytest.mark.parametrize(
    "text",
    [
        "see /tmp then /sd-lean",
        "/sd-lean: build it",
        "run `/sd-lean` now",
        "/x:sd-lean",
    ],
)
def test_prompt_activates_first_skill_with_rules(
    monkeypatch, capsys, project, text
) -> None:
    """Issue 155: the first /name that has a RULES.md activates."""
    add_skill(project, "sd-lean", STAGED_RULES)
    run(monkeypatch, capsys, prompt(text))
    assert state()["rules_path"].endswith("sd-lean/RULES.md")


def test_path_in_prompt_does_not_activate(monkeypatch, capsys, project) -> None:
    """A path that ends in a skill name is not a slash command."""
    add_skill(project, "sd-lean", STAGED_RULES)
    run(monkeypatch, capsys, prompt("open /home/x/sd-lean please"))
    assert state() == {}
