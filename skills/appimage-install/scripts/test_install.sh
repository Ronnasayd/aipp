#!/usr/bin/env bash
# Self-check for install.sh with a fake type-2 AppImage. Usage: bash test_install.sh
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home"
mkdir -p "$HOME/Downloads"
app="$HOME/Downloads/Foo-1.2.3-x86_64.AppImage"

# why: mimic the real runtime: one pattern per call, '*.png' matches root only, root icon is a symlink.
cat >"$app" <<'EOF'
#!/usr/bin/env bash
[[ "${1:-}" == --appimage-extract ]] || exit 1
r=squashfs-root; mkdir -p "$r"
deep=usr/share/icons/hicolor/256x256/apps/foo.png
case "${2:-}" in
  '*.png') ln -sf "$deep" "$r/foo.png" ;;
  "$deep") mkdir -p "$r/$(dirname "$deep")"; printf 'png' >"$r/$deep" ;;
  '.DirIcon') ln -sf foo.png "$r/.DirIcon" ;;
  '*.desktop') printf '%s\n' '[Desktop Entry]' 'Name=Foo' 'Exec=AppRun --no-sandbox %U' \
    'Icon=foo' 'TryExec=AppRun' 'Type=Application' 'Categories=Development;' \
    'MimeType=x-scheme-handler/foo;' 'X-AppImage-Version=1.2.3' >"$r/foo.desktop" ;;
esac
EOF
chmod +x "$app"

out=$(bash "$here/install.sh" "$app" --bin)
d="$HOME/.local/share/applications/foo.desktop"
fail() { echo "FAIL: $1"; echo "$out"; cat "$d"; exit 1; }

[[ -x "$HOME/Applications/Foo.AppImage" ]] || fail "binary not moved"
[[ "$(cat "$HOME/.local/share/icons/foo.png" 2>/dev/null)" == png ]] || fail "icon not extracted"
grep -qx "Exec=$HOME/Applications/Foo.AppImage %U" "$d" || fail "Exec not rewritten"
grep -qx "Icon=$HOME/.local/share/icons/foo.png" "$d" || fail "Icon not rewritten"
grep -qx 'MimeType=x-scheme-handler/foo;' "$d" || fail "MimeType lost"
grep -qx 'Categories=Development;' "$d" || fail "Categories lost"
grep -q '^TryExec=\|^X-AppImage-' "$d" && fail "stale keys kept"
[[ -L "$HOME/.local/bin/foo" ]] || fail "bin link missing"
echo PASS
