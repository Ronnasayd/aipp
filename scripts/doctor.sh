#!/usr/bin/env bash
# aipp --doctor: report health of the aipp install. Exit 1 if any [fail].
# Usage: doctor.sh <aipp_source_dir>   (run from the project dir to check its .claude/)
SOURCE="${1:?usage: doctor.sh <aipp_source_dir>}"
LOCAL="$(pwd)"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
MIN_NODE_MAJOR=24
FAILS=0

ok()   { echo "[ok]   $1"; }
warn() { echo "[warn] $1"; }
fail() { echo "[fail] $1"; FAILS=$((FAILS + 1)); }

check_tool() {
  local level="$1" bin="$2"
  if command -v "$bin" >/dev/null 2>&1; then ok "$bin"; return; fi
  "$level" "$bin not found in PATH"
}

echo "== tools"
for t in uv git claude jq; do check_tool fail "$t"; done
for t in serena rtk rag-rat codebase-memory-mcp bat fzf shellcheck lefthook ai-memory tlc; do check_tool warn "$t"; done
node_major="$(node -v 2>/dev/null | sed 's/^v//' | cut -d. -f1)"
if [ -n "$node_major" ] && [ "$node_major" -ge "$MIN_NODE_MAJOR" ]; then
  ok "node v$node_major"
else
  warn "node >= $MIN_NODE_MAJOR required (found: ${node_major:-none})"
fi

echo "== install"
if [ "$(readlink -f "$HOME/.local/bin/aipp" 2>/dev/null)" = "$(readlink -f "$SOURCE/install.sh")" ]; then
  ok "aipp symlink"
else
  fail "aipp symlink: $HOME/.local/bin/aipp does not point to $SOURCE/install.sh"
fi
if [ -d "$SOURCE/.venv" ]; then ok "venv"; else fail "venv missing: run 'uv sync --project $SOURCE'"; fi
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ok "$HOME/.local/bin in PATH" ;;
  *) warn "$HOME/.local/bin not in PATH" ;;
esac
if [ "$(readlink -f "${AI_PROJECT_ROOT_DIR:-/nonexistent}" 2>/dev/null)" = "$(readlink -f "$SOURCE")" ]; then
  ok "AI_PROJECT_ROOT_DIR"
else
  warn "AI_PROJECT_ROOT_DIR is '${AI_PROJECT_ROOT_DIR:-unset}', expected $SOURCE"
fi
if [ -n "$CLAUDE_CONFIG_DIR" ]; then ok "CLAUDE_CONFIG_DIR"; else warn "CLAUDE_CONFIG_DIR unset"; fi
if [ -e "$HOME/.aipp.alias.zshrc" ]; then ok "$HOME/.aipp.alias.zshrc"; else warn "$HOME/.aipp.alias.zshrc missing"; fi

echo "== claude config"
if [ "$(readlink -f "$HOME/.claude/settings.json" 2>/dev/null)" = "$(readlink -f "$SOURCE/claude/settings.json")" ]; then
  ok "$HOME/.claude/settings.json"
else
  fail "$HOME/.claude/settings.json does not point to $SOURCE/claude/settings.json: run 'aipp --claude'"
fi
for mod_dir in "$SOURCE/claude/dev-mods/"*/; do
  [ -d "$mod_dir" ] || continue
  mod="$(basename "$mod_dir")"
  if [ "$(readlink -f "$HOME/.claude/dev-mods/$mod" 2>/dev/null)" = "$(readlink -f "$mod_dir")" ]; then
    ok "dev-mod $mod"
  else
    fail "dev-mod $mod not linked in ~/.claude/dev-mods: run 'aipp --claude'"
  fi
done

echo "== claude plugins"
plugins_json="$CLAUDE_DIR/plugins/installed_plugins.json"
for p in rag-rat@rag-rat caveman@caveman ponytail@ponytail; do
  if ! jq -e --arg p "$p" '.plugins | has($p)' "$plugins_json" >/dev/null 2>&1; then
    warn "plugin $p not installed"
  elif ! jq -e --arg p "$p" '.enabledPlugins[$p] == true' "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    warn "plugin $p not enabled in $CLAUDE_DIR/settings.json"
  else
    ok "plugin $p"
  fi
done

echo "== project ($LOCAL)"
if [ -d "$LOCAL/.claude" ]; then
  # why: -xtype is GNU-only; with -L, BSD and GNU find both report only links that do not resolve
  broken="$(find -L "$LOCAL/.claude" -type l 2>/dev/null)"
  if [ -z "$broken" ]; then ok "no broken symlinks in .claude/"; fi
  while IFS= read -r l; do [ -n "$l" ] && fail "broken symlink: $l"; done <<< "$broken"

  settings="$LOCAL/.claude/settings.local.json"
  if [ ! -f "$settings" ]; then
    fail "settings.local.json missing: run 'aipp --claude'"
  else
    # why: hooks read these from settings env, not from the shell (Claude Code does not source ~/.bashrc)
    for pair in "AI_PROJECT_ROOT_DIR=$SOURCE" "CLAUDE_PROJECT_DIR=$LOCAL"; do
      key="${pair%%=*}" want="${pair#*=}"
      got="$(jq -r --arg k "$key" '.env[$k] // ""' "$settings" 2>/dev/null)"
      if [ -n "$got" ] && [ "$(readlink -f "$got")" = "$(readlink -f "$want")" ]; then
        ok "settings.local.json $key"
      else
        fail "settings.local.json $key is '${got:-unset}', expected $want: run 'aipp --claude'"
      fi
    done
  fi

  for rel in .claude/skills/index.yaml .claude/hooks/scripts .mcp.json; do
    if [ -e "$LOCAL/$rel" ]; then ok "$rel"; else fail "missing $rel: run 'aipp --claude'"; fi
  done
  if [ -e "$LOCAL/.mcp.json" ] && ! jq empty "$LOCAL/.mcp.json" >/dev/null 2>&1; then
    fail ".mcp.json is not valid JSON"
  fi

  if [ ! -e "$LOCAL/lefthook.yml" ]; then
    warn "lefthook.yml missing: run 'aipp --claude'"
  elif hook="$(git -C "$LOCAL" rev-parse --path-format=absolute --git-path hooks/pre-commit 2>/dev/null)"; then
    if grep -q lefthook "$hook" 2>/dev/null; then
      ok "git hooks (lefthook)"
    else
      warn "git hooks not installed: run 'lefthook install'"
    fi
  fi
else
  warn "no .claude/ here: run 'aipp --claude' to link this project"
fi

echo
if [ "$FAILS" -gt 0 ]; then echo "$FAILS check(s) failed"; exit 1; fi
echo "All required checks passed"
