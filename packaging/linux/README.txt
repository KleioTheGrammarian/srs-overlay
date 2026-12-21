Scriptorium @VERSION@ for Linux
===============================

Flashcards and texts for Ancient Greek and Latin.

To install it, in a terminal in this folder:

    ./install.sh            for you (nothing outside your home folder changes)
    sudo ./install.sh       for everyone on this computer

It's then in your desktop's list of apps. To uninstall it, run uninstall.sh (install.sh says where it put it).
Your cards, texts and settings are kept in ~/.local/share/Scriptorium, which uninstalling leaves.

It works on X11 desktops and on Wayland ones (GNOME, KDE Plasma and the rest), where it runs through
XWayland, as Tk programs do. On Wayland:

  - The shortcuts that work in any program (Ctrl+Alt+Space to review, Ctrl+Alt+N to add a card) can't be set by
    the app: give them a shortcut in your desktop's keyboard settings instead, to run `scriptorium --now` and
    `scriptorium --add`. Settings > Shortcuts says the commands.
  - Click a pop-up's card to type into it.

The tray icon needs a desktop with a system tray (KDE, Xfce, Cinnamon, MATE and others have one; on GNOME,
the AppIndicator extension shows it: Ubuntu has it on, and elsewhere it can be added). Without one, closing the
window leaves Scriptorium running: start it again to bring the window back, and Settings has Quit.

The app is free software under the GNU General Public License, version 3 or later: app/LICENSE.txt. What it
carries and who made it: app/CREDITS.md, and the licenses in app/licenses.
