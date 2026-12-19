#!/usr/bin/env python3
"""Smart PreToolUse hook for Claude Code.

Decomposes compound bash commands (&&, ||, ;, |, $(), newlines) into
individual sub-commands and checks each against the allow/deny patterns
in $CLAUDE_CONFIG_DIR/settings.json.

Input:  JSON on stdin with tool_name and tool_input.command
Output: JSON with {"decision": "allow"/"deny", "reason": "..."} or silent exit

original file:https://github.com/liberzon/claude-hooks/blob/main/smart_approve.py
"""

import fnmatch
import json
import os
import re
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.append(script_dir)

from utils import autonomous_mode, split_on_operators  # noqa: E402

# Custom permissions, same style as settings.json permissions.{allow,deny,ask}.
# Merged into the settings layers by load_merged_settings (highest priority).
PERMISSIONS: dict[str, list[str]] = {
    "allow": [],
    "deny": [],
    "ask": [
        "Bash(curl:*)",
        "Bash(wget:*)",
        "Bash(eval:*)",
        "Bash(xargs:*)",
        "Bash(rm:*)",
        "Bash(gh:*)",
        "Bash(rmdir:*)",
        "Bash(rm -rf:*)",
        "Bash(rm -r:*)",
        "Bash(docker run:*)",
        "Bash(docker exec:*)",
        "Bash(git merge:*)",
        "Bash(git push:*)",
    ],
}

# why: denied for interactive sessions only; an autonomous cloud agent needs
# rebase to keep its PR branch current. Lives here, not in settings.json,
# because settings.json is shared by both environments.
INTERACTIVE_ONLY_DENY: list[str] = ["Bash(git rebase:*)"]

# why: these "ask" patterns publish outside the machine, so they still prompt
# even when permission_mode is "bypassPermissions" -- unless AIPP_AUTONOMOUS=1,
# where no human exists to answer and protect_branches.py guards main branches.
BYPASS_IMMUNE_ASK: list[str] = ["Bash(git push:*)"]

# why: broad prefixes that can run arbitrary code or destroy work (env/timeout
# wrap any command, find -delete, awk system(), sed -i). Interactive auto mode
# leaves them to the classifier; autonomous sessions keep auto-approving them.
AUTONOMOUS_ONLY_ALLOW: list[str] = [
    "Bash(env:*)",
    "Bash(timeout:*)",
    "Bash(find:*)",
    "Bash(awk:*)",
    "Bash(sed:*)",
    "Bash(cp:*)",
    "Bash(mv:*)",
    "Bash(git checkout:*)",
]


def load_settings(path: str | None = None) -> dict:
    """Load and return the permissions dict from settings.json.

    Args:
        path: Optional path to settings.json.
            Defaults to $CLAUDE_CONFIG_DIR/settings.json.

    Returns:
        dict: The loaded settings dictionary, or empty dict if file not found.
    """
    if path is None:
        config_dir = os.getenv("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude"))
        path = f"{config_dir}/settings.json"
    path = os.path.expanduser(path)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def load_merged_settings(global_path: str | None = None) -> dict:
    """Load and merge all settings layers matching Claude Code's behavior.

    Loads up to three sources and merges their permissions.allow/deny arrays:
      1. Global:        $CLAUDE_CONFIG_DIR/settings.json (or $CLAUDE_SETTINGS_PATH)
      2. Project:       $CLAUDE_PROJECT_DIR/.claude/settings.json (committed)
      3. Project-local: $CLAUDE_PROJECT_DIR/.claude/settings.local.json (gitignored)

    Args:
        global_path: Optional override path for the global settings file.

    Returns:
        dict: Merged settings with deduplicated permission patterns.
    """
    settings = load_settings(global_path)

    project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    if not project_dir:
        return _merge_custom_permissions(settings)

    # Load both project settings files
    project_shared = load_settings(
        os.path.join(project_dir, ".claude", "settings.json")
    )
    project_local = load_settings(
        os.path.join(project_dir, ".claude", "settings.local.json")
    )

    if not project_shared and not project_local:
        return _merge_custom_permissions(settings)

    # Merge permissions arrays from all layers (deduplicated, order-preserving)
    global_perms = settings.get("permissions", {})
    shared_perms = project_shared.get("permissions", {})
    local_perms = project_local.get("permissions", {})

    merged_allow = list(
        dict.fromkeys(
            global_perms.get("allow", [])
            + shared_perms.get("allow", [])
            + local_perms.get("allow", [])
        )
    )
    merged_deny = list(
        dict.fromkeys(
            global_perms.get("deny", [])
            + shared_perms.get("deny", [])
            + local_perms.get("deny", [])
        )
    )
    merged_ask = list(
        dict.fromkeys(
            global_perms.get("ask", [])
            + shared_perms.get("ask", [])
            + local_perms.get("ask", [])
        )
    )

    settings.setdefault("permissions", {})
    settings["permissions"]["allow"] = merged_allow
    settings["permissions"]["deny"] = merged_deny
    settings["permissions"]["ask"] = merged_ask

    return _merge_custom_permissions(settings)


def _merge_custom_permissions(settings: dict) -> dict:
    """Merge the hardcoded PERMISSIONS dict into settings.permissions.

    Custom patterns are appended after the settings-file patterns
    (deduplicated, order-preserving) for allow/deny/ask.
    """
    custom = {k: list(PERMISSIONS.get(k, [])) for k in ("allow", "deny", "ask")}
    if autonomous_mode():
        custom["allow"] += AUTONOMOUS_ONLY_ALLOW
    else:
        custom["deny"] += INTERACTIVE_ONLY_DENY
    if not any(custom.values()):
        return settings

    perms = settings.setdefault("permissions", {})
    for key, extra in custom.items():
        perms[key] = list(dict.fromkeys(perms.get(key, []) + extra))
    return settings


def parse_bash_patterns(patterns: list[str]) -> list[tuple[str, str]]:
    """Extract command prefixes from Bash(...) permission patterns.

    "Bash(git status:*)" -> "git status"
    "Bash(rm:*)"         -> "rm"
    Non-Bash patterns are skipped.

    Returns a list of (prefix_string, glob_pattern) tuples.
    The glob_pattern is what fnmatch should match against.

    Args:
        patterns: List of permission pattern strings.

    Returns:
        list[tuple[str, str]]: List of (prefix, glob_pattern) tuples.
    """
    result = []
    for pat in patterns:
        m = re.match(r"^Bash\((.+)\)$", pat)
        if not m:
            continue
        inner = m.group(1)
        # inner is like "git status:*" or "rm:*" or "/Users/yair/...adb*"
        # Split on first ':'
        colon_idx = inner.find(":")
        if colon_idx == -1:
            # Pattern like "Bash(something)" with no colon — treat as exact prefix
            result.append((inner, inner))
        else:
            prefix = inner[:colon_idx]
            suffix = inner[colon_idx + 1 :]
            # The glob pattern is prefix + ' ' + suffix (for matching with args)
            # But we also want bare prefix to match (no args)
            glob_pat = prefix + " " + suffix if suffix else prefix
            result.append((prefix, glob_pat))
    return result


def command_matches_pattern(cmd: str, patterns: list[tuple[str, str]]) -> bool:
    """Check if a command matches any of the parsed Bash patterns.

    Each pattern is (prefix, glob_pattern).
    A command matches if:
      - It equals the prefix exactly (bare command, no args), OR
      - fnmatch(cmd, glob_pattern) is True

    Args:
        cmd: The command string to check.
        patterns: List of (prefix, glob_pattern) tuples.

    Returns:
        bool: True if command matches any pattern, False otherwise.
    """
    for prefix, glob_pat in patterns:
        if cmd == prefix:
            return True
        if fnmatch.fnmatch(cmd, glob_pat):
            return True
    return False


def _find_closing_paren(command: str, open_idx: int) -> int:
    """Find the paren matching the one at open_idx.

    Args:
        command: The command string.
        open_idx: Index of an opening paren.

    Returns:
        int: Index of the matching ")", or len(command) when unbalanced.
    """
    depth = 0
    for j in range(open_idx, len(command)):
        if command[j] == "(":
            depth += 1
        elif command[j] == ")":
            depth -= 1
            if depth == 0:
                return j
    return len(command)


def extract_subshells(command: str) -> list[str]:
    """Extract contents of $() and backtick subshells, recursively.

    Args:
        command: The command string to extract subshells from.

    Returns:
        list[str]: List of subshell content strings.
    """
    subshells = []

    # Extract $(...) — handle nested parens, but skip $((...)) arithmetic
    i = 0
    while i < len(command):
        if (
            command[i] == "$"
            and i + 1 < len(command)
            and command[i + 1] == "("
            and not (i + 2 < len(command) and command[i + 2] == "(")
        ):
            j = _find_closing_paren(command, i + 1)
            if j < len(command):
                content = command[i + 2 : j]
                subshells.append(content)
                # why: recurse into content, since subshells can nest
                subshells.extend(extract_subshells(content))
            i = j + 1
        else:
            i += 1

    # Extract backtick subshells (no nesting)
    parts = command.split("`")
    # Odd-indexed parts are inside backticks
    for idx in range(1, len(parts), 2):
        content = parts[idx]
        if content.strip():
            subshells.append(content)
            subshells.extend(extract_subshells(content))

    return subshells


def _skip_shell_value(cmd: str, i: int) -> int:
    """Skip past one shell 'word' value starting at position i.

    Handles quoted strings, $() subshells (tracking paren depth), and
    bare non-whitespace runs.  Returns the index just past the value.
    """
    if i >= len(cmd):
        return i

    # Quoted value
    if cmd[i] == '"':
        i += 1
        while i < len(cmd) and cmd[i] != '"':
            if cmd[i] == "\\" and i + 1 < len(cmd):
                i += 2
            else:
                i += 1
        if i < len(cmd):
            i += 1  # skip closing quote
        return i
    if cmd[i] == "'":
        i += 1
        while i < len(cmd) and cmd[i] != "'":
            i += 1
        if i < len(cmd):
            i += 1  # skip closing quote
        return i

    # Unquoted value — consume non-whitespace, tracking $() depth
    paren_depth = 0
    while i < len(cmd):
        ch = cmd[i]
        if ch == "$" and i + 1 < len(cmd) and cmd[i + 1] == "(":
            paren_depth += 1
            i += 2
            continue
        if ch == "(" and paren_depth > 0:
            paren_depth += 1
            i += 1
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            i += 1
            continue
        if paren_depth > 0:
            i += 1
            continue
        if ch in (" ", "\t"):
            break
        i += 1
    return i


def strip_env_vars(cmd: str) -> str:
    """Strip leading environment variable assignments (FOO=bar cmd ...).

    Returns the command with env var prefixes removed.
    Correctly handles values containing $() subshells.

    Args:
        cmd: The command string to process.

    Returns:
        str: Command with environment variable assignments stripped.
    """
    while True:
        m = re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", cmd)
        if not m:
            break
        # Find end of value (respecting quotes and $() depth)
        i = _skip_shell_value(cmd, m.end())
        # If nothing follows the assignment, this IS the command — keep it
        rest = cmd[i:].lstrip()
        if not rest:
            break
        cmd = rest
    return cmd


def strip_redirections(cmd: str) -> str:
    """Strip output/input redirections from a command.

    Removes patterns like >file, >>file, 2>&1, <file, etc.

    Args:
        cmd: The command string to process.

    Returns:
        str: Command with redirections removed and stripped.
    """
    # Remove redirections: N>file, N>>file, N>&N, <file, <<word, <<<word
    cmd = re.sub(r"\d*>>?\s*&?\d*\S*", "", cmd)
    cmd = re.sub(r"<<<?\s*\S+", "", cmd)
    # Simple input redirection: < file
    cmd = re.sub(r"<\s*\S+", "", cmd)
    return cmd.strip()


# Shell keywords that are structural, not commands to approve/deny.
# These appear as segments after splitting on ;/newlines in for/while/if blocks.
SHELL_KEYWORDS = frozenset(
    {
        "do",
        "done",
        "then",
        "else",
        "elif",
        "fi",
        "esac",
        "{",
        "}",
        "break",
        "continue",
    }
)

# Keywords that can prefix a command when joined by ; (e.g. "do echo hello").
# These should be stripped to expose the real command underneath.
_KEYWORD_PREFIX_RE = re.compile(r"^(do|then|else|elif)\s+")

# Patterns for shell compound statement headers (for, while, until, if, case).
# These introduce control flow but aren't executable commands themselves.
_COMPOUND_HEADER_RE = re.compile(r"^(for|while|until|if|case|select)\b")


def strip_keyword_prefix(cmd: str) -> str:
    """Strip leading shell keyword prefix from a command.

    "do echo hello" -> "echo hello"
    "then git status" -> "git status"

    Args:
        cmd: The command string to process.

    Returns:
        str: Command with keyword prefix removed.
    """
    m = _KEYWORD_PREFIX_RE.match(cmd)
    if m:
        return cmd[m.end() :]
    return cmd


def is_shell_structural(cmd: str) -> bool:
    """Return True if cmd is a shell keyword or compound-statement header.

    Args:
        cmd: The command string to check.

    Returns:
        bool: True if cmd is a shell keyword or compound statement, False otherwise.
    """
    if cmd in SHELL_KEYWORDS:
        return True
    return bool(_COMPOUND_HEADER_RE.match(cmd))


def is_standalone_assignment(cmd: str) -> bool:
    """Return True if cmd is purely a variable assignment (no following command).

    e.g. "result=$(curl ...)" or "FOO=bar" — these are not commands to check.
    The subshell contents, if any, are extracted and checked separately.

    Args:
        cmd: The command string to check.

    Returns:
        bool: True if cmd is a standalone assignment, False otherwise.
    """
    m = re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", cmd)
    if not m:
        return False
    # Check if the entire string is consumed by the assignment value
    end = _skip_shell_value(cmd, m.end())
    rest = cmd[end:].strip()
    return rest == ""


def strip_rtk_prefix(cmd: str) -> str:
    """Strip a leading 'rtk ' proxy prefix so 'rtk git status' matches 'git status'.

    'rtk proxy <cmd>' also unwraps to '<cmd>'. Bare 'rtk' (meta command like
    'rtk gain') is left untouched.

    Args:
        cmd: The command string to process.

    Returns:
        str: Command with rtk proxy prefix removed.
    """
    m = re.match(r"^rtk\s+(?:proxy\s+)?(\S.*)$", cmd)
    if m:
        return m.group(1)
    return cmd


def normalize_command(cmd: str) -> str:
    """Normalize a command by stripping env vars, redirections, and whitespace.

    Args:
        cmd: The command string to normalize.

    Returns:
        str: Normalized command string.
    """
    cmd = cmd.strip()
    if not cmd:
        return cmd
    cmd = strip_keyword_prefix(cmd)
    cmd = strip_env_vars(cmd)
    cmd = strip_redirections(cmd)
    cmd = strip_rtk_prefix(cmd)
    # Collapse multiple spaces
    cmd = re.sub(r"\s+", " ", cmd)
    return cmd.strip()


def decompose_command(command: str) -> list[str]:
    """Decompose a compound command into all individual sub-commands.

    Splits on operators, extracts subshell contents, normalizes each.
    Filters out shell structural keywords (for/do/done/etc.) and
    standalone variable assignments (whose subshell contents are checked
    separately).

    Args:
        command: The compound command string to decompose.

    Returns:
        list[str]: List of normalized command strings.
    """
    all_commands: list[str] = []

    # Get top-level segments
    segments = split_on_operators(command)

    for seg in segments:
        # Also decompose any subshells found in this segment
        for sub in extract_subshells(seg):
            all_commands.extend(
                n for n in map(normalize_command, split_on_operators(sub)) if n
            )

        # Normalize the top-level segment itself
        normalized = normalize_command(seg)
        if normalized:
            all_commands.append(normalized)

    # Filter out shell structural keywords and standalone assignments
    return [
        cmd
        for cmd in all_commands
        if not is_shell_structural(cmd) and not is_standalone_assignment(cmd)
    ]


def _ask_decision(cmd: str, bypass_permissions: bool) -> tuple[str, str]:
    """Resolve an "ask" match, promoting it to "allow" in bypass or autonomous mode.

    Args:
        cmd: The sub-command that matched an ask pattern.
        bypass_permissions: Whether permission_mode is "bypassPermissions".

    Returns:
        tuple[str, str]: (decision, reason).
    """
    # why: cloud sessions run in "auto" mode, never bypassPermissions, and no
    # human is attached to answer a prompt; deny rules still apply upstream.
    if autonomous_mode():
        return (
            "allow",
            f"Sub-command '{cmd}' matches ask pattern; "
            "promoted to allow (AIPP_AUTONOMOUS=1)",
        )
    immune = command_matches_pattern(cmd, parse_bash_patterns(BYPASS_IMMUNE_ASK))
    if bypass_permissions and not immune:
        return (
            "allow",
            f"Sub-command '{cmd}' matches ask pattern; "
            "promoted to allow (bypassPermissions mode)",
        )
    return "ask", f"Sub-command '{cmd}' matches ask pattern"


def _interactive_auto_decision(
    sub_commands: list[str],
) -> tuple[str | None, str | None]:
    """Withhold allow/ask in interactive auto mode, except bypass-immune asks.

    Args:
        sub_commands: Normalized sub-commands of the Bash call.

    Returns:
        tuple[str | None, str | None]: ("ask", reason) for a bypass-immune
            sub-command, else (None, None) so the classifier decides.
    """
    immune_patterns = parse_bash_patterns(BYPASS_IMMUNE_ASK)
    for cmd in sub_commands:
        if command_matches_pattern(cmd, immune_patterns):
            return "ask", f"Sub-command '{cmd}' matches bypass-immune ask"
    return None, None


def decide(
    command: str,
    settings: dict,
    bypass_permissions: bool = False,
    auto_mode: bool = False,
) -> tuple[str | None, str | None]:
    """Make a permission decision for a compound command.

    Sub-commands are normalized (which strips any leading ``rtk`` proxy
    prefix), so a single settings pattern such as ``Bash(git push:*)``
    matches both ``git push`` and ``rtk git push``.

    When ``bypass_permissions`` is True (payload permission_mode ==
    "bypassPermissions"), an "ask" decision is promoted to "allow",
    except for BYPASS_IMMUNE_ASK patterns. With AIPP_AUTONOMOUS=1 every
    "ask" is promoted, in any permission mode. "deny" is always honored.

    When ``auto_mode`` is True (payload permission_mode == "auto") and the
    session is interactive, "allow" and "ask" are withheld so the auto mode
    classifier decides; only BYPASS_IMMUNE_ASK patterns still prompt.

    Args:
        command: The command string to check.
        settings: Dictionary containing permissions configuration.
        bypass_permissions: Whether to promote "ask" decisions to "allow".
        auto_mode: Whether permission_mode is "auto".

    Returns:
        tuple[str | None, str | None]: (decision, reason) tuple, where decision is
            "allow", "deny", "ask", or None; reason is the explanation or None.
    """
    sub_commands = decompose_command(command) if command and command.strip() else []
    if not sub_commands:
        return None, None

    permissions = settings.get("permissions", {})
    allow_patterns = parse_bash_patterns(permissions.get("allow", []))
    deny_patterns = parse_bash_patterns(permissions.get("deny", []))
    ask_patterns = parse_bash_patterns(permissions.get("ask", []))

    # Check deny first
    for cmd in sub_commands:
        if command_matches_pattern(cmd, deny_patterns):
            return "deny", f"Sub-command '{cmd}' matches deny pattern"

    # why: a hook "allow" skips the auto mode classifier and a hook "ask" sends
    # the call to a prompt it never reviews; autonomous sessions keep the old
    # promotion because no human is there to answer.
    if auto_mode and not autonomous_mode():
        return _interactive_auto_decision(sub_commands)

    # invariant: one ask sub-command forces a prompt for the whole chain,
    # unless bypassPermissions or AIPP_AUTONOMOUS=1 promotes it to allow.
    ask_cmds = [c for c in sub_commands if command_matches_pattern(c, ask_patterns)]
    # why: any bypass-immune ask must prompt, wherever it sits in the chain.
    decisions = [_ask_decision(c, bypass_permissions) for c in ask_cmds]
    if decisions:
        return next((d for d in decisions if d[0] == "ask"), decisions[0])

    if all(command_matches_pattern(c, allow_patterns) for c in sub_commands):
        return "allow", "All sub-commands match allow patterns"

    return None, None


_log_lines: list[str] = []


def _verbose_enabled() -> bool:
    """Check if verbose logging is enabled.

    Controlled by SMART_APPROVE_VERBOSE env var:
      "1", "true", "yes" → enabled
      "0", "false", "no", unset → disabled
    """
    return os.environ.get("SMART_APPROVE_VERBOSE", "").lower() in ("1", "true", "yes")


def log(msg: str) -> None:
    """Collect verbose log line when enabled.

    Args:
        msg: The log message to collect.
    """
    if _verbose_enabled():
        _log_lines.append(msg)


def _build_reason(reason: str | None) -> str | None:
    """Build the permissionDecisionReason, appending verbose logs if any."""
    if not _log_lines:
        return reason
    verbose = " | ".join(_log_lines)
    if reason:
        return f"{reason} | {verbose}"
    return verbose


def main() -> None:
    """Read hook input from stdin and emit a PreToolUse permission decision."""
    try:
        input_data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError):
        log("no valid JSON on stdin, skipping")
        sys.exit(0)

    tool_name = input_data.get("tool_name", "")
    if tool_name != "Bash":
        log(f"tool={tool_name}, not Bash — skipping")
        sys.exit(0)

    command = input_data.get("tool_input", {}).get("command", "")
    if not command:
        log("empty command, skipping")
        sys.exit(0)

    cmd_preview = command[:80].replace("\n", "\\n")
    log(f"checking: {cmd_preview}{'...' if len(command) > 80 else ''}")

    settings_path = os.environ.get("CLAUDE_SETTINGS_PATH")
    settings = load_merged_settings(settings_path)

    sub_commands = decompose_command(command)
    log(f"sub-commands: {sub_commands[:5]}{'...' if len(sub_commands) > 5 else ''}")

    bypass_permissions = input_data.get("permission_mode") == "bypassPermissions"
    if bypass_permissions:
        log("permission_mode=bypassPermissions — 'ask' promoted to 'allow'")

    auto_mode = input_data.get("permission_mode") == "auto"
    decision, reason = decide(command, settings, bypass_permissions, auto_mode)

    log(f"decision={decision or 'passthrough'} reason={reason or 'no pattern matched'}")

    if decision is not None:
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": _build_reason(reason),
            }
        }
        json.dump(output, sys.stdout)
        sys.stdout.write("\n")
    # else: silent exit — fall through to normal prompting


if __name__ == "__main__":
    main()
