"""Handwriting on a graph: strokes of the pen, on the surface itself or on a handwriting pad. They're kept in a file of
their own beside the graph (Map.ink by Map.canvas), so that a program that opens the graph and knows nothing of them can't
lose them.

A Stroke is a row of points, each with how wide the line is there. How it comes from the mouse's own points (made smooth, and
thinner where the hand was quick) is here, and how it's drawn as a curve, and rubbed out."""
from __future__ import annotations

import json
import math
import secrets
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from scriptorium.notebook.arrange import Box

VERSION = 1
FARTHEST = 1e12
QUICK = 2.4                                             # pixels a millisecond: writing this fast, the line is at its thinnest
SHAKES = 10                                             # pixels: how far on a hand is two points later, that isn't shaking
BROAD = "broad"                                         # a nib with an edge, held at 45°: see edge()
NIBS = ("", BROAD)
THIN, WIDE, TIP = .62, 1.18, .8                         # how wide it is for its pen: at its quickest, slowest, and at its ends


class NotInk(ValueError):
    """What's in the file can't be read as handwriting."""


@dataclass(frozen=True)
class Stroke:
    """A stroke of the pen. `points` is x, y, width, x, y, width, … in a row, from the place (`x`, `y`). On a pad (`pad` is its
    id) that's from the pad's own corner, in units as large as the pad's writing is."""
    id: str
    x: float
    y: float
    points: tuple[float, ...]
    color: str = ""                                     # as a node's: "" is the colour of the text
    pad: str = ""
    nib: str = ""                                       # "" is a round one, as wide as its points say
    more: dict = field(default_factory=dict)

    @property
    def box(self) -> Box:
        """Its left, top, right and bottom, with the width of the line."""
        xs, ys, half = self.points[0::3], self.points[1::3], max(self.points[2::3]) / 2
        return self.x + min(xs) - half, self.y + min(ys) - half, self.x + max(xs) + half, self.y + max(ys) + half


# ---------------------------------------------------------------- from the mouse

def edge(width: float) -> tuple[float, float, float]:
    """A broad nib that's so wide: how far across and down its edge goes from the middle to its end, and how thick that edge is.
    It goes from lower left to upper right, so a line up to the right is thin, and one down to the right as wide as can be."""
    far = width / 2 * math.sqrt(.5)
    return far, -far, max(width * .1, .5)


def written(raw: list[tuple[float, float, float]], width: float, unit: float = 1.0, nib: str = ""
            ) -> tuple[float, float, tuple[float, ...]] | None:
    """What a hand wrote, as a Stroke has it: (x, y, points). `raw` is where the pointer was, in pixels, and when (in ms);
    `width` the pen's, in pixels; `unit` how many pixels a unit takes; `nib` which one it has. None if there's nothing."""
    if not raw:
        return None
    raw = [p for n, p in enumerate(raw) if not n or p[:2] != raw[n - 1][:2]]
    x0, y0, _ = raw[0]
    if len(raw) == 1:                                   # a dot
        wide = width if nib else width * 1.25
        return _placed([(x0, y0, wide), (x0 + .01, y0, wide)], unit, width)
    # the hand's little shakes and the whole pixels of the mouse are taken out: each point is drawn toward its neighbours, if
    # they're near. (Where the hand was quick they're far apart, and it would make small letters rounder than they are.)
    pts = [(x, y) for x, y, _ in raw]
    for _ in range(3):
        now = [pts[0]]
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            k = .5 * max(0.0, 1 - (math.dist(a, b) + math.dist(b, c)) / SHAKES)
            now.append((b[0] + k * ((a[0] + c[0]) / 2 - b[0]), b[1] + k * ((a[1] + c[1]) / 2 - b[1])))
        pts = [*now, pts[-1]]
    if nib:                                             # (how wide a line of a broad nib is goes by its direction, not its speed)
        return _placed(_fewer([(x, y, width) for x, y in pts], .4), unit, width)
    widths, now = [], 1.0
    for n, (x, y, t) in enumerate(raw):
        if n:
            px, py, before = raw[n - 1]
            speed = math.hypot(x - px, y - py) / max(1.0, t - before)
            wanted = WIDE - (WIDE - THIN) * min(1.0, speed / QUICK)
            now += (wanted - now) * .35
        widths.append(now)
    widths[0] = widths[1]
    ends = max(1, min(3, len(raw) // 4))
    for n in range(ends):                               # and it's finer where the pen came down and went up
        k = TIP + (1 - TIP) * (n / ends)
        widths[n] *= k
        widths[-1 - n] *= k
    return _placed(_fewer([(x, y, w * width) for (x, y), w in zip(pts, widths)], max(.3, width * .12)), unit, width)


def _placed(pts: list[tuple[float, float, float]], unit: float, width: float) -> tuple[float, float, tuple[float, ...]]:
    """Points in pixels as units, from the first, and no finer than can be seen."""
    x0, y0 = pts[0][0] / unit, pts[0][1] / unit
    digits = max(0, math.ceil(-math.log10(width / unit / 40)))
    x0, y0 = round(x0, digits), round(y0, digits)
    least = 10 ** -digits
    out = [v for x, y, w in pts for v in (round(x / unit - x0, digits), round(y / unit - y0, digits),
                                          max(least, round(w / unit, digits)))]
    return x0, y0, tuple(out)


def _fewer(pts: list[tuple[float, float, float]], near: float) -> list[tuple[float, float, float]]:
    """The points without those that the line between their neighbours passes this near to (Ramer, Douglas and Peucker)."""
    keep, todo = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while todo:
        a, b = todo.pop()
        (ax, ay, aw), (bx, by, bw) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        long = dx * dx + dy * dy
        worst, at = near, None
        for n in range(a + 1, b):
            x, y, w = pts[n]
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / long)) if long else 0.0
            off = max(math.hypot(x - ax - t * dx, y - ay - t * dy), abs(w - aw - t * (bw - aw)) * .5)
            if off > worst:
                worst, at = off, n
        if at is not None:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return [pts[n] for n in sorted(keep)]


# ---------------------------------------------------------------- as it's drawn

def curve(points: tuple[float, ...], k: float, step: float = 5.0) -> list[tuple[float, float, float]]:
    """A stroke's points `k` times as large, with more between them so that it's a curve: about `step` apart. (It goes through
    every point, in the direction between that to the last and that to the next, more like that of the nearer one.)"""
    p = [(points[n] * k, points[n + 1] * k, points[n + 2] * k) for n in range(0, len(points), 3)]
    last, out = len(p) - 1, []
    far = [math.hypot(c[0] - b[0], c[1] - b[1]) for b, c in zip(p, p[1:])]
    for i in range(last):
        b, c, d = p[i], p[i + 1], far[i]
        many = min(40, int(d / step) + 1)
        out.append(b)
        if many == 1:
            continue
        x, y = c[0] - b[0], c[1] - b[1]
        (ux, uy), (vx, vy) = _heading(p, far, i, x, y, d), _heading(p, far, i + 1, x, y, d)
        for j in range(1, many):
            t = j / many
            t2, t3 = t * t, t * t * t
            to, start, end = 3 * t2 - 2 * t3, t3 - 2 * t2 + t, t3 - t2
            out.append((b[0] + to * x + start * ux + end * vx, b[1] + to * y + start * uy + end * vy,
                        b[2] + (c[2] - b[2]) * t))
    out.append(p[last])
    return out


def _heading(p: list[tuple[float, float, float]], far: list[float], n: int, x: float, y: float, d: float) -> tuple[float,
                                                                                                                   float]:
    """Which way a curve goes at its point `n`, for a part of it that's `d` long and goes (x, y)."""
    if not 0 < n < len(p) - 1:
        return x, y
    a, b = far[n - 1] or 1e-9, far[n] or 1e-9
    (ax, ay, _), (bx, by, _), (cx, cy, _) = p[n - 1:n + 2]
    before, after = d * b / (a + b) / a, d * a / (a + b) / b
    return before * (bx - ax) + after * (cx - bx), before * (by - ay) + after * (cy - by)


# ---------------------------------------------------------------- touching and rubbing out

def _near(x: float, y: float, ax: float, ay: float, bx: float, by: float) -> float:
    """How far a place is from the line between two."""
    dx, dy = bx - ax, by - ay
    long = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / long)) if long else 0.0
    return math.hypot(x - ax - t * dx, y - ay - t * dy)


def touched(stroke: Stroke, x: float, y: float, radius: float) -> bool:
    """Whether a stroke passes within `radius` of a place."""
    left, top, right, bottom = stroke.box
    if not (left - radius < x < right + radius and top - radius < y < bottom + radius):
        return False
    p, x, y = stroke.points, x - stroke.x, y - stroke.y
    return any(_near(x, y, p[n], p[n + 1], p[n + 3], p[n + 4]) < radius + (p[n + 2] + p[n + 5]) / 4
               for n in range(0, len(p) - 3, 3))


def rubbed(stroke: Stroke, x: float, y: float, radius: float) -> list[Stroke] | None:
    """What's left of a stroke when a round eraser is held at a place: itself in no, one or several parts. None if it doesn't
    touch it."""
    if not touched(stroke, x, y, radius):
        return None
    finest = max(radius / 4, min(stroke.points[2::3]) / 4)
    pts = curve(stroke.points, 1.0, finest)             # (so that it's cut where the eraser is, and not at the next point)
    x, y = x - stroke.x, y - stroke.y
    parts: list[list[tuple[float, float, float]]] = [[]]
    for q in pts:
        if math.hypot(q[0] - x, q[1] - y) < radius + q[2] / 2:
            if parts[-1]:
                parts.append([])
        else:
            parts[-1].append(q)
    out = []
    for part in parts:
        if len(part) < 2 or math.hypot(part[-1][0] - part[0][0], part[-1][1] - part[0][1]) < radius * .1 and len(part) < 4:
            continue
        wide = max(q[2] for q in part)
        px, py, points = _placed(_fewer(part, wide * .05), 1.0, wide)
        out.append(replace(stroke, id=new_id(), x=stroke.x + px, y=stroke.y + py, points=points))
    return out


def new_id() -> str:
    """An id for a stroke."""
    return secrets.token_hex(6)


# ---------------------------------------------------------------- the file

def dump(strokes: Iterable[Stroke], rest: Iterable = ()) -> str:
    """Strokes as a file has them, one on a line; `rest` is what read() couldn't make strokes of."""
    lines = []
    for s in strokes:
        out = {"id": s.id, "x": s.x, "y": s.y, "p": [int(v) if float(v).is_integer() else v for v in s.points]}
        if s.color:
            out["color"] = s.color
        if s.pad:
            out["pad"] = s.pad
        if s.nib:
            out["nib"] = s.nib
        lines.append(json.dumps(out | s.more, ensure_ascii=False, separators=(",", ":")))
    lines += [json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in rest]
    return f'{{"version":{VERSION},"strokes":[\n' + ",\n".join(lines) + "\n]}\n"


def read(text: str) -> tuple[dict[str, Stroke], list]:
    """(the strokes in a file, by id; what isn't a stroke, to be written back). NotInk if it can't be read."""
    if not text.strip():
        return {}, []
    try:
        its = json.loads(text)
    except (ValueError, RecursionError) as e:
        raise NotInk(f"The handwriting can't be read: {e}") from e
    if not isinstance(its, dict) or not isinstance(its.get("strokes"), list):
        raise NotInk("The handwriting can't be read.")
    out, rest = {}, []
    for raw in its["strokes"]:
        s = _stroke(raw)
        if s is None or s.id in out:
            rest.append(raw)
        else:
            out[s.id] = s
    return out, rest


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) < FARTHEST


def _stroke(raw) -> Stroke | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"]:
        return None
    p, color, pad = raw.get("p"), raw.get("color", ""), raw.get("pad", "")
    if not isinstance(p, list) or len(p) < 6 or len(p) % 3 or not all(map(_number, p)) or min(p[2::3]) <= 0:
        return None
    if not (_number(raw.get("x")) and _number(raw.get("y")) and isinstance(color, str) and isinstance(pad, str)):
        return None
    nib = raw["nib"] if raw.get("nib") in NIBS else ""  # (a later version's is kept, and drawn as a round one)
    known = ("id", "x", "y", "p", "color", "pad", *["nib"] * bool(nib))
    return Stroke(raw["id"], raw["x"], raw["y"], tuple(p), color, pad, nib, {k: v for k, v in raw.items() if k not in known})
