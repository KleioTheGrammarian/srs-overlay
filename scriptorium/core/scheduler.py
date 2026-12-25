"""Spaced-repetition scheduler: the FSRS-6 memory model, answered on a 1-10 scale.

Pure functions, no I/O, so it can be tested and tuned on its own. The app asks the store, which knows your settings and
which numbers the model has (Store.after_answer, Store.previews, Store.recall_chance).

How it works
------------
Every card has a *stability*: how many days it takes for your chance of
recalling it to fall to 90%. It also has a *difficulty*, from 1 (easy) to 10
(hard). Each answer updates both with the FSRS-6 model (open-spaced-repetition).
Its 21 numbers are the default ones, as in py-fsrs 6.3, unless you've had them
fitted to your own answers (fitting.py). The update uses how long it has really
been since you last saw the card, so a word you still know after a long gap
counts for more. The next gap is the time until your chance of recalling the
card falls to the retention you aim for (Settings, 90% unless you change it).

The scale
---------
FSRS has four grades. The ten chips are read in four bands:

  1-3   Forgot   the card comes back at the next pop-up
  4-5   Hard
  6-9   Good
  10    Easy

So 6, 7, 8 and 9 do the same thing. Only 10 is Easy, because Easy nearly
doubles how fast a card's gap grows: counting 9 as Easy too sent cards out too
far for someone who presses 9 and 10 for most passes. The number you pressed
is kept in the review history, so the bands can be checked against your own
answers later.

On the first sight of a card the grade matters most. A card you know at once
(Easy) starts at about 8 days, Good at 2, Hard at 1, and Forgot comes back at
the next pop-up. After that, how long the card has lasted does most of the
work, and the grade nudges it.

A failed card comes back after `retry_minutes`. The app passes its pop-up
interval, since that is when the card will actually be shown again. Answers
given on the same study day as the last one (retries) use FSRS's short-term
rule, so passing a retry 15 minutes after failing doesn't send the card away
for a week.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import lru_cache

DAY = 86400.0
MAX_INTERVAL_DAYS = 3650
PASS = 4                     # ratings >= PASS count as remembered
FORGOT = 1                   # what Mark as forgotten is kept as: the first of the Forgot band
DAY_STARTS_AT_HOUR = 4       # a card due "tomorrow" is due from 4am tomorrow
MIN_GAP_HOURS = 8            # ...but never sooner than this (answers after midnight)
RETRY_MINUTES = 10           # gap after a fail, unless the caller says otherwise
DEFAULT_RETENTION = 0.90     # the chance of recall a gap is aimed at
MIN_RETENTION, MAX_RETENTION = 0.70, 0.97
STRUGGLING_LAPSES = 3        # a card forgotten this often is struggling,
STRUGGLING_GAP = 21.0        # until its gap is back to this many days

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4
GRADE_NAMES = {AGAIN: "Forgot", HARD: "Hard", GOOD: "Good", EASY: "Easy"}
BANDS = ((AGAIN, 1, 3), (HARD, 4, 5), (GOOD, 6, 9), (EASY, 10, 10))  # grade, first, last rating
# Saved with the cards. When it changes (new bands or parameters), the store
# replays every card's answers again on opening.
VERSION = "fsrs-6/easy-10"

RATING_LABELS = {
    1: "Complete blank",
    2: "Wrong, didn't recognise it",
    3: "Wrong, but it felt familiar",
    4: "Right, but barely",
    5: "Right after real effort",
    6: "Right, some hesitation",
    7: "Right, normal effort",
    8: "Right, fairly quickly",
    9: "Quick and confident",
    10: "Instant, trivially easy",
}

# FSRS-6 default parameters w0..w20 (py-fsrs 6.3.4, DEFAULT_PARAMETERS).
W = (0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666,
     0.796, 1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658,
     0.1542)
STABILITY_MIN = 0.001
# Fuzz spreads cards that would otherwise stay bunched on the same days:
# (from, to, share) of the gap in days, as in py-fsrs.
FUZZ_RANGES = ((2.5, 7.0, 0.15), (7.0, 20.0, 0.10), (20.0, math.inf, 0.05))


@dataclass(frozen=True)
class CardState:
    """All the scheduler knows about a card: where it is in learning, how well it's remembered, when it's due."""
    state: str = "new"          # new | learning | review | relearning
    interval: float = 0.0       # days: the gap set when the card was last passed
    stability: float = 0.0      # days until the chance of recall falls to 90% (0: never answered)
    difficulty: float = 0.0     # 1 (easy) to 10 (hard); 0: never answered
    reps: int = 0
    lapses: int = 0             # times a review card was forgotten
    due: float = 0.0            # unix time
    last_review: float | None = None


def grade(rating: int) -> int:
    """The FSRS grade (AGAIN, HARD, GOOD or EASY) a 1-10 rating falls in."""
    for g, lo, hi in BANDS:
        if lo <= rating <= hi:
            return g
    raise ValueError(f"rating must be 1-10, got {rating}")


def band_name(rating: int) -> str:
    """What the app calls a rating: 4 is "Hard", 7 is "Good"."""
    return GRADE_NAMES[grade(rating)]


def struggling(state: str, interval: float, lapses: int) -> bool:
    """Whether a card won't stick: it's been forgotten again and again, and hasn't yet come through a gap that says you
    know it now. Its difficulty has no say. That's how slowly the memory of it grows, not whether it's there: two lapses
    put it near the top, and it takes dozens of right answers to come down."""
    return lapses >= STRUGGLING_LAPSES and not (state == "review" and interval >= STRUGGLING_GAP)


def _round(x: float) -> int:
    return math.floor(x + 0.5)              # 2.5 -> 3, unlike round()


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


# ---------------------------------------------------------------- the FSRS-6 model
class Memory:
    """The FSRS-6 model with one set of its 21 numbers (w0..w20): how a memory lasts, and what an answer does to it."""

    def __init__(self, w=W):
        self.w = tuple(w)
        self.decay = -self.w[20]
        self.factor = 0.9 ** (1 / self.decay) - 1

    def __eq__(self, other):
        return isinstance(other, Memory) and self.w == other.w

    def __hash__(self):
        return hash(self.w)

    def recall(self, elapsed_days: float, stability: float) -> float:
        """Chance of recalling a card `elapsed_days` after its last review."""
        if stability <= 0:
            return 0.0
        return (1 + self.factor * max(0.0, elapsed_days) / stability) ** self.decay

    def days_until(self, stability: float, retention: float = DEFAULT_RETENTION) -> float:
        """Days until the chance of recall falls to `retention` (not rounded)."""
        return stability / self.factor * (retention ** (1 / self.decay) - 1)

    def after(self, c: CardState, g: int, now: float) -> tuple[float, float]:
        """(stability, difficulty) after answering card `c` with grade `g` at `now`."""
        if c.state == "new" or c.stability <= 0:
            return max(self.w[g - 1], STABILITY_MIN), self._first_difficulty(g)
        d = c.difficulty if c.difficulty > 0 else self._first_difficulty(GOOD)
        last = c.last_review if c.last_review is not None else now
        if now - last < 2 * DAY and study_day(last) == study_day(now):      # a retry, or seen again the same day
            s = self._same_day(c.stability, g)
        else:
            r = self.recall((now - last) / DAY, c.stability)
            s = self._forgotten(d, c.stability, r) if g == AGAIN else self._recalled(d, c.stability, r, g)
        return max(s, STABILITY_MIN), self._next_difficulty(d, g)

    def _first_difficulty(self, g: int, clamp: bool = True) -> float:
        d = self.w[4] - math.exp(self.w[5] * (g - 1)) + 1
        return _clamp(d, 1.0, 10.0) if clamp else d

    def _next_difficulty(self, d: float, g: int) -> float:
        delta = -self.w[6] * (g - 3)
        damped = d + (10.0 - d) * delta / 9.0
        target = self._first_difficulty(EASY, clamp=False)
        return _clamp(self.w[7] * target + (1 - self.w[7]) * damped, 1.0, 10.0)

    def _recalled(self, d: float, s: float, r: float, g: int) -> float:
        w = self.w
        hard = w[15] if g == HARD else 1.0
        easy = w[16] if g == EASY else 1.0
        return s * (1 + math.exp(w[8]) * (11 - d) * s ** -w[9]
                    * (math.exp((1 - r) * w[10]) - 1) * hard * easy)

    def _forgotten(self, d: float, s: float, r: float) -> float:
        w = self.w
        long_term = (w[11] * d ** -w[12] * ((s + 1) ** w[13] - 1)
                     * math.exp((1 - r) * w[14]))
        return min(long_term, s / math.exp(w[17] * w[18]))

    def _same_day(self, s: float, g: int) -> float:
        w = self.w
        inc = math.exp(w[17] * (g - 3 + w[18])) * s ** -w[19]
        if g >= HARD:
            inc = max(inc, 1.0)
        return s * inc


STANDARD = Memory()             # how it is for most people: FSRS's default numbers


# ---------------------------------------------------------------- days
def study_day(ts: float):
    """The study day `ts` falls in (a study day starts at DAY_STARTS_AT_HOUR)."""
    return (datetime.fromtimestamp(ts) - timedelta(hours=DAY_STARTS_AT_HOUR)).date()


def day_start_after(ts: float, days: int) -> float:
    """Unix time when the study day `days` days after `ts` begins."""
    d = study_day(ts) + timedelta(days=days)
    return datetime(d.year, d.month, d.day, DAY_STARTS_AT_HOUR).timestamp()


def due_after(now: float, days: int) -> float:
    """When a card given a gap of `days` days at `now` is due: the start of that
    study day, but never sooner than MIN_GAP_HOURS. Without the floor, a card
    answered at 3:30 am with a 1-day gap would come back at 4 am."""
    return max(day_start_after(now, days), now + MIN_GAP_HOURS * 3600)


@lru_cache(maxsize=1 << 17)
def fuzz_draw(key: int | str, review: int) -> float:
    """Where in its spread a card's gap falls, from 0 to 1: fixed by the card
    (`key`, its id) and which answer this is (`review`: 1 for the first). So the
    gap shown when you hover a chip is the gap you get when you click it, replay()
    gives what answering gave, and moving the retention aim and back gives the
    same dates again."""
    return random.Random(f"{key}|{review}").random()


def _fuzz(days: int, rng: random.Random | None = None, draw: float | None = None) -> int:
    if days < 2.5 or (rng is None and draw is None):
        return days
    delta = 1.0
    for lo, hi, share in FUZZ_RANGES:
        delta += share * max(min(days, hi) - lo, 0.0)
    hi_days = min(_round(days + delta), MAX_INTERVAL_DAYS)
    lo_days = min(max(2, _round(days - delta)), hi_days)
    if draw is None:
        return rng.randint(lo_days, hi_days)
    return lo_days + min(int(draw * (hi_days - lo_days + 1)), hi_days - lo_days)


# ---------------------------------------------------------------- answering
def schedule(c: CardState, rating: int, now: float,
             rng: random.Random | None = None,
             retention: float = DEFAULT_RETENTION,
             retry_minutes: float = RETRY_MINUTES,
             key: int | str | None = None, memory: Memory = STANDARD) -> CardState:
    """Return the card's new state after it is answered with `rating` (1-10).

    Gaps of 3 days or more are spread a little, so cards added together don't
    stay bunched up on the same days forever: pass the card's id as `key` (the
    app does; see fuzz_draw), or an `rng` (simulations). With neither, no spread.
    """
    g = grade(rating)
    retention = _clamp(retention, MIN_RETENTION, MAX_RETENTION)
    s, d = memory.after(c, g, now)
    if g == AGAIN:
        if c.state in ("review", "relearning"):
            state = "relearning"
        else:
            state = "learning"
        return replace(c, state=state, interval=0.0, stability=s, difficulty=d,
                       reps=c.reps + 1, lapses=c.lapses + (c.state == "review"),
                       due=now + retry_minutes * 60, last_review=now)
    days = int(_clamp(_round(memory.days_until(s, retention)), 1, MAX_INTERVAL_DAYS))
    days = _fuzz(days, rng, None if key is None else fuzz_draw(key, c.reps + 1))
    return replace(c, state="review", interval=float(days), stability=s, difficulty=d,
                   reps=c.reps + 1, due=due_after(now, days), last_review=now)


def regap(c: CardState, retention: float, key: int | str | None = None, memory: Memory = STANDARD) -> CardState:
    """A review card's gap worked out again for a new retention aim, counted
    from its last review (Settings: Aim to remember)."""
    if c.state != "review" or c.stability <= 0 or c.last_review is None:
        return c
    retention = _clamp(retention, MIN_RETENTION, MAX_RETENTION)
    days = int(_clamp(_round(memory.days_until(c.stability, retention)), 1, MAX_INTERVAL_DAYS))
    days = _fuzz(days, None, None if key is None else fuzz_draw(key, c.reps))
    return replace(c, interval=float(days), due=due_after(c.last_review, days))


def replay(answers, retention: float = DEFAULT_RETENTION, retry_minutes: float = RETRY_MINUTES,
           key: int | str | None = None, memory: Memory = STANDARD) -> tuple[CardState, list[tuple[str, CardState]]]:
    """Answer a new card again with [(time, rating)], oldest first. Returns its
    final state and, for each answer, (state before it, state after it)."""
    c, trail = CardState(), []
    for ts, rating in answers:
        before = c.state
        c = schedule(c, rating, ts, None, retention, retry_minutes, key, memory)
        trail.append((before, c))
    return c, trail


class _Known:
    """What Memory.after() goes by, of a card."""
    __slots__ = ("state", "stability", "difficulty", "last_review")

    def __init__(self):
        self.state, self.stability, self.difficulty, self.last_review = "new", 0.0, 0.0, None


def replay_memory(answers, retention: float = DEFAULT_RETENTION, retry_minutes: float = RETRY_MINUTES,
                  key: int | str | None = None, memory: Memory = STANDARD) -> tuple[CardState, list[tuple[str, float, float]]]:
    """replay(), when all that's wanted of each answer is (the state before it, the stability and the difficulty after it).
    Several times as quick, as only the last answer's gap is worked out."""
    its, reps, lapses, trail = _Known(), 0, 0, []
    for ts, rating in answers[:-1]:
        g, before = grade(rating), its.state
        its.stability, its.difficulty = memory.after(its, g, ts)
        lapses += g == AGAIN and before == "review"
        its.state = "review" if g != AGAIN else "relearning" if before in ("review", "relearning") else "learning"
        its.last_review, reps = ts, reps + 1
        trail.append((before, its.stability, its.difficulty))
    if not answers:
        return CardState(), trail
    c = schedule(CardState(its.state, 0.0, its.stability, its.difficulty, reps, lapses, 0.0, its.last_review), answers[-1][1],
                 answers[-1][0], None, retention, retry_minutes, key, memory)
    trail.append((its.state, c.stability, c.difficulty))
    return c, trail


def recall_chance(c: CardState, now: float, memory: Memory = STANDARD) -> float | None:
    """Your chance of recalling the card right now, or None for a new card."""
    if c.state == "new" or c.stability <= 0 or c.last_review is None:
        return None
    return memory.recall((now - c.last_review) / DAY, c.stability)


def format_gap(seconds: float) -> str:
    """Short human label for a time gap: '5 min', '3 days', '2 mo', '1.4 yr'."""
    minutes = seconds / 60
    if minutes < 60:
        return f"{max(1, round(minutes))} min"
    hours = minutes / 60
    if hours < 20:
        return f"{round(hours)} h"
    days = seconds / DAY
    if days < 1.5:
        return "1 day"
    if days < 45:
        return f"{round(days)} days"
    if days < 365:
        return f"{round(days / 30.4)} mo"
    return f"{days / 365:.1f} yr"


def preview(c: CardState, now: float, retention: float = DEFAULT_RETENTION,
            retry_minutes: float = RETRY_MINUTES, key: int | str | None = None,
            memory: Memory = STANDARD) -> dict[int, str]:
    """Label for when the card would come back, for every rating. With the card's
    id as `key`, the labels match what answering will give."""
    out = {}
    for r in range(1, 11):
        nxt = schedule(c, r, now, None, retention, retry_minutes, key, memory)
        out[r] = format_gap(retry_minutes * 60) if r < PASS else format_gap(nxt.interval * DAY)
    return out
