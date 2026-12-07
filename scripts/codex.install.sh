#!/usr/bin/env bash
# shellcheck shell=bash
## CODEX
DEFAULT_FOLDER=".codex"
DEFAULT_LOCAL_AGENTS="agents"
CODEX_DIR="$HOME/.codex"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_install-helpers.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_link-with-backup.sh"

###########################################################################################
## AGENTS.md (Codex reads it natively; same block the claude installer writes)
build_instructions_context "$DEFAULT_FOLDER"
if [[ "${CLAUDE_INSTALL_SKIP_AUTO_CONTEXT:-}" != "1" ]]; then
    replace_between \
      "<!-- INIT:AUTO-GENERATED-CONTEXT:DO-NOT-MODIFY -->" \
      "<!-- END:AUTO-GENERATED-CONTEXT:DO-NOT-MODIFY -->" \
      "$INSTRUCTIONS_CONTEXT" \
      "$LOCAL/AGENTS.md"
fi
# why: older installs excluded AGENTS.md, hiding the canonical instruction file from git.
git_unexclude "AGENTS.md"

# why: older installs appended these rules to the global ~/.codex/AGENTS.md; they now come from the project block.
for rule in code agent; do
    rule_link="$CODEX_DIR/instructions/$rule.instructions.md"
    [[ "$(readlink "$rule_link")" == "$SOURCE/"* ]] && rm "$rule_link"
    if [ -f "$CODEX_DIR/AGENTS.md" ]; then
        grep -vxF -- "- $rule_link" "$CODEX_DIR/AGENTS.md" > "$CODEX_DIR/AGENTS.md.tmp" || true
        mv "$CODEX_DIR/AGENTS.md.tmp" "$CODEX_DIR/AGENTS.md"
    fi
done

###########################################################################################
## SKILLS (project scope: Codex scans <project>/.codex/skills recursively)
# why: older installs linked toolkit skills globally; left there they would duplicate the project ones.
find "$CODEX_DIR/skills" -maxdepth 1 -type l 2>/dev/null | while read -r link; do
    [[ "$(readlink "$link")" == "$SOURCE/skills/"* ]] && rm "$link"
done
link_skills "$LOCAL/$DEFAULT_FOLDER/skills"
link_local_items "$LOCAL/$DEFAULT_LOCAL_AGENTS/skills" "$LOCAL/$DEFAULT_FOLDER/skills" skill -type d

###########################################################################################
## PROMPTS (global only: Codex has no project prompts dir)
mkdir -p "$CODEX_DIR/prompts/"
find "$CODEX_DIR/prompts" -maxdepth 1 -type l | while read -r link; do
    [[ "$(readlink "$link")" == "$SOURCE/commands/"* ]] && rm "$link"
done
ln -s "$SOURCE/commands/"* "$CODEX_DIR/prompts/"

###########################################################################################
## AGENTS (global: Codex registers roles in ~/.codex/agents.toml)
mkdir -p "$CODEX_DIR/agents"
# why: md2toml never deletes; roles removed from the toolkit would stay registered.
rm -f "$CODEX_DIR/agents/"*.agent.toml
python3 "$SOURCE/scripts/md2toml.py" "$SOURCE/agents/" "$CODEX_DIR/agents/" --codex

{
    echo "[features]"
    echo "multi_agent = true"
    echo ""
    echo "[agents]"
    echo "# Concurrent open agent thread cap (Codex default: 6)"
    echo "max_threads = 6"
    echo "# Spawned agent nesting depth root session starts at 0 (Codex default: 1)"
    echo "max_depth = 1"
    echo ""
} > "$CODEX_DIR/agents.toml"

for agent_toml in "$CODEX_DIR/agents/"*.toml; do
    if [ -f "$agent_toml" ]; then
        agent_filename=$(basename "$agent_toml")
        agent_id="${agent_filename%.toml}"
        agent_id="${agent_id%.agent}"
        description=$(grep '^description =' "$agent_toml" | head -n 1 | sed 's/^description = "//;s/"$//')
        {
            echo "[agents.$agent_id]"
            echo "description = \"$description\""
            # why: Codex resolves config_file relative to agents.toml.
            echo "config_file = \"agents/$agent_filename\""
            echo ""
        } >> "$CODEX_DIR/agents.toml"
    fi
done
echo "✓ Codex agents generated at $CODEX_DIR/agents.toml"

###########################################################################################
## MCP: mirror the servers Claude loads for this project (trusted projects only).
MCP_JSON="$LOCAL/.mcp.json"
[ -f "$MCP_JSON" ] || MCP_JSON="$SOURCE/claude/.mcp.json"
python3 "$SOURCE/scripts/mcp_json_to_codex.py" "$MCP_JSON" "$LOCAL"

###########################################################################################
## HOOKS: mirror the Claude hooks into the project (trusted projects only).
python3 "$SOURCE/scripts/claude_hooks_to_codex.py" "$SOURCE/claude/settings.json" "$LOCAL" "$SOURCE" "${AIPP_AUTO:-0}"
# why: an older setup copied the Claude hooks into ~/.codex/hooks.json; next to the project file they would run twice.
if [ -f "$CODEX_DIR/hooks.json" ] && grep -q "hooks/scripts/" "$CODEX_DIR/hooks.json"; then
    mv "$CODEX_DIR/hooks.json" "$CODEX_DIR/hooks.json.bak.$(date +%Y%m%d%H%M%S)"
    echo "Moved legacy $CODEX_DIR/hooks.json to a .bak file"
fi
# hazard: the hook scripts read .claude/hooks, .claude/skills/skills.db and .claude/instructions from the project.
if [ ! -d "$LOCAL/.claude/hooks" ]; then
    echo "Warning: $LOCAL/.claude/hooks not found; run the claude installer too or Codex hooks will fail." >&2
fi

###########################################################################################
export RTK_TELEMETRY_DISABLED=1
if command -v rtk &>/dev/null; then
  yes | rtk init -g --codex > /dev/null && echo "rtk [ok]"
else
  echo "Warning: rtk não encontrado no PATH, pulando 'rtk init -g --codex'." >&2
fi

###########################################################################################
# codex-tool-history: tabbed tool-call viewer for Codex sessions (run in a side split)
link_with_backup "$SOURCE/scripts/codex_tool_history.py" "$HOME/.local/bin/codex-tool-history"

###########################################################################################
## GITIGNORE
# why: config.toml and hooks.env hold expanded env (tokens, absolute paths) — never commit them.
git_exclude \
    "$DEFAULT_FOLDER/config.toml" \
    "$DEFAULT_FOLDER/hooks.json" \
    "$DEFAULT_FOLDER/hooks.env" \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/instructions/*"

source "$SOURCE/scripts/ignores.sh"
