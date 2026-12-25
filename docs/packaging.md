# Building the installer

    py packaging\build.py

makes `packaging\dist\Scriptorium-Setup-<version>.exe` (about 32 MB; the version is in
`scriptorium/version.py`, which the build stamps on the program and the manuscript window gives
libraries). It needs Python 3.14 (the program is built with it and carries
it) and **Inno Setup** 6 or 7 (jrsoftware.org; installed for the current user is fine).
The first run makes `packaging\.venv` with PyInstaller, Lupa (Lua, which runs the scripts of the notes' graphs;
only one of the versions in it is built in) and Pillow (which the manuscript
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
   Pillow's and Lupa's (`licenses\Pillow.txt`, `licenses\Lupa.txt`) go next to `Scriptorium.exe`.
2. If a certificate is set up, `Scriptorium.exe` is **signed** ([below](#signing)).
3. The build **tests itself** as a brand-new copy (`Scriptorium.exe --selftest <folder>`,
   on empty folders, without touching the registry): the welcome window, the shipped
   decks in the deck list, the manuscript list and its marks files, every page, the
   credits window, Pillow and the manuscript window (with no network), the offer of a newer
   version (with a made-up one: GitHub isn't asked), a script in Lua, every tool's code,
   and tools run in the background the way the app runs them. Its
   report and a picture of each page go in `packaging\build\selftest`. If anything fails,
   no installer is made.
4. **Inno Setup** (`packaging\scriptorium.iss`) wraps the folder into the installer. Its
   first page is the license in brief (`packaging\installer-notice.txt`). It signs the installer,
   and the uninstaller in it, with the same certificate.

## Signing

Unsigned, the installer makes Windows say "Windows protected your PC", with *Unknown publisher*. Signed, it names the
publisher. **The warning doesn't stop at once:** Microsoft lets it go when enough people have installed the program
without trouble ("several weeks and hundreds of clean installs"). What signing changes is that the good name is the
publisher's, and passes to the next version if that's signed as the same publisher. Unsigned, every version starts from nothing.
The dear kind of certificate (EV) has done no better at this since 2024.

A certificate says who you are, so only you can get one. As of December 2026:

| | Who can | What it costs | Whose name is shown |
|---|---|---|---|
| **Azure Artifact Signing** (Microsoft; Trusted Signing till lately) | a person in the USA or Canada, or an organization there or in some other countries, the EU's and the UK among them; they check your ID (1 to 30 working days) | about $10 a month | yours |
| **A certificate from a company that sells them**, on a USB key or in their cloud | people and organizations, as each seller says; they check your ID | it varies: ask the seller | yours |
| **SignPath Foundation** | open-source projects it accepts; an automatic build has to make the installer from the public source, and each release is approved by hand | free | SignPath Foundation's |

Then, once:

1. Install the **Windows SDK's signing tools** (`signtool.exe`, in Visual Studio's installer or by itself).
2. **For Azure**, make the account, the identity check and a *Public Trust* certificate profile in the Azure portal, install
   Microsoft's **Artifact Signing Client Tools** (`winget install -e --id Microsoft.Azure.ArtifactSigningClientTools`)
   and sign in with `az login`. Write a `metadata.json`, outside this folder, with the account's address (the one for
   its region) and names:

       {"Endpoint": "https://eus.codesigning.azure.net", "CodeSigningAccountName": "…", "CertificateProfileName": "…"}

   and put where it is in the environment variable `SCRIPTORIUM_SIGN_METADATA`. If the build can't find the tools'
   `Azure.CodeSigning.Dlib.dll`, say where it is in `SCRIPTORIUM_SIGN_DLIB`.
3. **For any other certificate** that Windows lists (`certmgr.msc` → Personal → Certificates; a USB key's is there while it's
   plugged in), put its thumbprint (Details → Thumbprint) in `SCRIPTORIUM_SIGN_ID`.

From then on `py packaging\build.py` signs, and checks that Windows accepts each signature. If something it needs is
missing, it stops at the start, and if signing fails it makes no installer. With neither variable set it makes an unsigned one,
and says so. The build is never given a password or a key: Azure's sign-in, or the USB key's own window, asks for it.
Don't put any of it in the repository. SignPath signs on its own servers, so it would need a GitHub workflow that builds the Windows
installer, which there isn't yet.

What's been tried: the whole build, with a throwaway certificate that Windows doesn't trust. Neither Azure nor a bought
certificate has been.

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
