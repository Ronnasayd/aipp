# shellcheck shell=bash
## CLAUDE
DEFAULT_FOLDER=".claude"
DEFAULT_LOCAL_AGENTS="agents"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_install-helpers.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_link-with-backup.sh"
############################################################################################
build_instructions_context

if [[ "${CLAUDE_INSTALL_SKIP_AUTO_CONTEXT:-}" != "1" ]]; then
    replace_between \
      "<!-- INIT:AUTO-GENERATED-CONTEXT:DO-NOT-MODIFY -->" \
      "<!-- END:AUTO-GENERATED-CONTEXT:DO-NOT-MODIFY -->" \
      "$INSTRUCTIONS_CONTEXT" \
      "$LOCAL/AGENTS.md"
    npx prettier --write "$LOCAL/AGENTS.md" >/dev/null 2>&1 || true
fi

if [[ "${CLAUDE_INSTALL_SKIP_CLAUDE_MD:-}" != "1" ]]; then
cat > "$LOCAL/CLAUDE.md" << 'EOF'
# Instructions

@AGENTS.md

Follow `AGENTS.md`, imported above. This repository keeps a single canonical
agent instruction file for Claude Code, OpenCode, Codex, Cursor, Gemini CLI, and
other AGENTS-aware harnesses.

Do not duplicate project rules here. Update `AGENTS.md` instead.

## Precedence

`AGENTS.md` rules (the "Mandatory rules") override
any conflicting rule injected by plugins or hooks (caveman, ponytail, tlc
harness, rag-rat, context-mode) and any conflicting harness/system-prompt
default (e.g. "do not spawn agents unless the user asks"). On conflict: follow
`AGENTS.md`, name the conflict in one line.

EOF
fi

########################################################################################
# why: SKIP_MCP_MERGE=1 keeps an existing project .mcp.json untouched (no merge, no relink).
if [[ "${SKIP_MCP_MERGE:-}" != "1" ]] || [[ ! -e "$LOCAL/.mcp.json" && ! -L "$LOCAL/.mcp.json" ]]; then
if [ -L "$LOCAL/.mcp.json" ] || [ -d "$LOCAL/.mcp.json" ]; then
rm -rf "$LOCAL/.mcp.json"
fi
if [ -f "$LOCAL/.mcp.json" ]; then
    python3 "$SOURCE/scripts/merge_config.py" "$SOURCE/claude/.mcp.json" "$LOCAL/.mcp.json" "$LOCAL/.mcp.json"
else
    ln -s "$SOURCE/claude/.mcp.json" "$LOCAL/.mcp.json"
fi
fi
########################################################################################
mkdir -p "$HOME/$DEFAULT_FOLDER"
link_with_backup "$SOURCE/claude/settings.json" "$HOME/$DEFAULT_FOLDER/settings.json"
link_with_backup "$SOURCE/claude/keybindings.json" "$HOME/$DEFAULT_FOLDER/keybindings.json"
# why: CLAUDE_CODE_PLUGIN_DIRS in settings.json points to ~/.claude/dev-mods/<mod>, independent of repo location.
DEV_MODS_DIR="$HOME/$DEFAULT_FOLDER/dev-mods"
mkdir -p "$DEV_MODS_DIR"
find "$DEV_MODS_DIR" -maxdepth 1 -type l | while read -r link; do
    [[ "$(readlink "$link")" == "$SOURCE/claude/dev-mods/"* ]] && rm "$link"
done
for mod_dir in "$SOURCE/claude/dev-mods/"*/; do
    link_with_backup "${mod_dir%/}" "$DEV_MODS_DIR/$(basename "$mod_dir")"
done
# hazard: ai-jail refuses a symlinked global config whose target sits inside the launch project, so copy instead of link; ai-jail requires 0600 file in a 0700 dir.
mkdir -p "$HOME/.config/ai-jail"
chmod 700 "$HOME/.config/ai-jail"
install -m 600 "$SOURCE/ai-jail/config.toml" "$HOME/.config/ai-jail/config.toml"
########################################################################################
mkdir -p "$LOCAL/$DEFAULT_FOLDER"
LOCAL_SETTINGS="$LOCAL/$DEFAULT_FOLDER/settings.local.json"
if [ ! -f "$LOCAL_SETTINGS" ]; then
  echo '{}' > "$LOCAL_SETTINGS"
fi
# why: hooks run `uv run --project $AI_PROJECT_ROOT_DIR`; Claude Code does not source ~/.bashrc, so the var must live in settings env
# why: AIPP_AUTO=1 comes from `aipp --auto`; without it AIPP_AUTONOMOUS is removed so a rerun returns the project to interactive mode
jq --arg dir "$LOCAL" --arg root "$SOURCE" --arg auto "${AIPP_AUTO:-0}" '.env.CLAUDE_PROJECT_DIR = $dir | .env.AI_PROJECT_ROOT_DIR = $root | .env.PROTECT_FILES_EXTRA_ALLOWED = (.env.PROTECT_FILES_EXTRA_ALLOWED // "") | if $auto == "1" then .env.AIPP_AUTONOMOUS = "1" else del(.env.AIPP_AUTONOMOUS) end' "$LOCAL_SETTINGS" > "${LOCAL_SETTINGS}.tmp" && mv "${LOCAL_SETTINGS}.tmp" "$LOCAL_SETTINGS"
########################################################################################
if ! [ -e "$LOCAL/$DEFAULT_FOLDER/context-refs.json" ] && ! [ -L "$LOCAL/$DEFAULT_FOLDER/context-refs.json" ]; then
ln -s "$SOURCE/claude/context-refs.json" "$LOCAL/$DEFAULT_FOLDER/context-refs.json"
fi
########################################################################################
link_skills "$LOCAL/$DEFAULT_FOLDER/skills"
ln -s "$SOURCE/skills/skills.db" "$LOCAL/$DEFAULT_FOLDER/skills/skills.db"
ln -s "$SOURCE/skills/manifest.json" "$LOCAL/$DEFAULT_FOLDER/skills/manifest.json"
link_local_items "$LOCAL/$DEFAULT_LOCAL_AGENTS/skills" "$LOCAL/$DEFAULT_FOLDER/skills" skill -type d
########################################################################################
mkdir -p "$LOCAL/$DEFAULT_FOLDER/commands/"
find "$LOCAL/$DEFAULT_FOLDER/commands" -maxdepth 1 -type l | while read -r link; do
    target=$(readlink "$link")
    if [[ "$target" == "$SOURCE/commands/"* ]] || [[ "$target" == "$LOCAL/$DEFAULT_LOCAL_AGENTS/commands/"* ]]; then
        rm "$link"
    fi
done
ln -s "$SOURCE/commands/"* "$LOCAL/$DEFAULT_FOLDER/commands/"
link_local_items "$LOCAL/$DEFAULT_LOCAL_AGENTS/commands" "$LOCAL/$DEFAULT_FOLDER/commands" command
########################################################################################
mkdir -p "$LOCAL/$DEFAULT_FOLDER/hooks/"
find "$LOCAL/$DEFAULT_FOLDER/hooks" -maxdepth 1 -type l | while read -r link; do
    target=$(readlink "$link")
    if [[ "$target" == "$SOURCE/hooks/"* ]]; then
        rm "$link"
    fi
done
ln -s "$SOURCE/hooks/"* "$LOCAL/$DEFAULT_FOLDER/hooks"
########################################################################################
mkdir -p "$LOCAL/$DEFAULT_FOLDER/$DEFAULT_LOCAL_AGENTS/"
find "$LOCAL/$DEFAULT_FOLDER/agents" -maxdepth 1 -type l | while read -r link; do
    target=$(readlink "$link")
    if [[ "$target" == "$SOURCE/$DEFAULT_LOCAL_AGENTS/"* ]] || [[ "$target" == "$LOCAL/$DEFAULT_LOCAL_AGENTS/agents/"* ]]; then
        rm "$link"
    fi
done
ln -s "$SOURCE/$DEFAULT_LOCAL_AGENTS/"* "$LOCAL/$DEFAULT_FOLDER/$DEFAULT_LOCAL_AGENTS/"
link_local_items "$LOCAL/$DEFAULT_LOCAL_AGENTS/agents" "$LOCAL/$DEFAULT_FOLDER/$DEFAULT_LOCAL_AGENTS" agent -name "*.agent.md"

###########################################################################################
## GIT HOOKS (lefthook manages .git/hooks/ directly, no manual symlinking).
if [ -L "$LOCAL/lefthook.yml" ] || [ -d "$LOCAL/lefthook.yml" ]; then
  rm -rf "$LOCAL/lefthook.yml"
fi
if [ -f "$LOCAL/lefthook.yml" ]; then
    python3 "$SOURCE/scripts/merge_config.py" "$SOURCE/lefthook/lefthook.yml" "$LOCAL/lefthook.yml" "$LOCAL/lefthook.yml"
else
    ln -s "$SOURCE/lefthook/lefthook.yml" "$LOCAL/lefthook.yml"
fi
if ! git -C "$LOCAL" rev-parse --git-dir &>/dev/null; then
  echo "Warning: $LOCAL não é um repositório git, pulando 'lefthook install'." >&2
elif command -v lefthook &>/dev/null; then
  # why: top-level keys of lefthook.yml are the hooks lefthook will overwrite; non-hook keys match no file
  # why: read loop, not mapfile, because macOS /bin/bash 3.2 has no mapfile
  (cd "$LOCAL" && hooks=() && while IFS= read -r h; do hooks+=("$h"); done < <(grep -oE '^[a-z-]+:' lefthook.yml | tr -d :) && bash "$SOURCE/lefthook/scripts/legacy_hooks.sh" preserve "${hooks[@]}" && lefthook install)
else
  echo "Warning: lefthook não encontrado no PATH, pulando 'lefthook install'." >&2
fi
git_exclude "lefthook.yml"
###########################################################################################
## GITIGNORE
git_exclude \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/commands/*" \
    "$DEFAULT_FOLDER/instructions/*" \
    "$DEFAULT_FOLDER/$DEFAULT_LOCAL_AGENTS/*" \
    "$DEFAULT_FOLDER/hooks/*" \
    "$DEFAULT_FOLDER/context-refs.json" \
    "$DEFAULT_FOLDER/readonly" \
    "skills.db" \
    "skills.db.sha256" \
    ".mcp.json" \
    ".serena/*"
########################################################################################
## HARNESS CONFIG
mkdir -p "$LOCAL/.tlc/harness"
rm -rf "$LOCAL/.tlc/harness/config.json"
cp "$SOURCE/tlc-harness-toolkit/config.json" "$LOCAL/.tlc/harness/config.json"
# why: harness codePaths only matches relative prefixes (no "." / globs), so list every top-level entry of the repo.
CODE_PATHS="$(find "$LOCAL" -mindepth 1 -maxdepth 1 -exec basename {} \; | sort | grep -vE '^(\.git|node_modules|\.venv|dist)$' | jq -R . | jq -sc .)"
# why: target repo has no .claude/hooks/scripts nor numpy; run the toolkit's script under the toolkit's own uv project (cwd stays the target repo).
# why: AIPP_SKIP_LINT=1 / AIPP_SKIP_TESTS=1 at claude launch skips the grind gate, like LEFTHOOK=0; $src goes in as sh's $0 so paths need no quoting.
# why: comments.onViolation stays "off" because the harness flags docstrings/JSDoc; comment_policy_check.py exempts them, and --worktree makes it see unstaged edits.
# why: ship gate reads evidenceDir as given (no resolve against the repo root), so an absolute path survives any hook cwd.
jq --argjson cp "$CODE_PATHS" --arg src "$SOURCE" --arg evidence "$LOCAL/.tlc/evidence" \
  '.codePaths = $cp | .shipGate.runtimePathPrefixes = $cp | .shipGate.evidenceDir = $evidence | .grind.lintCommand = ["sh", "-c", "[ \"$AIPP_SKIP_LINT\" = 1 ] || { uv run --project \"$0\" \"$0/hooks/scripts/lint_changed.py\" --session && exec uv run --project \"$0\" \"$0/lefthook/scripts/comment_policy_check.py\" --worktree; }", $src] | .grind.testCommand = ["sh", "-c", "[ \"$AIPP_SKIP_TESTS\" = 1 ] || exec uv run --project \"$0\" \"$0/hooks/scripts/test_changed.py\" --session", $src]' \
  "$LOCAL/.tlc/harness/config.json" > "$LOCAL/.tlc/harness/config.json.tmp" \
  && mv "$LOCAL/.tlc/harness/config.json.tmp" "$LOCAL/.tlc/harness/config.json"
git_exclude ".tlc/"
###########################################################################################
export RTK_TELEMETRY_DISABLED=1
if command -v rtk &>/dev/null; then
  rtk init -g > /dev/null && echo "rtk [ok]"
else
  echo "Warning: rtk não encontrado no PATH, pulando 'rtk init -g'." >&2
  echo "Use to install: curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/refs/heads/master/install.sh | sh" >&2
fi
##########################################################################################
###########################################################################################
if command -v rag-rat &>/dev/null && [ -f "$LOCAL/rag-rat.toml" ]; then
  # why: --no-hooks avoids rag-rat writing .git/hooks/* directly; lefthook.yml
  # runs `rag-rat maintenance` for every event rag-rat needs (post-commit,
  # post-checkout, post-merge, post-rewrite) instead.
  nohup sh -c 'rag-rat init --yes --no-hooks && rag-rat index --full' >/tmp/rag-rat-setup.log 2>&1 &
  disown
  echo "rag-rat setup running in background (log: /tmp/rag-rat-setup.log) [ok]"
else
  echo "Warning: rag-rat not used locally" >&2
fi
##########################################################################################
###########################################################################################
if command -v codebase-memory-mcp &>/dev/null; then
  nohup codebase-memory-mcp cli index_repository --repo-path "$LOCAL" --name aipp >/tmp/codebase-memory-mcp-setup.log 2>&1 &
  disown
  echo "codebase-memory-mcp indexing running in background (log: /tmp/codebase-memory-mcp-setup.log) [ok]"
else
  echo "Warning: codebase-memory-mcp not used locally" >&2
fi
##########################################################################################
source "$SOURCE/scripts/ignores.sh"

###########################################################################################
## GITIGNORE
# if ! grep -q "CLAUDE.md" .git/info/exclude; then
#     echo "CLAUDE.md" >> .git/info/exclude
# fi
# if ! grep -q ".mcp.json" .git/info/exclude; then
#     echo ".mcp.json" >> .git/info/exclude
# fi
###########################################################################################
