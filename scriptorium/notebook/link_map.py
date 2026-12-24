"""The link map: your notes and graphs as dots, with a line for each link between them, laid out so that what's linked is near.

Every dot pushes the ones round it away, and every line pulls its two ends together (Fruchterman and Reingold's way), a little
less with each step, till it's at rest. Only what's near is looked at, so thousands of notes can be laid out."""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

APART = 60.0                                            # units between dots that nothing pulls or pushes
NEAR = 3.2 * APART                                      # how far one pushes
SPREAD = 2.399963                                       # the angle between the seeds of a sunflower


@dataclass
class Dot:
    """A note, a graph or a tag: `kind` is "note", "graph" or "tag", and `id` its path, or the tag."""
    id: str
    kind: str
    name: str
    x: float = 0.0
    y: float = 0.0
    near: set[str] = field(default_factory=set)         # the ids of those it's linked with


class LinkMap:
    """The dots, by id, and the lines between them, each once. `held` are dots that stay where they are."""

    def __init__(self, dots: Iterable[Dot], links: Iterable[tuple[str, str]]):
        self.dots = {d.id: d for d in dots}
        self.lines: list[tuple[str, str]] = []
        self.held: set[str] = set()
        for a, b in links:
            if a != b and a in self.dots and b in self.dots and b not in self.dots[a].near:
                self.dots[a].near.add(b)
                self.dots[b].near.add(a)
                self.lines.append((a, b))
        self.alone = [d for d in self.dots.values() if not d.near]

    def around(self, its_id: str, steps: int = 2) -> set[str]:
        """What's no more than so many links from one, itself too."""
        if its_id not in self.dots:
            return set()
        out, edge = {its_id}, {its_id}
        for _ in range(steps):
            edge = {b for a in edge for b in self.dots[a].near} - out
            out |= edge
        return out

    def begin(self, was: dict[str, tuple[float, float]] | None = None):
        """Put them where they start: where they were (`was`), or near something they're linked with, and else round a
        middle, those with the most links innermost. Those without any are in rows under the rest once it's laid out."""
        was = was or {}
        order, seen = [], set()
        for d in sorted((d for d in self.dots.values() if d.near), key=lambda d: (-len(d.near), d.id)):
            if d.id in seen:
                continue
            todo = deque([d.id])
            seen.add(d.id)
            while todo:
                its = self.dots[todo.popleft()]
                order.append(its)
                for i in sorted(its.near - seen, key=lambda i: (-len(self.dots[i].near), i)):
                    seen.add(i)
                    todo.append(i)
        for n, d in enumerate(order):
            if d.id in was:
                d.x, d.y = was[d.id]
                continue
            there = [was[i] for i in d.near if i in was]
            far, turn = APART * .8 * math.sqrt(n + .5), n * SPREAD
            x, y = there[0] if there else (0.0, 0.0)
            d.x, d.y = x + (APART if there else far) * math.cos(turn), y + (APART if there else far) * math.sin(turn)

    def settle(self, stop: Callable[[], bool] = lambda: False, steps: int = 0, after: Callable[[], None] = lambda: None,
               warm: float = 1.0):
        """Lay them out. `after` is called after each step; `warm` is less than 1 if they're nearly in their places."""
        its = [d for d in self.dots.values() if d.near]
        n = len(its)
        steps = steps or max(110, min(280, int(240_000 / max(1, n))))
        stride = APART * .9 * warm * max(1.0, math.sqrt(n) / 11)        # (how far one goes in a step, at first)
        at = {d.id: k for k, d in enumerate(its)}
        xs, ys = [d.x for d in its], [d.y for d in its]
        lines = [(at[a], at[b]) for a, b in self.lines]
        pull = [1 / math.sqrt(len(d.near)) for d in its]
        held = {at[i] for i in self.held if i in at}
        for step in range(steps):
            if stop():
                return
            most = stride * (1 - step / steps) ** 1.5 + .4
            dx, dy = [0.0] * n, [0.0] * n
            cells: dict[tuple[int, int], list[int]] = {}
            for i in range(n):
                cells.setdefault((int(xs[i] // NEAR), int(ys[i] // NEAR)), []).append(i)
            for (cx, cy), some in cells.items():
                for ox, oy in ((0, 0), (1, 0), (0, 1), (1, 1), (1, -1)):
                    others = some if not ox and not oy else cells.get((cx + ox, cy + oy))
                    if not others:
                        continue
                    for k, i in enumerate(some):
                        x, y = xs[i], ys[i]
                        for j in (others[k + 1:] if others is some else others):
                            vx, vy = x - xs[j], y - ys[j]
                            d2 = vx * vx + vy * vy
                            if d2 < 1e-6:                   # (one on the other: apart they go, always the same way)
                                vx, vy, d2 = math.cos(i * SPREAD), math.sin(i * SPREAD), 1.0
                            if d2 < NEAR * NEAR:
                                f = APART * APART / d2
                                dx[i] += vx * f
                                dy[i] += vy * f
                                dx[j] -= vx * f
                                dy[j] -= vy * f
            for a, b in lines:
                vx, vy = xs[a] - xs[b], ys[a] - ys[b]
                f = math.hypot(vx, vy) / APART
                dx[a] -= vx * f * pull[a]
                dy[a] -= vy * f * pull[a]
                dx[b] += vx * f * pull[b]
                dy[b] += vy * f * pull[b]
            for i in range(n):
                if i in held:
                    continue
                ax, ay = dx[i] - xs[i] * .06, dy[i] - ys[i] * .06       # (and all of it a little to the middle)
                far = math.hypot(ax, ay)
                if far > most:
                    ax, ay = ax * most / far, ay * most / far
                xs[i] += ax
                ys[i] += ay
            for d, x, y in zip(its, xs, ys):
                d.x, d.y = x, y
            after()
        self.place_alone()

    def place_alone(self):
        """Put those without any links in rows, under the rest."""
        others = [d for d in self.dots.values() if d.near]
        if not self.alone:
            return
        left, right = min((d.x for d in others), default=0.0), max((d.x for d in others), default=0.0)
        low = max((d.y for d in others), default=-2 * APART)
        gap = APART * .7
        across = max(8, int((right - left) / gap), int(math.sqrt(len(self.alone) * 4)))
        start = (left + right) / 2 - (min(across, len(self.alone)) - 1) * gap / 2
        for n, d in enumerate(sorted(self.alone, key=lambda d: d.id)):
            d.x, d.y = start + (n % across) * gap, low + 2 * APART + (n // across) * gap

    def places(self) -> dict[str, tuple[float, float]]:
        """Where they all are."""
        return {d.id: (d.x, d.y) for d in self.dots.values()}
