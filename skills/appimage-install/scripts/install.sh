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
root="$tmp/squashfs-root"
# why: the type-2 runtime honours only one pattern per --appimage-extract call.
# hazard: type-1 AppImages lack --appimage-extract; failure only skips icon/metadata.
fetch() { (cd "$tmp" && "$target" --appimage-extract "$1" >/dev/null 2>&1) || true; }
for pat in '*.desktop' '*.png' '*.svg' '.DirIcon'; do fetch "$pat"; done

# why: root icons are often symlinks into usr/share/icons, which '*.png' does not extract.
materialize() {
  local c=$1 rel _
  for _ in 1 2 3 4; do
    [[ -e "$c" ]] && return 0
    [[ -L "$c" ]] || return 1
    rel=$(realpath -m --relative-to="$root" "$c")
    [[ "$rel" == ../* ]] && return 1
    fetch "$rel"
  done
  [[ -e "$c" ]]
}
found=""
for c in "$root/.DirIcon" $(find "$root" -maxdepth 1 \( -name "*.png" -o -name "*.svg" \) 2>/dev/null); do
  if materialize "$c"; then found=$(realpath "$c"); break; fi
done
if [[ -n "$found" ]]; then
  ext=${found##*.}; [[ "$ext" == svg ]] || ext=png
  icon="$icons/$name.$ext"
  cp "$found" "$icon"
else
  icon="application-x-executable"
fi

desktop="$menu/$name.desktop"
inner=$(find "$root" -maxdepth 1 -name "*.desktop" -print -quit 2>/dev/null || true)
if [[ -n "$inner" ]]; then
  # why: reuse the packaged entry to keep Comment, MimeType (OAuth scheme handlers) and actions.
  # hazard: packaged Electron entries often add --no-sandbox; drop it, sandbox off needs user consent.
  sed -E -e "s|^Exec=[^ ]*|Exec=$target|" -e '/^Exec=/s/ --no-sandbox//g' \
    -e "s|^Icon=.*|Icon=$icon|" -e '/^TryExec=/d' \
    -e '/^X-AppImage-/d' "$inner" >"$desktop"
else
  printf '%s\n' "[Desktop Entry]" "Type=Application" "Name=$Name" "Exec=$target %U" \
    "Icon=$icon" "Categories=Utility;" "Terminal=false" >"$desktop"
fi
update-desktop-database "$menu" 2>/dev/null || true
xdg-desktop-menu forceupdate 2>/dev/null || true

if [[ $want_bin == 1 ]]; then
  mkdir -p "$HOME/.local/bin"
  ln -sf "$target" "$HOME/.local/bin/$name"
  [[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || echo "warn: ~/.local/bin not in PATH" >&2
fi

echo "binary:  $target"
echo "icon:    $icon"
echo "desktop: $desktop"
[[ $want_bin == 1 ]] && echo "command: $HOME/.local/bin/$name"
echo "note:    menu not showing it? reload the menu applet or restart the desktop shell (Cinnamon: Alt+F2, r)"
exit 0
