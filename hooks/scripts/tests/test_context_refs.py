"""Tests for the rule files injected with an Edit/Write result."""

# pylint: disable=protected-access
# why: the size limit is only observable on the serializer, before stdout

from __future__ import annotations

import context_refs

# why: Claude Code replaces a longer hook output with a short preview
HOOK_OUTPUT_LIMIT = 10_000


def entry(name: str, size: int) -> dict:
    """Build one embedded file entry.

    Args:
        name: rule file name.
        size: content length in characters.

    Returns:
        dict: the entry, as _build_files returns it.
    """
    return {"description": name, "location": f"/refs/{name}", "content": "x" * size}


def test_small_refs_keep_their_content() -> None:
    """Contents that fit are all embedded."""
    files = [entry("a.md", 3_000), entry("b.md", 3_000)]

    context = context_refs._fit_context(files)

    assert context.count('"content"') == 2


def test_oversized_refs_drop_only_the_largest_content() -> None:
    """The largest rule becomes a pointer; the others stay whole."""
    files = [entry("a.md", 3_700), entry("big.md", 5_000), entry("c.md", 3_700)]

    context = context_refs._fit_context(files)

    assert len(context) <= HOOK_OUTPUT_LIMIT
    assert ["content" in f for f in files] == [True, False, True]
    assert "/refs/big.md" in context


def test_single_ref_over_the_limit_becomes_a_pointer() -> None:
    """One rule longer than the limit still reaches the model as a location."""
    context = context_refs._fit_context([entry("huge.md", 20_000)])

    assert len(context) <= HOOK_OUTPUT_LIMIT
    assert "/refs/huge.md" in context


def test_instructions_match_when_the_text_arrives() -> None:
    """The context arrives with the tool result, so it cannot gate the edit."""
    assert "before this edit" not in context_refs._INSTRUCTIONS
    assert "without it" in context_refs._INSTRUCTIONS
