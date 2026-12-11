# shellcheck shell=bash
## CLAUDE CLEAN
DEFAULT_FOLDER=".claude"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_clean-links.sh"

echo "Cleaning claude symlinks..."

########################################################################################
if [ -L "$LOCAL/.mcp.json" ]; then
  rm "$LOCAL/.mcp.json"
fi
########################################################################################
if [ -d "$LOCAL/.tlc" ]; then
  rm -rf "$LOCAL/.tlc"
fi
########################################################################################
if [ -L "$LOCAL/$DEFAULT_FOLDER/settings.local.json" ]; then
  rm "$LOCAL/$DEFAULT_FOLDER/settings.local.json"
fi
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/skills" "$SOURCE/skills/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/commands" "$SOURCE/commands/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/hooks" "$SOURCE/hooks/"
########################################################################################
if command -v lefthook &>/dev/null; then
  (cd "$LOCAL" && lefthook uninstall) 2>/dev/null
fi
if [ -L "$LOCAL/lefthook.yml" ]; then
  rm "$LOCAL/lefthook.yml"
fi
########################################################################################
git_unexclude \
    "lefthook.yml" \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/commands/*" \
    "$DEFAULT_FOLDER/instructions/*" \
    "$DEFAULT_FOLDER/agents/*" \
    "$DEFAULT_FOLDER/hooks/*" \
    "$DEFAULT_FOLDER/context-refs.json" \
    "$DEFAULT_FOLDER/readonly" \
    "skills.db" \
    "skills.db.sha256" \
    ".mcp.json" \
    ".serena/*" \
    ".tlc/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/agents" "$SOURCE/agents/"
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/instructions" "$SOURCE/instructions/"
########################################################################################
if [ -L "$HOME/.config/Code/User/mcp.json" ]; then
  rm "$HOME/.config/Code/User/mcp.json"
fi
########################################################################################
echo "Claude symlinks cleaned."
