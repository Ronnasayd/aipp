#!/usr/bin/python3
"""UserPromptSubmit hook that surfaces relevant ai-memory `_global` pages."""

import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request

sys.path.insert(0, str(Path(__file__).parent))
from utils import (
    emit_additional_context,
    extract_query_text,
    get_hooks_logger,
    minify_json,
    read_cached_json,
    write_cached_json,
)

LOG = get_hooks_logger("GlobalMemorySearch")

DEFAULT_SERVER_URL = "http://127.0.0.1:49374"
PROJECT = "_global"
TOP_N = 3
QUERY_LIMIT = 10
# why: calibrated on live _global pages: relevant top hits score ~0.5,
# unrelated prompts stay under ~0.25.
MIN_COSINE = 0.35
MIN_WORDS = 3
TIMEOUT_SECONDS = 3
CACHE_DIR = Path.home() / ".cache" / "global-memory-search-cache"
CACHE_TTL_SECONDS = 60 * 60


def _cache_path(query: str) -> Path:
    digest = hashlib.sha1(query.encode()).hexdigest()  # noqa: S324 - cache key, not security
    return CACHE_DIR / f"{digest}.json"


def fetch_hits(query: str, token: str) -> list[dict]:
    """Run ai-memory's hybrid `memory_query` over the `_global` project.

    Args:
        query: the user's prompt.
        token: bearer token for the ai-memory server.

    Returns:
        Hits with `score_details`, best first, or [] if none.

    Raises:
        RuntimeError: the server reported the tool call as an error.
    """
    cached = read_cached_json(_cache_path(query), CACHE_TTL_SECONDS)
    if cached is not None:
        return cached

    base = os.environ.get("AI_MEMORY_HOOK_URL") or DEFAULT_SERVER_URL
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "memory_query",
            "arguments": {
                "query": query,
                "project": PROJECT,
                "limit": QUERY_LIMIT,
                "explain": True,
            },
        },
    }
    req = urllib.request.Request(  # noqa: S310 - local ai-memory server
        f"{base.rstrip('/')}/mcp",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:  # noqa: S310
        payload = json.load(resp)
    result = payload["result"]
    if result.get("isError"):
        raise RuntimeError("memory_query returned an error")
    hits = json.loads(result["content"][0]["text"]).get("hits") or []
    write_cached_json(_cache_path(query), hits)
    return hits


def top_pages(hits: list[dict]) -> list[dict]:
    """Keep hits whose vector similarity clears ``MIN_COSINE``, best first.

    Args:
        hits: `memory_query` hits with `score_details`.

    Returns:
        Up to ``TOP_N`` {path, title} dicts.
    """
    scored = [
        (h.get("score_details", {}).get("cosine") or 0.0, h)
        for h in hits
        if h.get("path")
    ]
    kept = sorted(
        (s for s in scored if s[0] >= MIN_COSINE), key=lambda s: s[0], reverse=True
    )
    LOG.debug("cosines: %s", [(round(c, 2), h["path"]) for c, h in scored])
    return [{"path": h["path"], "title": h.get("title")} for _, h in kept[:TOP_N]]


def main() -> None:
    """Search `_global` ai-memory pages for the prompt and emit matches."""
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError) as e:
        LOG.debug("Failed to parse stdin JSON: %s", e)
        sys.exit(0)

    prompt = extract_query_text(payload)
    if not prompt or len(prompt.split()) < MIN_WORDS:
        LOG.debug("Prompt missing or too short — skipping")
        sys.exit(0)

    token = os.environ.get("AI_MEMORY_AUTH_TOKEN")
    if not token:
        LOG.debug("AI_MEMORY_AUTH_TOKEN unset — skipping")
        sys.exit(0)

    try:
        hits = fetch_hits(prompt, token)
    except Exception as e:  # pylint: disable=broad-exception-caught
        # hazard: never log the request; it carries the bearer token.
        LOG.warning("memory_query failed: %s", type(e).__name__)
        sys.exit(0)

    pages = top_pages(hits)
    if not pages:
        sys.exit(0)

    context = minify_json(
        {
            "instruction": (
                "these ai-memory `_global` pages may be relevant; read one with "
                "`ai-memory read-page --project _global --path <path>` only if "
                "it applies to the task"
            ),
            "global_memory_pages": pages,
        }
    )
    emit_additional_context("UserPromptSubmit", context, LOG)
    sys.exit(0)


if __name__ == "__main__":
    main()
