"""Texts of your own, as you typed or pasted them, kept in cards.db with your other work: unlike the rest of the
library, they can't be downloaded again. What the importer makes of one is in library.db, like any other text's
(importing/plain.py reads it, tools/build_library.py --own puts it in)."""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict, dataclass

from scriptorium.lang.languages import LANGUAGES, lang_of_urn

SOURCE = "own"                  # what works.source says of them


def is_own(urn: str | None) -> bool:
    """Whether a text is one of yours, by its name."""
    return f":{SOURCE}." in (urn or "")


def new_urn(lang: str, taken=()) -> str:
    """A name for a new text, by the time, and none of those taken."""
    n = int(time.time() * 1000)
    while (urn := f"urn:cts:{LANGUAGES[lang].namespace}:{SOURCE}.t{n:x}") in taken:
        n += 1
    return urn


@dataclass(frozen=True)
class OwnText:
    """A text of yours."""
    urn: str                    # urn:cts:latinLit:own.t18f3a2b9c0: the language is told from it, as from any text's
    author: str
    title: str
    text: str                   # just as it was pasted
    verse: bool

    @property
    def lang(self) -> str:
        """The code of the language it's in."""
        return lang_of_urn(self.urn)


class OwnTexts:
    """All your own texts, in the card file."""

    def __init__(self, store):
        self.db: sqlite3.Connection = store.db

    def _rows(self, where: str = "", args: tuple = ()) -> list[OwnText]:
        return [OwnText(*r[:4], bool(r[4])) for r in self.db.execute(
            f"SELECT urn, author, title, text, verse FROM own_texts {where} ORDER BY created", args)]

    def all(self) -> list[OwnText]:
        """Every text of yours, the oldest first."""
        return self._rows()

    def changed(self) -> dict[str, float]:
        """When each of them was last changed: {urn: when}."""
        return dict(self.db.execute("SELECT urn, changed FROM own_texts"))

    def get(self, urn: str) -> OwnText | None:
        """One by its urn, or None if there's no such one."""
        return next(iter(self._rows("WHERE urn=?", (urn,))), None)

    def save(self, lang: str, author: str, title: str, text: str, verse: bool, urn: str | None = None) -> OwnText:
        """Keep a new text, or with its urn, a changed one. One that's now in another language gets another name, and what
        you've kept about it goes along."""
        now, was = time.time(), None
        if urn is None or lang_of_urn(urn) != lang:
            was, urn = urn, new_urn(lang, self.changed())
        own = OwnText(urn, author.strip(), title.strip(), text, verse)
        with self.db:
            self.db.execute("""INSERT INTO own_texts (urn, author, title, text, verse, created, changed)
                VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (urn) DO UPDATE SET author=excluded.author,
                title=excluded.title, text=excluded.text, verse=excluded.verse, changed=excluded.changed""",
                            (own.urn, own.author, own.title, own.text, int(verse), now, now))
            if was:
                self._follow(was, own.urn)
        return own

    def _follow(self, was: str, now: str):
        """A text has another name: so have your highlights and notes in it, your quotes and the rest. (Notes and the
        reading log go by an id of their own as well, which gets new too, as two computers in step take what has the same
        one for the same.) The headwords and parses you chose were the other language's, so they go."""
        self.db.execute("DELETE FROM own_texts WHERE urn = ?", (was,))
        for table in ("notes", "reading"):
            self.db.execute(f"UPDATE {table} SET urn = ?, uid = lower(hex(randomblob(10))) WHERE urn = ?", (now, was))
        for table in ("quotes", "my_translations", "finished", "pasted_editions"):
            self.db.execute(f"UPDATE {table} SET urn = ? WHERE urn = ?", (now, was))
        for table in ("lemma_fixes", "parse_fixes"):
            self.db.execute(f"DELETE FROM {table} WHERE urn = ?", (was,))
        for key in ("mnemotype_places", "my_reading_sets", "compare_picked"):          # (JSON with names of texts in it)
            self.db.execute("UPDATE settings SET value = replace(value, ?, ?) WHERE key = ?", (was, now, key))

    def remove(self, urn: str):
        """Forget a text for good."""
        with self.db:
            self.db.execute("DELETE FROM own_texts WHERE urn=?", (urn,))


def dump(texts: list[OwnText]) -> str:
    """Texts for the importer, which has no business in the card file: JSON."""
    return json.dumps([asdict(t) for t in texts], ensure_ascii=False)


def load(data: str) -> list[OwnText]:
    """The texts dump() wrote down."""
    return [OwnText(**t) for t in json.loads(data)]
