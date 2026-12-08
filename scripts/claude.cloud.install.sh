#!/usr/bin/env bash

WORKDIR="$(pwd)/$(ls -d -- */)"

git clone https://github.com/Ronnasayd/mcp-manager.git "$HOME/mcp-manager"

# why: setup scripts run before the environment variables exist and the docs do not say CLAUDE_CODE_REMOTE is set yet, so skip only when it is set to something other than true.
if [ "${CLAUDE_CODE_REMOTE:-true}" = "true" ]; then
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
  # invariant: keep the default data dir (~/.local/share/ai-memory). init mints the bearer token there, and the hooks, CLI and mcp-bridge only look there; a pinned AI_MEMORY_DATA_DIR makes every client get 401.
  "$HOME/.local/bin/ai-memory" init
  # why: scripts/ai-memory-wiki-sync.sh defaults to ~/.ai-memory/data/wiki.
  [ -e "$HOME/.ai-memory/data" ] || { mkdir -p "$HOME/.ai-memory" && ln -s "$HOME/.local/share/ai-memory" "$HOME/.ai-memory/data"; }
  # why: wiki clone, reindex and server start live in scripts/ai-memory-cloud-session.sh (SessionStart hook): this setup script runs before the environment's variables (the wiki token) exist, and the environment cache keeps no running processes.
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
