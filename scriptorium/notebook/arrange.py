"""Where things on a graph are and go: the curve of a line between two boxes, snapping to what's near, lining boxes up. Only
sums: a box is (left, top, right, bottom)."""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

Box = tuple[float, float, float, float]
Point = tuple[float, float]
OUT = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}      # which way each side faces
HANDLES = ("nw", "n", "ne", "e", "se", "s", "sw", "w")


def middle(box: Box) -> Point:
    """The middle of a box."""
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def around(boxes: Iterable[Box]) -> Box:
    """The box round all of these."""
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


def within(box: Box, frame: Box) -> bool:
    """Whether a box is wholly inside another."""
    return frame[0] <= box[0] and frame[1] <= box[1] and box[2] <= frame[2] and box[3] <= frame[3]


ACROSS = .25                                            # a line goes across, and not down, from this much as far across
OPPOSITE = {"top": "bottom", "right": "left", "bottom": "top", "left": "right"}


def touches(a: Box, b: Box) -> bool:
    """Whether two boxes have any place in common."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ---------------------------------------------------------------- lines

def nearest_sides(a: Box, b: Box) -> tuple[str, str]:
    """The sides of two boxes that a line between them should go from and to."""
    across = max(b[0] - a[2], a[0] - b[2])              # how far apart they are, side by side and one over the other
    down = max(b[1] - a[3], a[1] - b[3])
    (ax, ay), (bx, by) = middle(a), middle(b)
    if across < 0 and down < 0:                         # one is on the other
        across, down = abs(bx - ax), abs(by - ay)
    if across >= down or across > 0 and across >= down * ACROSS:
        return ("right", "left") if bx >= ax else ("left", "right")
    return ("bottom", "top") if by >= ay else ("top", "bottom")


def on_side(box: Box, side: str) -> Point:
    """The middle of a side of a box."""
    x, y = middle(box)
    return {"top": (x, box[1]), "right": (box[2], y), "bottom": (x, box[3]), "left": (box[0], y)}[side]


def curve(p: Point, p_side: str, q: Point, q_side: str = "") -> tuple[float, ...]:
    """A line from p, on this side of something, to q: the four points of a Bézier curve, as one row of numbers. Without a
    side at q (it's still being drawn) it comes in straight."""
    far = math.hypot(q[0] - p[0], q[1] - p[1])
    (dx, dy) = OUT[p_side]
    ahead = (q[0] - p[0]) * dx + (q[1] - p[1]) * dy
    reach = far * (0.4 if ahead > 0 else 0.7)           # (it swings out farther to go back past where it began)
    if q_side:
        ex, ey = OUT[q_side]
        end = q[0] + ex * reach, q[1] + ey * reach
    else:
        end = q
    return *p, p[0] + dx * reach, p[1] + dy * reach, *end, *q


def side_at(box: Box, p: Point) -> str:
    """The side of a box that a place in it or beside it belongs to."""
    (x, y), wide, high = middle(box), max(box[2] - box[0], 1e-9), max(box[3] - box[1], 1e-9)
    dx, dy = (p[0] - x) / wide, (p[1] - y) / high
    if abs(dx) >= abs(dy):
        return "right" if dx >= 0 else "left"
    return "bottom" if dy >= 0 else "top"


def routed(p: Point, p_side: str, q: Point, q_side: str, a: Box, b: Box) -> tuple[float, ...]:
    """A line from a side of box `a` to a side of box `b` that were chosen, and needn't face each other: the shortest of some
    curves that goes round both, and not over what's in them."""
    its = curve(p, p_side, q, q_side)
    if touches(a, b) or not _crosses(its, a, b):
        return its
    gap = .1 * min(a[2] - a[0], a[3] - a[1], b[2] - b[0], b[3] - b[1])
    size = max(a[2] - a[0], a[3] - a[1], b[2] - b[0], b[3] - b[1])
    (dx, dy), (ex, ey) = OUT[p_side], OUT[q_side]
    ways = []
    for out in (.35, .7, 1.2):                          # how far it goes out from the sides, and to which hand
        for far in (0, .4, .7, 1.1, 1.6, 2.4):
            for x, y in ((0, -1), (0, 1), (-1, 0), (1, 0)) if far else ((0, 0),):
                r, x, y = out * size, x * far * size, y * far * size
                way = (*p, p[0] + dx * r + x, p[1] + dy * r + y, q[0] + ex * r + x, q[1] + ey * r + y, *q)
                ways.append((sum(math.hypot(way[n + 2] - way[n], way[n + 3] - way[n + 1]) for n in (0, 2, 4)), way))
    ways = [way for _, way in sorted(ways) if not _crosses(way, a, b)]
    return next((way for way in ways if not _crosses(way, a, b, gap)), ways[0] if ways else its)


def _crosses(its: tuple[float, ...], a: Box, b: Box, gap: float = 0) -> bool:
    """Whether a curve goes over the inside of either box; or with a gap, whether it's nearer than that to one of them, except
    where it begins and ends, which is on their sides."""
    near, end = gap or -1e-6 * max(1.0, *(abs(v) for v in its)), 3 if gap else 1
    for n in range(end, 25 - end):
        x, y = on_curve(its, n / 24)
        if any(box[0] - near < x < box[2] + near and box[1] - near < y < box[3] + near for box in (a, b)):
            return True
    return False


def on_curve(its: tuple[float, ...], t: float) -> Point:
    """The place that's this much of the way along a curve, from 0 to 1."""
    u = 1 - t
    k = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
    return sum(a * b for a, b in zip(k, its[0::2])), sum(a * b for a, b in zip(k, its[1::2]))


# ---------------------------------------------------------------- moving and sizing

def fine(value: float, zoom: float) -> float:
    """A place rounded to no more than a pixel at this zoom: to whole numbers, or as fine as is needed when zoomed in."""
    if zoom <= 1:
        return float(round(value))
    digits = math.ceil(math.log10(zoom))
    return round(value, digits)


def snapped(box: Box, others: Iterable[Box], near: float) -> tuple[float, float, list[tuple[Point, Point]]]:
    """How far to shift a box that's being moved so that it lines up with one that's near (its edges or its middle, within
    `near`), and the lines that show what with: (across, down, [(from, to)])."""
    best = [(near, 0.0, None), (near, 0.0, None)]
    others = list(others)
    for other in others:
        for way in (0, 1):
            mine = (box[way], (box[way] + box[way + 2]) / 2, box[way + 2])
            its = (other[way], (other[way] + other[way + 2]) / 2, other[way + 2])
            for i, a in enumerate(mine):
                for j, b in enumerate(its):
                    if (i == 1) == (j == 1) and abs(b - a) < best[way][0]:      # (middles only with middles)
                        best[way] = abs(b - a), b - a, b
    dx, dy = best[0][1], best[1][1]
    now = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
    lines = []
    for way, (_, _, at) in enumerate(best):
        if at is None:
            continue
        along = 1 - way
        its = [b for b in others if any(abs(v - at) < near * 1e-6 for v in (b[way], (b[way] + b[way + 2]) / 2, b[way + 2]))]
        lo = min(now[along], *(b[along] for b in its))
        hi = max(now[along + 2], *(b[along + 2] for b in its))
        lines.append(((at, lo), (at, hi)) if way == 0 else ((lo, at), (hi, at)))
    return dx, dy, lines


def resized(box: Box, handle: str, dx: float, dy: float, least: tuple[float, float], same_shape: bool = False) -> Box:
    """A box with one of its HANDLES pulled this far, but not made smaller than `least`. `same_shape` keeps its proportions,
    for a corner."""
    left, top, right, bottom = box
    wide, high = right - left, bottom - top
    w = max(least[0], wide + (dx if "e" in handle else -dx if "w" in handle else 0))
    h = max(least[1], high + (dy if "s" in handle else -dy if "n" in handle else 0))
    if same_shape and len(handle) == 2:
        k = max(w / wide, h / high, least[0] / wide, least[1] / high)
        w, h = wide * k, high * k
    if "w" in handle:
        left = right - w
    if "n" in handle:
        top = bottom - h
    return left, top, left + w, top + h


# ---------------------------------------------------------------- several at once

ALIGN = {"left": (0, 0), "center": (0, 1), "right": (0, 2), "top": (1, 0), "middle": (1, 1), "bottom": (1, 2)}


def aligned(boxes: Mapping[str, Box], how: str) -> dict[str, Point]:
    """Where each box goes (its left and top) to line them up by their left sides, middles, bottoms: see ALIGN."""
    way, part = ALIGN[how]
    whole = around(boxes.values())
    out = {}
    for i, b in boxes.items():
        at = [b[0], b[1]]
        size = b[way + 2] - b[way]
        at[way] = whole[way] if part == 0 else (whole[way] + whole[way + 2] - size) / 2 if part == 1 else whole[way + 2] - size
        out[i] = (at[0], at[1])
    return out


def spread(boxes: Mapping[str, Box], down: bool = False) -> dict[str, Point]:
    """Where each box goes to have as much room between each and the next, from the first to the last, across or down."""
    way = int(down)
    order = sorted(boxes, key=lambda i: boxes[i][way] + boxes[i][way + 2])
    whole = around(boxes.values())
    gap = (whole[way + 2] - whole[way] - sum(b[way + 2] - b[way] for b in boxes.values())) / max(1, len(boxes) - 1)
    out, at = {}, whole[way]
    for i in order:
        b = boxes[i]
        out[i] = (b[0], at) if down else (at, b[1])
        at += b[way + 2] - b[way] + gap
    return out


def free_place(box: Box, others: Iterable[Box], gap: float) -> Point:
    """The left and top for something new that would be in `box`: there, or as near as there's room for it."""
    others, (wide, high) = list(others), (box[2] - box[0], box[3] - box[1])
    for ring in range(12):
        for x, y in sorted(((x, y) for x in range(-ring, ring + 1) for y in range(-ring, ring + 1) if max(abs(x),
                                                                                                          abs(y)) == ring),
                           key=lambda p: (abs(p[0]) + abs(p[1]), -p[0], -p[1])):
            left, top = box[0] + x * (wide + gap) / 2, box[1] + y * (high + gap) / 2
            its = left - gap / 2, top - gap / 2, left + wide + gap / 2, top + high + gap / 2
            if not any(touches(its, o) for o in others):
                return left, top
    return box[0], box[1]


def seen_part(its: tuple[float, ...], view: Box, fine_: float = 24.0) -> list[list[float]]:
    """What can be seen of a long curve, as rows of points close enough together to look like one: [[x, y, x, y, …], …]. The
    rest of it, which can be millions of pixels, is left out."""
    out: list[list[float]] = []

    def go(c: tuple[float, ...], depth: int):
        xs, ys = c[0::2], c[1::2]
        if min(xs) > view[2] or max(xs) < view[0] or min(ys) > view[3] or max(ys) < view[1]:
            return
        if depth > 60 or max(max(xs) - min(xs), max(ys) - min(ys)) <= fine_:
            if out and out[-1][-2:] == [c[0], c[1]]:
                out[-1] += [c[6], c[7]]
            else:
                out.append([c[0], c[1], c[6], c[7]])
            return
        x0, y0, x1, y1, x2, y2, x3, y3 = c              # (de Casteljau's halving)
        ax, ay, bx, by, cx, cy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 + x2) / 2, (y1 + y2) / 2, (x2 + x3) / 2, (y2 + y3) / 2
        dx, dy, ex, ey = (ax + bx) / 2, (ay + by) / 2, (bx + cx) / 2, (by + cy) / 2
        fx, fy = (dx + ex) / 2, (dy + ey) / 2
        go((x0, y0, ax, ay, dx, dy, fx, fy), depth + 1)
        go((fx, fy, ex, ey, cx, cy, x3, y3), depth + 1)
    go(tuple(its), 0)
    return out
