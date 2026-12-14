---
name: appimage-install
description: "Install an AppImage on Linux: move it to ~/Applications, make it executable, add a .desktop menu entry with its icon, and optionally a ~/.local/bin command. Use when user says 'install this AppImage', 'where do I save an AppImage', 'add AppImage to the app menu', 'onde salvar appimage', 'instalar appimage', or 'colocar appimage no menu'. Do NOT use for Flatpak, Snap, .deb/.rpm packages, or building AppImages."
metadata:
  author: Ronnasayd Machado - github.com/Ronnasayd
  version: "2.0.0"
---

# AppImage install

## Install

Source path: from user, else newest `~/Downloads/*.AppImage`; ask only if none. Add `--bin` only if user wants a terminal command.

```bash
bash <skill-dir>/scripts/install.sh "<path>.AppImage" [--bin]
```

Script: name from filename (version/arch dropped, so updates overwrite), moves to `~/Applications/<Name>.AppImage`, `chmod +x`, extracts icon to `~/.local/share/icons`, writes `~/.local/share/applications/<name>.desktop` (copies the packaged entry, rewriting `Exec`/`Icon`, dropping `TryExec` and `--no-sandbox`), `--bin` links `~/.local/bin/<name>`. Prints final paths; report them.

Hook denies path outside project → don't retry; give user the command to run with `!`.

## Verify

Run `~/Applications/<Name>.AppImage --version` or launch briefly.

- `dlopen(): error loading libfuse.so.2` → install `libfuse2` (Ubuntu ≥24.04: `libfuse2t64`) or run with `--appimage-extract-and-run`.
- Chromium/Electron sandbox error on Ubuntu ≥24.04 → AppArmor restriction; `--no-sandbox` only as user-acknowledged workaround.

## Uninstall

Confirm with user first. Config in `~/.config/<app>`: mention, don't delete.

```bash
rm -f ~/Applications/<Name>.AppImage ~/.local/share/applications/<name>.desktop ~/.local/share/icons/<name>.* ~/.local/bin/<name>
```

## Alternative

Auto-integration/updates wanted → Gear Lever (`flatpak install flathub it.mijorus.gearlever`) or AppImageLauncher.
