# shellcheck shell=bash
## CODEX CLEAN
DEFAULT_FOLDER=".codex"
source "$(dirname "${BASH_SOURCE[0]}")/_git-exclude.sh"

echo "Cleaning codex symlinks..."

########################################################################################
# why: older installs linked skills globally; current ones link them into the project.
for skills_dir in "$HOME/.codex/skills" "$LOCAL/$DEFAULT_FOLDER/skills"; do
    find "$skills_dir" -maxdepth 1 -type l 2>/dev/null | while read -r link; do
        [[ "$(readlink "$link")" == "$SOURCE/skills/"* || "$(readlink "$link")" == "$LOCAL/agents/skills/"* ]] && rm "$link"
    done
done
########################################################################################
find "$LOCAL/$DEFAULT_FOLDER/instructions" -maxdepth 1 -type l 2>/dev/null | while read -r link; do
    [[ "$(readlink "$link")" == "$SOURCE/instructions/"* || "$(readlink "$link")" == "$LOCAL/agents/instructions/"* ]] && rm "$link"
done
########################################################################################
find "$HOME/.codex/prompts" -maxdepth 1 -type l 2>/dev/null | while read -r link; do
    [[ "$(readlink "$link")" == "$SOURCE/commands/"* ]] && rm "$link"
done
########################################################################################
rm -f "$LOCAL/$DEFAULT_FOLDER/hooks.json" "$LOCAL/$DEFAULT_FOLDER/hooks.env"
########################################################################################
git_unexclude \
    "$DEFAULT_FOLDER/config.toml" \
    "$DEFAULT_FOLDER/hooks.json" \
    "$DEFAULT_FOLDER/hooks.env" \
    "$DEFAULT_FOLDER/skills/*" \
    "$DEFAULT_FOLDER/instructions/*" \
    ".claude/instructions/*"
########################################################################################
echo "Codex symlinks cleaned."
