# shellcheck shell=bash
# Shared helper for *.clean.sh. Source this file; do not execute it.

# Remove symlinks directly inside $1 whose target starts with $2.
rm_links_into() {
  find "$1" -maxdepth 1 -type l 2>/dev/null | while read -r link; do
    if [[ "$(readlink "$link")" == "$2"* ]]; then
      rm "$link"
    fi
  done
}
