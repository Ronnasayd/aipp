#!/usr/bin/env bash
set -euo pipefail

SCRIPT_FILE="${BASH_SOURCE[0]}"
if [ -L "$SCRIPT_FILE" ]; then
  SCRIPT_FILE="$(readlink -f "$SCRIPT_FILE")"
fi
SOURCE="$(cd "$(dirname "$SCRIPT_FILE")" && pwd)"

echo "Uninstalling from: $SOURCE"


# Remove global command symlinks.
if [ -L "$HOME/.local/bin/aipp" ]; then
  rm "$HOME/.local/bin/aipp" && echo "Removed $HOME/.local/bin/aipp"
fi
# why: legacy installs put the link in /usr/local/bin, which needs root
if [ -L /usr/local/bin/aipp ]; then
  sudo rm /usr/local/bin/aipp && echo "Removed /usr/local/bin/aipp"
fi

if command -v tlc &> /dev/null; then
  tlc harness uninstall  --purge  --yes
fi

# Strip lines this project's install.sh injected into shell rc files.
# invariant: install.sh ends every rc line it adds with "# aipp"; unmarked
# lines may be the user's own, so only the two aipp-only legacy lines go too.
strip_lines() {
  local rc="$1"
  [ -f "$rc" ] || return 0
  if grep -q '# aipp$' "$rc" || grep -qF "$SOURCE/.aipp.alias.zshrc" "$rc" || grep -qF "AI_PROJECT_ROOT_DIR=\"$SOURCE\"" "$rc"; then
    sed -i.bak \
      -e '/# aipp$/d' \
      -e "\#^source $SOURCE/.aipp.alias.zshrc\$#d" \
      -e "\#^export AI_PROJECT_ROOT_DIR=\"$SOURCE\"\$#d" \
      "$rc"
    echo "Cleaned $rc (backup: $rc.bak)"
  fi
}

strip_lines ~/.bashrc
strip_lines ~/.zshrc
rm -f "$HOME/.aipp.alias.zshrc"

echo "Uninstall complete."
