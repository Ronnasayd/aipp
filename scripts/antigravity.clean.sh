# shellcheck shell=bash
## ANTIGRAVITY CLEAN
DEFAULT_FOLDER=".agents"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_clean-links.sh"

echo "Cleaning antigravity symlinks..."

########################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/settings.json" ]; then
#   rm "$HOME/$DEFAULT_FOLDER/settings.json"
# fi
########################################################################################
if [ -L "$HOME/$DEFAULT_FOLDER/.geminignore" ]; then
  rm "$HOME/$DEFAULT_FOLDER/.geminignore"
fi
########################################################################################
# if [ -L "$LOCAL/$DEFAULT_FOLDER/commands/scripts" ]; then
#   rm -rf "$LOCAL/$DEFAULT_FOLDER/commands/scripts"
# fi
########################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/policies" ]; then
#   rm "$HOME/$DEFAULT_FOLDER/policies"
# fi
########################################################################################
# if [ -L "$HOME/$DEFAULT_FOLDER/mcp-server-enablement.json" ]; then
#   rm "$HOME/$DEFAULT_FOLDER/mcp-server-enablement.json"
# fi
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/skills" "$SOURCE/skills/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/rules" "$SOURCE/instructions/"
########################################################################################
git_unexclude \
    ".agents/skills/*" \
    "skills-lock.json" \
    "GEMINI.md" \
    "$DEFAULT_FOLDER/rules/*" \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/mcp_config.json"
########################################################################################
echo "Gemini symlinks cleaned."
