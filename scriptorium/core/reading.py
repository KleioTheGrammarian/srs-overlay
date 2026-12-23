"""The reading log: how long you spent on each page of your texts, and its words once you'd read it. It's kept in cards.db
and goes nowhere else.

A Clock counts the time on one page, in the reader; the page counts as read when you turn on from it, if that was long
enough to have read it (enough()). ReadingLog keeps it, adds it up by the day, and lets you put it right."""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass

from scriptorium.core.scheduler import day_start_after, study_day

IDLE = 300          # seconds without touching the computer after which you're taken to have stopped reading
FASTEST = 250       # words a minute: a page turned sooner than this was only looked at
LEAST = 15          # seconds that any page takes, however few words are on it
WORTH = 20          # seconds on a page that aren't worth a line in the log if it wasn't read
DAY = 86400


def enough(words: int, seconds: float) -> bool:
    """Whether so many seconds are long enough to have read so many words."""
    return words > 0 and seconds >= max(LEAST, 60 * words / FASTEST)


class Clock:
    """How long you've been reading a page. It's told now and then whether you're reading just then."""

    def __init__(self, now: float):
        self.seconds = 0.0
        self._last, self._on = now, False

    def tell(self, now: float, reading: bool):
        """You're reading now, or you aren't: the time since it was last told counts if you were then too."""
        if self._on and reading:
            self.seconds += min(max(0.0, now - self._last), 60)     # (longer, and the computer was asleep)
        self._last, self._on = now, reading

    def start_again(self):
        """Another page, or this one's been counted."""
        self.seconds = 0.0


@dataclass
class Read:
    """A line of the log."""
    id: int
    at: float
    urn: str
    title: str
    place: str
    seconds: float
    words: int
    pages: int


@dataclass
class Day:
    """What was read in a day, or in a longer time."""
    seconds: float = 0.0
    words: int = 0
    pages: int = 0

    def add(self, seconds: float, words: int, pages: int):
        """Count this too."""
        self.seconds += seconds
        self.words += words
        self.pages += pages


class ReadingLog:
    """All of it. Adding to it doesn't count as a change to your cards (Store.version)."""

    def __init__(self, store):
        self.store = store
        self.db: sqlite3.Connection = store.db

    @property
    def on(self) -> bool:
        """Whether it's kept at all (Statistics → Reading)."""
        return self.store.setting("reading_log") == "1"

    def add(self, urn: str, title: str, place: str, seconds: float, words: int = 0, now: float | None = None) -> int:
        """You were on a page for so long, and read its words if there are any. A page you come back to on the same day
        goes on the line it has, until you've read it. The line's id."""
        now = time.time() if now is None else now
        last = self.db.execute("SELECT id FROM reading WHERE urn = ? AND place = ? AND pages = 0 AND at >= ? "
                               "ORDER BY at DESC LIMIT 1", (urn, place, day_start_after(now, 0))).fetchone()
        pages = int(words > 0)
        with self.db:
            if last:
                self.db.execute("UPDATE reading SET at = ?, seconds = seconds + ?, words = ?, pages = ? WHERE id = ?",
                                (now, seconds, words, pages, last[0]))
                return last[0]
            return self.db.execute("INSERT INTO reading (uid, at, urn, title, place, seconds, words, pages) "
                                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                   (secrets.token_hex(10), now, urn, title, place, seconds, words, pages)).lastrowid

    def more(self, its_id: int, seconds: float):
        """You stayed on a page for longer, after it was counted."""
        with self.db:
            self.db.execute("UPDATE reading SET seconds = seconds + ? WHERE id = ?", (seconds, its_id))

    def take_back(self, its_id: int) -> float:
        """A page wasn't finished after all: take its line out. How long you'd been on it."""
        row = self.db.execute("SELECT seconds FROM reading WHERE id = ?", (its_id,)).fetchone()
        self.remove([its_id])
        return row[0] if row else 0.0

    def texts(self) -> set[str]:
        """The texts you've read any page of."""
        return {u for u, in self.db.execute("SELECT DISTINCT urn FROM reading WHERE pages > 0")}

    def lines(self, since: float = 0.0, until: float | None = None) -> list[Read]:
        """What was read from one time to another, the latest first."""
        rows = self.db.execute("SELECT id, at, urn, title, place, seconds, words, pages FROM reading "
                               "WHERE at >= ? AND at < ? ORDER BY at DESC, id DESC",
                               (since, float("inf") if until is None else until))
        return [Read(*r) for r in rows]

    def change(self, its_id: int, minutes: float, words: int):
        """Put a line right: you read it for so many minutes, and so many words of it (none: you didn't finish the
        page)."""
        with self.db:
            self.db.execute("UPDATE reading SET seconds = ?, words = ?, pages = ? WHERE id = ?",
                            (max(0.0, minutes * 60), max(0, words), int(words > 0), its_id))

    def remove(self, ids: list[int]):
        """Take lines out of the log."""
        with self.db:
            self.db.executemany("DELETE FROM reading WHERE id = ?", [(i,) for i in ids])

    # ------------------------------------------------------------ added up
    def days(self, now: float, n: int) -> list[Day]:
        """What was read on each of the last n days, today last. (A day starts when a day of your cards does.)"""
        out = [Day() for _ in range(n)]
        today = study_day(now)
        for r in self.lines(day_start_after(now, 1 - n)):
            ago = (today - study_day(r.at)).days
            if 0 <= ago < n:
                out[n - 1 - ago].add(r.seconds, r.words, r.pages)
        return out

    def total(self, since: float = 0.0, until: float | None = None) -> Day:
        """What was read from one time to another."""
        out = Day()
        for r in self.lines(since, until):
            out.add(r.seconds, r.words, r.pages)
        return out

    def streak(self, now: float) -> int:
        """How many days in a row you've read something, up to today, or yesterday if you haven't today."""
        read = {study_day(at) for at, in self.db.execute("SELECT at FROM reading WHERE at < ?", (now + DAY,))}
        ago = 0 if study_day(now) in read else 1
        n = 0
        while study_day(day_start_after(now, -ago - n)) in read:
            n += 1
        return n


def duration(seconds: float) -> str:
    """A length of time, as the windows say it: "under a minute", "25 min", "1 h 10 min"."""
    minutes = int(seconds / 60 + 0.5)
    if minutes < 1:
        return "under a minute" if seconds else "0 min"
    hours, rest = divmod(minutes, 60)
    return " ".join(x for x in (f"{hours} h" if hours else "", f"{rest} min" if rest or not hours else "") if x)
