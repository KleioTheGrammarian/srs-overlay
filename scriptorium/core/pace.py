"""What a number of new cards a day leads to: how many answers a day it comes to at its busiest.

New cards are quick to add and slow to pay for: each comes back several times in its first weeks, so a pace that's
easy in the first week can be a lot of work in the second month. busiest() follows a made-up learner day by day
through the app's own scheduler, so it goes by your settings, and stays right when the scheduler changes.

The learner remembers a card as often as the scheduler expects you to. What the scheduler can't know is how a
new word goes, so that's a guess: nearly half are missed the first time they're seen, as they were never learned
anywhere else."""
from __future__ import annotations

import random
from collections import defaultdict
from functools import lru_cache

from scriptorium.core import scheduler
from scriptorium.core.scheduler import DAY, STANDARD, CardState, Memory

WORDS = 1000                                    # how many new words it's worked out for: a Top 1000 deck
FIRST = ((2, 0.45), (7, 0.45), (10, 0.10))      # how a new word goes: the rating, and how often
LATER = ((5, 0.12), (7, 0.80), (10, 0.08))      # and one you remember, when it comes back
RETRY = ((2, 0.15), (7, 0.85))                  # and one you missed, a few minutes later
START = 1_800_000_000                           # some day or other


@lru_cache(maxsize=64)
def busiest(per_day: int, retention: float, retry_minutes: int, words: int = WORDS, memory: Memory = STANDARD) -> int:
    """About how many answers a day it takes in the busiest week, learning this many words at `per_day` new ones a
    day. Every answer counts, those to a card you missed too. It takes a moment (up to about 0.3 s), so it's
    remembered."""
    if per_day <= 0:
        return 0
    rng = random.Random(3)
    pick = lambda odds: rng.choices([r for r, _ in odds], [p for _, p in odds])[0]
    today = scheduler.day_start_after(START, 0)
    due: dict[int, list] = defaultdict(list)    # day -> [(card, its state)]
    answers: list[int] = []
    made = day = 0
    while made < words or day % 7:              # it's busiest about when the new cards run out
        noon, n = today + day * DAY + 8 * 3600, 0
        cards = due.pop(day, [])
        for _ in range(min(per_day, words - made)):
            made += 1
            cards.append((made, CardState()))
        for key, card in cards:
            now, rating = noon, 0
            while rating < scheduler.PASS:      # till it's right, a few minutes apart
                if rating:
                    rating = pick(RETRY)
                elif card.state == "new":
                    rating = pick(FIRST)
                else:
                    rating = pick(LATER) if rng.random() < scheduler.recall_chance(card, now, memory) else 2
                card = scheduler.schedule(card, rating, now, None, retention, retry_minutes, key, memory)
                now += retry_minutes * 60
                n += 1
            due[max(day + 1, round((card.due - today) / DAY))].append((key, card))
        answers.append(n)
        day += 1
    return round(max(sum(answers[i:i + 7]) / 7 for i in range(len(answers) - 6)))


def describe(per_day: int, retention: float, retry_minutes: int, memory: Memory = STANDARD) -> str:
    """What Settings says under New cards per day."""
    if per_day <= 0:
        return "No new cards: only the ones you've studied come up."
    n = busiest(per_day, retention, retry_minutes, memory=memory)
    n = round(n / 10) * 10 if n >= 95 else max(5, round(n / 5) * 5)       # it's rough: no odd figures
    days = -(-WORDS // per_day)
    return (f"{WORDS:,} new words take about {days:,} days at this pace. Each comes back several times, so expect "
            f"roughly {n:,} answers a day at the busiest, towards the end.")
