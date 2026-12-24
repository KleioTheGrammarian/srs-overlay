"""What you've read on manuscript pages, as you typed it, in the card file. A page can have several texts on it, so it's kept
for a text's page. (What a cutout says is kept with the cutout: texts/cutouts.py.)"""
from __future__ import annotations

import sqlite3
import time


class PageReadings:
    """Yours. page: the text, the library's list of the manuscript's pages, and the page's id in that."""

    def __init__(self, store):
        self.db: sqlite3.Connection = store.db

    def get(self, page: tuple[str, str, str]) -> str:
        """What you typed for a page, or ""."""
        row = self.db.execute("SELECT text FROM page_readings WHERE urn=? AND manifest=? AND canvas=?", page).fetchone()
        return row[0] if row else ""

    def all(self) -> list[tuple[tuple[str, str, str], str]]:
        """[(the page, what you typed)], the latest first."""
        rows = self.db.execute("SELECT urn, manifest, canvas, text FROM page_readings ORDER BY changed DESC").fetchall()
        return [((r[0], r[1], r[2]), r[3]) for r in rows]

    def keep(self, page: tuple[str, str, str], text: str):
        """Keep it. With nothing in it, the page has none."""
        with self.db:
            if text.strip():
                self.db.execute("INSERT OR REPLACE INTO page_readings (urn, manifest, canvas, text, changed) "
                                "VALUES (?, ?, ?, ?, ?)", (*page, text.strip(), time.time()))
            else:
                self.db.execute("DELETE FROM page_readings WHERE urn=? AND manifest=? AND canvas=?", page)
