# Scriptorium on a Mac

The code supports macOS 11 or later as well as Windows, but **it hasn't been run on a Mac yet**. What's
shared by both is tested on Windows as always. The Mac's own half is written but untried, apart from what
`tests/test_platform.py` can check of it on Windows: the start at login, the folders, the language tools'
downloads, the keys and the mouse, and how its pieces fit together.

## What's different on a Mac

| | Windows | Mac |
|---|---|---|
| The app's icon | in the tray | in the menu bar (with PyObjC, which the Mac app carries); the Dock's opens the window |
| Review now | Ctrl+Alt+Space (or Ctrl+Alt+R, Ctrl+Shift+Alt+Space) | Ctrl+Option+R (or Ctrl+Shift+Option+Space, Ctrl+Shift+Option+R): macOS keeps Ctrl+Option+Space for switching keyboards |
| Add a card from any app | Ctrl+Alt+N (or Ctrl+Shift+Alt+N) | Ctrl+Option+N (or Ctrl+Shift+Option+N) |
| Shortcuts in the app | Ctrl+S, Ctrl+F, Ctrl+Enter… | Cmd+S, Cmd+F, Cmd+Enter… (Ctrl does the same); Option+Backspace for Ctrl+Backspace |
| Menus | right-click | right-click, or Control-click |
| The pop-up | clicking it doesn't take the keyboard | clicking it makes Scriptorium the active app; when it closes, the keyboard goes back |
| Starting when you sign in | the registry's Run key | a launch agent: `~/Library/LaunchAgents/org.scriptorium.Scriptorium.plist` |
| Your cards and texts (the installed app) | `%APPDATA%\Scriptorium` | `~/Library/Application Support/Scriptorium` |
| OdyCy and LatinCy | `%LOCALAPPDATA%\Scriptorium` | `~/Library/Caches/Scriptorium` |
| Notifications | the tray icon's | macOS's, shown as Script Editor's |
| Font | Segoe UI | Helvetica Neue |

The app's own windows name the right keys on each. The manual still describes Windows.

## Where the code is

- **`scriptorium/ui/platform/`**: everything that talks to the system. `__init__.py` picks the half for
  this computer, `windows.py` or `mac.py`, as `system`. `INTERFACE` lists the names all of them have (Linux's
  `linux.py` too: docs/linux.md), and the
  rest of the app uses no others. It also holds what's shared but differs inside: the mouse wheel's step,
  right-clicks, Ctrl/Cmd shortcuts (`mac_sequence`; `ui/keys.py` binds them) and the icon.
- **`startup.py`**: the registry's Run key, or the launch agent.
- **`paths.py`**: the folders above (`home_dirs`), and an environment's Python (`venv_python`).
- **`tools/install_odycy.py`**: uv and Python 3.12 for each system (`BUILDS`, with their checksums).
- **`ui/theme.py`**: the fonts (`ui_font`, `ui_semibold`).
- **`packaging/build_mac.py`** and `packaging/scriptorium.spec` (one spec for both): the Mac app.

Only `ui/platform/` (and `startup.py`, `toolrun.py`, `selftest.py`) may import the systems' own modules
(ctypes, winreg, AppKit…) or ask which system it is; `tests/test_platform.py` fails otherwise. Something new
the app needs from the system goes in each system's part and in `INTERFACE`.

How the Mac half works:

- **The menu-bar icon and its menu**: PyObjC's AppKit (`NSStatusItem`). Without PyObjC the app still runs,
  with no icon.
- **The global shortcuts**: Carbon's `RegisterEventHotKey`, through ctypes. It needs no permission.
- **The pop-up**: its NSWindow is found by its title, then shown in front without making the app active
  (`orderFrontRegardless`), on every desktop.
- **The app in front, giving the keyboard back**: `NSWorkspace` and `NSRunningApplication`.
- **Time since the last key or mouse movement**: CoreGraphics.
- **Light or dark**: `prefers_light()` asks what macOS is set to, for the theme that's *The same as the Mac*, and `prepare()` makes the app's
  windows and their title bars light or dark.
- **Sizes**: Tk is set to 96 pixels an inch, so the sizes the app was laid out in on Windows come out the
  same on a Mac.

## Running it from the sources on a Mac

1. Install Python 3.10 or later from python.org (its Python has Tk; Homebrew's needs `python-tk` as well).
   At the end, run **Install Certificates.command** (the installer opens its folder): without it, python.org's
   Python can't check websites' certificates, and every download fails. (The Mac app carries its own.)
2. `python3 -m pip install pyobjc-framework-Cocoa pillow lupa`: PyObjC for the menu-bar icon and the pop-up,
   Pillow for pictures (optional, as on Windows).
3. `python3 Scriptorium.pyw`. As on Windows, its data goes in `data/` next to it.

The tests were written on Windows, and some may take it for granted; GitHub's Macs run them too (below).

## Building the Mac app

On a Mac with python.org's Python 3.14:

    python3.14 packaging/build_mac.py

It makes `packaging/dist/Scriptorium-<version>-mac-<arm64 or x86_64>.dmg`, for the kind of Mac it's built
on (Apple's chips or Intel's), after the same self-test as the Windows build. The top of `build_mac.py` lists
its steps.

**Signing.** A Mac won't open an app from the internet that isn't signed and notarized by Apple. Unsigned,
it has to be allowed under System Settings → Privacy & Security → Open Anyway. To sign and notarize, join
the Apple Developer Program ($99 a year), make a *Developer ID Application* certificate, and save a notary
profile once:

    xcrun notarytool store-credentials scriptorium --apple-id <your Apple ID> --team-id <team ID>

Then build with:

    SCRIPTORIUM_SIGN_ID="Developer ID Application: <name> (<team ID>)" SCRIPTORIUM_NOTARY_PROFILE=scriptorium python3.14 packaging/build_mac.py

## Building on GitHub (no Mac needed)

`.github/workflows/mac.yml` builds both kinds on GitHub's own Macs. On the repository's page: **Actions** →
**mac** → **Run workflow**. When the run is done (a green tick), its page has them under **Artifacts**, at the
bottom: `Scriptorium-mac-arm64` (Macs with Apple's chips, from late 2020 on) and `Scriptorium-mac-x86_64`
(Intel Macs), each a .zip with the .dmg in it. Publishing a release on GitHub builds them too, and adds the
two .dmg files to the release, next to the Windows installer.

- The **Run workflow** button only shows once the file is on the repository's default branch. The list next
  to it picks which branch is built.
- Each build tests itself, and if a check fails, no .dmg is made. What each check said is under Artifacts
  as well (`selftest-mac-…`).
- A run started by hand runs the tests on a Mac afterwards too, for information. A failure there shows on
  that step only; the .dmg is kept.
- GitHub's Macs are free in a public repository. In a private one they use up the monthly allowance quickly.
- The workflow's Python is python.org's 3.14 installer, named with its checksum at the top of the file. When
  `packaging/build.py` moves to a newer Python, change it there too (a test checks that they match).

**Signing there.** Add these as the repository's secrets (Settings → Secrets and variables → Actions):

| Secret | What it is |
|---|---|
| `MAC_CERTIFICATE` | Your Developer ID Application certificate with its key, as a .p12 file, in base64: `base64 -i certificate.p12` on a Mac, or `[Convert]::ToBase64String([IO.File]::ReadAllBytes("certificate.p12"))` in PowerShell |
| `MAC_CERTIFICATE_PASSWORD` | The .p12's password |
| `MAC_NOTARY_APPLE_ID` | Your Apple ID (its email address) |
| `MAC_NOTARY_TEAM_ID` | Your team ID (developer.apple.com → Account → Membership) |
| `MAC_NOTARY_PASSWORD` | An app-specific password for that Apple ID (account.apple.com → Sign-In and Security) |

With only the first two, the app is signed but not notarized. The certificate is made at
developer.apple.com from a certificate request: Keychain Access makes one on a Mac, and `openssl` can make
one (and then the .p12) anywhere. None of the signing has been tried yet.

## What to try first on a Mac

None of this has been run yet. In order:

1. The app starts, and the welcome window and the main window are the right size, with readable text.
2. The menu-bar icon shows, and its menu works: Review now, Add card, Manage cards, Pause, Quit.
3. With another app in front, Ctrl+Option+R pops up cards and Ctrl+Option+N opens Add card. When they close,
   the keyboard goes back to that app.
4. The pop-up shows over other apps without taking the keyboard, on whichever desktop is showing. Clicking
   it, rating a card and letting it close gives the keyboard back. Once it's engaged, keys reach it.
5. The pop-up waits for a pause in your typing, and with Settings' "Hold cards back while a fullscreen app
   is in front" ticked, it stays away from a full-screen video.
6. Cmd+Q, the Dock's icon, and Scriptorium → Settings… (Cmd+,).
7. Settings → Start Scriptorium when you sign in: after logging out and in again, it's in the menu bar.
8. The mouse wheel and the trackpad scroll and zoom (manuscripts) at a good speed; right-click and
   Control-click menus open.
9. Typing polytonic Greek in a card and in the Production page.
10. Settings: installing OdyCy and LatinCy (the Mac's uv and Python), then importing a text.
11. Notifications, and pasting a copied image onto a card.

What's most likely to need work: whether Tk lets the borderless pop-up take the keyboard (point 4), and the
wheel's speed (point 8, `WHEEL_NOTCH` in `ui/platform/__init__.py`).
