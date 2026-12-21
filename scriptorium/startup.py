"""Starting the app when you sign in, quietly, in the tray (--tray).

On Windows that's an entry in the registry's Run key; on a Mac, a launch agent: a file in
~/Library/LaunchAgents that macOS reads when you log in. write_entry() and delete_entry() are the only
functions that change either (the build's self-test stands in for them).
"""
from __future__ import annotations

import os
import plistlib
import shlex
import sys

from scriptorium import paths

MAC = sys.platform == "darwin"
if not MAC:
    import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Scriptorium"
OLD_RUN_NAME = "SRS Overlay"        # the sign-in entry's name before the app was renamed (only ever on Windows)
AGENT = "org.scriptorium.Scriptorium"     # a Mac's launch agent: its label and its file's name


def launch_args() -> list[str]:
    """How the system starts the app at sign-in: the program and what it's given."""
    if getattr(sys, "frozen", False):           # the packaged program
        return [sys.executable, "--tray"]
    python = sys.executable
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not MAC and os.path.exists(pyw):         # Windows: Python without a console window
        python = pyw
    return [python, os.path.join(paths.APP_DIR, "Scriptorium.pyw"), "--tray"]


def launch_command() -> str:
    """launch_args() as one line: on Windows as the Run entry has it, on a Mac as a shell would."""
    if MAC:
        return shlex.join(launch_args())
    return " ".join(a if a.startswith("--") else f'"{a}"' for a in launch_args())


def agent_path() -> str:
    """Where a Mac's launch agent for the app goes."""
    return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", AGENT + ".plist")


def startup_command(name: str = RUN_NAME) -> str | None:
    """The sign-in entry as it stands, or None when there isn't one."""
    if MAC:
        if name != RUN_NAME:
            return None
        try:
            with open(agent_path(), "rb") as f:
                return shlex.join(plistlib.load(f)["ProgramArguments"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except OSError:
        return None


def write_entry(command: str) -> None:
    """Write the sign-in entry, to start the app with this command."""
    if MAC:
        os.makedirs(os.path.dirname(agent_path()), exist_ok=True)
        agent = {"Label": AGENT, "ProgramArguments": shlex.split(command), "RunAtLoad": True,
                 "LimitLoadToSessionType": "Aqua", "ProcessType": "Interactive"}
        with open(agent_path(), "wb") as f:
            plistlib.dump(agent, f)
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)


def delete_entry(name: str = RUN_NAME) -> None:
    """Take a sign-in entry out, if it's there."""
    if MAC:
        if name == RUN_NAME:
            try:
                os.remove(agent_path())
            except FileNotFoundError:
                pass
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        try:
            winreg.DeleteValue(k, name)
        except FileNotFoundError:
            pass


def keep_startup_entry(wanted: bool) -> None:
    """At start-up: put the sign-in entry back if it's wanted and missing, and bring
    an older version's up to date: one without --tray (which would open the window at
    every sign-in) or one under the app's old name (which would start it twice)."""
    old = startup_command(OLD_RUN_NAME)
    entry = startup_command()
    if (wanted or is_ours(entry) or old is not None) and entry != launch_command():
        set_start_at_sign_in(True)
    if old is not None:
        delete_entry(OLD_RUN_NAME)


def is_ours(entry: str | None) -> bool:
    """Is a sign-in entry this kind of copy's (the packaged program's, or one run from the
    sources)? Then it's brought up to date; the other kind's is left alone, so an installed
    copy and one run from the sources (which keep separate data) don't take it from each other."""
    if entry is None:
        return False
    packaged = ".pyw" not in entry.lower() and "app.py" not in entry.lower()
    return packaged == bool(getattr(sys, "frozen", False))


def starts_at_sign_in() -> bool:
    """Whether there's a sign-in entry, so the system starts the app."""
    return startup_command() is not None


def set_start_at_sign_in(on: bool) -> None:
    """Add the sign-in entry, for this copy of the app, or take it out."""
    if on:
        write_entry(launch_command())
    else:
        delete_entry()
