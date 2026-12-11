# shellcheck shell=bash
## CODEX CLEAN
DEFAULT_FOLDER=".codex"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"
source "$(dirname "${BASH_SOURCE[0]}")/_clean-links.sh"

echo "Cleaning codex symlinks..."

########################################################################################
# why: older installs linked skills globally; current ones link them into the project.
for skills_dir in "$HOME/.codex/skills" "$LOCAL/$DEFAULT_FOLDER/skills"; do
    rm_links_into "$skills_dir" "$SOURCE/skills/" "$LOCAL/agents/skills/"
done
########################################################################################
rm_links_into "$LOCAL/$DEFAULT_FOLDER/instructions" "$SOURCE/instructions/" "$LOCAL/agents/instructions/"
########################################################################################
rm_links_into "$HOME/.codex/prompts" "$SOURCE/commands/"
########################################################################################
rm -f "$LOCAL/$DEFAULT_FOLDER/hooks.json" "$LOCAL/$DEFAULT_FOLDER/hooks.env"
########################################################################################
git_unexclude \
    "$DEFAULT_FOLDER/config.toml" \
    "$DEFAULT_FOLDER/hooks.json" \
    "$DEFAULT_FOLDER/hooks.env" \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/instructions/*"
########################################################################################
echo "Codex symlinks cleaned."
