#!/usr/bin/env bash
# Commit pending changes in the ai-memory wiki git repo; push unpushed commits only when
# AI_MEMORY_WIKI_SYNC=1 (opt-in).
# Started in the background by `aipp --claude` (install.sh).
set -uo pipefail

WIKI_DIR="${AI_MEMORY_WIKI_DIR:-$HOME/.ai-memory/data/wiki}"
COMMIT_MESSAGE="update ai-memory wiki"

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

git -C "$WIKI_DIR" rev-parse --git-dir >/dev/null 2>&1 || { log "skip: $WIKI_DIR is not a git repo"; exit 0; }
cd "$WIKI_DIR" || exit 0

if [ -n "$(git status --porcelain)" ]; then
  git add -A && git commit -q -m "$COMMIT_MESSAGE" && log "committed: $COMMIT_MESSAGE"
fi

# why: the wiki holds content distilled from sessions; publishing it must be an explicit choice.
[ "${AI_MEMORY_WIKI_SYNC:-}" = "1" ] || { log "skip push: set AI_MEMORY_WIKI_SYNC=1 to push"; exit 0; }
git rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1 || { log "skip push: no upstream branch"; exit 0; }
ahead="$(git rev-list --count '@{u}..HEAD')"
[ "$ahead" -gt 0 ] || { log "nothing to push"; exit 0; }
git push -q && log "pushed $ahead commit(s)"
