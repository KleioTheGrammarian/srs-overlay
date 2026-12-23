"""What you've finished reading: pages, books and whole texts, kept in cards.db with your other work.

It's kept as parts of a text, by the first and the last of their passages, as the pages themselves can start in other
places when the text is read again. settle() moves them then, to where the same passages are. A part that the new copy
doesn't have is `lost`: it's kept, and looked for again the next time."""
from __future__ import annotations

import sqlite3
import sys
import time
from collections.abc import Callable, Iterable

Span = tuple[int, int]                          # the first passage and the last, by their seq
WHOLE = (0, -1)                                 # as (seq, end_seq): the whole text, however long it is


def merged(spans) -> list[Span]:
    """The same parts, in order, with those that overlap or follow each other as one."""
    out: list[Span] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def covers(spans, first: int, last: int) -> bool:
    """Whether everything from one passage to another is in these parts (from merged())."""
    return any(a <= first and last <= b for a, b in spans)


def percent(share: float) -> str:
    """A share as it's shown: "35%", but never 0% of something begun, or 100% of something with some left."""
    return f"{max(1, min(99, round(100 * share)))}%" if 0 < share < 1 else f"{100 * share:.0f}%"


class Finished:
    """All of it. Marking something doesn't count as a change to your cards (Store.version)."""

    def __init__(self, store):
        self.db: sqlite3.Connection = store.db

    def texts(self) -> set[str]:
        """The texts you've finished something of."""
        return {u for u, in self.db.execute("SELECT DISTINCT urn FROM finished WHERE lost = 0")}

    def spans(self, urn: str, size: int) -> list[Span]:
        """The parts of a text you've finished, for a text of so many passages."""
        rows = self.db.execute("SELECT seq, end_seq FROM finished WHERE urn = ? AND lost = 0", (urn,)).fetchall()
        return merged((0, size - 1) if tuple(r) == WHOLE else (r[0], min(r[1], size - 1)) for r in rows)

    def is_whole(self, urn: str, size: int) -> bool:
        """Whether you've finished all of a text."""
        return size > 0 and covers(self.spans(urn, size), 0, size - 1)

    def when(self, urn: str, first: int, last: int) -> float:
        """When the last of these passages was marked, for a part that's finished."""
        rows = self.db.execute("SELECT seq, end_seq, at FROM finished WHERE urn = ? AND lost = 0", (urn,))
        return max((at for a, b, at in rows if (a, b) == WHOLE or a <= last and b >= first), default=0.0)

    def mark(self, work: dict, passages, first: int, last: int, now: float | None = None) -> bool:
        """You've finished everything from one passage of a text to another (a work from Library.works, and its
        passages). False if it was marked already."""
        urn, size = work["urn"], len(passages)
        if covers(self.spans(urn, size), first, last):
            return False
        whole = first == 0 and last == size - 1
        with self.db:
            if whole:                       # (the pages it's made up of keep the days you finished them)
                first, last = WHOLE
            self.db.execute("INSERT INTO finished (urn, seq, end_seq, cite, end_cite, copy, at) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (urn, first, last, passages[first][1] or "", passages[last][1] or "",
                             work.get("imported") or 0.0, time.time() if now is None else now))
        return True

    def unmark(self, work: dict, passages, first: int, last: int):
        """You haven't finished these after all: what's before them and after them stays marked."""
        urn, size = work["urn"], len(passages)
        rows = self.db.execute("SELECT id, seq, end_seq, at FROM finished WHERE urn = ? AND lost = 0", (urn,)).fetchall()
        copy = work.get("imported") or 0.0
        with self.db:
            for its_id, a, b, at in rows:
                a, b = (0, size - 1) if (a, b) == WHOLE else (a, b)
                if b < first or a > last:
                    continue
                self.db.execute("DELETE FROM finished WHERE id = ?", (its_id,))
                for lo, hi in ((a, first - 1), (last + 1, min(b, size - 1))):
                    if lo <= hi:
                        self.db.execute("INSERT INTO finished (urn, seq, end_seq, cite, end_cite, copy, at) "
                                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                                        (urn, lo, hi, passages[lo][1] or "", passages[hi][1] or "", copy, at))

    def shares(self, library, urn: str, of: list[Span]) -> list[float]:
        """How much of each of these parts of a text you've finished, from 0 to 1, by its letters."""
        sizes = library.sizes(urn)
        done = [False] * len(sizes)
        for a, b in self.spans(urn, len(sizes)):
            done[a:b + 1] = [True] * (b + 1 - a)
        out = []
        for a, b in of:
            total = sum(sizes[a:b + 1])
            read = sum(n for n, d in zip(sizes[a:b + 1], done[a:b + 1]) if d)
            out.append(read / total if total else float(all(done[a:b + 1])))
        return out

    def share(self, library, urn: str) -> float:
        """How much of a text you've finished, from 0 to 1."""
        return self.shares(library, urn, [(0, sys.maxsize)])[0]

    # ------------------------------------------------------------ texts that were read again
    def settle(self, library, moved: dict[str, Callable[[int, int], tuple[int, int] | None]] | None = None,
               but: Iterable[str] = ()):
        """Move what's marked in every text whose copy isn't the one it was marked in to where the same passages are in
        the copy there is now. `moved` says where they went, where that's known; otherwise it goes by their numbers.
        `but` are texts to leave for next time."""
        copies = {w["urn"]: w["imported"] or 0.0 for w in library.works()}
        stale = [r for r in self.db.execute("SELECT * FROM finished")
                 if r["urn"] in copies and copies[r["urn"]] != r["copy"] and r["urn"] not in but]
        cites: dict[str, list[str]] = {}
        done = []
        for r in stale:
            urn, a, b, its = r["urn"], r["seq"], r["end_seq"], []
            if (a, b) != WHOLE:
                if urn not in cites:
                    cites[urn] = library.cites(urn)
                now, its = (moved or {}).get(urn), cites[urn]
                if now is not None and not r["lost"]:
                    there = [at[0] for k in range(a, b + 1) if (at := now(k, 0))]
                    a, b = (min(there), max(there)) if there else (-1, -1)
                elif not (b < len(its) and (its[a], its[b]) == (r["cite"], r["end_cite"])):
                    a = next((k for k, c in enumerate(its) if c and c == r["cite"]), -1)
                    b = next((k for k in range(len(its) - 1, -1, -1) if its[k] and its[k] == r["end_cite"]), -1)
            lost = (a, b) != WHOLE and not 0 <= a <= b < len(its)
            if lost:                                        # (its numbers are kept, for a copy that has them)
                a, b = r["seq"], r["end_seq"]
            done.append((a, b, copies[urn], int(lost), r["id"]))
        with self.db:
            self.db.executemany("UPDATE finished SET seq = ?, end_seq = ?, copy = ?, lost = ? WHERE id = ?", done)
