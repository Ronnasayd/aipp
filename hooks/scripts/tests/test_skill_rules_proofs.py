"""Tests for how skill_rules.py recognizes proofs in tool calls (issue 155)."""

# pylint: disable=missing-param-doc,missing-return-doc,missing-type-doc,missing-any-param-doc
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import skill_rules
from test_skill_rules import MEMORY, STAGED_RULES, bash


@pytest.mark.parametrize(
    ("pattern", "command", "proven"),
    [
        ("git commit", "git log --grep commit", False),
        ("git commit", "git show commit", False),
        ("git commit", "git diff commit", False),
        ("git commit", "git -C commit status", False),
        ("git commit", "git commit --dry-run -m x", False),
        ("git commit", "git help commit", False),
        ("git commit", "git -C repo commit -m x", True),
        ("git commit", "git -c user.name=x commit -m y", True),
        ("git commit", "bash -c 'git commit -m x'", True),
        ("git commit", 'sh -ec "git add . && git commit -m x"', True),
        ("git commit", "(cd a && git commit -m x)", True),
        ("git commit", "sha=$(git commit -m x)", True),
        ("git commit", "if true; then git commit -m x; fi", True),
        ("git commit", "for f in a; do git commit -m $f; done", True),
        ("git commit", "echo $(git log --grep commit)", False),
        ("validate_plan.py", "python3 -I s/validate_plan.py f", True),
        ("validate_plan.py", "python3 -u -X dev s/validate_plan.py", True),
        ("validate_plan.py", "uv run --project X python -I validate_plan.py", True),
        ("validate_plan.py", "python3 -W ignore validate_plan.py", True),
        ("playwright", "pnpm exec playwright test", True),
        ("playwright", "yarn playwright test", True),
        ("playwright", "npm exec playwright test", True),
        ("playwright", "bunx playwright test", True),
        ("playwright", "npx -y playwright test", True),
        ("playwright", "npx --yes playwright test", True),
        ("playwright", "npx @playwright/test test", True),
        ("playwright", "npm exec -- playwright test", True),
        ("playwright", "yarn add playwright", False),
    ],
)
def test_command_phrase_shell_and_wrappers(pattern, command, proven) -> None:
    """Issue 155: contiguous subcommand, shell structures, package runners."""
    assert skill_rules.command_matches(pattern, command) is proven


GLOB = "file(.specs/features/*/request.md)"


@pytest.mark.parametrize(
    ("payload", "proven"),
    [
        (
            {
                "tool_name": "Write",
                "tool_input": {"file_path": "./.specs/features/x/request.md"},
            },
            True,
        ),
        (
            {
                "tool_name": "Write",
                "tool_input": {"file_path": "/wt/b/.specs/features/x/request.md"},
            },
            True,
        ),
        (
            {
                **bash("cat > .specs/features/x/request.md <<'EOF'\nhi\nEOF"),
                "cwd": "/p",
            },
            True,
        ),
        ({**bash("echo hi >>.specs/features/x/request.md"), "cwd": "/p"}, True),
        ({**bash("printf x | tee -a features/x/request.md"), "cwd": "/p/.specs"}, True),
        ({**bash("cat > request.md"), "cwd": "/p/.specs/features/x"}, True),
        ({**bash("cat .specs/features/x/request.md"), "cwd": "/p"}, False),
        ({**bash("cat > notes.md"), "cwd": "/p/.specs/features/x"}, False),
    ],
)
def test_file_proof_paths_and_shell_writes(payload: dict, proven: bool) -> None:
    """Issue 155: ./, worktrees and Bash redirects/tee count as writes."""
    assert skill_rules.proof_matches(GLOB, payload) is proven


@pytest.mark.parametrize(
    ("tool", "tool_input", "proven"),
    [
        ("mcp__plugin_ai-memory_ai-memory__memory_write_page", {}, True),
        ("mcp__plugin_ai-memory_ai-memory__memory_query", {}, False),
        (
            "mcp__aipp_mcp-manager__call_tool",
            {"server": "ai-memory", "tool_name": "memory_write_page"},
            True,
        ),
        (
            "mcp__aipp_mcp-manager__call_tool",
            {"server": "ai-memory", "tool_name": "memory_query"},
            False,
        ),
    ],
)
def test_mcp_proof_with_tool(tool: str, tool_input: dict, proven: bool) -> None:
    """Issue 155: mcp(server/tool) pins the tool, so reads do not prove a write."""
    payload = {"tool_name": tool, "tool_input": tool_input}
    assert (
        skill_rules.proof_matches("mcp(ai-memory/memory_write_page)", payload) is proven
    )


@pytest.mark.parametrize(
    ("code", "proven"),
    [
        (
            "from mcp_bridge import call_mcp_tool\n"
            "call_mcp_tool('playwright', 'x', {})",
            True,
        ),
        ("from servers import playwright\nplaywright.browser_navigate(url='x')", True),
        ("print('no browser')", False),
    ],
)
def test_mcp_manager_execute_code(code: str, proven: bool) -> None:
    """Issue 155: mcp-manager execute_code that calls the server proves mcp()."""
    payload = {
        "tool_name": "mcp__aipp_mcp-manager__execute_code",
        "tool_input": {"code": code},
    }
    assert skill_rules.proof_matches("mcp(playwright)", payload) is proven


@pytest.mark.parametrize(
    ("command", "proven"),
    [
        ("ai-memory write-page --path a.md", True),
        ("ai-memory read-page --path a.md", False),
        ("ai-memory search x", False),
        ("ai-memory status", False),
    ],
)
def test_memory_rule_needs_a_write(command: str, proven: bool) -> None:
    """Issue 155: reading memory does not satisfy the memory rule."""
    assert skill_rules.item_matches(MEMORY[0], bash(command)) is proven


def test_subagent_counts_on_subagent_stop_only() -> None:
    """Issue 155: launching an agent proves nothing; its SubagentStop does."""
    launch = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Agent",
        "tool_input": {"subagent_type": "reviewer", "run_in_background": True},
    }
    done = {
        "hook_event_name": "SubagentStop",
        "agent_type": "reviewer",
        "agent_id": "a",
    }
    assert not skill_rules.proof_matches("subagent(reviewer)", launch)
    assert skill_rules.proof_matches("subagent(reviewer)", done)
    assert not skill_rules.proof_matches("subagent(other)", done)


@pytest.mark.parametrize(
    ("message", "skips"),
    [
        ("- RULE_SKIP: plan — short path", {"plan": "short path"}),
        ("**RULE_SKIP: plan** — short path", {"plan": "short path"}),
        ("`RULE_SKIP: plan \u2013 short path`", {"plan": "short path"}),
        ("RULE_SKIP: plan-short path", {"plan": "short path"}),
        ("RULE_SKIP: plan — a; RULE_SKIP: docs — b", {"plan": "a;", "docs": "b"}),
        ("RULE_SKIP: plan-review \u2013 short", {"plan-review": "short"}),
        ("RULE_SKIP: plan-review-short", {"plan-review": "short"}),
        ("RULE_SKIP: plan —", {}),
        ("RULE_SKIP: plan — `", {}),
    ],
)
def test_skip_line_markdown_forms(message: str, skips: dict) -> None:
    """Issue 155: RULE_SKIP survives markdown, en-dash, tight hyphen, two per line."""
    stages = skill_rules.parse_rules(STAGED_RULES)
    stages[0].append({**stages[0][0], "id": "plan-review"})
    st = {"stages": stages, "skips": {}}
    skill_rules.record_skips(st, message)
    assert st["skips"] == skips


@pytest.mark.parametrize(
    ("pattern", "command", "proven"),
    [
        ("git commit", "git", False),
        ("git commit", "(git commit)", True),
        ("git commit", "(cd a && git commit)", True),
    ],
)
def test_command_edges(pattern, command, proven) -> None:
    """Mutation: a short command and a closing paren on the last word."""
    assert skill_rules.command_matches(pattern, command) is proven


def test_subagent_tool_call_is_not_its_stop() -> None:
    """Mutation: a subagent's own tool call carries agent_type but is not the end."""
    call = {**bash("ls"), "agent_id": "a", "agent_type": "reviewer"}
    assert not skill_rules.proof_matches("subagent(reviewer)", call)


def test_short_relative_path_does_not_match_longer_glob() -> None:
    """Mutation: a path with fewer parts than the glob never matches."""
    payload = {"tool_name": "Write", "tool_input": {"file_path": "request.md"}}
    assert not skill_rules.proof_matches(GLOB, payload)


@pytest.mark.parametrize("bad", [1, 3.5, True, "x", ["a"]])
def test_non_dict_tool_input_proves_nothing(bad) -> None:
    """Fuzz: a malformed tool_input is rejected, never raised on."""
    payload = {"tool_name": "Bash", "tool_input": bad}
    assert not skill_rules.proof_matches("command(git commit)", payload)
    assert not skill_rules.proof_matches("file(a/*)", payload)
