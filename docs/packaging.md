# Building the installer

    py packaging\build.py

makes `packaging\dist\Scriptorium-Setup-<version>.exe` (about 17 MB; the version is in
`scriptorium/version.py`, which the build stamps on the program and the manuscript window gives
libraries). It needs Python 3.14 (the program is built with it and carries
it) and **Inno Setup** 6 or 7 (jrsoftware.org; installed for the current user is fine).
The first run makes `packaging\.venv` with PyInstaller and Pillow (which the manuscript
window uses to show JPEG pictures and to zoom smoothly; without it, run from the sources,
the window asks libraries for PNG instead, which Tk shows itself; the Vatican's and the
Homer Multitext's send only JPEG, so theirs need Pillow). Then:

1. **PyInstaller** (`packaging\scriptorium.spec`) makes `packaging\dist\Scriptorium`:
   `Scriptorium.exe` and `_internal` with Python, Tcl/Tk and the app. The tools are in it
   compiled, run as `Scriptorium.exe --tool build_lexicon.py` (and so on) where the
   sources run `Scriptorium.pyw --tool build_lexicon.py`; and as source, in `_internal\src`, which
   OdyCy's own Python runs when importing texts (LatinCy's runs only
   `read_sentences.py`). The shipped decks and the
   list of manuscripts go in `_internal\resources`; Scriptorium's license (`LICENSE.txt`), `CREDITS.md` and Python's
   license (`licenses\Python.txt`, which covers the libraries Python carries too) and
   Pillow's (`licenses\Pillow.txt`) go next to `Scriptorium.exe`.
2. The build **tests itself** as a brand-new copy (`Scriptorium.exe --selftest <folder>`,
   on empty folders, without touching the registry): the welcome window, the shipped
   decks in the deck list, the manuscript list and its marks files, every page, the
   credits window, Pillow and the manuscript window (with no network), the offer of a newer
   version (with a made-up one: GitHub isn't asked), every tool's code,
   and tools run in the background the way the app runs them. Its
   report and a picture of each page go in `packaging\build\selftest`. If anything fails,
   no installer is made.
3. **Inno Setup** (`packaging\scriptorium.iss`) wraps the folder into the installer. Its
   first page is the license in brief (`packaging\installer-notice.txt`).

To get rid of the SmartScreen warning, sign `Scriptorium.exe` and the installer with a
code-signing certificate (Microsoft's Trusted Signing is the cheapest) before
publishing.

## Publishing a release

The app tells people of a new version (`scriptorium/jobs/updates.py`) from the repository's newest release on
GitHub, so for it to find one:

- **Put the version up** in `scriptorium/version.py`. A version is newer by its number only: a second build
  with the same number is never offered.
- **Tag it `v` and the version** (`v1.3.3`), and **publish** the release. A draft isn't seen, and a release
  marked as a pre-release isn't offered, which is a way to try a build without telling anyone.
- **Attach the Windows installer.** Publishing it starts the Mac and Linux builds, which attach their own files
  when they're done (15–30 minutes). Each kind of computer is told only once its file is there.

The button opens the release's page; nothing is downloaded for anyone.

## The Mac app

On a Mac, `python3.14 packaging/build_mac.py` makes `Scriptorium-<version>-mac-<arch>.dmg` from the same
spec, with the same self-test; docs/mac.md says how, and how to sign it. Without a Mac, GitHub's Macs can
build it (`.github/workflows/mac.yml`: Actions → mac → Run workflow, or publishing a release). No Mac version
has been built yet.

## The Linux app

On Linux, `python3.14 packaging/build_linux.py` makes `Scriptorium-<version>-linux-<arch>.tar.gz` from the same
spec, with the same self-test: the program, and `install.sh` and `uninstall.sh` (`packaging/linux`). One build
is for X11 and Wayland desktops alike; docs/linux.md says why, which Python it needs, and what's been tried.
GitHub builds it too (`.github/workflows/linux.yml`: Actions → linux → Run workflow, or publishing a release),
for x86_64 and aarch64.
