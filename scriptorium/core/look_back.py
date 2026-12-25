"""A look back at a week: the words you learned, what slipped, and what you read and marked. It's worked out from your
cards' history, the reading log and your notes; nothing is kept for it."""
from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field

from scriptorium.core.reading import Day, ReadingLog
from scriptorium.core.scheduler import PASS, day_start_after, study_day

DAYS = 7


def week(now: float, back: int = 0) -> tuple[float, float]:
    """When the last seven days began and end, today included; with `back`, so many weeks before those."""
    return day_start_after(now, 1 - DAYS * (back + 1)), day_start_after(now, 1 - DAYS * back)


@dataclass
class Slip:
    """A card you knew and then didn't."""
    card: int
    front: str
    back: str
    times: int
    learning: bool              # it hasn't been passed again yet


@dataclass
class Week:
    """What was done from one time to another."""
    learned: list[tuple[int, str, str]] = field(default_factory=list)      # (a card, its front, its back), the first first
    slipped: list[Slip] = field(default_factory=list)                      # the most often first
    answered: int = 0
    read: Day = field(default_factory=Day)
    texts: list[tuple[str, Day]] = field(default_factory=list)             # each text read in, the most time first
    notes: int = 0


def look_back(store, since: float, until: float, unit_of: Callable[[int], str] = lambda card: "") -> Week:
    """What you did from one time to another. `unit_of` tells the word a card teaches ("": it stands for itself), so a
    word with two cards is learned once: the first time one of them is passed."""
    out, q = Week(), store.db.execute
    first: dict[str, tuple[float, int]] = {}
    for card, ts in q("SELECT r.card_id, MIN(r.ts) FROM reviews r JOIN cards c ON c.id = r.card_id WHERE r.rating >= ? "
                      "AND r.marked = 0 AND c.kind = 'word' GROUP BY r.card_id", (PASS,)):
        unit = unit_of(card) or f"card {card}"
        first[unit] = min(first.get(unit, (float("inf"), 0)), (ts, card))
    sides = {i: (front, back) for i, front, back in q("SELECT id, front, back FROM cards")}
    out.learned = [(card, *sides[card]) for ts, card in sorted(first.values()) if since <= ts < until]
    for card, times, state in q(
            "SELECT r.card_id, COUNT(*), c.state FROM reviews r JOIN cards c ON c.id = r.card_id WHERE r.rating < ? AND "
            "r.prev_state = 'review' AND r.ts >= ? AND r.ts < ? GROUP BY r.card_id ORDER BY COUNT(*) DESC, MAX(r.ts) DESC",
            (PASS, since, until)):
        out.slipped.append(Slip(card, *sides[card], times, state != "review"))
    out.answered = q("SELECT COUNT(*) FROM reviews WHERE marked = 0 AND ts >= ? AND ts < ?", (since, until)).fetchone()[0]
    out.answered += q("SELECT COALESCE(SUM(answers), 0) FROM past_days WHERE day >= ? AND day < ?",        # (of deleted cards)
                      (study_day(since).isoformat(), study_day(until).isoformat())).fetchone()[0]
    texts: dict[str, tuple[str, Day]] = {}
    for r in ReadingLog(store).lines(since, until):
        out.read.add(r.seconds, r.words, r.pages)
        texts.setdefault(r.urn, (r.title, Day()))[1].add(r.seconds, r.words, r.pages)
    out.texts = sorted(texts.values(), key=lambda its: -its[1].seconds)
    out.notes = q("SELECT COUNT(*) FROM notes WHERE created >= ? AND created < ?", (since, until)).fetchone()[0]
    return out


def finished_between(library, finished, since: float, until: float) -> list[str]:
    """The names of the texts you finished from one time to another, and of the books of those you haven't finished
    all of: ["Apology", "Iliad 1"]."""
    out = []
    for urn in finished.texts():
        work = library.work(urn)
        if work is None:
            continue
        whole = finished.is_whole(urn, len(library.sizes(urn)))
        parts = {"": (0, sys.maxsize)} if whole else library.part_spans(urn)
        shares = [1.0] if whole else finished.shares(library, urn, list(parts.values()))
        out += [f"{work['title']} {name}".strip() for (name, span), share in zip(parts.items(), shares)
                if share == 1 and since <= finished.when(urn, *span) < until]
    return sorted(out)
