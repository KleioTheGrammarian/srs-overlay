#!/bin/sh
# Installs Scriptorium @VERSION@ from this folder:
#
#   ./install.sh            for you: the program in ~/.local/lib/scriptorium, the command `scriptorium` in
#                           ~/.local/bin, and Scriptorium in your desktop's list of apps
#   sudo ./install.sh       for everyone: /opt/scriptorium, /usr/local/bin and /usr/share/applications
#
# Running it again with a newer version updates it. Your cards, texts and settings are kept apart, in
# ~/.local/share/Scriptorium, so installing, updating and uninstall.sh never touch them.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
if [ "$(id -u)" = 0 ]; then
    lib=/opt/scriptorium
    bin=/usr/local/bin
    share=/usr/share
else
    lib="$HOME/.local/lib/scriptorium"
    bin="$HOME/.local/bin"
    share="${XDG_DATA_HOME:-$HOME/.local/share}"
fi

if [ ! -x "$here/app/Scriptorium" ]; then
    echo "This folder has no app/Scriptorium: run install.sh from the folder the download unpacked to." >&2
    exit 1
fi

# A copy that's running holds a lock on this file (ui/platform/linux.py); it has to be quit before it's replaced.
if [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -d "${XDG_RUNTIME_DIR:-}" ]; then
    lock="$XDG_RUNTIME_DIR/Scriptorium.lock"
else
    lock="${TMPDIR:-/tmp}/Scriptorium-$(id -u).lock"
fi
if [ -e "$lock" ] && command -v flock > /dev/null 2>&1 && ! flock -n "$lock" true 2> /dev/null; then
    echo "Scriptorium is running: quit it first (right-click its icon in the tray, then Quit; or Settings >" >&2
    echo "Quit Scriptorium), then run install.sh again." >&2
    exit 1
fi

mkdir -p "$(dirname "$lib")" "$bin" "$share/applications" "$share/icons/hicolor/256x256/apps"
rm -rf "$lib.new"
cp -R "$here/app" "$lib.new"
cp "$here/uninstall.sh" "$lib.new/uninstall.sh"
chmod 755 "$lib.new/uninstall.sh" "$lib.new/Scriptorium"
rm -rf "$lib"
mv "$lib.new" "$lib"

ln -sf "$lib/Scriptorium" "$bin/scriptorium"
cp "$here/scriptorium.png" "$share/icons/hicolor/256x256/apps/scriptorium.png"
# (Desktop Entry Specification: the program's path in quotes; the actions are in the menu a right-click on
# the app's icon in a dock or the list of apps opens)
cat > "$share/applications/scriptorium.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Scriptorium
GenericName=Flashcards and texts
Comment=Flashcards and texts for Ancient Greek and Latin
Exec="$lib/Scriptorium"
Icon=scriptorium
Terminal=false
Categories=Education;Languages;
Keywords=Greek;Latin;flashcards;SRS;
StartupWMClass=Scriptorium
Actions=review;add;

[Desktop Action review]
Name=Review now
Exec="$lib/Scriptorium" --now

[Desktop Action add]
Name=Add a card
Exec="$lib/Scriptorium" --add
EOF
command -v update-desktop-database > /dev/null 2>&1 && update-desktop-database -q "$share/applications" || true
# (the system's icons have a cache to bring up to date; a user's own folder has none, and needs none)
if [ "$(id -u)" = 0 ] && [ -f "$share/icons/hicolor/icon-theme.cache" ]; then
    command -v gtk-update-icon-cache > /dev/null 2>&1 && gtk-update-icon-cache -q -t "$share/icons/hicolor" || true
fi

echo "Scriptorium @VERSION@ is installed in $lib: it's in your list of apps."
case ":$PATH:" in
    *":$bin:"*) echo "The command \`scriptorium\` starts it too." ;;
    *) echo "($bin isn't on your PATH, so start it from the list of apps, or as $lib/Scriptorium.)" ;;
esac
echo "To uninstall it: $lib/uninstall.sh"
