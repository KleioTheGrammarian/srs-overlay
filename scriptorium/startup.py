"""Starting the app when you sign in, quietly, in the tray (--tray).

On Windows that's an entry in the registry's Run key; on a Mac, a launch agent: a file in
~/Library/LaunchAgents that macOS reads when you log in; on Linux, a desktop entry in ~/.config/autostart,
which GNOME, KDE, Xfce and the others start at sign-in (the XDG autostart standard). write_entry() and
delete_entry() are the only functions that change any of them (the build's self-test stands in for them).

A Linux desktop's own settings can turn the entry off without taking it away (Hidden=true): it still counts
as there, as a Run entry turned off in Windows' Task Manager does, and ticking the box again turns it on.
"""
from __future__ import annotations

import os
import plistlib
import re
import shlex
import sys

from scriptorium import paths

MAC = sys.platform == "darwin"
LINUX = not MAC and sys.platform != "win32"
if sys.platform == "win32":
    import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Scriptorium"
OLD_RUN_NAME = "SRS Overlay"        # the sign-in entry's name before the app was renamed (only ever on Windows)
AGENT = "org.scriptorium.Scriptorium"     # a Mac's launch agent: its label and its file's name
DESKTOP_FILE = "scriptorium.desktop"      # Linux's autostart entry
# the characters that make an argument in a desktop entry's Exec need quoting, and those escaped inside quotes
EXEC_RESERVED = frozenset(" \t\n\"'\\><~|&;$*?#()`")
EXEC_ESCAPED = frozenset("\"`$\\")


def launch_args() -> list[str]:
    """How the system starts the app at sign-in: the program and what it's given."""
    if getattr(sys, "frozen", False):           # the packaged program
        return [sys.executable, "--tray"]
    python = sys.executable
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not (MAC or LINUX) and os.path.exists(pyw):     # Windows: Python without a console window
        python = pyw
    return [python, os.path.join(paths.APP_DIR, "Scriptorium.pyw"), "--tray"]


def launch_command() -> str:
    """launch_args() as one line: on Windows as the Run entry has it, on a Mac and Linux as a shell would."""
    if MAC or LINUX:
        return shlex.join(launch_args())
    return " ".join(a if a.startswith("--") else f'"{a}"' for a in launch_args())


def agent_path() -> str:
    """Where a Mac's launch agent for the app goes, or Linux's autostart entry (in XDG_CONFIG_HOME, which is
    ~/.config unless it's set)."""
    if MAC:
        return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", AGENT + ".plist")
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(config, "autostart", DESKTOP_FILE)


def desktop_exec(args: list[str]) -> str:
    """A command as a desktop entry's Exec has it: each argument quoted where it needs to be, % doubled, and
    then the file's own escapes for a backslash and a line's end (the Desktop Entry Specification's two
    layers)."""
    parts = []
    for a in args:
        if not a or EXEC_RESERVED & set(a):
            a = '"' + "".join("\\" + c if c in EXEC_ESCAPED else c for c in a) + '"'
        parts.append(a.replace("%", "%%"))
    line = " ".join(parts)
    return line.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")


def exec_args(value: str) -> list[str]:
    """A desktop entry's Exec, as the command's arguments: desktop_exec() undone."""
    line, i = [], 0
    while i < len(value):                       # the file's escapes
        if value[i] == "\\" and i + 1 < len(value):
            line.append({"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}.get(value[i + 1],
                                                                                 "\\" + value[i + 1]))
            i += 2
        else:
            line.append(value[i])
            i += 1
    text = "".join(line)
    args, cur, started, quoted, i = [], [], False, False, 0
    while i < len(text):                        # the arguments, quoted or not
        c = text[i]
        if quoted and c == "\\" and i + 1 < len(text):
            cur.append(text[i + 1])
            i += 1
        elif c == '"':
            quoted, started = not quoted, True
        elif c in " \t" and not quoted:
            if started:
                args.append("".join(cur))
            cur, started = [], False
        else:
            cur.append(c)
            started = True
        i += 1
    if started:
        args.append("".join(cur))
    return [a.replace("%%", "%") for a in args]


def desktop_entry(command: str) -> str:
    """Linux's autostart entry, to start the app with this command."""
    return ("[Desktop Entry]\nType=Application\nName=Scriptorium\n"
            "Comment=Flashcards and texts for Ancient Greek and Latin\n"
            f"Exec={desktop_exec(shlex.split(command))}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def entry_exec(text: str) -> str | None:
    """The Exec of a desktop entry's [Desktop Entry] group, or None."""
    group = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            group = line
        elif group == "[Desktop Entry]" and line.startswith("Exec") and line[4:].lstrip().startswith("="):
            return line.split("=", 1)[1].strip()
    return None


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
    if LINUX:
        if name != RUN_NAME:
            return None
        try:
            with open(agent_path(), encoding="utf-8") as f:
                found = entry_exec(f.read())
        except (OSError, UnicodeDecodeError):
            return None
        return shlex.join(exec_args(found)) if found else None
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
    if LINUX:
        os.makedirs(os.path.dirname(agent_path()), exist_ok=True)
        with open(agent_path(), "w", encoding="utf-8", newline="\n") as f:
            f.write(desktop_entry(command))
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)


def delete_entry(name: str = RUN_NAME) -> None:
    """Take a sign-in entry out, if it's there."""
    if MAC or LINUX:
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
    every sign-in) or one under the app's old name (which would start it twice). Another copy's
    is left alone, wanted or not (is_anothers)."""
    old = startup_command(OLD_RUN_NAME)
    entry = startup_command()
    if (wanted or is_ours(entry) or old is not None) and entry != launch_command() and not is_anothers(entry):
        set_start_at_sign_in(True)
    if old is not None:
        delete_entry(OLD_RUN_NAME)


def is_ours(entry: str | None) -> bool:
    """Is a sign-in entry this kind of copy's (the packaged program's, or one run from the
    sources)? Then it's brought up to date."""
    if entry is None:
        return False
    packaged = ".pyw" not in entry.lower() and "app.py" not in entry.lower()
    return packaged == bool(getattr(sys, "frozen", False))


def started_program(entry: str) -> str:
    """The copy of the app a sign-in entry starts: its packaged program, or its Scriptorium.pyw."""
    args = shlex.split(entry) if MAC or LINUX else [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', entry)]
    return next((a for a in args if a.lower().endswith((".pyw", "app.py"))), args[0] if args else "")


def is_anothers(entry: str | None) -> bool:
    """Does a sign-in entry start another copy of the app, with cards of its own? A copy run from a folder keeps
    its cards there, so it and the installed one, or two folders, don't take the entry from each other. (Two
    installed versions have the same cards: the newer takes it.) If the program it names is gone, it's nobody's."""
    if entry is None:
        return False
    program = started_program(entry)
    if not os.path.exists(program) or (is_ours(entry) and getattr(sys, "frozen", False)):
        return False
    return os.path.normcase(os.path.abspath(program)) != \
        os.path.normcase(os.path.abspath(started_program(launch_command())))


def another_copy() -> str:
    """The other copy of the app that starts when you sign in, in place of this one, or "" if there's none."""
    entry = startup_command()
    return started_program(entry) if entry is not None and is_anothers(entry) else ""


def starts_at_sign_in() -> bool:
    """Whether there's a sign-in entry for this copy, so the system starts it."""
    entry = startup_command()
    return entry is not None and not is_anothers(entry)


def set_start_at_sign_in(on: bool) -> None:
    """Add the sign-in entry, for this copy of the app (in place of another copy's, if there's one), or take it
    out (but not another copy's)."""
    if on:
        write_entry(launch_command())
    elif not is_anothers(startup_command()):
        delete_entry()
