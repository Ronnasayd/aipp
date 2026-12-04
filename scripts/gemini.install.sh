# shellcheck shell=bash
## GEMINI
DEFAULT_FOLDER=".gemini"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_install-helpers.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_link-with-backup.sh"
yes | rtk init -g --gemini
python3 "$SOURCE/scripts/md2toml.py" "$SOURCE/commands/" "$LOCAL/$DEFAULT_FOLDER/commands/"

############################################################################################
extract_body() {
    local file="$1"
    awk '/^---$/{s++; next} s==2' "$file"
}

instructions=""
references=""

reset_dir "$LOCAL/$DEFAULT_FOLDER/instructions"
while read -r rule; do
    rule_file="$SOURCE/instructions/$rule"
    applyto=$(extract_applyto "$rule_file")

    if [[ "$applyto" == "**/*" ]]; then
        instructions+=$'\n'"$(extract_body "$rule_file")"
    else
        ln -s "$SOURCE/instructions/$rule" "$LOCAL/$DEFAULT_FOLDER/instructions/$rule"
        references+=$'\n'"- [$(basename "$rule_file" .md)]($DEFAULT_FOLDER/instructions/$(basename "$rule_file")) — applies to: \`$applyto\`"
    fi
done < <(jq -r --arg local "$LOCAL" '.projects[$local].instructions // {} | to_entries[] | select(.value == true) | .key' "$CLAUDE_CONFIG_DIR/aipp-settings.json")

if [[ -n "$references" ]]; then
    instructions+=$'\n\n## Context-Specific Rules\n\nThe following rules apply to specific file types:'"$references"
fi

replace_between \
  "<!-- INIT AUTO-CONTEXT -->" \
  "<!-- END AUTO-CONTEXT -->" \
  "$instructions" \
  "$LOCAL/AGENTS.md"

write_agents_pointer "$LOCAL/GEMINI.md"

#######################################################################################
link_with_backup "$SOURCE/gemini/settings.json" "$HOME/$DEFAULT_FOLDER/settings.json"
#######################################################################################
link_with_backup "$SOURCE/gemini/.geminignore" "$HOME/$DEFAULT_FOLDER/.geminignore"
#######################################################################################
if [ -L "$LOCAL/$DEFAULT_FOLDER/commands/scripts" ] || [ -d "$LOCAL/$DEFAULT_FOLDER/commands/scripts" ]; then
rm -rf "$LOCAL/$DEFAULT_FOLDER/commands/scripts"
fi
ln -s "$SOURCE/commands/scripts"* "$LOCAL/$DEFAULT_FOLDER/commands/scripts"
#######################################################################################
link_with_backup "$SOURCE/gemini/policies" "$HOME/$DEFAULT_FOLDER/policies"
#######################################################################################
link_with_backup "$SOURCE/gemini/mcp-server-enablement.json" "$HOME/$DEFAULT_FOLDER/mcp-server-enablement.json"
#######################################################################################
link_skills "$LOCAL/$DEFAULT_FOLDER/skills"
########################################################################################
mkdir -p "$LOCAL/$DEFAULT_FOLDER/agents/"
find "$LOCAL/$DEFAULT_FOLDER/agents" -maxdepth 1 -type l | while read -r link; do
    target=$(readlink "$link")
    if [[ "$target" == "$SOURCE/agents/"* ]]; then
        rm "$link"
    fi
done
ln -s "$SOURCE/agents/"* "$LOCAL/$DEFAULT_FOLDER/agents/"
########################################################################################
if [ -L "$HOME/$DEFAULT_FOLDER/hooks/scripts" ] || [ -d "$HOME/$DEFAULT_FOLDER/hooks/scripts" ]; then
rm -rf "$HOME/$DEFAULT_FOLDER/hooks/scripts"
fi
mkdir -p "$HOME/$DEFAULT_FOLDER/hooks/scripts"
cp -r "$SOURCE/hooks/scripts"* "$HOME/$DEFAULT_FOLDER/hooks"

########################################################################################
if  [ ! -f "$LOCAL/skills-lock.json" ]; then
  npx -y skills add JuliusBrussee/caveman -a gemini-cli --yes
  git_exclude ".agents/skills/*" "skills-lock.json"
fi
########################################################################################
## GITIGNORE
git_exclude "GEMINI.md" "$DEFAULT_FOLDER/"
###########################################################################################

source "$SOURCE/scripts/ignores.sh"
