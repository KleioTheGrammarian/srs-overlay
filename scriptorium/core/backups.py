"""Copies of cards.db, and of the notes folder as a .zip, made for you: once a day, if Settings → Back up my cards and
notes once a day is ticked, and only when something in them (besides the settings) has changed since the last one. The
newest KEEP of each are kept in the backups folder, with the last one of each of the WEEKS and MONTHS before. Copies you
make yourself (Back up now) have other names, and are never deleted.

And going back to a copy of the cards (Settings → Go back to a copy): it's put beside cards.db, and takes its place when the
app starts again, before anything has opened it.

Everything here opens the files for itself, so it can run in a thread while the app is using them.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
import time
import zipfile
import zlib
from datetime import datetime
from typing import NamedTuple

KEEP = 10                       # how many automatic copies are kept, the newest
WEEKS, MONTHS = 5, 12           # and of how many weeks and months the last one is
FIRST_AFTER = 60                # seconds after the app starts: not while it's starting
RETRY = 3600                    # after one that failed (a full disk, a folder that can't be written)
NAME = re.compile(r"cards-auto-(\d{8}-\d{6})\.db")
NOTES = re.compile(r"notes-auto-(\d{8}-\d{6})\.zip")
STAMP = "%Y%m%d-%H%M%S"
PART, NOTES_PART = "cards-auto.part", "notes-auto.part"     # one that isn't finished, or was cut short
MOST, LEAST_COPIES = 1024 ** 3, 3       # the copies of each may take a gigabyte in all; but three are kept
NEXT = ".next"                  # after cards.db: the copy that's to take its place
PACKED = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".zip", ".mp3", ".pdf")     # what a .zip can't make smaller


def copies(folder: str, names: re.Pattern = NAME) -> list[str]:
    """The names of the automatic copies in the folder, the oldest first: of the cards, or with NOTES of the notes. Never one
    you made yourself."""
    try:
        return sorted(n for n in os.listdir(folder) if names.fullmatch(n))
    except OSError:
        return []


def worth_keeping(names: list[str], pattern: re.Pattern) -> set[str]:
    """Which of these copies to keep, the oldest given first: the newest, and the last of each week and each month that has
    one, as far back as those go. A mistake is often noticed only weeks later."""
    out, weeks, months = set(names[-KEEP:]), {}, {}
    for name in names:
        try:
            day = datetime.strptime(pattern.fullmatch(name)[1], STAMP)
        except ValueError:                              # (a name that only looks like a date)
            continue
        weeks[tuple(day.isocalendar())[:2]] = months[day.year, day.month] = name
    for its, most in ((weeks, WEEKS), (months, MONTHS)):
        out.update(its[k] for k in sorted(its)[-most:])
    return out


def _tidy(folder: str, pattern: re.Pattern, least: int) -> None:
    """Delete the automatic copies that aren't worth keeping, and the oldest of the rest while they take more than MOST, down to
    `least`."""
    names, size = copies(folder, pattern), 0
    keep = worth_keeping(names, pattern)
    for n, name in enumerate(reversed(names), 1):
        full = os.path.join(folder, name)
        try:
            size += os.path.getsize(full)
            if name not in keep or n > least and size > MOST:
                os.remove(full)
        except OSError:                                 # open in another program: next time
            pass


def last(folder: str) -> float:
    """When the newest automatic copy was made, of the cards or the notes (0: there's none)."""
    newest = 0.0
    for names in (NAME, NOTES):
        for name in reversed(copies(folder, names)):
            try:
                newest = max(newest, time.mktime(time.strptime(names.fullmatch(name)[1], STAMP)))
                break
            except (ValueError, OverflowError):         # (a name that only looks like a date)
                continue
    return newest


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
    """Copy the card file at `path` into the folder, and delete the automatic copies that needn't be kept any more. The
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
    _tidy(folder, NAME, KEEP)
    return made


# ---------------------------------------------------------------- going back to one
class Copy(NamedTuple):
    """A copy of the card file, and what's in it."""
    path: str
    when: float
    why: str                    # what it was made for, as the window says it
    cards: int
    answers: int


_WHY = ((NAME, "daily"), (re.compile(r"cards-(\d{8}-\d{6})\.db"), "made by you"),
        (re.compile(r"cards-before-fitting-(\d{8}-\d{6})\.db"), "before your own schedule"),
        (re.compile(r"cards-before-in-step-(\d{8}-\d{6})\.db"), "before keeping in step"),
        (re.compile(r"cards-before-going-back-(\d{8}-\d{6})\.db"), "before going back to a copy"))


def look_into(path: str) -> tuple[int, int]:
    """How many cards and answers a card file has. A sqlite3.Error if it isn't one, or it's damaged."""
    db = _open(path)
    try:
        return tuple(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("cards", "reviews"))
    finally:
        db.close()


def all_copies(folder: str) -> list[Copy]:
    """Every copy of the cards there is, yours too, the newest first. Those that can't be read are left out."""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    for name in names:
        full = os.path.join(folder, name)
        its = next(((m[1], why) for pattern, why in _WHY if (m := pattern.fullmatch(name))), None)
        try:
            if its:
                when, why = time.mktime(time.strptime(its[0], STAMP)), its[1]
            elif name.startswith("cards.db.before-") and name.endswith(".bak"):
                when, why = os.path.getmtime(full), "before an update"
            else:
                continue
            out.append(Copy(full, when, why, *look_into(full)))
        except (OSError, ValueError, OverflowError, sqlite3.Error):
            continue
    return sorted(out, key=lambda c: -c.when)


def go_back(copy: str, path: str) -> None:
    """Have a copy take the place of the card file at `path` when the app next starts (put_in_place). It's copied and checked
    first; an OSError or a sqlite3.Error, and nothing changed, if it can't be."""
    part = path + NEXT + ".part"
    if os.path.exists(part):
        os.remove(part)
    source = _open(copy)
    try:
        its = sqlite3.connect(part)
        try:
            source.backup(its)
            said = its.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            its.close()
    finally:
        source.close()
    if said != "ok":
        os.remove(part)
        raise sqlite3.DatabaseError(f"the copy isn't sound: {said}")
    os.replace(part, path + NEXT)


def put_in_place(path: str) -> bool:
    """As the app starts, before the card file is opened: if a copy is waiting to take its place, it does. Whether one was."""
    if not os.path.exists(path + NEXT):
        return False
    os.replace(path + NEXT, path)
    for more in ("-journal", "-wal", "-shm"):           # (what SQLite had beside the other one isn't this one's)
        if os.path.exists(path + more):
            os.remove(path + more)
    return True


def files_in(notes: str) -> dict[str, str]:
    """{its path from there, with /: where it is} for every file among the notes, but not the trash or anything else whose
    name begins with a dot."""
    out = {}
    for where, inner, names in os.walk(notes):
        inner[:] = sorted(n for n in inner if not n.startswith("."))
        for n in sorted(names):
            if not n.startswith("."):
                full = os.path.join(where, n)
                out[os.path.relpath(full, notes).replace(os.sep, "/")] = full
    return out


def _same(zipped: str, files: dict[str, str]) -> bool:
    """Whether a copy of the notes has just these files, as they are now."""
    try:
        with zipfile.ZipFile(zipped) as z:
            its = {i.filename: i for i in z.infolist()}
        if set(its) != set(files) or any(os.path.getsize(p) != its[n].file_size for n, p in files.items()):
            return False
        for n, p in files.items():
            with open(p, "rb") as f:
                if zlib.crc32(f.read()) != its[n].CRC:
                    return False
        return True
    except (OSError, zipfile.BadZipFile):
        return False


def zip_notes(notes: str, path: str) -> int:
    """Put every file among the notes in a .zip, and check that it can be read again. How many there were."""
    files, n = files_in(notes), 0
    with zipfile.ZipFile(path, "w") as z:
        for name, full in files.items():
            changed = max(os.path.getmtime(full), 315_622_800)      # (a .zip knows nothing earlier than 1980)
            info = zipfile.ZipInfo(name, time.localtime(changed)[:6])
            info.compress_type = zipfile.ZIP_STORED if name.lower().endswith(PACKED) else zipfile.ZIP_DEFLATED
            try:
                with open(full, "rb") as f:
                    z.writestr(info, f.read())
                n += 1
            except FileNotFoundError:                   # deleted meanwhile
                continue
    with zipfile.ZipFile(path) as z:
        wrong = z.testzip()
    if wrong:
        raise zipfile.BadZipFile(f"the copy of {wrong} isn't sound")
    return n


def make_notes(notes: str, folder: str, now: float | None = None) -> str | None:
    """Copy the notes into the backups folder as a .zip, and delete the automatic ones that needn't be kept any more. The
    copy's path, or None if there are no notes or they're as they were."""
    files = files_in(notes)
    had = copies(folder, NOTES)
    if not files or had and _same(os.path.join(folder, had[-1]), files):
        return None
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(folder, NOTES_PART)
    try:
        zip_notes(notes, part)
        made = os.path.join(folder, time.strftime(f"notes-auto-{STAMP}.zip", time.localtime(now or time.time())))
        os.replace(part, made)
    except BaseException:
        if os.path.exists(part):
            os.remove(part)
        raise
    _tidy(folder, NOTES, LEAST_COPIES)
    return made


def make_in_background(path: str, folder: str, done, notes: str = "") -> threading.Thread:
    """make(), and make_notes() for the folder `notes`, in a thread: done(whether it worked, the copy's path or None, what
    went wrong or None)."""
    def work():
        try:
            made = make(path, folder)
            made = notes and make_notes(notes, folder) or made
        except Exception as e:  # noqa: BLE001  (the app logs it, and tries again later)
            done(False, None, e)
        else:
            done(True, made, None)
    t = threading.Thread(target=work, name="backup", daemon=True)
    t.start()
    return t
