#!/usr/bin/env bash

WORKDIR="$(pwd)/$(ls -d -- */)"

git clone https://github.com/Ronnasayd/mcp-manager.git "$HOME/mcp-manager"

# why: whole ai-memory setup needs the wiki token; without it, skip and let install.sh handle ai-memory as usual.
if [ -n "${AI_MEMORY_GH_TOKEN:-}${AI_MEMORY_GITHUB_TOKEN:-}" ]; then
  # why: cloud sandboxes have no Docker, so the default ai-memory wrapper cannot run; install the native release binary instead.
  # invariant: must run before install.sh so its install_tool check finds ai-memory and skips the Docker wrapper.
  AI_MEMORY_ARTIFACT="ai-memory-linux-$(uname -m | sed 's/amd64/x86_64/;s/arm64/aarch64/')"
  AI_MEMORY_URL="https://github.com/akitaonrails/ai-memory/releases/latest/download/${AI_MEMORY_ARTIFACT}.tar.gz"
  AI_MEMORY_TMP="$(mktemp -d)"
  curl -fsSL "$AI_MEMORY_URL" -o "$AI_MEMORY_TMP/ai-memory.tar.gz"
  curl -fsSL "$AI_MEMORY_URL.sha256" | awk '{print $1"  ai-memory.tar.gz"}' > "$AI_MEMORY_TMP/ai-memory.tar.gz.sha256"
  (cd "$AI_MEMORY_TMP" && sha256sum -c ai-memory.tar.gz.sha256) || exit 1
  tar -xzf "$AI_MEMORY_TMP/ai-memory.tar.gz" -C "$AI_MEMORY_TMP"
  mkdir -p "$HOME/.local/bin" && install -m 755 "$AI_MEMORY_TMP/ai-memory" "$HOME/.local/bin/ai-memory"
  rm -rf "$AI_MEMORY_TMP"
  # why: pinned data dir so the wiki clone path is known and matches scripts/ai-memory-wiki-sync.sh default.
  export AI_MEMORY_DATA_DIR="$HOME/.ai-memory/data"
  "$HOME/.local/bin/ai-memory" init
  # why: cloud VM has no SSH key; HTTPS + AI_MEMORY_GH_TOKEN/AI_MEMORY_GITHUB_TOKEN from env settings (not GH_TOKEN, which would override the cloud GitHub proxy for the whole session).
  # hazard: single quotes keep the token out of argv and .git/config; the helper shell expands it from env at call time.
  # shellcheck disable=SC2016
  git -c credential.helper='!f() { echo username=x-access-token; echo "password=${AI_MEMORY_GH_TOKEN:-$AI_MEMORY_GITHUB_TOKEN}"; }; f' \
    clone https://github.com/Ronnasayd/ai-memory-wiki.git "$AI_MEMORY_DATA_DIR/wiki"
  # invariant: reindex refuses while any ai-memory process runs, so it must finish before the server starts.
  "$HOME/.local/bin/ai-memory" reindex
  nohup "$HOME/.local/bin/ai-memory" serve --transport http > "${TMPDIR:-/tmp}/ai-memory-server.log" 2>&1 < /dev/null &
  # why: claude/.mcp.json has no ai-memory entry; register it in ~/.claude.json. Hooks need no install: claude/settings.json already calls `ai-memory hook` on 127.0.0.1:49374.
  # hazard: never run `ai-memory install-hooks --apply` here; ~/.claude/settings.json is a symlink into this repo and would be rewritten.
  "$HOME/.local/bin/ai-memory" install-mcp --client claude-code --apply --server-url "http://127.0.0.1:49374/mcp"
fi

git clone https://github.com/Ronnasayd/aipp.git "$HOME/aipp"
cd "$HOME/aipp" && bash install.sh < <(yes)

export AI_PROJECT_ROOT_DIR="$HOME/aipp"
export CLAUDE_CONFIG_DIR="$HOME/.claude"
export PATH="$HOME/.local/bin:$PATH"

cd "$WORKDIR" || exit 1
"$HOME/aipp/install.sh" --claude "$@" < <(yes)
"$HOME/aipp/install.sh" --doctor
