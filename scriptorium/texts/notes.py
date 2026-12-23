"""Your highlights and notes in the texts: some words of a text in one of four colours, with or without something you
wrote about them. They're kept in cards.db with your other work.

What's highlighted is kept as a saved quote is (quotes.py), so it can be listed and searched when the text has been
removed, and with what's around it (anchors.py), so it stays on the same words when the text is read again: settle() sees
to that, whenever the library's copy of a text isn't the one its notes were last placed in. Words that aren't in the new
copy leave their note `lost`: it's kept, and looked for again the next time."""
from __future__ import annotations

import secrets
import sqlite3
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from scriptorium.lang.languages import bare
from scriptorium.texts import anchors, quotes
from scriptorium.texts.anchors import Anchor, Letters, Place
from scriptorium.texts.quotes import Excerpt, Quote, excerpt, from_row, to_row

COLORS = {"yellow": "Yellow", "green": "Green", "blue": "Blue", "pink": "Pink"}    # as they're kept, and as they're named
FIRST = "yellow"
Now = Callable[[int, int], "tuple[int, int] | None"]        # where a place of the old copy is now (texts/moves.py)


@dataclass
class Note:
    """Some highlighted words, and what you wrote about them, if anything."""
    id: int
    uid: str                # its id for good, the same in every copy of cards.db (`id` is this file's)
    quote: Quote            # the words, and where they are: as Quote has it
    color: str
    text: str               # what you wrote
    changed: float
    anchor: Anchor
    copy: float             # when the copy of the text it's placed in was imported
    lost: bool              # that copy doesn't have the words

    @property
    def urn(self) -> str:
        """The text it's in."""
        return self.quote.urn


class Notes:
    """All of them. Making or changing one doesn't count as a change to your cards (Store.version)."""

    def __init__(self, store):
        self.db: sqlite3.Connection = store.db

    @staticmethod
    def _from(r) -> Note:
        return Note(r["id"], r["uid"], from_row(r), r["color"], r["note"], r["changed"],
                    Anchor(r["raw"], r["before"], r["after"]), r["copy"], bool(r["lost"]))

    def all(self) -> list[Note]:
        """Every note, the latest first."""
        return [self._from(r) for r in self.db.execute("SELECT * FROM notes ORDER BY created DESC, id DESC")]

    def of(self, urn: str) -> list[Note]:
        """Those in one text, in the order of the text."""
        return [self._from(r) for r in self.db.execute(
            "SELECT * FROM notes WHERE urn = ? ORDER BY seq, start, id", (urn,))]

    def get(self, its_id: int) -> Note | None:
        """One of them."""
        r = self.db.execute("SELECT * FROM notes WHERE id = ?", (its_id,)).fetchone()
        return self._from(r) if r else None

    def add(self, work: dict, passages, part: Excerpt, color: str = FIRST, text: str = "",
            now: float | None = None) -> Note:
        """Highlight part of a text (a work from Library.works, and its passages). The same words again get the new
        colour, and keep what you wrote."""
        now = time.time() if now is None else now
        urn, copy = work["urn"], work.get("imported") or 0.0
        have = self.db.execute("SELECT id FROM notes WHERE urn = ? AND seq = ? AND start = ? AND end_seq = ? AND stop = ? "
                               "AND lost = 0", (urn, *part.start, *part.end)).fetchone()
        if have:
            return self.change(have[0], color=color, text=text or None, now=now)
        its = anchors.anchor(passages, *_places(passages, part))
        names = (*quotes.COLUMNS, "uid", "color", "note", "changed", "raw", "before", "after", "copy")
        with self.db:
            new = self.db.execute(
                f"INSERT INTO notes ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
                (*to_row(work, part, now), secrets.token_hex(10), color, text.strip(), now, its.words, its.before, its.after,
                 copy)).lastrowid
        return self.get(new)

    def change(self, its_id: int, color: str | None = None, text: str | None = None, now: float | None = None
               ) -> Note | None:
        """Give one another colour, or put something else in it; None leaves that as it is."""
        note = self.get(its_id)
        if note is None:
            return None
        new = (note.color if color is None else color, note.text if text is None else text.strip())
        if new != (note.color, note.text):
            with self.db:
                self.db.execute("UPDATE notes SET color = ?, note = ?, changed = ? WHERE id = ?",
                                (*new, time.time() if now is None else now, its_id))
        return self.get(its_id)

    def remove(self, its_id: int):
        """Take a highlight away, with what you wrote."""
        with self.db:
            self.db.execute("DELETE FROM notes WHERE id = ?", (its_id,))

    # ------------------------------------------------------------ texts that were read again
    def settle(self, library, moved: dict[str, Now] | None = None, but: Iterable[str] = ()) -> int:
        """Put the notes of every text whose copy isn't the one they were placed in on the same words of the copy there
        is now; how many were looked at. `moved` says where the passages of a text went, where that's known, and `but`
        which texts to leave for next time."""
        copies = {w["urn"]: w["imported"] or 0.0 for w in library.works()}
        stale = {urn for urn, copy in self.db.execute("SELECT DISTINCT urn, copy FROM notes")
                 if urn in copies and copies[urn] != copy and urn not in but}
        return sum(self._place(library, urn, copies[urn], (moved or {}).get(urn)) for urn in stale)

    def _place(self, library, urn: str, copy: float, now: Now | None) -> int:
        passages, sections = library.passages(urn), library.sections(urn)
        letters, lemmas, rows = None, library.lemmas(), []
        notes = [n for n in self.of(urn) if n.copy != copy]
        for note in notes:
            first, last = note.quote.start, note.quote.end
            if now is not None:
                first, last = now(*first), now(*last)
            if first is None or last is None or not anchors.still_there(note.anchor, passages, first, last):
                letters = letters or Letters(passages)
                near = first or now and _nearest(now, note.quote.start[0])
                ends = anchors.find(note.anchor, passages, near, letters)
                if ends is None:
                    rows.append(("UPDATE notes SET copy = ?, lost = 1 WHERE id = ?", (copy, note.id)))
                    continue
                first, last = ends
            part = part_of(passages, sections, first, last, lemmas)
            its = anchors.anchor(passages, first, last)
            row = dict(zip(quotes.COLUMNS, to_row({**note.quote.work, "urn": urn}, part, note.quote.created)))
            row |= {"raw": its.words, "before": its.before, "after": its.after, "copy": copy, "lost": 0}
            rows.append((f"UPDATE notes SET {', '.join(f'{k} = ?' for k in row)} WHERE id = ?", (*row.values(), note.id)))
        with self.db:
            for sql, args in rows:
                self.db.execute(sql, args)
        return len(notes)


def _places(passages, part: Excerpt) -> tuple[Place, Place]:
    """Where a part of a text is, by the numbers of its passages in the list instead of their own."""
    at = {p[0]: i for i, p in enumerate(passages)}
    return (at[part.start[0]], part.start[1]), (at[part.end[0]], part.end[1])


def _nearest(now: Now, passage: int) -> Place | None:
    """Where the passages just before one that's gone are now."""
    return next((at for k in range(passage - 1, max(-1, passage - 50), -1) if (at := now(k, 0))), None)


def part_of(passages, sections: dict, first: Place, last: Place, lemmas: dict) -> Excerpt:
    """The part of a text from one place to another, with the headwords its words have in the library."""
    words = [(k, s, e, lemmas.get(lid, ("",))[0] or passages[k][3][s:e])
             for k in range(first[0], last[0] + 1) for s, e, lid, _ in passages[k][4]
             if (k, s) >= first and (k, e) <= last]
    return excerpt(passages, sections, first, last, words)


def topmost(notes: Iterable[Note]) -> list[Note]:
    """Notes that share a word, in the order they show in: the shortest is on top of the rest, and the latest of two
    that are as long."""
    def size(note):
        (i, a), (j, b) = note.quote.start, note.quote.end
        return j - i, b - a if i == j else 0
    return sorted(notes, key=lambda n: (size(n), -n.quote.created, -n.id))


def at(notes: Iterable[Note], seq: int, letter: int) -> Note | None:
    """The note on a letter of a text, by its passage's seq: the one that shows, if there's more than one."""
    return next(iter(topmost(n for n in notes if not n.lost and n.quote.start <= (seq, letter) < n.quote.end)), None)


# ---------------------------------------------------------------- search and filters

def matches(note: Note, text: str) -> bool:
    """Whether every word of a search is in a note, whatever the accents and capitals: in what you wrote, or in what's
    highlighted and where it's from, as quotes.matches() has it."""
    mine = " ".join(bare(w) for w in note.text.split())
    return all(b in mine or quotes.matches(note.quote, b) for b in quotes.wanted(text))


def narrow(notes: Iterable[Note], text: str = "", lang: str = "all", urn: str = "", color: str = "",
           written: bool | None = None) -> list[Note]:
    """The notes that pass every filter that's set: a search, a language, a text, a colour, and whether there's something
    written in them."""
    return [n for n in notes if lang in ("all", n.quote.lang) and urn in ("", n.urn) and color in ("", n.color)
            and written in (None, bool(n.text)) and matches(n, text)]
