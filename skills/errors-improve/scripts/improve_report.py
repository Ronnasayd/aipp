"""Print the evidence report that the errors-improve skill turns into proposals.

Usage: cat hooks-fails.log | improve_report.py [--project DIR] [--days N]

Sources: failed tool calls (stdin, written by hooks/scripts/log_hooks.py),
Harness blocks (`tlc harness why`) and Decision log answers that went against
the recommended option. Read-only; secrets are masked before printing.
"""

import argparse
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys

MASK_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "mask-secrets"
MIN_REPEATS = 2
MAX_GROUPS = 25
MAX_LINE = 400
# hazard: the id pattern is quadratic on long dashed text; far above MAX_LINE so a
# key cut here is never printed.
MAX_SCAN = 2000
MAX_DAYS = 36500
HARNESS_RECORDS = "3000"
HARNESS_OK = {"pass", "context", "allow"}

NOISE_LINE = re.compile(r"^(yarn run v|\$ )")
# why: volatile parts would split one recurring failure into many groups.
VOLATILE = (
    (re.compile(r"(?:~|\.{1,2})?(?:/[\w.@+-]+)+/?"), "<path>"),
    (re.compile(r"\b(?=[0-9a-f-]*\d)[0-9a-f]{7,}(?:-[0-9a-f]+)*\b"), "<id>"),
    (re.compile(r"\d+"), "<n>"),
)
SECTION = re.compile(r"^## (D\d+) - ", re.MULTILINE)
OPTION = re.compile(r"^- \[([ x])\] \*\*(.+?)\*\*( \(recomendada\))?$", re.MULTILINE)
TIMED_OUT = "respondida automaticamente"


@dataclass
class FailureGroup:
    """Failures of one tool that share the same normalized error."""

    tool: str
    example: str
    count: int = 0
    sessions: set[str] = field(default_factory=set)


def in_window(stamp: str, since: datetime) -> bool:
    """Tell whether a text starting with YYYY-MM-DD is on or after since.

    Args:
        stamp: Text starting with an ISO date.
        since: First day of the window.

    Returns:
        False for older dates and for text without a valid date.
    """
    try:
        return datetime.strptime(stamp[:10], "%Y-%m-%d").date() >= since.date()
    except ValueError:
        return False


def summarize_error(error: str) -> str:
    """Reduce an error to its exit code and first line that names a cause.

    Args:
        error: Raw `error` text of a PostToolUseFailure payload.

    Returns:
        One line, or an empty string for a blank error.
    """
    lines = [s for line in error.splitlines() if (s := line.strip())]
    head = lines[:1] if lines and lines[0].startswith("Exit code") else []
    rest = [line for line in lines[len(head) :] if not NOISE_LINE.match(line)]
    if rest and rest[0].startswith("Traceback"):
        rest = rest[-1:]
    return " | ".join(head + [line[:MAX_SCAN] for line in rest[:1]])


def signature(summary: str) -> str:
    """Replace paths, ids and numbers so equal failures compare equal.

    Args:
        summary: Output of summarize_error.

    Returns:
        The normalized text; the exit code is kept.
    """
    head, separator, cause = summary.rpartition(" | ")
    for pattern, placeholder in VOLATILE:
        cause = pattern.sub(placeholder, cause)
    return head + separator + cause


def parse_failure(line: str) -> dict | None:
    """Parse one hooks-fails.log line.

    Args:
        line: `<date> <time> [session]-[level]-[name]: <json payload>`.

    Returns:
        The payload, or None for a malformed line or a user interrupt.
    """
    try:
        payload = json.loads(line.partition("]: ")[2])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict) or payload.get("is_interrupt"):
        return None
    if not all(isinstance(payload.get(key), str) for key in ("cwd", "error")):
        return None
    return payload


def group_failures(
    lines: Iterable[str], project: str, since: datetime
) -> list[FailureGroup]:
    """Group the project's repeated failures, most widespread first.

    Args:
        lines: Lines of hooks-fails.log.
        project: Absolute project folder; subfolders count too.
        since: First day of the window.

    Returns:
        Groups seen at least MIN_REPEATS times, by sessions, then count.
    """
    groups: dict[tuple[str, str], FailureGroup] = {}
    for line in lines:
        payload = parse_failure(line) if in_window(line, since) else None
        if not payload or not Path(payload["cwd"]).is_relative_to(project):
            continue
        summary = summarize_error(payload["error"])
        if not summary:
            continue
        tool = str(payload.get("tool_name"))
        group = groups.setdefault(
            (tool, signature(summary)), FailureGroup(tool, summary)
        )
        group.count += 1
        group.sessions.add(str(payload.get("session_id")))
    repeated = [g for g in groups.values() if g.count >= MIN_REPEATS]
    return sorted(repeated, key=lambda g: (-len(g.sessions), -g.count))


def read_harness(project: Path) -> list[dict] | None:
    """Read the Harness decisions through its own read command.

    Args:
        project: Project folder the Harness state belongs to.

    Returns:
        Decision records, or None when the Harness gives no usable answer.
    """
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, no user input
            ["tlc", "harness", "why", HARNESS_RECORDS, "--json"],  # noqa: S607
            cwd=project,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        return json.loads(result.stdout)["decisions"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def group_blocks(records: list[dict], since: datetime) -> list[str]:
    """Count Harness decisions that stopped or warned, by rule.

    Args:
        records: Output of read_harness.
        since: First day of the window.

    Returns:
        One line per (subject, verdict, rule), most frequent first.
    """
    groups: dict[str, list[str]] = {}
    for record in records:
        if record["verdict"] in HARNESS_OK or not in_window(record["ts"], since):
            continue
        rule = record.get("rule") or "no-rule"
        key = f"{record['about']} {record['verdict']} {rule}"
        groups.setdefault(key, []).append(record.get("detail") or "")
    ranked = sorted(groups.items(), key=lambda item: -len(item[1]))
    return [f"{len(seen)}x {key} | e.g. {seen[0]}" for key, seen in ranked]


def describe_override(section: str) -> str | None:
    """Summarize a Decision log section answered against the recommendation.

    Args:
        section: Text of one `## D<n>` section, without its heading number.

    Returns:
        One line, or None when the user followed it, there was no
        recommendation, or the answer was automatic.
    """
    options = OPTION.findall(section)
    recommended = [label for _, label, mark in options if mark]
    followed = any(mark and check == "x" for check, _, mark in options)
    if not recommended or followed or TIMED_OUT in section:
        return None
    fields = dict(
        re.findall(r"^\*\*([\w ]+):\*\* (.+?)(?=\n\n|\Z)", section, re.M | re.S)
    )
    answers = [fields.get("Resposta"), fields.get("Resposta livre")]
    parts = [
        f"answer: {'; '.join(filter(None, answers))}",
        f"recommended: {'; '.join(recommended)}",
    ]
    if note := fields.get("Nota"):
        parts.append(f"note: {note}")
    # why: questions run long and lines are cut at MAX_LINE, so they go last.
    return " | ".join([*parts, fields.get("Pergunta", "?")])


def find_overrides(project: Path, since: datetime) -> list[str]:
    """List Decision log answers that rejected the recommended option.

    Args:
        project: Project folder holding `.decisions/`.
        since: First day of the window, compared with the file name date.

    Returns:
        One line per decision, newest file first.
    """
    found = []
    for path in sorted((project / ".decisions").glob("*.md"), reverse=True):
        if not in_window(path.name, since):
            continue
        pieces = SECTION.split(path.read_text(encoding="utf-8", errors="replace"))
        for number, section in zip(pieces[1::2], pieces[2::2], strict=True):
            if line := describe_override(section):
                found.append(f"{path.name} {number}: {line}")
    return found


def render_section(title: str, entries: list[str]) -> str:
    """Render one report section, saying how many entries were left out.

    Args:
        title: Section heading.
        entries: Entries, most relevant first.

    Returns:
        Markdown text; every entry stays on one line.
    """
    shown = [f"- {' '.join(entry.split())}" for entry in entries[:MAX_GROUPS]]
    if len(entries) > MAX_GROUPS:
        shown.append(f"- ... {len(entries) - MAX_GROUPS} more not shown")
    return "\n".join([f"## {title}", "", *(shown or ["none"]), ""])


def mask(text: str) -> str:
    """Mask secrets, then cut long lines.

    Args:
        text: Full report.

    Returns:
        The text that is safe to print.
    """
    try:
        # hazard: cutting first could leave half a key that no detector matches.
        masked = subprocess.run(  # noqa: S603 - fixed argv, text goes to stdin
            [str(MASK_SCRIPT)], input=text, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"improve_report: masking failed, report withheld ({exc})")
    return "\n".join(line[:MAX_LINE] for line in masked.splitlines())


def parse_days(value: str) -> int:
    """Validate --days.

    Args:
        value: Raw argument.

    Returns:
        Days between 1 and MAX_DAYS.

    Raises:
        ArgumentTypeError: The number is out of range.
    """
    days = int(value)
    if not 1 <= days <= MAX_DAYS:
        raise argparse.ArgumentTypeError(f"must be between 1 and {MAX_DAYS}")
    return days


def main() -> None:
    """Build the report from stdin and the project, and print it masked."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--days", type=parse_days, default=30)
    args = parser.parse_args()
    project = args.project.resolve()
    since = datetime.now() - timedelta(days=args.days)

    failures = [
        f"{g.count}x in {len(g.sessions)} session(s), {g.tool}: {g.example}"
        for g in group_failures(sys.stdin, str(project), since)
    ]
    records = read_harness(project)
    blocks = ["unavailable"] if records is None else group_blocks(records, since)
    report = [
        f"# Evidence for {project.name}, last {args.days} day(s)\n",
        render_section("Repeated tool failures", failures),
        render_section("Harness blocks", blocks),
        render_section(
            "Answers against the recommendation", find_overrides(project, since)
        ),
    ]
    sys.stdout.write(mask("\n".join(report)) + "\n")


if __name__ == "__main__":
    main()
