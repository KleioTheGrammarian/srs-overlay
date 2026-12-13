"""Starting with Windows: the app's entry in the registry's Run key."""
from __future__ import annotations

import os
import sys
import winreg

from scriptorium import paths

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Scriptorium"
OLD_RUN_NAME = "SRS Overlay"        # the sign-in entry's name before the app was renamed


def launch_command() -> str:
    """How Windows starts the app at sign-in: quietly, in the tray (--tray)."""
    if getattr(sys, "frozen", False):           # the packaged Scriptorium.exe
        return f'"{sys.executable}" --tray'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.join(paths.APP_DIR, "Scriptorium.pyw")
    return f'"{pyw}" "{script}" --tray'


def startup_command(name: str = RUN_NAME) -> str | None:
    """The sign-in entry as it stands, or None when there isn't one."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except OSError:
        return None


def keep_startup_entry(wanted: bool) -> None:
    """At start-up: put the sign-in entry back if it's wanted and missing, and bring
    an older version's up to date: one without --tray (which would open the window at
    every sign-in) or one under the app's old name (which would start it twice)."""
    old = startup_command(OLD_RUN_NAME)
    entry = startup_command()
    if (wanted or is_ours(entry) or old is not None) and entry != launch_command():
        set_start_with_windows(True)
    if old is not None:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, OLD_RUN_NAME)


def is_ours(entry: str | None) -> bool:
    """Is a sign-in entry this kind of copy's (the packaged program's, or one run from the
    sources)? Then it's brought up to date; the other kind's is left alone, so an installed
    copy and one run from the sources (which keep separate data) don't take it from each other."""
    if entry is None:
        return False
    packaged = ".pyw" not in entry.lower() and "app.py" not in entry.lower()
    return packaged == bool(getattr(sys, "frozen", False))


def starts_with_windows() -> bool:
    """Whether there's a sign-in entry, so Windows starts the app."""
    return startup_command() is not None


def set_start_with_windows(on: bool) -> None:
    """Add the sign-in entry, for this copy of the app, or take it out."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass
