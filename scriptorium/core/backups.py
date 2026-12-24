"""Copies of cards.db made for you: once a day, if Settings → Back up my cards once a day is ticked, and only when
something in it besides the settings has changed since the last one. The newest KEEP are kept in the backups folder.
Copies you make yourself (Back up now) have other names, and are never deleted.

Everything here opens the file for itself, so it can run in a thread while the app is using it.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
import time

KEEP = 10                       # how many automatic copies are kept
FIRST_AFTER = 60                # seconds after the app starts: not while it's starting
RETRY = 3600                    # after one that failed (a full disk, a folder that can't be written)
NAME = re.compile(r"cards-auto-(\d{8}-\d{6})\.db")
STAMP = "%Y%m%d-%H%M%S"
PART = "cards-auto.part"        # one that isn't finished, or was cut short


def copies(folder: str) -> list[str]:
    """The names of the automatic copies in the folder, the oldest first. Never one you made yourself."""
    try:
        return sorted(n for n in os.listdir(folder) if NAME.fullmatch(n))
    except OSError:
        return []


def last(folder: str) -> float:
    """When the newest automatic copy was made (0: there's none)."""
    for name in reversed(copies(folder)):
        try:
            return time.mktime(time.strptime(NAME.fullmatch(name)[1], STAMP))
        except (ValueError, OverflowError):     # (a name that only looks like a date)
            continue
    return 0.0


def due(now: float, started: float, looked: float, failed: float) -> bool:
    """Whether it's time to see if a copy is wanted: a little after starting, once a day (`looked` is when it last
    did), and an hour after one that failed."""
    def day(t: float) -> tuple:
        return time.localtime(t)[:3]
    return now - started >= FIRST_AFTER and day(now) != day(looked) and now - failed >= RETRY


def contents(db: sqlite3.Connection) -> str:
    """A fingerprint of everything in the file but the settings, which the app changes by itself all the time, and what's
    kept of the rest to stay in step with another computer (core/sync.py)."""
    h = hashlib.sha1()
    tables = [t for t, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    for table in tables:
        if table in ("settings", "sync_state") or table.startswith("sqlite_"):
            continue
        name = table.replace('"', '""')
        h.update(table.encode())
        for row in db.execute(f'SELECT * FROM "{name}" ORDER BY rowid'):
            for value in row:                   # (pictures as they are: they're most of the file)
                h.update(value if isinstance(value, bytes) else repr(value).encode("utf-8", "replace"))
                h.update(b"|")
    return h.hexdigest()


def _open(path: str) -> sqlite3.Connection:
    name = os.path.abspath(path).replace("%", "%25").replace("?", "%3f").replace("#", "%23")
    return sqlite3.connect(f"file:{name}?mode=ro", uri=True, timeout=30)


def make(path: str, folder: str, now: float | None = None) -> str | None:
    """Copy the card file at `path` into the folder, and delete the automatic copies past the newest KEEP. The
    copy's path, or None if nothing has changed since the last one. The copy is written under another name and
    checked before it counts, so a computer switched off halfway never leaves a broken one, and nothing older is
    deleted until it's there."""
    os.makedirs(folder, exist_ok=True)
    source = _open(path)
    try:
        for name in reversed(copies(folder)):
            try:
                was = _open(os.path.join(folder, name))
                try:
                    if contents(was) == contents(source):
                        return None
                finally:
                    was.close()
            except sqlite3.Error:           # the last one is damaged: make another
                pass
            break
        part = os.path.join(folder, PART)
        if os.path.exists(part):
            os.remove(part)
        copy = sqlite3.connect(part)
        try:
            source.backup(copy)
            said = copy.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            copy.close()
    finally:
        source.close()
    if said != "ok":
        os.remove(part)
        raise sqlite3.DatabaseError(f"the copy of {os.path.basename(path)} isn't sound: {said}")
    made = os.path.join(folder, time.strftime(f"cards-auto-{STAMP}.db", time.localtime(now or time.time())))
    os.replace(part, made)
    for name in copies(folder)[:-KEEP]:
        try:
            os.remove(os.path.join(folder, name))
        except OSError:                     # open in another program: next time
            pass
    return made


def make_in_background(path: str, folder: str, done) -> threading.Thread:
    """make(), in a thread: done(whether it worked, the copy's path or None, what went wrong or None)."""
    def work():
        try:
            made = make(path, folder)
        except Exception as e:  # noqa: BLE001  (the app logs it, and tries again later)
            done(False, None, e)
        else:
            done(True, made, None)
    t = threading.Thread(target=work, name="backup", daemon=True)
    t.start()
    return t
