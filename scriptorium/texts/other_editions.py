"""The editions of a text there are to compare it with (ui/compare_window.py): those the collections have besides the one
in the catalog (resources/editions/others.tsv, made by maintenance/list_editions.py), and those you've pasted, which are
kept with your cards."""
from __future__ import annotations

import os
import sqlite3
import time
from functools import lru_cache
from typing import NamedTuple

from scriptorium import paths

PATH = os.path.join(paths.RESOURCES, "editions", "others.tsv")


class Listed(NamedTuple):
    """One in the collections. file: its name there, "tlg0085.tlg005.1st1K-grc1". source: which of importing's SOURCES."""
    file: str
    source: str
    size: int

    @property
    def key(self) -> str:
        """What it's remembered by."""
        return self.file


class Pasted(NamedTuple):
    """One you've pasted. name: whose it is, as you called it."""
    id: int
    urn: str
    name: str
    text: str

    @property
    def key(self) -> str:
        """What it's remembered by."""
        return f"pasted:{self.id}"


@lru_cache(maxsize=1)
def _the_list() -> dict[str, list[Listed]]:
    out: dict[str, list[Listed]] = {}
    try:
        with open(PATH, encoding="utf-8") as f:
            for row in f:
                if not row.startswith("#"):
                    file, source, size = row.rstrip("\n").split("\t")
                    out.setdefault(file.rsplit(".", 1)[0], []).append(Listed(file, source, int(size)))
    except OSError:
        pass
    return out


def listed(urn: str, edition: str = "") -> list[Listed]:
    """The collections' other editions of a text, without the one you have."""
    return [e for e in _the_list().get(urn.split(":")[-1], ()) if e.file != edition.split(":")[-1]]


class PastedEditions:
    """Those you've pasted, in the card file."""

    def __init__(self, store):
        self.db: sqlite3.Connection = store.db

    def of(self, urn: str) -> list[Pasted]:
        """A text's, the oldest first."""
        return [Pasted(*r) for r in self.db.execute(
            "SELECT id, urn, name, text FROM pasted_editions WHERE urn=? ORDER BY id", (urn,))]

    def add(self, urn: str, name: str, text: str) -> Pasted:
        """Keep one."""
        with self.db:
            c = self.db.execute("INSERT INTO pasted_editions (urn, name, text, created) VALUES (?, ?, ?, ?)",
                                (urn, name.strip(), text, time.time()))
        return Pasted(c.lastrowid, urn, name.strip(), text)

    def remove(self, id_: int):
        """Forget one for good."""
        with self.db:
            self.db.execute("DELETE FROM pasted_editions WHERE id=?", (id_,))
