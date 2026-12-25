# Scriptorium on Linux

The code supports Linux as well as Windows and the Mac, from one codebase. What's shared is tested on Windows
as always; Linux's own part, `scriptorium/ui/platform/linux.py`, has been run under WSL (Windows' Linux, whose
desktop is a Wayland one with XWayland), but not yet on a real Linux desktop. "What's been tried" below says
how far.

## One build for X11 and Wayland

There's **one Linux build**, not one for X11, one for Wayland and one for XWayland. Tk (Tkinter's toolkit,
which draws every window of the app) can only draw through X11. On an X11 desktop that's direct. Every Wayland
desktop (GNOME, KDE Plasma, Sway and the others) runs **XWayland** for X11 programs, so on Wayland the app is
an XWayland program, as every Tk program is. A Wayland-only build would need another toolkit for the whole
app.

What differs is found out when the app starts (`WAYLAND` in `linux.py`: `XDG_SESSION_TYPE=wayland`, or
`WAYLAND_DISPLAY` set), and the app adapts:

| | X11 desktop | Wayland desktop (through XWayland) |
|---|---|---|
| Review now / Add a card from any program | Ctrl+Alt+Space / Ctrl+Alt+N (or the next choices, as on Windows), grabbed from the X server | Wayland doesn't let a program take keys from the others. Settings → Shortcuts gives the commands, `scriptorium --now` and `scriptorium --add`, to bind in the desktop's own keyboard settings. The running copy gets them through a socket |
| The pop-up | a window no window manager handles (as on Windows): above the others, it doesn't take the keyboard | an ordinary window without a title bar, asked to stay above the others, on every desktop, out of the taskbar. Clicking it gives it the keyboard; when it closes, the keyboard goes back (as on a Mac) |
| Holding cards back while you type | the X server's idle time (libXss) | GNOME's or KDE's idle time over D-Bus; elsewhere it isn't known, and cards aren't held back |
| Holding cards back during full-screen programs | the window manager says which window is in front and whether it's full screen | only X11 programs' windows can be seen |
| The window in front, to give the keyboard back | the window manager's `_NET_ACTIVE_WINDOW` | the same, for X11 programs; for Wayland ones the desktop decides |

The rest is the same on both:

| | Windows | Linux |
|---|---|---|
| The app's icon | in the tray | in the system tray: a StatusNotifierItem over D-Bus (KDE, Xfce, Cinnamon, MATE, LXQt…; on GNOME the AppIndicator extension, which Ubuntu has on). Without a tray, closing the window leaves the app running, starting it again brings the window back, and Settings has **Quit Scriptorium** |
| Shortcuts in the app | Ctrl+S, Ctrl+F… | the same |
| Starting when you sign in | the registry's Run key | `~/.config/autostart/scriptorium.desktop` (the XDG autostart standard) |
| Your cards and texts (the installed app) | `%APPDATA%\Scriptorium` | `~/.local/share/Scriptorium` (`XDG_DATA_HOME`) |
| OdyCy and LatinCy | `%LOCALAPPDATA%\Scriptorium` | `~/.cache/Scriptorium` (`XDG_CACHE_HOME`) |
| Notifications | the tray icon's | the desktop's (D-Bus), or `notify-send` |
| Font | Segoe UI | Noto Sans, or what the desktop puts in its place; Greek in Gentium where it's installed, else Noto Serif or DejaVu Serif |
| Sizes | Windows' scaling | Tk is set to the desktop's `Xft.dpi` (96 an inch where it doesn't say) |

## Where the code is

- **`scriptorium/ui/platform/linux.py`**: Linux's part, with the same names as `windows.py` and `mac.py`
  (`INTERFACE`). It uses libX11 (and libXss and libXrandr, where installed) through ctypes, and jeepney (pure
  Python) for D-Bus. Nothing is loaded when it's imported, so its small parts are tested on Windows too.
  - **Shortcuts (X11)**: `Keys` grabs them with `XGrabKey` on a display of its own, read on Tk's own thread
    when the X server sends something (Xlib isn't safe from two threads before libX11 1.8, which Ubuntu 22.04
    hasn't). A key another program has makes the X server answer BadAccess, which would stop the app through
    Tk's error handler: `take_errors()` keeps the errors of this part's own displays.
  - **The tray icon**: `StatusIcon`, a StatusNotifierItem and its menu (`com.canonical.dbusmenu`), answering on
    a thread of its own. It registers again if the desktop's tray starts later or restarts.
  - **Starting once**: a lock (`flock`) on `$XDG_RUNTIME_DIR/Scriptorium.lock`, and a socket beside it, on
    which a second start says `show`, `review` or `add` (`show_running`). That's how `scriptorium --now`
    reaches the copy that's running.
  - **The mouse wheel**: Tk 8.6 on X11 gives it as buttons 4 and 5. `wheel_from_buttons()` makes them
    `<MouseWheel>` events, as Windows gives them, so the app's wheel code is the same.
  - **Light or dark**: `prefers_light()` asks the desktop, for the theme that's *The same as the desktop*, and `title_bar()` asks for a title bar
    to match.
- **`startup.py`**: the autostart entry (`desktop_entry`, with the Desktop Entry Specification's quoting in
  `desktop_exec`).
- **`paths.py`**: the XDG folders (`home_dirs`).
- **`tools/install_odycy.py`**: uv and Python 3.12 for Linux, x86_64 and aarch64 (`BUILDS`).
- **`ui/theme.py`**: the fonts.
- **`packaging/build_linux.py`**, `packaging/linux/` (install.sh, uninstall.sh, README.txt) and
  `packaging/scriptorium.spec` (one spec for all three).

## Running it from the sources

1. Python 3.10 or later with Tkinter: on Debian and Ubuntu `sudo apt install python3-tk`, on Fedora
   `sudo dnf install python3-tkinter`, on Arch `sudo pacman -S tk`.
2. Optional: `python3 -m pip install pillow lupa jeepney` (or the distribution's `python3-pil` and
   `python3-jeepney`): Pillow for pictures, as on Windows; jeepney for the tray icon.
3. `python3 Scriptorium.pyw`. As on Windows, its data goes in `data/` next to it.

## Building the Linux app

    python3.14 packaging/build_linux.py

It makes `packaging/dist/Scriptorium-<version>-linux-<x86_64 or aarch64>.tar.gz`, for the kind of machine it's
built on, after the same self-test as the Windows build (under Xvfb when there's no screen). The top of
`build_linux.py` lists its steps.

**Which Python.** It needs a Python 3.14 whose Tk draws with the desktop's fonts (Xft). GitHub's (from
`actions/setup-python`) with Ubuntu's Tk 8.6 is one, and it's what GitHub builds with. **Not**
python-build-standalone's (uv's, and `install_odycy.py`'s): its Tk has only X11's bitmap fonts, which have no
Greek; the build stops if it's given one.

**What it carries.** Python, Tk 8.6, Xft and Xss, and the libraries Python was built with, are inside. The
X11, font (fontconfig, FreeType) and compression libraries every desktop has are the system's (the spec
leaves them out), so the desktop's font settings are read by its own fontconfig. The licenses of what's
carried are in `app/licenses`; those of Ubuntu's libraries are Ubuntu's copyright files, and a Python package's own cover
the libraries it brought. On GitHub the build stops at a library without one: a package that's added to the build goes in
`licensed`, in `build_linux.py`, too. Websites'
certificates are the system's own file (`/etc/ssl/certs/ca-certificates.crt` on Debian, Ubuntu and Arch,
and Fedora's, openSUSE's and others' where they keep theirs: `paths.CA_BUNDLES`), or certifi's, which the app
carries, where there's none.

**What it runs on.** Linux with glibc 2.35 or later, which GitHub's Ubuntu 22.04 builds for: Ubuntu 22.04
and later, Debian 12 and later, Fedora 36 and later, Linux Mint 21 and later, and Arch.

**Installing it.** Unpack the .tar.gz and run `./install.sh` in its folder: the program goes in
`~/.local/lib/scriptorium`, the command `scriptorium` in `~/.local/bin`, and Scriptorium in the list of apps
(with Review now and Add a card in its right-click menu). `sudo ./install.sh` installs it for everyone
(`/opt/scriptorium`). `uninstall.sh` takes it away again and leaves your cards.

## Building on GitHub

`.github/workflows/linux.yml` builds both kinds on GitHub's Ubuntu 22.04 machines. On the repository's page:
**Actions** → **linux** → **Run workflow**. When the run is done, its page has them under **Artifacts**, at
the bottom: `Scriptorium-linux-x86_64` (PCs with Intel's or AMD's chips) and `Scriptorium-linux-aarch64` (ARM:
a Raspberry Pi 4 or 5 with a 64-bit system, ARM laptops), each a .zip with the .tar.gz in it. Publishing a
release on GitHub builds them too, and adds the two .tar.gz files to the release.

- The **Run workflow** button only shows once the file is on the repository's default branch.
- Each build tests itself, on a screen in memory (Xvfb), and if a check fails no .tar.gz is made. What each
  check said is under Artifacts too (`selftest-linux-…`).
- A run started by hand runs the tests on Linux afterwards, for information.
- GitHub's Linux machines are free in a public repository; the ARM ones are only there for public ones.
- The workflow's Python is GitHub's 3.14, named at the top of the file. When `packaging/build.py` moves to
  a newer Python, change it there too (a test checks that they match).

## Later, if wanted

- **An AppImage** (one file to download and run) or a **Flatpak** (Flathub, and sandboxed). A Flatpak would
  need the tray, the shortcuts and the pop-up to go through its portals.
- **A .deb and an .rpm**, for the distributions' own installers.
- **Wayland's global shortcuts portal** (`org.freedesktop.portal.GlobalShortcuts`, in KDE Plasma 6 and GNOME
  48 and later), so the app could ask the desktop for its shortcuts itself instead of the user setting them.

## What's been tried

Under WSL (Ubuntu 24.04, whose WSLg desktop is a Wayland one with XWayland), with GitHub's Python 3.14 and
Ubuntu's Tk 8.6:

- the whole test suite, as a Wayland desktop and as an X11 one, and the build with its self-test (every
  check it had then), then install.sh, uninstall.sh, and install.sh refusing while a copy runs, in a scratch home folder;
- the X11 parts on XWayland: properties on windows, the work area, and two programs' shortcuts (the second
  gets the next choice, and the first's BadAccess doesn't stop it);
- the tray icon on a D-Bus of its own, with a stand-in for the desktop's tray that starts after the app: it
  registers then, and its tooltip, icon, menu, click and menu clicks work; and the idle time from a stand-in
  for GNOME's;
- starting once, and a second start passing `--now` on.

Not yet, on a real desktop, in order:

1. The app starts, and the welcome and main windows are the right size, with readable Greek.
2. The tray icon shows on KDE, on GNOME with AppIndicator, and on Xfce, and its menu works.
3. On X11: with another program in front, Ctrl+Alt+Space pops up cards and Ctrl+Alt+N opens Add card, and the
   keyboard goes back when they close.
4. On Wayland: the pop-up shows above other windows without a title bar; `scriptorium --now` bound to a
   shortcut in the desktop's settings pops up cards.
5. The pop-up waits for a pause in your typing, and stays away from a full-screen video (X11).
6. Start at sign-in, notifications, the mouse wheel's speed, typing polytonic Greek, and installing OdyCy and
   LatinCy.

What's most likely to need work: the pop-up on Wayland, where each desktop treats "keep above" and focus its
own way (point 4). The app asks for it in both ways EWMH has (`overlay_hints` before the pop-up shows,
`ask_overlay_state` once it does, each time, as window managers drop it when a window is hidden), but WSLg's
window manager ignores both, so it hasn't been seen to work.
