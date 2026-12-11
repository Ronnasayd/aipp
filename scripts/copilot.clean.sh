# shellcheck shell=bash
## GITHUB COPILOT CLEAN
DEFAULT_FOLDER=".github"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_clean-links.sh"

echo "Cleaning copilot symlinks..."

########################################################################################
if [ -L "$HOME/.copilot/mcp-config.json" ]; then
  rm "$HOME/.copilot/mcp-config.json"
fi
########################################################################################
if [ -L "$HOME/.copilot/config.json" ]; then
  rm "$HOME/.copilot/config.json"
fi
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/skills" "$SOURCE/skills/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/prompts" "$SOURCE/commands/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/hooks" "$SOURCE/hooks/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/agents" "$SOURCE/agents/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/instructions" "$SOURCE/instructions/"
########################################################################################
if [ -L "$HOME/.config/Code/User/mcp.json" ]; then
  rm "$HOME/.config/Code/User/mcp.json"
fi
########################################################################################
git_unexclude \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/prompts/*" \
    "$DEFAULT_FOLDER/instructions/*" \
    "$DEFAULT_FOLDER/agents/*" \
    "$DEFAULT_FOLDER/hooks/*" \
    ".agents/skills/*" \
    "skills-lock.json"
########################################################################################
echo "Copilot symlinks cleaned."
