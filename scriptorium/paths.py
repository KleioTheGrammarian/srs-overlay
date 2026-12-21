"""Where the app keeps its files.

Everything it makes (cards, imported texts, dictionaries) goes in the `data`
folder next to the program, not in %APPDATA%. A program started from inside a
Store-installed app (a packaged app's terminal, for instance) is given a private
copy of AppData, so the same program started two ways could find two different
sets of files there; the program's own folder is the same however it's started.

The packaged program (Scriptorium.exe, from the installer) keeps them in
%APPDATA%\\Scriptorium instead, so updating or uninstalling it never touches them; on a Mac,
Scriptorium.app keeps them in ~/Library/Application Support/Scriptorium, and on Linux in
~/.local/share/Scriptorium (XDG_DATA_HOME's, where that's set).

Set SCRIPTORIUM_DATA to use another folder.
"""
from __future__ import annotations

import os
import sqlite3
import sys

FROZEN = bool(getattr(sys, "frozen", False))      # the packaged Scriptorium.exe (or Scriptorium.app)
MAC = sys.platform == "darwin"
WINDOWS = os.name == "nt"
LINUX = not (MAC or WINDOWS)            # (and the other systems like it)
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the folder the scriptorium package is in
RESOURCES = os.path.join(APP_DIR, "resources")      # what ships with the app: the decks, the list of manuscripts
# the code as files, for another Python to run (packaged, APP_DIR is _internal, which has a copy of them in src)
CODE_DIR = os.path.join(APP_DIR, "src") if FROZEN else APP_DIR
TOOLS_DIR = os.path.join(CODE_DIR, "scriptorium", "tools")


def home_dirs(mac: bool, env, home: str, linux: bool = False) -> tuple[str, str]:
    """(the folder for what the packaged app keeps, the one for OdyCy's and LatinCy's Pythons), each with a
    Scriptorium folder in it: on Windows %APPDATA% and %LOCALAPPDATA%; on a Mac ~/Library/Application Support
    and ~/Library/Caches (Apple's place for what can be downloaded again); on Linux XDG_DATA_HOME and
    XDG_CACHE_HOME, which are ~/.local/share and ~/.cache unless they're set. APPDATA and LOCALAPPDATA count on
    a Mac and Linux too, so the tests and the build's self-test can give it empty folders."""
    if mac:
        library = os.path.join(home, "Library")
        return (env.get("APPDATA") or os.path.join(library, "Application Support"),
                env.get("LOCALAPPDATA") or os.path.join(library, "Caches"))
    if linux:
        return (env.get("APPDATA") or env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"),
                env.get("LOCALAPPDATA") or env.get("XDG_CACHE_HOME") or os.path.join(home, ".cache"))
    return env.get("APPDATA") or home, env.get("LOCALAPPDATA") or home


_APPDATA = home_dirs(MAC, os.environ, os.path.expanduser("~"), LINUX)[0]
USER_DIR = os.path.join(_APPDATA, "Scriptorium")    # when the program's folder can't be written to
OLD_DIR = os.path.join(_APPDATA, "SRS Overlay")     # where it kept its files long ago (as SRS Overlay)
DATABASES = ("cards.db", "library.db", "lexicon.db", "morph.db", "latin.db", "grammar.db")


# Where Linux systems keep the certificates websites are checked against, as one file
CA_BUNDLES = ("/etc/ssl/certs/ca-certificates.crt",                 # Debian, Ubuntu, Arch, Gentoo
              "/etc/pki/tls/certs/ca-bundle.crt",                   # Fedora, RHEL
              "/etc/ssl/ca-bundle.pem",                             # openSUSE
              "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",  # CentOS, RHEL 7
              "/etc/ssl/cert.pem")                                  # Alpine


def certificates_file(platform_name: str, cafile: str | None, exists=os.path.exists) -> str | None:
    """The file of certificates to check websites against, where Python's own won't do (Scriptorium.pyw sets
    SSL_CERT_FILE to it), or None to leave Python to it: on Windows (the system's own), and wherever Python
    found a file of them (cafile). A Mac: certifi's (python.org's Python has none of the Mac's). Linux: the
    system's own file (CA_BUNDLES), so certificates its administrator added count too, else certifi's (which
    the Linux app carries). The Linux app's OpenSSL looks only where Ubuntu's does, and not every Ubuntu has a
    file there: 22.04 has only a folder, which OpenSSL reads one certificate at a time."""
    if platform_name == "win32" or cafile:
        return None
    if platform_name != "darwin":
        found = next((p for p in CA_BUNDLES if exists(p)), None)
        if found:
            return found
    try:
        import certifi
        return certifi.where()
    except ImportError:
        return None


def data_dir() -> str:
    """The folder everything the app makes goes in, made if it isn't there: SCRIPTORIUM_DATA if that's set,
    else as the top of this file says."""
    env = os.environ.get("SCRIPTORIUM_DATA") or os.environ.get("SRS_OVERLAY_DATA")   # (the old name)
    if env:
        os.makedirs(env, exist_ok=True)
        return env
    if FROZEN:                              # it has only ever kept its files here: nothing to bring over
        os.makedirs(USER_DIR, exist_ok=True)
        return USER_DIR
    d = os.path.join(APP_DIR, "data")
    if not os.path.isdir(d):
        try:
            os.makedirs(d)
        except OSError:                     # the program's folder can't be written to
            if not os.path.isdir(USER_DIR):
                os.makedirs(USER_DIR)
                bring_over(OLD_DIR, USER_DIR)
            return USER_DIR
        bring_over(OLD_DIR, d)
    return d


def bring_over(old: str, new: str) -> None:
    """First start with a data folder: copy in what the old place had (the old
    files stay where they are)."""
    if not os.path.exists(os.path.join(old, "cards.db")):
        return
    for name in DATABASES:
        src = os.path.join(old, name)
        if os.path.exists(src):
            copy_db(src, os.path.join(new, name))


def copy_db(src: str, dst: str) -> None:
    """Copy an SQLite database safely, even while something has it open."""
    a = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    b = sqlite3.connect(dst)
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()


def sources_dir() -> str:
    """Downloaded source files (the lookup table, dictionary sources)."""
    return os.path.join(data_dir(), "sources")


def local_dir() -> str:
    """%LOCALAPPDATA%\\Scriptorium (a Mac's ~/Library/Caches/Scriptorium, Linux's ~/.cache/Scriptorium):
    OdyCy's and LatinCy's Python and environments (big, and not worth roaming)."""
    return os.path.join(home_dirs(MAC, os.environ, os.path.expanduser("~"), LINUX)[1], "Scriptorium")


def venv_python(venv: str) -> str:
    """A Python environment's own Python: Scripts\\python.exe on Windows, bin/python on a Mac and Linux."""
    return os.path.join(venv, "Scripts", "python.exe") if WINDOWS else os.path.join(venv, "bin", "python")


def latin_venv() -> str:
    """The Python environment with LatinCy. (It can't share OdyCy's: they need different
    versions of spaCy.)"""
    return os.path.join(local_dir(), "latin-venv")


def nlp_venv() -> str:
    """The Python environment with OdyCy (see docs/data-and-tools.md); it stays where it was made,
    as a Python environment can't be moved: one made under the old name still counts."""
    new = os.path.join(local_dir(), "nlp-venv")
    old = os.path.join(os.path.dirname(local_dir()), "SRS Overlay", "nlp-venv")
    return old if not os.path.isdir(new) and os.path.isdir(old) else new
