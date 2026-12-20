#!/usr/bin/env bash
# SessionStart hook for Claude Code cloud sessions: update the aipp clone, clone (or update) the ai-memory wiki,
# reindex it and start the ai-memory server. No-op outside the cloud.
set -uo pipefail

# why: cloud setup scripts run before environment variables exist, so the wiki token is only visible here.
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0

# why: the environment cache keeps the aipp clone from setup time, so pushes to master never reach later sessions without a pull.
# hazard: git replaces files by new inode, so pulling this running script is safe; a failed pull must not block the session.
git -C "${AI_PROJECT_ROOT_DIR:-$HOME/aipp}" pull -q --ff-only 2>/dev/null || true

WIKI_DIR="${AI_MEMORY_WIKI_DIR:-${AI_MEMORY_DATA_DIR:-$HOME/.local/share/ai-memory}/wiki}"
WIKI_URL="${AI_MEMORY_WIKI_URL:-https://github.com/Ronnasayd/ai-memory-wiki.git}"
BIN="${AI_MEMORY_BIN:-$HOME/.local/bin/ai-memory}"

[ -x "$BIN" ] || { echo "skip: $BIN not installed (cloud setup script installs it)" >&2; exit 0; }

# why: cloud VM has no SSH key; HTTPS + AI_MEMORY_GH_TOKEN/AI_MEMORY_GITHUB_TOKEN from env settings (not GH_TOKEN, which would override the cloud GitHub proxy for the whole session).
# hazard: single quotes keep the token out of argv and .git/config; the helper shell expands it from env at call time.
# shellcheck disable=SC2016
CRED='!f() { echo username=x-access-token; echo "password=${AI_MEMORY_GH_TOKEN:-$AI_MEMORY_GITHUB_TOKEN}"; }; f'

if git -C "$WIKI_DIR" remote get-url origin >/dev/null 2>&1; then
  # why: hook runs on every session including resumed ones; a cached clone only needs an update, and a failed update must not block the session.
  [ -z "${AI_MEMORY_GH_TOKEN:-}${AI_MEMORY_GITHUB_TOKEN:-}" ] || git -C "$WIKI_DIR" -c credential.helper="$CRED" pull -q --ff-only || true
elif [ -n "${AI_MEMORY_GH_TOKEN:-}${AI_MEMORY_GITHUB_TOKEN:-}" ]; then
  # why: `ai-memory init` creates an empty local wiki repo (no origin) here; keep it aside so the clone target is free.
  [ ! -e "$WIKI_DIR" ] || mv "$WIKI_DIR" "$WIKI_DIR.init-$(date +%s)"
  git -c credential.helper="$CRED" clone -q "$WIKI_URL" "$WIKI_DIR" || exit 0
else
  echo "skip: set AI_MEMORY_GH_TOKEN in the cloud environment variables to clone the wiki" >&2
  exit 0
fi

# invariant: reindex refuses while any ai-memory process runs, so it only runs before the server starts.
if ! pgrep -f "$BIN serve" >/dev/null; then
  "$BIN" reindex
  nohup "$BIN" serve --transport http > "${TMPDIR:-/tmp}/ai-memory-server.log" 2>&1 < /dev/null &
  SERVE_PID=$!
  # why: the `ai-memory hook --event session-start` call chained after this script queries the server right away; wait (max ~10s) until it listens or dies.
  for _ in $(seq 50); do
    kill -0 "$SERVE_PID" 2>/dev/null || break
    (exec 3<>/dev/tcp/127.0.0.1/49374) 2>/dev/null && break
    sleep 0.2
  done
fi
exit 0
