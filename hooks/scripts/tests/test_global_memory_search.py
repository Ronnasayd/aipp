"""Regression suite for the `_global` ai-memory search hook."""

# pylint: disable=missing-param-doc,missing-return-doc
# why: test names and docstrings state intent; pytest fixtures need no param docs

from __future__ import annotations

import io
import json
import sys
from typing import Any

import global_memory_search as hook
import pytest  # type: ignore[import-not-found]  # pylint: disable=import-error

PROMPT = "lefthook commit blocked by comment policy"
RELEVANT = {
    "path": "gotchas/lefthook-commit-hooks.md",
    "title": "Shared lefthook and branch hooks",
    "score_details": {"cosine": 0.49},
}
UNRELATED = {
    "path": "gotchas/acli-two-atlassian-accounts.md",
    "title": "acli accounts",
    "score_details": {"cosine": 0.05},
}


def run_hook(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fetch: Any,
    prompt: str = PROMPT,
    token: str | None = "t0k",
) -> tuple[str, list[str]]:
    """Run main() on a prompt payload with the server call faked."""
    searched: list[str] = []

    def fake_fetch(query: str, _token: str) -> list[dict]:
        searched.append(query)
        return fetch()

    monkeypatch.setattr(hook, "fetch_hits", fake_fetch)
    if token is None:
        monkeypatch.delenv("AI_MEMORY_AUTH_TOKEN", raising=False)
    else:
        monkeypatch.setenv("AI_MEMORY_AUTH_TOKEN", token)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"prompt": prompt})))
    with pytest.raises(SystemExit) as exc:
        hook.main()
    assert exc.value.code == 0
    return capsys.readouterr().out, searched


def test_relevant_pages_injected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Hits above the cosine cutoff are injected; those below are dropped."""
    out, _ = run_hook(monkeypatch, capsys, lambda: [UNRELATED, RELEVANT])
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert RELEVANT["path"] in context
    assert UNRELATED["path"] not in context


def test_at_most_three_pages(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the top three matches are injected."""
    hits = [
        {"path": f"p{i}.md", "score_details": {"cosine": 0.4 + i / 100}}
        for i in range(5)
    ]
    out, _ = run_hook(monkeypatch, capsys, lambda: hits)
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert [p["path"] for p in json.loads(context)["global_memory_pages"]] == [
        "p4.md",
        "p3.md",
        "p2.md",
    ]


def test_no_matches_injects_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No hit above the cutoff means no output."""
    out, _ = run_hook(monkeypatch, capsys, lambda: [UNRELATED])
    assert out == ""


def test_missing_token_skips_search(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without AI_MEMORY_AUTH_TOKEN the server is never called."""
    out, searched = run_hook(monkeypatch, capsys, lambda: [RELEVANT], token=None)
    assert out == ""
    assert not searched


def test_server_error_fails_open(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failing server call exits 0 with no output."""

    def boom() -> list[dict]:
        raise OSError("connection refused")

    out, _ = run_hook(monkeypatch, capsys, boom)
    assert out == ""


def test_short_prompt_skipped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Confirmation prompts like 'sim' cost no search."""
    out, searched = run_hook(monkeypatch, capsys, lambda: [RELEVANT], prompt="sim")
    assert out == ""
    assert not searched


class _FakeResponse(io.BytesIO):
    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _envelope(hits: list[dict], is_error: bool = False) -> bytes:
    text = json.dumps({"hits": hits})
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["isError"] = True
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()


def test_fetch_hits_parses_envelope_and_caches(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """fetch_hits unwraps the JSON-RPC envelope and serves repeats from cache."""
    calls: list[Any] = []

    def fake_urlopen(req: Any, timeout: float) -> _FakeResponse:
        calls.append(req)
        return _FakeResponse(_envelope([RELEVANT]))

    monkeypatch.setattr(hook, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(hook.urllib.request, "urlopen", fake_urlopen)
    assert hook.fetch_hits(PROMPT, "t0k") == [RELEVANT]
    assert hook.fetch_hits(PROMPT, "t0k") == [RELEVANT]
    assert len(calls) == 1


def test_fetch_hits_raises_on_tool_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """An isError result raises instead of being cached as no hits."""
    monkeypatch.setattr(hook, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(
        hook.urllib.request,
        "urlopen",
        lambda req, timeout: _FakeResponse(_envelope([], is_error=True)),
    )
    with pytest.raises(RuntimeError):
        hook.fetch_hits(PROMPT, "t0k")
    assert not list(tmp_path.iterdir())
