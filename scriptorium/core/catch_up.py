"""Catching up after a break. When far more cards are waiting than you usually do in a day, only so many come up each
day, until none are left over. It's a limit and nothing else: no card's schedule changes, so stopping it puts everything
back as it was. The store keeps to it (Store.due_cards), and ui/catch_up_dialog.py offers it.

The cards waiting longest come first, as always. Other orders were tried on a made-up learner back from 2 weeks to 3
months away: whichever came first, as many cards were known in the end, and starting with the ones likeliest to be
forgotten, or slipping fastest, took 3 to 13 days longer."""
from __future__ import annotations

import heapq
import json
import random
from dataclasses import asdict, dataclass

from scriptorium.core import scheduler
from scriptorium.core.scheduler import DAY, CardState, Memory

BIG = 60                # fewer than this waiting is never a backlog,
TIMES = 2               # nor is less than this many of your usual days
ASK_AGAIN = 7 * DAY     # how long Not now holds
LONGEST = 60            # days: a pace that needs longer isn't offered
PACES = (*range(20, 100, 10), *range(100, 300, 20), *range(300, 1001, 50))      # cards a day there can be
TARGETS = (28, 14, 7, 4)            # the days to offer a pace for,
USUAL = 14                          # and the one chosen to begin with


@dataclass(frozen=True)
class CatchUp:
    """How you're catching up: so many cards a day since then, and some more on one day if you asked for them."""
    per_day: int
    since: float
    new_too: bool = False           # whether new cards come up as well
    more: int = 0
    more_day: float = 0.0           # when the study day they're for began

    def share(self, day: float) -> int:
        """How many of the cards waiting come up on the study day that began then."""
        return self.per_day + (self.more if self.more_day == day else 0)

    def to_text(self) -> str:
        """As it's kept in the settings."""
        return json.dumps(asdict(self))


def from_text(text: str) -> CatchUp | None:
    """The other way round. None when you aren't catching up, or what's kept makes no sense."""
    try:
        plan = CatchUp(**json.loads(text or "null"))
        return plan if plan.per_day > 0 and plan.since + plan.more + plan.more_day >= 0 else None
    except (ValueError, TypeError):
        return None


def is_big(waiting: int, usual: float) -> bool:
    """Whether so many cards waiting is a backlog, for someone who answers `usual` on a day they study."""
    return waiting >= max(BIG, TIMES * usual)


def days_needed(cards: list[tuple[int, CardState]], per_day: int, now: float, retention: float, retry_minutes: int,
                memory: Memory, new: tuple[int, int] = (0, 0)) -> int | None:
    """About how many days it takes at this pace, doing it every day: today is the first. The learner is made up, and
    remembers a card as often as the scheduler expects you to. Cards that come due meanwhile are counted, those you've
    just answered too. `cards` are all you've studied: [(id, its state)]; `new`: (new cards a day, how many there are).
    None if it takes longer than LONGEST."""
    rng = random.Random(3)
    due = [(c.due, key, c) for key, c in cards]
    heapq.heapify(due)
    pace, left = new
    for day in range(LONGEST):
        t, done = now + day * DAY, []
        while due and due[0][0] <= t and len(done) < per_day:
            _, key, card = heapq.heappop(due)
            done.append((key, card, rng.random() < scheduler.recall_chance(card, t, memory)))
        if not due or due[0][0] > t:
            return day + 1
        for _ in range(min(pace, left)):
            left -= 1
            done.append((-left - 1, CardState(), rng.random() < 0.5))
        for key, card, known in done:
            if not known:
                card = scheduler.schedule(card, 2, t, None, retention, retry_minutes, key, memory)
            card = scheduler.schedule(card, 7, t, None, retention, retry_minutes, key, memory)
            heapq.heappush(due, (card.due, key, card))
    return None


def choices(waiting: int, needed) -> list[tuple[int, int]]:
    """The paces to offer: [(cards a day, about how many days)], the gentlest first. For each of TARGETS, the smallest
    pace that's done in time. `needed(pace)` is days_needed() for your cards."""
    paces, out = [p for p in PACES if p < waiting], {}
    known: dict[int, int] = {}

    def days(pace: int) -> int:
        if pace not in known:
            known[pace] = needed(pace) or LONGEST + 1
        return known[pace]
    for target in TARGETS:
        lo, hi = 0, len(paces)
        while lo < hi:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if days(paces[mid]) <= target else (mid + 1, hi)
        if lo < len(paces) and days(paces[lo]) > 1:
            out[paces[lo]] = days(paces[lo])
    return sorted(out.items())
