"""Your own translations of sentences from your texts: what you write on the Practice page's Sentences tab, kept in
cards.db with your other work. Each has the sentence as a saved quote is kept (quotes.py), so it stays as it was when
its text is read again or removed, and can be opened there."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass

from scriptorium.texts.quotes import COLUMNS, Excerpt, Quote, from_row, to_row


@dataclass
class MyTranslation:
    """A sentence, what you made of it, and when you last changed that."""
    id: int
    quote: Quote
    mine: str
    changed: float


class MyTranslations:
    """All of them. Saving one doesn't count as a change to your cards (Store.version)."""

    def __init__(self, store):
        self.db: sqlite3.Connection = store.db

    def all(self) -> list[MyTranslation]:
        """Every one, the one changed last first."""
        return [self._from(r) for r in self.db.execute("SELECT * FROM my_translations ORDER BY changed DESC, id DESC")]

    @staticmethod
    def _from(r) -> MyTranslation:
        return MyTranslation(r["id"], from_row(r), r["mine"], r["changed"])

    def count(self) -> int:
        """How many there are."""
        return self.db.execute("SELECT count(*) FROM my_translations").fetchone()[0]

    def of(self, urn: str, text: str, cite: str) -> MyTranslation | None:
        """Yours of this sentence, if you've translated it."""
        r = self.db.execute("SELECT * FROM my_translations WHERE urn = ? AND text = ? AND cite = ?",
                            (urn, text, cite)).fetchone()
        return self._from(r) if r else None

    def places(self) -> set[tuple[str, int, int]]:
        """Where those you've translated start: (their text, passage's seq, letter)."""
        rows = self.db.execute("SELECT urn, seq, start FROM my_translations")
        return {(r["urn"], r["seq"], r["start"]) for r in rows}

    def save(self, quote: Quote, mine: str, now: float | None = None) -> MyTranslation | None:
        """Keep what you made of a sentence, in place of what you'd made of it before. Nothing typed: it's removed."""
        mine, now = mine.strip(), time.time() if now is None else now
        have = self.of(quote.urn, quote.text, quote.cite)
        if not mine:
            if have:
                self.remove(have.id)
            return None
        with self.db:
            if have is None:
                part = Excerpt(quote.text, quote.words, quote.cite, quote.verse, quote.start, quote.end, quote.opening)
                self.db.execute(f"INSERT INTO my_translations ({', '.join(COLUMNS)}, mine, changed) "
                                f"VALUES ({', '.join('?' * (len(COLUMNS) + 2))})",
                                (*to_row({**quote.work, "urn": quote.urn}, part, now), mine, now))
            elif have.mine != mine:
                self.db.execute("UPDATE my_translations SET mine = ?, changed = ? WHERE id = ?", (mine, now, have.id))
        return self.of(quote.urn, quote.text, quote.cite)

    def remove(self, its_id: int):
        """Delete one."""
        with self.db:
            self.db.execute("DELETE FROM my_translations WHERE id = ?", (its_id,))
