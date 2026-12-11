# shellcheck shell=bash
# Shared helper for *.clean.sh. Source this file; do not execute it.

# Remove symlinks directly inside $1 whose target starts with any of the prefixes $2...
rm_links_into() {
  local dir="$1" prefix target
  shift
  find "$dir" -maxdepth 1 -type l 2>/dev/null | while read -r link; do
    target="$(readlink "$link")"
    for prefix in "$@"; do
      if [[ "$target" == "$prefix"* ]]; then
        rm "$link"
        break
      fi
    done
  done
}
