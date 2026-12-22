"""Regression suite for typed decisions and the question tool enforcer."""

from __future__ import annotations

import io
import json
import os
import sys
from typing import TYPE_CHECKING, Any
import urllib.error

import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error
import question_tool_enforcer as enforcer
import utils

if TYPE_CHECKING:
    from pathlib import Path
    from urllib.request import Request

TOKEN = "secret-token"
QUESTION = "Quer que eu faça commit agora?"


def clef_reply(noul: float) -> bytes:
    """Build a successful Clef envelope for the enforcer's question.

    Args:
        noul: probability to report.

    Returns:
        bytes: the JSON body Cloudflare would send.
    """
    answer = {"type": "noul", "noul": noul}
    result = {"answers": {enforcer.QUESTION_ID: answer}, "model": "clef"}
    return json.dumps({"success": True, "result": result}).encode()


def serve(monkeypatch: pytest.MonkeyPatch, body: bytes) -> list[Request]:
    """Replace urlopen with a fake that records requests and returns body.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        body: response bytes.

    Returns:
        list[Request]: requests received, filled as the code under test runs.
    """
    seen: list[Request] = []

    def fake_urlopen(request: Request, timeout: float) -> io.BytesIO:
        """Record the request and answer with the canned body.

        Args:
            request: outgoing HTTP request.
            timeout: timeout the code under test passed.

        Returns:
            io.BytesIO: the canned response body.
        """
        assert timeout == utils.DECISION_TIMEOUT_SECONDS
        seen.append(request)
        return io.BytesIO(body)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    return seen


def run_hook(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    message: str,
    extra: dict[str, Any] | None = None,
) -> str:
    """Run the hook's main() on a Stop payload.

    Args:
        monkeypatch: pytest monkeypatch fixture.
        capsys: pytest stdout capture fixture.
        message: last assistant message.
        extra: additional payload fields.

    Returns:
        str: what the hook printed to stdout.
    """
    payload = {"hook_event_name": "Stop", "last_assistant_message": message}
    payload |= extra or {}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        enforcer.main()
    return capsys.readouterr().out


@pytest.fixture(autouse=True)
def clef_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every test fake credentials and the default backend and model.

    Args:
        monkeypatch: pytest monkeypatch fixture.
    """
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", TOKEN)
    monkeypatch.delenv("DECISION_BACKEND", raising=False)
    monkeypatch.delenv("CLEF_MODEL", raising=False)
    monkeypatch.delenv("AIPP_AUTONOMOUS", raising=False)


def test_real_question_injects_rule(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A message the backend judges as asking the user gets the reminder.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, clef_reply(0.98))
    out = run_hook(monkeypatch, capsys, QUESTION)
    assert json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_autonomous_mode_skips_reminder_and_backend(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With AIPP_AUTONOMOUS=1 nobody can answer, so no reminder and no request.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    monkeypatch.setenv("AIPP_AUTONOMOUS", "1")
    seen = serve(monkeypatch, clef_reply(0.98))
    assert run_hook(monkeypatch, capsys, QUESTION) == ""
    assert not seen


def test_codex_stop_skips_reminder_and_backend(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Codex rejects hookSpecificOutput on Stop and ends the turn, so stay silent.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, clef_reply(0.98))
    assert run_hook(monkeypatch, capsys, QUESTION, {"turn_id": "t1"}) == ""
    assert not seen


def test_rhetorical_question_injects_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A '?' that does not ask the user anything stays silent.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, clef_reply(0.01))
    assert run_hook(monkeypatch, capsys, "Por que falha? Regex corta cedo.") == ""


def test_message_without_question_mark_skips_backend(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The free '?' check runs first, so plain messages cost no request.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, clef_reply(0.98))
    assert run_hook(monkeypatch, capsys, "Tudo pronto.") == ""
    assert not seen


def test_network_failure_keeps_reminder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unreachable backend falls back to the plain '?' behavior.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """

    def refuse(request: Request, timeout: float) -> io.BytesIO:
        raise urllib.error.URLError(f"down: {request.full_url} {timeout}")

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    assert run_hook(monkeypatch, capsys, QUESTION)


@pytest.mark.parametrize("var", ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"])
def test_missing_credential_keeps_reminder_without_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], var: str
) -> None:
    """Without credentials nothing is sent and the reminder still fires.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
        var: credential env var removed for this case.
    """
    seen = serve(monkeypatch, clef_reply(0.01))
    monkeypatch.delenv(var)
    assert run_hook(monkeypatch, capsys, QUESTION)
    assert not seen


def test_malformed_answer_keeps_reminder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A success envelope with no usable answer counts as a failure.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, json.dumps({"success": True, "result": {}}).encode())
    assert run_hook(monkeypatch, capsys, QUESTION)


def test_clef_request_follows_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """decide() posts state and questions with the bearer token.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, clef_reply(0.5))
    monkeypatch.setenv("CLEF_MODEL", "clef-flash")
    questions = {"q": {"type": "noul", "instructions": "x"}}
    assert "answers" in utils.decide("estado", questions)
    assert seen[0].full_url.endswith("/accounts/acct/ai/run/@cf/cloudflare/clef-flash")
    assert seen[0].get_header("Authorization") == f"Bearer {TOKEN}"
    assert json.loads(seen[0].data) == {  # type: ignore[arg-type]
        "model": "clef-flash",
        "state": "estado",
        "questions": questions,
    }


def test_clef_failure_is_error_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """API-reported failures become an error that never leaks the token.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    errors = [{"message": f"bad token {TOKEN}"}]
    serve(monkeypatch, json.dumps({"success": False, "errors": errors}).encode())
    error = utils.decide("s", {}).get("error", "")
    assert "bad token" in error
    assert TOKEN not in error


def test_long_message_sends_only_the_tail(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Very long messages are clipped to the end, where questions live.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, clef_reply(0.98))
    run_hook(monkeypatch, capsys, "x" * enforcer.MAX_STATE_CHARS + QUESTION)
    state = json.loads(seen[0].data)["state"]  # type: ignore[arg-type]
    assert len(state) == enforcer.MAX_STATE_CHARS
    assert state.endswith(QUESTION)


def test_backend_is_swappable(monkeypatch: pytest.MonkeyPatch) -> None:
    """A registered backend serves the same contract with no other change.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """

    def local_model(state: Any, questions: dict[str, Any]) -> dict[str, Any]:
        """Answer every question with the state itself.

        Args:
            state: conversation state sent to the backend.
            questions: question ids mapped to their specs.

        Returns:
            dict[str, Any]: one answer per question id.
        """
        return {"answers": dict.fromkeys(questions, state)}

    monkeypatch.setitem(utils.DECISION_BACKENDS, "local", local_model)
    monkeypatch.setenv("DECISION_BACKEND", "local")
    assert utils.decide("s", {"q": {}}) == {"answers": {"q": "s"}}


def test_unknown_backend_is_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A misconfigured backend name is reported, not raised.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    monkeypatch.setenv("DECISION_BACKEND", "nope")
    assert "nope" in utils.decide("s", {}).get("error", "")


def test_raising_backend_becomes_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """decide() contains any backend crash, so hooks never die on it.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, b"[]")
    assert "error" in utils.decide("s", {})


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        ({"stop_hook_active": True}, "stop_hook_active"),
        ({"last_assistant_message": ""}, "no assistant message"),
        ({"last_assistant_message": "Tudo pronto."}, "no '?'"),
        ({"last_assistant_message": "Por que falha?"}, "does not ask the user"),
    ],
)
def test_skip_reason_is_logged(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    payload: dict[str, Any],
    reason: str,
) -> None:
    """Every silent exit leaves its reason in the log.

    Args:
        caplog: pytest fixture that captures log records.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
        payload: hook stdin payload for this case.
        reason: skip reason expected in the log.
    """
    serve(monkeypatch, clef_reply(0.01))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        enforcer.main()
    assert reason in caplog.text


def test_unavailable_decision_is_logged(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A fail-open decision names the question and the backend's error.

    Args:
        caplog: pytest fixture that captures log records.
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN")
    run_hook(monkeypatch, capsys, QUESTION)
    assert f"{enforcer.QUESTION_ID}: unavailable" in caplog.text
    assert "Missing CLOUDFLARE_ACCOUNT_ID" in caplog.text


def ask(state: str = QUESTION, instructions: str = "It asks.") -> bool:
    """Ask the fixed yes/no question used by the decision cache tests.

    Args:
        instructions: statement the backend judges.
        state: conversation state sent to the backend.

    Returns:
        bool: True when the backend decides yes.
    """
    return utils.decide_yes(state, "q", instructions)


def reply_q(noul: float) -> bytes:
    """Build a successful Clef envelope for the cache tests' question.

    Args:
        noul: probability returned by the fake Clef reply.

    Returns:
        bytes: JSON-encoded Clef success envelope.
    """
    answer = {"type": "noul", "noul": noul}
    return json.dumps({"success": True, "result": {"answers": {"q": answer}}}).encode()


@pytest.mark.parametrize(("noul", "expected"), [(0.9, True), (0.0, False)])
def test_repeated_state_asks_backend_once(
    monkeypatch: pytest.MonkeyPatch, noul: float, *, expected: bool
) -> None:
    """A repeated state reuses the answer, including a zero probability.

    Args:
        expected: yes/no result expected from the cached decision.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
        noul: probability returned by the fake Clef reply.
    """
    seen = serve(monkeypatch, reply_q(noul))
    assert ask() is expected
    assert ask() is expected
    assert len(seen) == 1


def test_cached_answer_honors_the_callers_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The probability is cached, not the yes/no reached with one threshold.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, reply_q(0.6))
    assert utils.decide_yes(QUESTION, "q", "It asks.", threshold=0.5)
    assert not utils.decide_yes(QUESTION, "q", "It asks.", threshold=0.7)
    assert len(seen) == 1


def test_failed_decision_is_not_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    """An outage fails open once, without pinning that answer to the state.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, json.dumps({"success": False, "errors": []}).encode())
    assert ask()
    seen = serve(monkeypatch, reply_q(0.1))
    assert not ask()
    assert len(seen) == 1


@pytest.mark.parametrize(
    "change",
    [
        lambda mp: ask(state="Outra mensagem?"),
        lambda mp: ask(instructions="It asks something else."),
        lambda mp: (mp.setenv("CLEF_MODEL", "clef-flash"), ask()),
    ],
    ids=["state", "instructions", "model"],
)
def test_anything_shaping_the_answer_misses_the_cache(
    monkeypatch: pytest.MonkeyPatch, change: Any
) -> None:
    """A different state, statement or model gets a fresh answer.

    Args:
        change: callable that alters one input that shapes the answer.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, reply_q(0.9))
    ask()
    change(monkeypatch)
    assert len(seen) == 2


def test_expired_decision_asks_again(
    monkeypatch: pytest.MonkeyPatch, isolated_decision_cache: Path
) -> None:
    """Past the TTL the cached answer is ignored.

    Args:
        isolated_decision_cache: fixture that points the decision cache at a temp dir.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, reply_q(0.9))
    ask()
    expired = 1000.0
    for entry in isolated_decision_cache.iterdir():
        os.utime(entry, (expired, expired))
    ask()
    assert len(seen) == 2


def test_corrupt_cache_entry_asks_again(
    monkeypatch: pytest.MonkeyPatch, isolated_decision_cache: Path
) -> None:
    """A damaged entry behaves as a miss instead of killing the hook.

    Args:
        isolated_decision_cache: fixture that points the decision cache at a temp dir.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, reply_q(0.9))
    ask()
    for entry in isolated_decision_cache.iterdir():
        entry.write_text("{not json", encoding="utf-8")
    assert ask()
    assert len(seen) == 2


def test_unwritable_cache_keeps_the_decision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A cache that cannot be written never costs the hook its decision.

    Args:
        monkeypatch: pytest fixture that patches env, attributes and stdin.
        tmp_path: pytest fixture with a per-test temporary directory.
    """
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(utils, "DECISION_CACHE_DIR", blocker / "sub")
    serve(monkeypatch, reply_q(0.1))
    assert not ask()


def test_cache_stores_no_message_text(
    monkeypatch: pytest.MonkeyPatch, isolated_decision_cache: Path
) -> None:
    """Prompts stay off the disk: the entry holds only a hash and a number.

    Args:
        isolated_decision_cache: fixture that points the decision cache at a temp dir.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, reply_q(0.9))
    ask()
    (entry,) = isolated_decision_cache.iterdir()
    assert QUESTION not in entry.name
    assert json.loads(entry.read_text(encoding="utf-8")) == 0.9


def test_cache_hit_is_logged_without_state(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A cached decision says so, explaining why no request happened.

    Args:
        caplog: pytest fixture that captures log records.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    serve(monkeypatch, reply_q(0.9))
    ask()
    ask()
    assert "q: cached noul=0.9" in caplog.text
    assert QUESTION not in caplog.text


def test_hook_replay_skips_backend(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The enforcer gives the same verdict on replay with a single request.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, clef_reply(0.98))
    first = run_hook(monkeypatch, capsys, QUESTION)
    assert first
    assert run_hook(monkeypatch, capsys, QUESTION) == first
    assert len(seen) == 1


def test_subagent_stop_skips_reminder_and_backend(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A subagent cannot ask the user, so it never gets the reminder.

    Args:
        capsys: pytest fixture that captures stdout/stderr.
        monkeypatch: pytest fixture that patches env, attributes and stdin.
    """
    seen = serve(monkeypatch, clef_reply(0.98))
    extra = {"hook_event_name": "SubagentStop"}
    assert run_hook(monkeypatch, capsys, QUESTION, extra) == ""
    assert not seen
