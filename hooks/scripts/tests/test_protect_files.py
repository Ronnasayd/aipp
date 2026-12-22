"""Regression suite for protect_files.py false positives seen in real session logs."""

# pylint: disable=missing-param-doc,missing-return-doc,redefined-outer-name
# pylint: disable=missing-any-param-doc,missing-type-doc,missing-yield-doc
# pylint: disable=missing-yield-type-doc
# why: test names state intent; pytest fixtures need no param docs

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

HOOK = Path(__file__).parents[1].joinpath("protect_files.py")


@pytest.fixture(scope="module")
def sandbox():
    """Project + fake aipp root + fake config dir, all outside the /tmp allowlist."""
    # why: /tmp/** is allowlisted by the hook, so a pytest tmp_path would make
    # every outside-project assertion pass vacuously.
    cache = Path.home() / ".cache"
    cache.mkdir(exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix="protect-files-test-", dir=cache))
    proj, aipp, cfg = base / "proj", base / "aipp", base / "cfg"
    files = {
        proj / "README.md": "x",
        proj / "sub" / "dir" / "a.txt": "x",
        proj / ".env": "K=v",
        proj / ".env.example": "K=",
        proj / "example.env": "K=",
        proj / ".git" / "hooks" / "pre-commit": "x",
        proj / ".git" / "config": "x",
        aipp / "lefthook" / "lefthook.yml": "x",
        aipp / "skills" / "s" / "x.md": "x",
        aipp / ".env": "K=v",
        cfg / "projects" / "p" / "tool-results" / "a.txt": "x",
        cfg / "skills" / "synced" / "k" / "SKILL.md": "x",
        cfg / "logs" / "hooks.log": "x",
        base / ".cache" / "claude" / "logs" / "hooks.log": "x",
        base / "outside" / "secret.txt": "x",
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    (proj / "lefthook.yml").symlink_to(aipp / "lefthook" / "lefthook.yml")
    (proj / ".claude" / "skills").mkdir(parents=True)
    (proj / ".claude" / "skills" / "s").symlink_to(aipp / "skills" / "s")
    (proj / "escape").symlink_to(base / "outside")
    yield {"base": base, "proj": proj, "aipp": aipp, "cfg": cfg}
    shutil.rmtree(base)


def run_hook(
    sandbox, tool_input: dict, tool_name: str = "Bash", autonomous: str = ""
) -> tuple[int, dict | None]:
    """Feed one tool call to the hook; return (exit code, parsed deny JSON)."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PROTECT_FILES_EXTRA_ALLOWED", "PROTECT_FILES_MCP_ALLOWLIST")
    }
    env |= {
        "CLAUDE_PROJECT_DIR": str(sandbox["proj"]),
        "AI_PROJECT_ROOT_DIR": str(sandbox["aipp"]),
        "CLAUDE_CONFIG_DIR": str(sandbox["cfg"]),
        # why: base is HOME, so HOOK_LOGS_DIR lands in the sandbox, outside /tmp
        "HOME": str(sandbox["base"]),
        "AIPP_AUTONOMOUS": autonomous,
    }
    proc = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"tool_name": tool_name, "tool_input": tool_input}),
        capture_output=True,
        text=True,
        cwd=sandbox["proj"],
        env=env,
        check=False,
    )
    deny = None
    if proc.returncode == 2:
        deny = json.loads(proc.stderr.strip().splitlines()[-1])
    return proc.returncode, deny


ALLOWED_COMMANDS = [
    # why: sed/awk/grep script or pattern is not a path
    "sed -n '/## /,$p' README.md",
    "sed -n '/^## Checks/,/^## Handoff/p' README.md",
    "awk '/^foo/{f=1} f' README.md",
    "awk -F'/' '{print $1}' README.md",
    "awk -F / '{print $1}' README.md",
    "grep -v '/android/' README.md",
    "grep -n -A 3 '/clear|x' README.md",
    "git log | sed -n '/lint-staged/,/summary/p'",
    # why: read commands honor ":r" allowlist entries
    "cat CFG/projects/p/tool-results/a.txt",
    "sed -n 1,5p CFG/projects/p/tool-results/a.txt",
    "grep x CFG/projects/p/tool-results/a.txt",
    "sed -n 1,5p .claude/skills/s/x.md",
    # why: symlinked toolkit files resolve into the aipp root
    "cat lefthook.yml",
    "head -5 AIPP/lefthook/lefthook.yml",
    "cat CFG/skills/synced/k/SKILL.md",
    # why: hook logs are readable (":r") wherever CLAUDE_CONFIG_DIR points
    "cat LOGS/hooks.log",
    "tail -n 5 LOGS/hooks.log",
    "grep x LOGS/hooks.log",
    # why: a leading ~ is HOME (the sandbox base), so the ":r" entry applies
    "cat ~/.cache/claude/logs/hooks.log",
    # why: a ~ that is not the first character stays literal, inside the project
    "cat ./~/x",
    # why: ~+ with no cd is the hook cwd, the project itself
    "cat ~+/README.md",
    # why: a cd earlier in the command shifts the base for relative paths
    "cd sub/dir && cat ../../README.md",
    "cd sub/dir; sed -n 1p ../../README.md",
    # why: find -name predicates expose no secrets
    "find . -iname '*.env'",
    "find . -name '.env' -o -name '*.pem'",
    "find . -name '*.pyc' -delete",
    "find . -regex '.*\\.pyc' -delete",
    # why: only find's own name globs count, not words after a shell operator
    "find . -name '*.tmp' -delete && echo -name '*.pem'",
    # why: a trailing name predicate with no value is not a glob
    "find sub -type f -delete -name",
    # why: reading hooks is harmless; writing them is the risk
    "cat .git/hooks/pre-commit",
    # why: trailing punctuation from subshell text is not part of a path
    "x=$(ls 2>/dev/null)",
    # why: fd duplication and heredoc delimiters are not files
    "cd BASE/outside && echo hi 2>&1",
    "echo hi >&2",
    "cd BASE/outside && python3 - <<'EOF'\nprint(1)\nEOF",
    # why: process substitution inside a segment is checked as its own command
    "grep -c x <(sed -n '/### T8:/,/### T15:/p' README.md)",
    # why: find/cp only read their sources
    "find .claude/skills/s -type f",
    "cp .claude/skills/s/x.md sub/copy.md",
]

DENIED_COMMANDS = [
    "cat .env",
    "grep K .env",
    "sed -n 1p .env",
    "sed -e '/x/d' .env",
    "grep -e K .env",
    "grep -f .env README.md",
    "sed -f .env README.md",
    "awk -f .env README.md",
    "awk '{print}' .env",
    "cat AIPP/.env",
    # why: env templates can hold real secrets pasted by mistake
    "cat .env.example",
    "cat example.env",
    "cat .git/config",
    "echo x > .git/hooks/pre-commit",
    "sed -i s/x/y/ CFG/projects/p/tool-results/a.txt",
    "sed -ni s/x/y/ lefthook.yml",
    "echo x >> lefthook.yml",
    "cat BASE/outside/secret.txt",
    # why: the hook log dir is read-only; the old config-dir log entry is gone
    "echo x > LOGS/hooks.log",
    "cat CFG/logs/hooks.log",
    # why: a leading ~ is checked as HOME, not as <cwd>/~ inside the project
    "echo x > ~/.cache/claude/logs/hooks.log",
    "cat ~/outside/secret.txt",
    "cat ~",
    "cat '~/outside/secret.txt'",
    'cat "~/outside/secret.txt"',
    # why: bash ~+ is PWD and ~- is OLDPWD, not <cwd>/~+ inside the project
    "cd BASE/outside && cat ~+/secret.txt",
    "cd BASE/outside && cd BASE/proj && cat ~-/secret.txt",
    "cd BASE/outside && echo x > ~+/secret.txt",
    "cat ~1/secret.txt",
    "cat escape/secret.txt",
    "cd sub && cat ../../outside/secret.txt",
    "cd BASE/outside && cat secret.txt",
    "find . -name x -exec cat .env \\;",
    "sed 's/a/b/w BASE/outside/out' README.md",
    "echo x >&BASE/outside/out",
    "find .claude/skills/s -delete",
    # why: a write/exec predicate acts on every file the name glob matches
    "find . -name '*.pem' -delete",
    "find . -name '*.pem' -exec cat {} \\;",
    "find . -iname .env -o -name x -execdir rm {} +",
    "find . -path './certs/*.key' -ok rm {} \\;",
    "find . -ipath '*/id_rsa' -delete",
    "find . -wholename './x/.env' -delete",
    "find . -iwholename './x/.env' -delete",
    "find . -regex '.*\\.pem' -delete",
    "find . -iregex '.*/\\.env' -exec cat {} \\;",
    "find . -regex '^.*/id_rsa$' -delete",
    "find . -regex '.*\\.(pem|key)' -delete",
    "cp README.md .claude/skills/s/",
    "cp -t .claude/skills/s README.md",
    "cp .env sub/",
    "grep x <(cat .env)",
]


def _fill(sandbox, cmd: str) -> str:
    for key in ("cfg", "aipp", "base"):
        cmd = cmd.replace(key.upper(), str(sandbox[key]))
    return cmd.replace("LOGS", str(sandbox["base"] / ".cache" / "claude" / "logs"))


@pytest.mark.parametrize("cmd", ALLOWED_COMMANDS)
def test_command_allowed(sandbox, cmd: str) -> None:
    """Commands seen as false positives in session logs must pass."""
    rc, deny = run_hook(sandbox, {"command": _fill(sandbox, cmd)})
    assert rc == 0, deny


@pytest.mark.parametrize("cmd", DENIED_COMMANDS)
def test_command_denied(sandbox, cmd: str) -> None:
    """Real protected/outside access must still be denied."""
    rc, deny = run_hook(sandbox, {"command": _fill(sandbox, cmd)})
    assert rc == 2, deny


def test_read_tool_symlinked_toolkit_file_allowed(sandbox) -> None:
    """Read of a project symlink into the aipp root passes."""
    rc, deny = run_hook(
        sandbox, {"file_path": str(sandbox["proj"] / "lefthook.yml")}, "Read"
    )
    assert rc == 0, deny


def test_write_tool_symlinked_toolkit_file_denied(sandbox) -> None:
    """Writing through a symlink into the aipp root stays denied."""
    rc, _ = run_hook(
        sandbox,
        {"file_path": str(sandbox["proj"] / "lefthook.yml"), "content": "x"},
        "Write",
    )
    assert rc == 2


def test_outside_deny_reason_names_resolved_path_and_fix(sandbox) -> None:
    """Outside-project denial explains where the path resolved and how to allow it."""
    _, deny = run_hook(sandbox, {"command": "cat escape/secret.txt"})
    assert deny is not None
    assert str(sandbox["base"] / "outside" / "secret.txt") in deny["reason"]
    assert "PROTECT_FILES_EXTRA_ALLOWED" in deny["reason"]


def test_outside_deny_reason_asks_nobody_in_autonomous_mode(sandbox) -> None:
    """With no human attached the denial stands but never says to ask the user."""
    command = {"command": "cat escape/secret.txt"}
    _, interactive = run_hook(sandbox, command)
    code, deny = run_hook(sandbox, command, autonomous="1")
    assert interactive is not None
    assert "ask the user" in interactive["reason"]
    assert code == 2
    assert deny is not None
    assert "ask the user" not in deny["reason"]
    assert "BLOCKED" in deny["reason"]


def test_write_deny_source_label_is_write(sandbox) -> None:
    """A redirect write is not labeled as a read."""
    _, deny = run_hook(sandbox, {"command": "echo x > .git/hooks/pre-commit"})
    assert deny is not None
    assert deny["source"] == "command_write"


@pytest.mark.parametrize(
    ("regex", "glob"),
    [
        (r".*\.pem", "*.pem"),
        (r"^.*/id_rsa$", "*/id_rsa"),
        (r"./x/.env", "?/x/?env"),
        (r".*\.(pem|key)", "*"),
        (r".*\.pe+m", "*"),
        (r".*\.\(pem\|key\)", "*"),
        (r".*\.pe\{1,2\}m", "*"),
    ],
)
def test_find_regex_to_glob(regex: str, glob: str) -> None:
    """find -regex values become the glob the protected-path check matches."""
    import protect_files  # pylint: disable=import-outside-toplevel

    assert protect_files.find_regex_to_glob(regex) == glob


ENV_WITH_SECRETS = (
    "# comment\n"
    "export API_KEY=sk-live-123\n"
    "DEBUG=\n"
    "EMPTY_QUOTED=''\n"
    'PRIVATE_KEY="-----BEGIN KEY-----\n'
    "MIIabc=\n"
    "Zx9_secret=\n"
    '-----END KEY-----"\n'
    "NEXT = 1 # trailing\n"
    "not a key line\n"
    "\n"
    "# HIDDEN=x\n"
    "1BAD=x\n"
    "BAD-NAME=x\n"
    "BACKTICK=`line1\n"
    "Btick_secret=\n"
    "`\n"
    "SINGLE='it\\'s\n"
    "Sq_secret=\n"
    "'\n"
    "LAST=2\n"
)


def test_env_deny_lists_keys_without_values(sandbox) -> None:
    """A denied .env read names each key with set/empty, never a value."""
    env_file = sandbox["proj"] / "keys" / ".env"
    env_file.parent.mkdir(exist_ok=True)
    env_file.write_text(ENV_WITH_SECRETS)
    for tool_input, tool_name in (
        ({"file_path": str(env_file)}, "Read"),
        ({"command": "cat keys/.env"}, "Bash"),
    ):
        code, deny = run_hook(sandbox, tool_input, tool_name)
        assert code == 2
        assert deny is not None
        reason = deny["reason"]
        for expected in (
            "API_KEY (set)",
            "DEBUG (empty)",
            "EMPTY_QUOTED (empty)",
            "PRIVATE_KEY (set)",
            "NEXT (set)",
            "BACKTICK (set)",
            "SINGLE (set)",
            "LAST (set)",
        ):
            assert expected in reason
        # invariant: values, comments, bad names and multiline lines never leak
        for leaked in (
            "sk-live",
            "MIIabc",
            "Zx9_secret",
            "BEGIN",
            "1 #",
            "HIDDEN",
            "BAD",
            "Btick_secret",
            "Sq_secret",
        ):
            assert leaked not in reason


@pytest.mark.parametrize("kind", ["missing", "directory"])
def test_env_key_extraction_failure_still_denies(sandbox, kind: str) -> None:
    """An unreadable .env target fails closed: still exit 2, no key list."""
    target = sandbox["proj"] / kind / ".env"
    target.parent.mkdir(exist_ok=True)
    if kind == "directory":
        target.mkdir(exist_ok=True)
    tool_name = "Write" if kind == "missing" else "Read"
    code, deny = run_hook(
        sandbox, {"file_path": str(target), "content": "X=1"}, tool_name
    )
    assert code == 2
    assert deny is not None
    assert "keys" not in deny["reason"]


def test_env_key_summary_edge_values(tmp_path: Path) -> None:
    """`#` without a leading space is a value; an escaped backslash closes a quote."""
    import protect_files  # pylint: disable=import-outside-toplevel

    env_file = tmp_path / ".env"
    env_file.write_text(
        'COLOR=#fff\nDIR="C:\\\\tools\\\\"\nLATER=1\nC= # note\nQ="" # c\nS=\'\' # c\n'
    )
    assert protect_files.env_key_summary(str(env_file)) == (
        "COLOR (set), DIR (set), LATER (set), C (empty), Q (empty), S (empty)"
    )


def test_env_keys_read_from_resolved_path(sandbox) -> None:
    """A $VAR path is expanded before reading, so its keys are listed."""
    env_file = sandbox["proj"] / "keys" / ".env"
    env_file.parent.mkdir(exist_ok=True)
    env_file.write_text("RESOLVED_KEY=1\n")
    _, deny = run_hook(sandbox, {"file_path": "$CLAUDE_PROJECT_DIR/keys/.env"}, "Read")
    assert deny is not None
    assert "RESOLVED_KEY (set)" in deny["reason"]


@pytest.mark.parametrize(
    ("tool_name", "key"),
    [("Read", "file_path"), ("mcp__serena__read_file", "relative_path")],
)
def test_env_keys_never_listed_outside_project(sandbox, tool_name, key) -> None:
    """An .env outside the project is denied without naming its keys."""
    outside = sandbox["base"] / "outside" / ".env"
    outside.write_text("OUTSIDE_NAME=1\n")
    code, deny = run_hook(sandbox, {key: str(outside)}, tool_name)
    assert code == 2
    assert deny is not None
    assert "OUTSIDE_NAME" not in deny["reason"]


def test_env_fifo_target_does_not_hang(sandbox) -> None:
    """A FIFO named .env is denied without being opened."""
    fifo = sandbox["proj"] / "fifo" / ".env"
    fifo.parent.mkdir(exist_ok=True)
    if not fifo.exists():
        os.mkfifo(fifo)
    code, deny = run_hook(sandbox, {"file_path": str(fifo)}, "Read")
    assert code == 2
    assert deny is not None
    assert "keys" not in deny["reason"]


def test_read_tool_hook_log_allowed(sandbox) -> None:
    """Read of a file in the hook log dir passes."""
    log = sandbox["base"] / ".cache" / "claude" / "logs" / "hooks.log"
    rc, deny = run_hook(sandbox, {"file_path": str(log)}, tool_name="Read")
    assert rc == 0, deny


def test_write_tool_hook_log_denied(sandbox) -> None:
    """Write into the hook log dir is denied: the entry is read-only."""
    log = sandbox["base"] / ".cache" / "claude" / "logs" / "hooks.log"
    rc, deny = run_hook(
        sandbox, {"file_path": str(log), "content": "x"}, tool_name="Write"
    )
    assert rc == 2, deny


@pytest.mark.parametrize(
    ("cmd", "target"), [("cat a~b", "a~b"), ("cat ./~/x", "./~/x")]
)
def test_mid_path_tilde_stays_literal(sandbox, cmd: str, target: str) -> None:
    """Only a leading ~ expands; a ~ later in the path is a literal character."""
    code = (
        "import json, sys, protect_files as p;"
        "print(json.dumps(p.extract_file_targets(sys.argv[1])))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code, cmd],
        cwd=HOOK.parent,
        env={**os.environ, "HOME": str(sandbox["base"])},
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert [t for t, _ in json.loads(out)] == [target]
