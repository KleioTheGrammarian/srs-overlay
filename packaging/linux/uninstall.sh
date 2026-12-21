#!/bin/sh
# Takes Scriptorium off this computer: the program, the `scriptorium` command, its place in the list of apps and
# its start at sign-in. What install.sh did for you is undone by running it as you; for everyone, with sudo.
#
# Your cards, texts and settings are left where they are, in ~/.local/share/Scriptorium (and OdyCy's and
# LatinCy's files in ~/.cache/Scriptorium), in case you install it again: delete those folders to remove them too.
set -eu

if [ "$(id -u)" = 0 ]; then
    lib=/opt/scriptorium
    bin=/usr/local/bin
    share=/usr/share
else
    lib="$HOME/.local/lib/scriptorium"
    bin="$HOME/.local/bin"
    share="${XDG_DATA_HOME:-$HOME/.local/share}"
fi

if [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -d "${XDG_RUNTIME_DIR:-}" ]; then
    lock="$XDG_RUNTIME_DIR/Scriptorium.lock"
else
    lock="${TMPDIR:-/tmp}/Scriptorium-$(id -u).lock"
fi
if [ -e "$lock" ] && command -v flock > /dev/null 2>&1 && ! flock -n "$lock" true 2> /dev/null; then
    echo "Scriptorium is running: quit it first (right-click its icon in the tray, then Quit; or Settings >" >&2
    echo "Quit Scriptorium), then run uninstall.sh again." >&2
    exit 1
fi

if [ -x "$lib/Scriptorium" ]; then
    rm -rf "$lib"
fi
if [ -L "$bin/scriptorium" ]; then
    rm -f "$bin/scriptorium"
fi
rm -f "$share/applications/scriptorium.desktop" "$share/icons/hicolor/256x256/apps/scriptorium.png"
if [ "$(id -u)" != 0 ]; then
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/scriptorium.desktop"
fi
command -v update-desktop-database > /dev/null 2>&1 && update-desktop-database -q "$share/applications" || true

echo "Scriptorium is uninstalled. Your cards, texts and settings are still in"
echo "${XDG_DATA_HOME:-$HOME/.local/share}/Scriptorium (and OdyCy's and LatinCy's files in"
echo "${XDG_CACHE_HOME:-$HOME/.cache}/Scriptorium): delete those folders to remove them too."
