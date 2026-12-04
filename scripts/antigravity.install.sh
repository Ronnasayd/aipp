# shellcheck shell=bash
## ANTIGRAVITY
DEFAULT_FOLDER=".agents"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_install-helpers.sh"
yes | rtk init -g --gemini
# python3 $SOURCE/scripts/md2toml.py $SOURCE/commands/  $LOCAL/$DEFAULT_FOLDER/commands/

############################################################################################
instructions=""
while read -r rule; do
    instructions+=$'\n'"$(<"$SOURCE/instructions/$rule")"
done < <(jq -r --arg local "$LOCAL" '.projects[$local].instructions // {} | to_entries[] | select(.value == true) | .key' "$CLAUDE_CONFIG_DIR/aipp-settings.json")

replace_between \
  "<!-- INIT AUTO-CONTEXT -->" \
  "<!-- END AUTO-CONTEXT -->" \
  "$instructions" \
  "$LOCAL/AGENTS.md"

write_agents_pointer "$LOCAL/GEMINI.md"
#######################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/settings.json" ] || [ -f "$HOME/$DEFAULT_FOLDER/settings.json" ]; then
# rm $HOME/$DEFAULT_FOLDER/settings.json
# fi
# ln -s "$SOURCE/gemini/settings.json" "$HOME/$DEFAULT_FOLDER/settings.json"
#######################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/.geminignore" ] || [ -f "$HOME/$DEFAULT_FOLDER/.geminignore" ]; then
# rm $HOME/$DEFAULT_FOLDER/.geminignore
# fi
# ln -s "$SOURCE/gemini/.geminignore" "$HOME/$DEFAULT_FOLDER/.geminignore"
#######################################################################################
# if [ -L "$LOCAL/$DEFAULT_FOLDER/commands/scripts" ] || [ -d "$LOCAL/$DEFAULT_FOLDER/commands/scripts" ]; then
# rm -rf $LOCAL/$DEFAULT_FOLDER/commands/scripts
# fi
# ln -s "$SOURCE/commands/scripts"* "$LOCAL/$DEFAULT_FOLDER/commands/scripts"
#######################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/policies" ] || [ -f "$HOME/$DEFAULT_FOLDER/policies" ]; then
# rm $HOME/$DEFAULT_FOLDER/policies
# fi
# ln -s "$SOURCE/gemini/policies"* "$HOME/$DEFAULT_FOLDER/policies"
#######################################################################################
if [ -L "$LOCAL/$DEFAULT_FOLDER/mcp_config.json" ]; then
rm "$LOCAL/$DEFAULT_FOLDER/mcp_config.json"
fi
if [ -f "$LOCAL/$DEFAULT_FOLDER/mcp_config.json" ]; then
    python3 "$(dirname "${BASH_SOURCE[0]}")/merge_config.py" "$SOURCE/antigravity/mcp_config.json" "$LOCAL/$DEFAULT_FOLDER/mcp_config.json" "$LOCAL/$DEFAULT_FOLDER/mcp_config.json"
else
    ln -s "$SOURCE/antigravity/mcp_config.json" "$LOCAL/$DEFAULT_FOLDER/mcp_config.json"
fi
#######################################################################################
link_skills "$LOCAL/$DEFAULT_FOLDER/skills"
########################################################################################
mkdir -p "$LOCAL/$DEFAULT_FOLDER/rules/"
find "$LOCAL/$DEFAULT_FOLDER/rules" -maxdepth 1 -type l | while read -r link; do
    target=$(readlink "$link")
    if [[ "$target" == "$SOURCE/instructions/"* ]]; then
        rm "$link"
    fi
done
ln -s "$SOURCE/instructions/"* "$LOCAL/$DEFAULT_FOLDER/rules/"
##########################################################################################
# mkdir -p $LOCAL/$DEFAULT_FOLDER/agents/
# find "$LOCAL/$DEFAULT_FOLDER/agents" -maxdepth 1 -type l | while read -r link; do
#     target=$(readlink "$link")
#     if [[ "$target" == "$SOURCE/agents/"* ]]; then
#         rm "$link"
#     fi
# done
# ln -s "$SOURCE/agents/"* "$LOCAL/$DEFAULT_FOLDER/agents/"
########################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/hooks/scripts" ] || [ -d "$HOME/$DEFAULT_FOLDER/hooks/scripts" ]; then
# rm -rf $HOME/$DEFAULT_FOLDER/hooks/scripts
# fi
# mkdir -p $HOME/$DEFAULT_FOLDER/hooks/scripts
# cp -r "$SOURCE/hooks/scripts"* "$HOME/$DEFAULT_FOLDER/hooks"

########################################################################################
if  [ ! -f "$LOCAL/skills-lock.json" ]; then
  npx -y skills add JuliusBrussee/caveman -a antigravity --yes
  git_exclude ".agents/skills/*" "skills-lock.json"
fi
########################################################################################
## GITIGNORE
git_exclude \
    "GEMINI.md" \
    "$DEFAULT_FOLDER/rules/*" \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/mcp_config.json"
###########################################################################################

source "$SOURCE/scripts/ignores.sh"
