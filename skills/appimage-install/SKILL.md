---
name: appimage-install
description: "Install an AppImage on Linux: move it to ~/Applications, make it executable, add a .desktop menu entry with its icon, and optionally a ~/.local/bin command. Use when user says 'install this AppImage', 'where do I save an AppImage', 'add AppImage to the app menu', 'onde salvar appimage', 'instalar appimage', or 'colocar appimage no menu'. Do NOT use for Flatpak, Snap, .deb/.rpm packages, or building AppImages."
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "1.0.0"
---

# AppImage install

Convention: binary in `~/Applications` (AppImageLauncher, Gear Lever use it). CLI use → symlink in `~/.local/bin`. Always `$HOME`, never hardcoded user path.

## Steps

1. Resolve source path (ask only if not given / not in `~/Downloads/*.AppImage`). Pick `<name>`: lowercase, no version.
2. Move + exec bit:

```bash
mkdir -p ~/Applications
mv "<src>.AppImage" ~/Applications/<Name>.AppImage
chmod +x ~/Applications/<Name>.AppImage
```

3. Icon: extract from AppImage, copy root `.DirIcon`/`*.png`/`*.svg`:

```bash
tmp=$(mktemp -d) && cd "$tmp"
~/Applications/<Name>.AppImage --appimage-extract '*.png' '*.svg' '.DirIcon' >/dev/null 2>&1
mkdir -p ~/.local/share/icons
cp -L squashfs-root/.DirIcon ~/.local/share/icons/<name>.png 2>/dev/null || cp "$(ls squashfs-root/*.{png,svg} 2>/dev/null | head -1)" ~/.local/share/icons/
cd - && rm -rf "$tmp"
```

Extract fails (old type-1 AppImage) → skip icon, `Icon=` generic.

4. Menu entry (reuse `Name`/`Categories`/`StartupWMClass` from `squashfs-root/*.desktop` if extracted):

```bash
cat > ~/.local/share/applications/<name>.desktop <<EOF
[Desktop Entry]
Name=<Name>
Exec=$HOME/Applications/<Name>.AppImage %U
Icon=$HOME/.local/share/icons/<name>.png
Type=Application
Categories=Utility;
Terminal=false
EOF
update-desktop-database ~/.local/share/applications 2>/dev/null || true
```

5. Optional CLI: `ln -sf ~/Applications/<Name>.AppImage ~/.local/bin/<name>`. Check `~/.local/bin` in `$PATH`.

## Verify

Run `~/Applications/<Name>.AppImage --version` or launch briefly. Error `dlopen(): error loading libfuse.so.2` → install `libfuse2` (Ubuntu ≥24.04: `libfuse2t64`) or run with `--appimage-extract-and-run`. Chromium/Electron sandbox error on Ubuntu ≥24.04 → AppArmor restriction; suggest `--no-sandbox` only as user-acknowledged workaround.

## Uninstall

```bash
rm ~/Applications/<Name>.AppImage ~/.local/share/applications/<name>.desktop ~/.local/share/icons/<name>.* ~/.local/bin/<name>
```

Confirm with user before `rm`. Config left in `~/.config/<app>` — mention, don't delete.

## Alternative

User wants auto-integration/updates → Gear Lever (`flatpak install flathub it.mijorus.gearlever`) or AppImageLauncher.
