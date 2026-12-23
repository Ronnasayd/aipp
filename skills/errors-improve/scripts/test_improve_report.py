"""Unit tests for improve_report.py (evidence report of the errors-improve skill)."""

from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

import improve_report
import pytest

SCRIPT_PATH = Path(__file__).parent / "improve_report.py"
PROJECT = "/work/app"
SINCE = datetime(2026, 12, 1)


def _line(error, day="2026-12-20", **payload):
    base = {
        "session_id": "s1",
        "cwd": PROJECT,
        "tool_name": "Bash",
        "error": error,
    }
    body = json.dumps(base | payload)
    return f"{day} 10:00:00,123 [s1]-[DEBUG]-[Hooks]: {body}\n"


def _groups(lines):
    return improve_report.group_failures(lines, PROJECT, SINCE)


def test_groups_same_failure_across_paths_numbers_and_ids():
    groups = _groups(
        [
            _line("Exit code 1\nno file /tmp/a1/x.py at line 10"),
            _line("Exit code 1\nno file /home/u/y.py at line 99", session_id="s2"),
        ]
    )
    assert [(g.count, len(g.sessions)) for g in groups] == [(2, 2)]
    assert groups[0].example == "Exit code 1 | no file /tmp/a1/x.py at line 10"


def test_different_tools_or_exit_codes_do_not_merge():
    lines = [_line("Exit code 1\nboom"), _line("Exit code 127\nboom")]
    lines.append(_line("Exit code 1\nboom", tool_name="Read"))
    assert _groups(lines) == []


def test_single_occurrence_is_dropped():
    assert _groups([_line("boom")]) == []


def test_keeps_project_and_subfolders_only():
    lines = [
        _line("boom"),
        _line("boom", cwd=f"{PROJECT}/src"),
        _line("boom", cwd=f"{PROJECT}-other"),
        _line("boom", cwd="/elsewhere"),
        _line("boom", cwd=None),
    ]
    assert [g.count for g in _groups(lines)] == [2]


def test_window_includes_first_day_and_drops_older():
    lines = [_line("boom", day=d) for d in ("2026-12-01", "2026-12-02", "2026-11-30")]
    assert [g.count for g in _groups(lines)] == [2]


def test_ignores_user_interrupts_and_malformed_lines():
    lines = [
        _line("boom", is_interrupt=True),
        _line("boom"),
        "garbage\n",
        "2026-12-20 10:00:00,1 [s]-[DEBUG]-[Hooks]: {broken\n",
        "2026-12-20 10:00:00,1 [s]-[DEBUG]-[Hooks]: [1]\n",
        "2026-99-99 10:00:00,1 [s]-[DEBUG]-[Hooks]: {}\n",
        _line(None),
        _line({"nested": 1}),
        _line("   "),
        _line("   "),
    ]
    assert _groups(lines) == []


def test_sorts_by_sessions_before_count():
    lines = [_line("one stuck session")] * 5
    lines += [_line("spread", session_id="a"), _line("spread", session_id="b")]
    assert [g.example for g in _groups(lines)] == ["spread", "one stuck session"]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ("Exit code 2", "Exit code 2"),
        ("Exit code 1\n\nyarn run v1.22\n$ eslint .\nreal cause", "real cause"),
        ("Traceback (most recent call last):\n  File x\nValueError: bad", "ValueError"),
    ],
)
def test_summary_reaches_the_cause(error, expected):
    assert expected in improve_report.summarize_error(error)


def test_huge_error_line_is_bounded():
    summary = improve_report.summarize_error("Exit code 1\n" + "a-" * 100_000)
    assert len(summary) <= improve_report.MAX_SCAN + len("Exit code 1 | ")


def test_section_says_how_many_entries_were_left_out():
    limit = improve_report.MAX_GROUPS
    exact = improve_report.render_section("T", ["x"] * limit)
    over = improve_report.render_section("T", ["x"] * (limit + 2))
    assert "more not shown" not in exact
    assert over.count("- x") == limit
    assert "2 more not shown" in over


DECISIONS = """# Registro de decisões

## D1 - Teste

**Pergunta:** Qual caminho?

**Resposta:** Mudar o hook

**Nota:** prefiro na origem

- [ ] **Corrigir o teste** (recomendada)
  texto

  ```
  - [x] **falso** (recomendada)
  ```

- [x] **Mudar o hook**

_2026-12-23 12:13, skill: nenhuma_

## D2 - Aceita

**Pergunta:** Ok?

**Resposta:** Sim

- [x] **Sim** (recomendada)
- [ ] **Não**

## D3 - Livre

**Pergunta:** E agora?

**Resposta livre:** faz diferente

- [ ] **A** (recomendada)
- [ ] **B**

## D4 - Timeout

**Pergunta:** Dormiu?

**Resposta:** B

- [ ] **A** (recomendada)
- [x] **B**

_12:13, skill: nenhuma, respondida automaticamente por inatividade_

## D5 - Sem recomendada

**Pergunta:** Tanto faz?

**Resposta:** B

- [ ] **A**
- [x] **B**
"""


def _decisions(tmp_path, name="2026-12-23-aaaabbbb.md"):
    folder = tmp_path / ".decisions"
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(DECISIONS, encoding="utf-8")


def test_lists_only_decisions_against_the_recommendation(tmp_path):
    _decisions(tmp_path)
    found = improve_report.find_overrides(tmp_path, SINCE)
    assert found == [
        "2026-12-23-aaaabbbb.md D1: answer: Mudar o hook"
        " | recommended: Corrigir o teste | note: prefiro na origem | Qual caminho?",
        "2026-12-23-aaaabbbb.md D3: answer: faz diferente | recommended: A | E agora?",
    ]


def test_overrides_list_newest_file_first_and_accept_missing_folder(tmp_path):
    assert not improve_report.find_overrides(tmp_path, SINCE)
    _decisions(tmp_path, "2026-12-22-aaaabbbb.md")
    _decisions(tmp_path)
    found = improve_report.find_overrides(tmp_path, SINCE)
    assert [line[:10] for line in found] == ["2026-12-23"] * 2 + ["2026-12-22"] * 2


def test_overrides_skip_files_outside_the_window_or_undated(tmp_path):
    _decisions(tmp_path, "2026-11-30-aaaabbbb.md")
    _decisions(tmp_path, "notes.md")
    assert not improve_report.find_overrides(tmp_path, SINCE)


def test_groups_harness_blocks_by_rule():
    records = [
        {"ts": "2026-12-20T10:00:00.000Z", "about": "shell", "verdict": "deny"}
        | {"rule": "unprovable-destruction", "detail": f"rm $x{i}"}
        for i in range(2)
    ]
    records.append(records[0] | {"verdict": "pass"})
    records.append(records[0] | {"ts": "2026-11-01T10:00:00.000Z"})
    records.append(records[0] | {"rule": None, "about": "gate lint", "verdict": "fail"})
    assert improve_report.group_blocks(records, SINCE) == [
        "2x shell deny unprovable-destruction | e.g. rm $x0",
        "1x gate lint fail no-rule | e.g. rm $x0",
    ]


def test_harness_unavailable_is_reported_not_raised(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert improve_report.read_harness(tmp_path) is None


def _run(project, stdin, days="36500"):
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--project", str(project), "--days", days],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_masks_secrets_and_cuts_long_lines(tmp_path):
    token = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
    error = f"denied for {token} " + "word " * 200
    result = _run(tmp_path, _line(error, cwd=str(tmp_path)) * 2)
    assert result.returncode == 0, result.stderr
    assert token not in result.stdout
    assert "ghp_" not in result.stdout
    assert "2x in 1 session(s), Bash: denied for [REDACTED]" in result.stdout
    assert max(map(len, result.stdout.splitlines())) <= improve_report.MAX_LINE


def test_cli_prints_nothing_when_masking_fails(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(improve_report, "MASK_SCRIPT", tmp_path / "missing")
    monkeypatch.setattr(sys, "argv", ["improve_report.py", "--project", str(tmp_path)])
    monkeypatch.setattr(sys, "stdin", iter([_line("boom", cwd=str(tmp_path))] * 2))
    with pytest.raises(SystemExit) as exc:
        improve_report.main()
    assert exc.value.code
    assert capsys.readouterr().out == ""


def test_report_says_when_harness_is_unavailable(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(improve_report, "read_harness", lambda _project: None)
    monkeypatch.setattr(sys, "argv", ["improve_report.py", "--project", str(tmp_path)])
    monkeypatch.setattr(sys, "stdin", iter([]))
    improve_report.main()
    assert "## Harness blocks\n\n- unavailable" in capsys.readouterr().out


def test_cli_with_no_evidence_says_none(tmp_path):
    result = _run(tmp_path, "")
    assert result.returncode == 0, result.stderr
    assert "none" in result.stdout


@pytest.mark.parametrize("days", ["0", "-1", "x", "99999999999"])
def test_cli_rejects_bad_days(tmp_path, days):
    result = _run(tmp_path, "", days)
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
