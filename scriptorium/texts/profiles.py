"""Which words every text of the catalog has, and how often: enough to tell how much of one you'd know before it's in your
library.

They come with the program, a file for each language (resources/profiles; the README there has the format), made by
maintenance/make_profiles.py. A text's words are counted in a sample of at most some 8,000 running words, taken from all
over it or, for some, from its beginning, and they're counted as the reader counts them: by headword, without names, or
words no dictionary has (core/vocab.py)."""
from __future__ import annotations

import os
import sqlite3
import zlib
from array import array
from typing import NamedTuple

from scriptorium import paths
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.texts.library import both_names

FOLDER = os.path.join(paths.RESOURCES, "profiles")
SAMPLE = 8000           # how many words of a text are read, at most
FAR = 0xFFFF            # the furthest one number can be from the last; what's further has a stop on the way
SCHEMA = """
CREATE TABLE words (id INTEGER PRIMARY KEY, unit TEXT, texts INTEGER);
CREATE TABLE texts (urn TEXT PRIMARY KEY, author TEXT, title TEXT, author_grc TEXT, title_grc TEXT, source TEXT,
                    words INTEGER, sample INTEGER, grade_info TEXT, ids BLOB, times BLOB)"""


class Listed(NamedTuple):
    """A text of the list: its names, about how many words it has, how many of the sample's are counted, and what its level
    is worked out from (lang/grade.py)."""
    urn: str
    author: str
    title: str
    author_grc: str
    title_grc: str
    source: str
    words: int
    sample: int
    grade_info: str | None

    def names(self) -> tuple[str, str]:
        """(author, title) as shown: Greek first, English in brackets."""
        return both_names(self.author_grc, self.author), both_names(self.title_grc, self.title)


def pack(times: dict[int, int]) -> tuple[bytes, bytes]:
    """{a word's number: how often it comes}, as the file has it."""
    steps, counts, last = array("H"), array("H"), 0
    for i in sorted(times):
        while i - last > FAR:
            steps.append(FAR)
            counts.append(0)
            last += FAR
        steps.append(i - last)
        counts.append(min(times[i], FAR))
        last = i
    return tuple(zlib.compress(_little(x).tobytes(), 9) for x in (steps, counts))


def unpack(ids: bytes, times: bytes) -> tuple[list[int], array]:
    """(the numbers of a text's words, how often each comes), from what pack() made of them."""
    steps, counts = array("H"), array("H")
    steps.frombytes(zlib.decompress(ids))
    counts.frombytes(zlib.decompress(times))
    out, at = [], 0
    for step in _little(steps):
        at += step
        out.append(at)
    return out, _little(counts)


def _little(numbers: array) -> array:
    """The same with its bytes the other way round on a computer that has them so: the file has the small one first."""
    if array("H", [1]).tobytes() != b"\x01\x00":
        numbers = array("H", numbers)
        numbers.byteswap()
    return numbers


class Profiles:
    """A language's list. Reading all of it takes a moment, so it's for the background; there's no harm in several threads
    each having their own. Without its file, there are no texts in it."""

    def __init__(self, lang: str, folder: str = ""):
        self.path = os.path.join(folder or FOLDER, f"{LANG_NAMES[lang].lower()}.db")
        self.db = None
        if os.path.exists(self.path):
            # (it's never written, and may be where nothing can be: beside the program)
            self.db = sqlite3.connect(f"file:{_as_uri(self.path)}?mode=ro&immutable=1", uri=True, check_same_thread=False)

    def close(self):
        """Close the file."""
        if self.db is not None:
            self.db.close()
            self.db = None

    def texts(self) -> list[Listed]:
        """Every text in the list."""
        if self.db is None:
            return []
        return [Listed(*r) for r in self.db.execute(f"SELECT {', '.join(Listed._fields)} FROM texts")]

    def text(self, urn: str) -> Listed | None:
        """One of them."""
        row = self.db.execute(f"SELECT {', '.join(Listed._fields)} FROM texts WHERE urn = ?",
                              (urn,)).fetchone() if self.db is not None else None
        return Listed(*row) if row else None

    def by_level(self, levels: dict[str, int]) -> bytearray:
        """How well you know each word of the list, 0 to 4, by its number: `levels` is {the word, as Vocab.levels has it:
        how well}."""
        n = self.db.execute("SELECT MAX(id) FROM words").fetchone()[0] if self.db is not None else None
        out = bytearray((n or 0) + 1)
        if n:
            for i, unit in self.db.execute("SELECT id, unit FROM words"):
                out[i] = levels.get(unit, 0)
        return out

    def counts(self, urn: str) -> tuple[list[int], array]:
        """(the numbers of the words in a text's sample, how often each comes)."""
        row = self.db.execute("SELECT ids, times FROM texts WHERE urn = ?",
                              (urn,)).fetchone() if self.db is not None else None
        return unpack(*row) if row else ([], array("H"))

    def words(self, urn: str) -> dict[str, int]:
        """{a word, as Vocab counts it: how often it comes} in a text's sample."""
        ids, times = self.counts(urn)
        names = dict(self.db.execute("SELECT id, unit FROM words")) if ids else {}
        return {names[i]: n for i, n in zip(ids, times) if n}


def names_of(urn: str) -> dict | None:
    """What a text of the catalog's is called and where it's from, as Library.works() has it, if it's in the list."""
    its = Profiles(lang_of_urn(urn))
    try:
        t = its.text(urn)
    finally:
        its.close()
    return t and {"urn": urn, "author": t.author, "title": t.title, "author_grc": t.author_grc, "title_grc": t.title_grc,
                  "source": t.source}


def _as_uri(path: str) -> str:
    """A path as it goes in a "file:" address."""
    return os.path.abspath(path).replace("\\", "/").replace("%", "%25").replace("?", "%3f").replace("#", "%23")


def write(path: str, texts: list[tuple[Listed, dict[str, int]]]):
    """Make a language's file from its texts and the words of each: {a word: how often it comes}."""
    total, found_in = {}, {}
    for _, words in texts:
        for unit, n in words.items():
            total[unit] = total.get(unit, 0) + n
            found_in[unit] = found_in.get(unit, 0) + 1
    ids = {unit: i for i, unit in enumerate(sorted(total, key=lambda u: (-total[u], u)))}   # the commonest first
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.execute("PRAGMA page_size = 1024")
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO words VALUES (?, ?, ?)", [(i, unit, found_in[unit]) for unit, i in ids.items()])
    db.executemany(f"INSERT INTO texts VALUES ({', '.join('?' * 11)})", [
        (*t, *pack({ids[unit]: n for unit, n in words.items()})) for t, words in sorted(texts, key=lambda x: x[0].urn)])
    db.commit()
    db.execute("VACUUM")
    db.close()
