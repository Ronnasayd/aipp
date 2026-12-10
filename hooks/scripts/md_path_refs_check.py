#!/usr/bin/python3
"""Lint check: markdown must not reference files which are not pushed.

Rule: a markdown file that goes to the remote must not reference a file that
does not go with it (a lost reference). A reference is denied when it resolves
outside the repository, does not exist, or is ignored by git (.gitignore,
.git/info/exclude or the global excludesFile).

Run by lint_changed.py at stop points (grind, pre-commit). Only references
added since the base revision are checked: existing ones are debt and never
block. Markdown that is itself git-ignored, or lives under a planning
dir (.specs/, docs/plans/), is skipped.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess

# why: planning docs cite files that do not exist yet but will be pushed later.
EXEMPT_PREFIXES = (".specs/", "docs/plans/")

LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)")
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# why: placeholders, env vars, globs, package scopes and quoted strings are not paths.
NOT_A_PATH_RE = re.compile(r"[\s<>$~*?{}\"'\[\]@|]")
LOCATION_SUFFIX_RE = re.compile(r"(?::\d+(?:[-:]\d+)?)?(?:#.*)?$")


def _strip_location(ref: str) -> str:
    return LOCATION_SUFFIX_RE.sub("", ref)


def _looks_like_inline_path(token: str, top_level: set[str]) -> bool:
    """Strict heuristic: measured to drop slash commands, npm scopes, owner/repo."""
    if "/" not in token or NOT_A_PATH_RE.search(token) or "://" in token:
        return False
    if token.startswith(("./", "../")):
        return True
    if token.startswith("/"):
        return token.count("/") > 2
    return token.split("/", 1)[0] in top_level


def extract_refs(text: str, top_level: set[str]) -> set[str]:
    """Return file references from markdown links and path-like inline code.

    Args:
        text: markdown to scan, fenced code blocks included.
        top_level: entries at the repo root, used to spot root-relative paths.

    Returns:
        set[str]: references with :line and #anchor suffixes stripped.
    """
    refs: set[str] = set()
    for target in LINK_RE.findall(text):
        if target.startswith("#") or SCHEME_RE.match(target):
            continue
        if NOT_A_PATH_RE.search(target):
            continue
        refs.add(_strip_location(target))
    for token in INLINE_CODE_RE.findall(text):
        token = _strip_location(token.strip())
        if _looks_like_inline_path(token, top_level):
            refs.add(token)
    refs.discard("")
    return refs


def _within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def git_ignore_reason(root: Path, path: Path) -> str | None:
    """Return why git ignores path, failing open on git errors.

    A git error (not a repo, path beyond a symlink) counts as not ignored.

    Args:
        root: repository root.
        path: absolute path inside root.

    Returns:
        str | None: 'source:line (pattern)' when ignored, else None.
    """
    rel = path.relative_to(root).as_posix() + ("/" if path.is_dir() else "")
    result = subprocess.run(  # noqa: S603 - git subcommand, path is an argument
        ["git", "-C", str(root), "check-ignore", "-v", "--", rel],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return None
    source_line_pattern = result.stdout.split("\t", 1)[0]
    source, line, pattern = source_line_pattern.split(":", 2)
    return f"{source}:{line} ({pattern})"


def check_ref(ref: str, md_path: Path, root: Path) -> str | None:
    """Classify a reference against the pushed-files rule.

    Args:
        ref: path as written in the markdown.
        md_path: absolute path of the markdown being written.
        root: repository root.

    Returns:
        str | None: why ref is a lost reference, or None when it is pushed.
    """
    if ref.startswith("/"):
        candidates = [Path(os.path.normpath(ref))]
    else:
        candidates = [
            Path(os.path.normpath(md_path.parent / ref)),
            Path(os.path.normpath(root / ref)),
        ]
    inside = [c for c in candidates if _within(c, root)]
    if not inside:
        # why: outside paths that are not existing files are URL routes or
        # placeholders (/v1/models, /orders/:id), not lost file references.
        if any(c.is_file() for c in candidates):
            return "outside the repository"
        return None
    existing = [c for c in inside if c.exists()]
    if not existing:
        return "does not exist in the repository"
    for candidate in existing:
        reason = git_ignore_reason(root, candidate)
        if reason:
            return f"ignored by {reason}"
    return None


def lost_refs(root: Path, rel_md: str, text: str, base_text: str) -> list[str]:
    """List references text adds over base_text that are not pushed.

    Args:
        root: repository root.
        rel_md: markdown path relative to root.
        text: markdown content being pushed.
        base_text: same markdown at the base revision, empty when absent.

    Returns:
        list[str]: one "- `ref`: reason" line per lost reference.
    """
    md_path = root / rel_md
    if rel_md.startswith(EXEMPT_PREFIXES):
        return []
    # why: a markdown that is not pushed cannot leave a lost reference behind.
    if git_ignore_reason(root, md_path):
        return []
    top_level = set(os.listdir(root))
    new_refs = extract_refs(text, top_level) - extract_refs(base_text, top_level)
    problems = []
    for ref in sorted(new_refs):
        reason = check_ref(ref, md_path, root)
        if reason:
            problems.append(f"- `{ref}`: {reason}")
    return problems
