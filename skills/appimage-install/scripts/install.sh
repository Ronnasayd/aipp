#!/usr/bin/env bash
# Install an AppImage: ~/Applications, exec bit, icon, .desktop entry, optional ~/.local/bin link.
# Usage: install.sh <path/to/App.AppImage> [--bin]
set -euo pipefail

usage() { echo "usage: $(basename "$0") <file.AppImage> [--bin]" >&2; exit 2; }
[[ $# -ge 1 && -f "$1" ]] || usage
src=$(realpath "$1")
want_bin=0
[[ "${2:-}" == "--bin" ]] && want_bin=1

# why: drop extension, arch suffix and version so updates overwrite the same files.
base=$(basename "$src")
base=${base%.[Aa]pp[Ii]mage}
Name=$(sed -E 's/[-_.](x86_64|amd64|aarch64|arm64|i686)$//; s/[-_ ]v?[0-9][0-9.]*.*$//' <<<"$base")
[[ -n "$Name" ]] || Name=$base
name=$(tr '[:upper:] ' '[:lower:]-' <<<"$Name")

apps="$HOME/Applications"
icons="$HOME/.local/share/icons"
menu="$HOME/.local/share/applications"
target="$apps/$Name.AppImage"
mkdir -p "$apps" "$icons" "$menu"

[[ "$src" == "$target" ]] || mv -f "$src" "$target"
chmod +x "$target"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
icon="$icons/$name.png"
categories="Utility;"
wmclass=""
# hazard: type-1 AppImages lack --appimage-extract; failure only skips icon/metadata.
if (cd "$tmp" && "$target" --appimage-extract '*.png' '*.svg' '.DirIcon' '*.desktop' >/dev/null 2>&1); then
  root="$tmp/squashfs-root"
  if [[ -e "$root/.DirIcon" ]]; then
    cp -L "$root/.DirIcon" "$icon"
  else
    first=$(find "$root" -maxdepth 1 \( -name "*.png" -o -name "*.svg" \) -print -quit)
    if [[ -n "$first" ]]; then icon="$icons/$name.${first##*.}"; cp -L "$first" "$icon"; fi
  fi
  inner=$(find "$root" -maxdepth 1 -name "*.desktop" -print -quit)
  if [[ -n "$inner" ]]; then
    v=$(grep -m1 '^Name=' "$inner" | cut -d= -f2- || true); [[ -n "$v" ]] && Name=$v
    v=$(grep -m1 '^Categories=' "$inner" | cut -d= -f2- || true); [[ -n "$v" ]] && categories=$v
    wmclass=$(grep -m1 '^StartupWMClass=' "$inner" | cut -d= -f2- || true)
  fi
fi
[[ -f "$icon" ]] || icon="application-x-executable"

{
  echo "[Desktop Entry]"
  echo "Name=$Name"
  echo "Exec=$target %U"
  echo "Icon=$icon"
  echo "Type=Application"
  echo "Categories=$categories"
  echo "Terminal=false"
  [[ -n "$wmclass" ]] && echo "StartupWMClass=$wmclass"
} >"$menu/$name.desktop"
update-desktop-database "$menu" 2>/dev/null || true

if [[ $want_bin == 1 ]]; then
  mkdir -p "$HOME/.local/bin"
  ln -sf "$target" "$HOME/.local/bin/$name"
  [[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || echo "warn: ~/.local/bin not in PATH" >&2
fi

echo "binary:  $target"
echo "icon:    $icon"
echo "desktop: $menu/$name.desktop"
[[ $want_bin == 1 ]] && echo "command: $HOME/.local/bin/$name"
exit 0
