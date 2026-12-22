"""Fits the scheduler's memory model to your own answers.

FSRS's default numbers are how it is for most people. Yours can be different: you may forget sooner than they do, or need
fewer reviews. fit() looks for the 21 numbers (scheduler.Memory) with which the model would have expected your answers most
nearly: that you'd remember the cards you did, and not the ones you forgot. That is FSRS's own way of doing it
(open-spaced-repetition's fsrs-optimizer), done here in plain Python.

Few answers say little, so a number only moves away from the default as far as your answers make it. How far people's
numbers usually are from it (SPREAD) says how much that takes.

Whether the new numbers are any good is judged on answers they haven't seen: they're worked out from the older ones, and then
have to expect the most recent ones better than the default numbers do. That's done in two ROUNDS, each with the answers up
to a time and the ones just after it. Only if they do better is it worth having them, and then they're worked out once more,
from all your answers.

Pure functions, no I/O. tools/fit_schedule.py runs it on cards.db."""
from __future__ import annotations

import json
import math
from typing import NamedTuple

from scriptorium.core.scheduler import (AGAIN, DAY, EASY, HARD, STABILITY_MIN, STANDARD, VERSION, W, CardState, Memory,
                                        grade, schedule, study_day)

# the least and the most each number can be, and (from w4 on) how far people's usually are from the default:
# fsrs-optimizer's, for FSRS-6
BOUNDS = ((0.001, 100.0),) * 4 + (
    (1.0, 10.0), (0.001, 4.0), (0.001, 4.0), (0.001, 0.75), (0.0, 4.5), (0.0, 0.8), (0.001, 3.5), (0.001, 5.0),
    (0.001, 0.25), (0.001, 0.9), (0.0, 4.0), (0.0, 1.0), (1.0, 6.0), (0.0, 2.0), (0.0, 2.0), (0.01, 0.8), (0.1, 0.8))
SPREAD = (0.57, 0.28, 0.6, 0.12, 0.39, 0.18, 0.33, 0.3, 0.09, 0.16, 0.57, 0.25, 1.03, 0.31, 0.32, 0.14, 0.27)
# w0 to w3 are how many days a new card lasts, after each grade. They go up or down together (by a factor of e**0.9 or
# so), and each by itself less: so if you never press Hard, its number still goes with the others.
TOGETHER, ALONE = 0.9, 0.4
ROUNDS = (0.6, 0.8, 1.0)        # of your answers: from the first 60% and tried on the 20% after them; then from 80%
ENOUGH = 1000                   # answers, on a later day than the card's last: with fewer it helps few people
SURE = 1.0                      # how many times its own uncertainty the improvement has to be. Tried on made-up learners: of
                                # 80 like most people none got numbers of their own, of 80 quite unlike them 68 did
STEPS = 60                      # at most: it's usually there in 20 to 40

FIRST, SAME_DAY, UNCOUNTED, COUNTED = range(4)      # what an answer is, for the model


class Answer(NamedTuple):
    """One answer, as the model sees it."""
    days: float                 # since the card's last answer
    grade: int
    kind: int                   # FIRST, SAME_DAY, or on a later day: COUNTED, or UNCOUNTED for Mark as forgotten
    ts: float


class Fit(NamedTuple):
    """What came of it."""
    w: tuple[float, ...]        # the numbers, from all the answers
    answers: int                # how many there were to go by
    recent: int                 # and how many it was judged on
    remembered: float           # how much of those you remembered
    standard: float             # how much of them the default numbers expected you to
    fitted: float               # and the new ones, worked out from the answers before them
    gain: float                 # how much better the new ones expected each answer (log loss; below 0: worse)
    unsure: float               # give or take this
    better: bool


# ---------------------------------------------------------------- the setting
def to_text(fit: Fit, now: float) -> str:
    """A fitted schedule as the setting `own_schedule` keeps it: the numbers, when it was made, and from how many
    answers."""
    return json.dumps({"scheduler": VERSION, "w": fit.w, "when": round(now), "answers": fit.answers})


def from_text(text: str) -> tuple[Memory, float, int]:
    """The memory a saved schedule stands for, when it was made, and from how many answers. The standard one and
    zeros if there's none, if it was made for another version of the scheduler, or if it isn't sound."""
    try:
        saved = json.loads(text)
        w = [float(x) for x in saved["w"]]
        if saved["scheduler"] == VERSION and len(w) == 21 and all(lo <= x <= hi for x, (lo, hi) in zip(w, BOUNDS)):
            return Memory(w), float(saved["when"]), int(saved["answers"])
    except (ValueError, TypeError, KeyError):
        pass
    return STANDARD, 0.0, 0


def first_gaps(memory: Memory, retention: float, n: int = 4) -> list[int]:
    """The gaps, in days, of a card that's Good every time it comes up, from its first answer on: what a schedule is
    like, in a few figures."""
    card, now, out = CardState(), 1_800_000_000.0, []
    for _ in range(n):
        card = schedule(card, 7, now, retention=retention, memory=memory)
        out.append(int(card.interval))
        now = card.last_review + card.interval * DAY
    return out


# ---------------------------------------------------------------- your answers
def countable(cards: list[list[Answer]]) -> int:
    """How many of the answers say something about how long you remember: the ones on a later day."""
    return sum(a.kind == COUNTED for card in cards for a in card)


def history(answers) -> list[Answer]:
    """A card's answers, [(time, rating, whether it was marked as forgotten)], the oldest first, for fit()."""
    out: list[Answer] = []
    last = None
    for ts, rating, marked in answers:
        if last is None:
            days, kind = 0.0, FIRST
        else:
            days = max(0.0, ts - last) / DAY
            kind = SAME_DAY if study_day(last) == study_day(ts) else UNCOUNTED if marked else COUNTED
        out.append(Answer(days, grade(rating), kind, ts))
        last = ts
    return out


def fit(cards: list[list[Answer]], said=lambda done: None) -> Fit | None:
    """The numbers that go best with these cards' answers (each card's, from history()), and whether they're better than
    the default ones. None if there are too few answers. said(0..1) is told how far it is."""
    times = sorted(a.ts for card in cards for a in card if a.kind == COUNTED)
    if len(times) < ENOUGH:
        return None
    ends = [times[round(len(times) * x)] for x in ROUNDS[:-1]] + [math.inf]
    x = _start()
    tried: list[list[tuple[float, float, int]]] = [[] for _ in cards]   # [(standard chance, new chance, remembered)]
    for i, (since, until) in enumerate(zip(ends, ends[1:])):
        x = _best(_counted([a for a in card if a.ts < since] for card in cards), x,
                  lambda done: said((i + done) / len(ROUNDS)))
        w = _numbers(x)
        for card, its in zip(cards, tried):
            if card and card[-1].ts >= since:
                its += [(p, q, y) for (p, y, ts), (q, *_) in zip(expected(card, W), expected(card, w)) if since <= ts < until]
    n = sum(map(len, tried))
    # how much better, for each card: a card's answers aren't independent of each other
    gains = [sum(_loss(p, y) - _loss(q, y) for p, q, y in its) for its in tried]
    gain = sum(gains) / n
    unsure = math.sqrt(sum((g - gain * len(its)) ** 2 for g, its in zip(gains, tried))) / n
    whole = _best(_counted(cards), x, lambda done: said((len(ROUNDS) - 1 + done) / len(ROUNDS)))
    standard, fitted, remembered = (sum(its) / n for its in zip(*(each for its in tried for each in its)))
    return Fit(tuple(round(v, 5) for v in _in_order(_numbers(whole), cards)), len(times), n, remembered, standard, fitted,
               gain, unsure, gain > SURE * unsure)


def _counted(cards) -> list[list[Answer]]:
    """The cards that say anything about the model."""
    return [card for card in cards if any(a.kind == COUNTED for a in card)]


# ---------------------------------------------------------------- the model, and which way to go
def expected(card: list[Answer], w) -> list[tuple[float, int, float]]:
    """The chance the model with these numbers gave each counted answer of a card, whether you did remember it (1 or 0),
    and when that was."""
    out = []
    decay = -w[20]
    factor = 0.9 ** (1 / decay) - 1
    target = w[4] - math.exp(3 * w[5]) + 1
    s = d = 0.0
    for days, g, kind, ts in card:
        if kind == FIRST:
            s, d = max(w[g - 1], STABILITY_MIN), min(10.0, max(1.0, w[4] - math.exp(w[5] * (g - 1)) + 1))
            continue
        if kind == SAME_DAY:
            by = math.exp(w[17] * (g - 3 + w[18])) * s ** -w[19]
            after = s * (max(by, 1.0) if g >= HARD else by)
        else:
            r = (1 + factor * days / s) ** decay
            if kind == COUNTED:
                out.append((r, int(g != AGAIN), ts))
            if g == AGAIN:
                after = min(w[11] * d ** -w[12] * ((s + 1) ** w[13] - 1) * math.exp((1 - r) * w[14]),
                            s / math.exp(w[17] * w[18]))
            else:
                after = s * (1 + math.exp(w[8]) * (11 - d) * s ** -w[9] * (math.exp((1 - r) * w[10]) - 1)
                             * (w[15] if g == HARD else w[16] if g == EASY else 1.0))
        s = max(after, STABILITY_MIN)
        d = min(10.0, max(1.0, w[7] * target + (1 - w[7]) * (d + (10 - d) * -w[6] * (g - 3) / 9)))
    return out


def slope(cards: list[list[Answer]], w) -> tuple[float, list[float]]:
    """How badly the model with these numbers expected the answers (log loss, summed), and how that changes with each
    number: each card's answers forwards, as in expected(), then back again with the chain rule."""
    exp, log = math.exp, math.log
    loss, grad = 0.0, [0.0] * 21
    decay = -w[20]
    f1 = 0.9 ** (1 / decay)                             # the factor, and one more
    factor, factor_by_decay = f1 - 1, f1 * -log(0.9) / decay ** 2
    e3, e8, held = exp(3 * w[5]), exp(w[8]), exp(-w[17] * w[18])
    target, w7 = w[4] - e3 + 1, w[7]
    for card in cards:
        back = []                                       # for each answer after the first, what its way back takes
        s = d = 0.0
        for days, g, kind, _ in card:
            if kind == FIRST:
                s = w[g - 1]
                low = s < STABILITY_MIN
                s = max(s, STABILITY_MIN)
                e = exp(w[5] * (g - 1))
                d = w[4] - e + 1
                first = (g, low, 1.0 <= d <= 10.0, -(g - 1) * e)
                d = min(10.0, max(1.0, d))
                continue
            by_s, by_d, loss_by_s = 1.0, 0.0, 0.0       # the new stability by the old one, and by the difficulty
            mine: tuple = ()                            # and by each number: (which, how much)
            if kind == SAME_DAY:
                by = exp(w[17] * (g - 3 + w[18])) * s ** -w[19]
                if g >= HARD and by <= 1.0:
                    after = s
                else:
                    after = s * by
                    by_s = by * (1 - w[19])
                    mine = ((17, after * (g - 3 + w[18])), (18, after * w[17]), (19, -after * log(s)))
            else:
                x = days / s
                u = 1 + factor * x
                r = u ** decay
                r_by_s = -r * decay * factor * x / (s * u)
                r_by_20 = -r * (log(u) + decay * x * factor_by_decay / u)
                if kind == COUNTED:
                    if g == AGAIN:
                        lost = max(1 - r, 1e-9)
                        loss -= log(lost)
                        by_r = 1 / lost
                    else:
                        loss -= log(r)
                        by_r = -1 / r
                    loss_by_s = by_r * r_by_s
                    grad[20] += by_r * r_by_20
                if g == AGAIN:
                    grown = (s + 1) ** w[13]
                    a = w[11] * d ** -w[12] * exp((1 - r) * w[14])
                    after = a * (grown - 1)
                    if after < s * held:
                        by_s = a * w[13] * grown / (s + 1) - after * w[14] * r_by_s
                        by_d = -after * w[12] / d
                        mine = ((11, after / w[11]), (12, -after * log(d)), (13, a * grown * log(s + 1)),
                                (14, after * (1 - r)), (20, -after * w[14] * r_by_20))
                    else:
                        after, by_s = s * held, held
                        mine = ((17, -after * w[18]), (18, -after * w[17]))
                else:
                    a = e8 * (11 - d) * s ** -w[9]
                    if g == HARD:
                        a *= w[15]
                    elif g == EASY:
                        a *= w[16]
                    e = exp((1 - r) * w[10])
                    more = s * a * (e - 1)
                    by_r = -s * a * w[10] * e
                    after = s + more
                    by_s = 1 + a * (e - 1) * (1 - w[9]) + by_r * r_by_s
                    by_d = -more / (11 - d)
                    mine = ((8, more), (9, -more * log(s)), (10, s * a * (1 - r) * e), (20, by_r * r_by_20))
                    if g == HARD:
                        mine += ((15, more / w[15] if w[15] else 0.0),)
                    elif g == EASY:
                        mine += ((16, more / w[16]),)
            if after < STABILITY_MIN:
                after, by_s, by_d, mine = STABILITY_MIN, 0.0, 0.0, ()
            damped = d + (10 - d) * -w[6] * (g - 3) / 9
            new = w7 * target + (1 - w7) * damped
            free = 1.0 <= new <= 10.0
            back.append((by_s, by_d, loss_by_s, mine, free, (1 - w7) * (1 + w[6] * (g - 3) / 9),
                         -(1 - w7) * (10 - d) * (g - 3) / 9, target - damped))
            s, d = after, min(10.0, max(1.0, new))
        on_s = on_d = 0.0                               # how the loss from here on changes with the state
        for by_s, by_d, loss_by_s, mine, free, d_by_d, d_by_6, d_by_7 in reversed(back):
            if on_s:
                for i, x in mine:
                    grad[i] += on_s * x
            if free and on_d:
                grad[6] += on_d * d_by_6
                grad[7] += on_d * d_by_7
                grad[4] += on_d * w7
                grad[5] -= on_d * w7 * 3 * e3
                on_d *= d_by_d
            else:
                on_d = 0.0
            on_d += on_s * by_d
            on_s = on_s * by_s + loss_by_s
        if back:
            g, low, free, by_5 = first
            if not low:
                grad[g - 1] += on_s
            if free:
                grad[4] += on_d
                grad[5] += on_d * by_5
    return loss, grad


# ---------------------------------------------------------------- looking for the numbers
# They're looked for as x, how far each is from the default: the logarithm for w0 to w3, then counted in SPREADs. Zero is
# the default, and the usual distance is about 1.
def _start() -> list[float]:
    return [0.0] * 21


def _numbers(x: list[float]) -> tuple[float, ...]:
    """The model's numbers, within their bounds."""
    raw = [W[i] * math.exp(min(x[i], 20.0)) for i in range(4)] + [W[i] + SPREAD[i - 4] * x[i] for i in range(4, 21)]
    return tuple(min(hi, max(lo, v)) for v, (lo, hi) in zip(raw, BOUNDS))


def _cost(cards: list[list[Answer]], x: list[float]) -> tuple[float, list[float]]:
    """How bad the numbers are, and which way is worse: the answers they didn't expect, and how unusual they are."""
    w = _numbers(x)
    loss, grad = slope(cards, w)
    raw = [W[i] * math.exp(min(x[i], 20.0)) for i in range(4)] + [W[i] + SPREAD[i - 4] * x[i] for i in range(4, 21)]
    out = [0.0 if raw[i] != w[i] else grad[i] * (w[i] if i < 4 else SPREAD[i - 4]) for i in range(21)]
    shared = sum(x[:4]) * TOGETHER ** 2 / (ALONE ** 2 + 4 * TOGETHER ** 2)
    for i in range(4):
        out[i] += (x[i] - shared) / ALONE ** 2
        loss += x[i] * (x[i] - shared) / ALONE ** 2 / 2
    for i in range(4, 21):
        out[i] += x[i]
        loss += x[i] ** 2 / 2
    return loss, out


def _best(cards: list[list[Answer]], x: list[float], said) -> list[float]:
    """The x with the least cost, from this one on: downhill, learning the shape of the ground on the way (BFGS)."""
    n = range(21)
    dot = lambda a, b: sum(p * q for p, q in zip(a, b))                                             # noqa: E731
    cost, grad = _cost(cards, x)
    size = 1 / (1 + math.sqrt(dot(grad, grad)))
    shape = [[size * (i == j) for j in n] for i in n]
    for step in range(STEPS):
        said(step / STEPS)
        way = [-dot(row, grad) for row in shape]
        down = dot(way, grad)
        if down >= 0:                                   # (rounding: start again from the slope itself)
            shape = [[size * (i == j) for j in n] for i in n]
            way = [-size * g for g in grad]
            down = dot(way, grad)
        far = 1.0
        for _ in range(12):
            to = [a + far * b for a, b in zip(x, way)]
            less, there = _cost(cards, to)
            if less <= cost + 1e-4 * far * down:
                break
            far /= 3
        else:
            break
        moved, turned = [a - b for a, b in zip(to, x)], [a - b for a, b in zip(there, grad)]
        saved = cost - less
        x, cost, grad = to, less, there
        if saved < 0.01:                                # a hundredth of an answer: it doesn't matter any more
            break
        if (curve := dot(moved, turned)) > 1e-10:
            if step == 0:
                shape = [[curve / dot(turned, turned) * (i == j) for j in n] for i in n]
            seen = [dot(row, turned) for row in shape]
            both = (curve + dot(turned, seen)) / curve ** 2
            shape = [[shape[i][j] + both * moved[i] * moved[j] - (seen[i] * moved[j] + moved[i] * seen[j]) / curve
                      for j in n] for i in n]
    said(1.0)
    return x


def _loss(p: float, y: int) -> float:
    """How badly an answer was expected: nothing for a certainty that came true, and without limit for one that didn't."""
    return -math.log(max(p if y else 1 - p, 1e-9))


def _in_order(w: tuple[float, ...], cards: list[list[Answer]]) -> tuple[float, ...]:
    """The numbers, with a better first grade never lasting less long than a worse one: two that are the wrong way round
    become the same, nearer to the one with more answers."""
    many = [1] * 4
    for card in cards:
        if card and len(card) > 1:
            many[card[0].grade - 1] += 1
    groups: list[list[float]] = []                      # [logarithm, how many answers, how many grades]
    for i in range(4):
        groups.append([math.log(w[i]), many[i], 1])
        while len(groups) > 1 and groups[-2][0] > groups[-1][0]:
            b, a = groups.pop(), groups.pop()
            groups.append([(a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1], a[2] + b[2]])
    return (*(math.exp(x) for x, _, size in groups for _ in range(int(size))), *w[4:])
