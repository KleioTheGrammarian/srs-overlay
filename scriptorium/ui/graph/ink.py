"""Handwriting on the graph's canvas. What's on the surface itself is drawn on see-through tiles that lie over everything
else, a tile at a time, so that a graph can have thousands of strokes; what's on a pad is part of the pad's picture.

While there isn't time to draw them well (just after zooming) strokes are plain lines, which Tk has at once. Without
Pillow they stay so."""
from __future__ import annotations

import math
import time
from collections.abc import Container, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.notebook.arrange import Box
from scriptorium.notebook.graph import Node
from scriptorium.notebook.ink import BROAD, Stroke, curve, edge, touched
from scriptorium.ui.graph.colors import color_of
from scriptorium.ui.theme import LINE, TEXT, mix

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError:                                     # run from the sources without Pillow
    Image = ImageDraw = ImageTk = None

if TYPE_CHECKING:
    from scriptorium.ui.graph.board import Board

TILE = 256                                              # pixels
FINE = 3                                                # how many times as large it's drawn, to be smooth when it's made small
A_DRAW, A_SHIFT, A_SLICE = 0.035, 0.012, 0.015          # seconds spent on tiles while drawing, while the view is moved about,
                                                        # and at a time afterwards
A_PAD, AT_ONCE = 0.012, 12                              # seconds spent on a pad while drawing, and so many strokes at a time
KEPT_PADS = 40                                          # how many pads' pictures are kept
CELL = 512                                              # a pad larger than the canvas is drawn in parts of so many pixels
WIDEST = 3000                                           # pixels: a line wider than this isn't drawn
PAPER = pick("#2B2C35", "#FFFFFF")
RULED, LETTERS = 32, 28                                 # units between the lines of ruled paper, and of paper for letters
SEE_THROUGH = [max(1, v) for v in range(256)]           # (Tk is very slow with wholly see-through parts: these are almost)


@dataclass
class _PadPicture:
    """How a pad was drawn last. `x` and `y` are where its picture begins on it, in pixels."""
    id: str
    key: tuple
    x: float
    y: float
    u: float                                            # how many pixels a unit takes
    paper: object                                       # it without anything written on it,
    picture: object                                     # and with
    left: list[Stroke]                                  # what's still to be written on it,
    on: dict[str, Stroke]                               # and all that is, or will be
    shown: object = None                                # what's shown meanwhile, if not the picture
    photo: object = None                                # what Tk shows


class InkLayer:
    """The strokes of a Board's graph."""

    def __init__(self, board: Board):
        self.board, self.c = board, board.c
        self.lifted: set[str] = set()                   # strokes that are being moved: not on the tiles, but plain lines
        self._tiles: dict[tuple[int, int], tuple] = {}  # {(across, down): (its item, what Tk shows, the picture)}
        self._want: list[tuple[int, int]] = []
        self._curves: dict[str, tuple] = {}             # {id: (the stroke, its zoom, its curve in pixels, the box that's in)}
        self._boxes: dict[str, tuple[Stroke, Box, Box]] = {}        # {id: (the stroke, its box, the box its curve is in)}
        self._seen: dict[str, Box] = {}                 # {the id of one on the surface: where on the canvas it was drawn}
        self._pads: dict[str, _PadPicture] = {}
        self._job = None

    # ------------------------------------------------------------ strokes
    def box(self, s: Stroke) -> Box:
        """A stroke's box: worked out once."""
        return self._measured(s)[1]

    def _room(self, s: Stroke) -> Box:
        """The box that a stroke's curve is surely in: it can go a little beyond the points that it goes through."""
        return self._measured(s)[2]

    def _measured(self, s: Stroke) -> tuple[Stroke, Box, Box]:
        got = self._boxes.get(s.id)
        if got is None or got[0] is not s:
            p, b = s.points, s.box
            far = max(math.hypot(p[n + 3] - p[n], p[n + 4] - p[n + 1]) for n in range(0, len(p) - 3, 3)) * .3
            got = self._boxes[s.id] = s, b, (b[0] - far, b[1] - far, b[2] + far, b[3] + far)
        return got

    def _curve(self, s: Stroke, k: float) -> tuple[list, Box]:
        """A stroke's curve in pixels, from where it begins, and the box that's in."""
        got = self._curves.get(s.id)
        if got is None or got[0].points is not s.points or got[1] != k:
            its = curve(s.points, k)
            half = max(q[2] for q in its) / 2 + 1
            xs, ys = [q[0] for q in its], [q[1] for q in its]
            got = self._curves[s.id] = s, k, its, (min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half)
        return got[2], got[3]

    def _on_canvas(self, s: Stroke) -> Box:
        """Where a stroke of the surface is on the canvas, with some room for how far its curve goes beyond its points."""
        x0, y0, x1, y1 = self.board.camera.box(self._room(s))
        return x0 - 2, y0 - 2, x1 + 2, y1 + 2

    def _free(self) -> list[Stroke]:
        """The strokes on the surface itself."""
        return [s for s in self.board.graph.strokes.values() if not s.pad]

    # ------------------------------------------------------------ the tiles
    def forget(self):
        """Another graph is open."""
        for its in (self._curves, self._boxes, self._seen, self._pads):
            its.clear()
        self.lifted.clear()

    def draw(self):
        """Draw all that can be seen, after everything else has been: the canvas is empty of it."""
        self._tiles.clear()
        self._want.clear()
        self._seen.clear()
        if self._job is not None:
            self.c.after_cancel(self._job)
            self._job = None
        if len(self._curves) > 2 * len(self.board.graph.strokes) + 100:
            self._curves.clear()
        self.show_new()

    def show_new(self, seconds: float = A_DRAW):
        """Draw the tiles that have come into view, those there's time for."""
        cam, view = self.board.camera, self.board.camera.view
        plane = cam.seen(TILE + 4)
        strokes = []
        for s in self._free():
            b = self._room(s)
            if s.id not in self.lifted and b[0] < plane[2] and b[2] > plane[0] and b[1] < plane[3] and b[3] > plane[1]:
                strokes.append(s)
                self._seen[s.id] = self._on_canvas(s)
        if Image is None:
            self._plain(strokes)
            return
        want = {t for s in strokes for t in self._under(self._seen[s.id], view)} - set(self._tiles)
        self._again()
        if want:
            self._want += sorted(want - set(self._want))
            self._go_on(seconds)
            if self._want:                              # until there's been time for the rest
                left = set(self._want)
                self._plain([s for s in strokes if left & set(self._under(self._seen[s.id], view))])

    @staticmethod
    def _under(b: Box, view: Box, of: Container | None = None) -> list[tuple[int, int]]:
        """The tiles that a box of the canvas is on, of those that are in view or partly so; or only those among some."""
        x0, y0 = (int(max(b[n], view[n] // TILE * TILE) // TILE) for n in (0, 1))
        x1, y1 = (int(min(b[n], view[n]) // TILE) for n in (2, 3))
        return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if of is None or (x, y) in of]

    def _go_on(self, seconds: float = A_SLICE):
        """Draw some of the tiles that are wanted, and of what's written on the pads."""
        self._job = None
        until = time.perf_counter() + seconds
        while self._want and time.perf_counter() < until:
            self._tile(self._want.pop(0))
        if not self._want:
            self.c.delete("plain")
            for got in self._pads.values():
                while got.left and time.perf_counter() < until:
                    self._write_pad(got)
        self._again()

    def _again(self):
        """Come back for what there wasn't time for."""
        if self._job is None and (self._want or any(got.left for got in self._pads.values())):
            self._job = self.c.after(1, self._go_on)

    @property
    def busy(self) -> bool:
        """Whether there are tiles still to be drawn."""
        return self._job is not None

    def _tile(self, at: tuple[int, int]):
        """Draw a tile, or take it away if there's nothing on it."""
        x0, y0 = at[0] * TILE, at[1] * TILE
        cam, its = self.board.camera, []
        for i, s in self.board.graph.strokes.items():   # (in their order: the last is on top)
            b = self._seen.get(i)
            if b is None or i in self.lifted:
                continue
            if b[0] <= x0 + TILE and b[2] >= x0 and b[1] <= y0 + TILE and b[3] >= y0:
                x, y = cam.out((s.x, s.y))
                its_curve, box = self._curve(s, cam.k)
                its.append((its_curve, x - x0, y - y0, color_of(s.color, TEXT), box, s.nib))
        old = self._tiles.pop(at, None)
        if not its:
            if old is not None:
                self.c.delete(old[0])
            return
        self._put(at, painted(its, TILE, TILE), old)

    def _put(self, at: tuple[int, int], picture, old: tuple | None):
        """Show a tile's picture."""
        if old is not None:
            old[1].paste(shown(picture))
            self._tiles[at] = old[0], old[1], picture
            return
        made = ImageTk.PhotoImage(shown(picture), master=self.c)
        item = self.c.create_image(at[0] * TILE, at[1] * TILE, image=made, anchor="nw", tags=("ink", "drawn"))
        self._tiles[at] = item, made, picture

    def _on_top(self, s: Stroke, tiles: Iterable[tuple[int, int]]):
        """Draw a new stroke over what's on its tiles already: much quicker than drawing them again."""
        cam = self.board.camera
        (its, box), (x, y), color = self._curve(s, cam.k), cam.out((s.x, s.y)), color_of(s.color, TEXT)
        for at in tiles:
            old = self._tiles.get(at)
            if old is None:                             # (there can be something on it that's just out of view)
                self._tile(at)
                continue
            new = painted([(its, x - at[0] * TILE, y - at[1] * TILE, color, box, s.nib)], TILE, TILE)
            self._put(at, Image.alpha_composite(old[2], new), old)

    def _plain(self, strokes: Iterable[Stroke], tag: str = "plain"):
        """Strokes as Tk's own lines, straight from point to point and all of one width."""
        cam = self.board.camera
        k = cam.k
        for s in strokes:
            x, y = cam.out((s.x, s.y))
            wide = max(s.points[2::3]) * k
            if wide > WIDEST:
                continue
            row = [0.0] * (len(s.points) // 3 * 2)
            row[0::2] = [v * k + x for v in s.points[0::3]]
            row[1::2] = [v * k + y for v in s.points[1::3]]
            self._lines(row, wide, s, ("ink", tag, "drawn"))

    def _lines(self, row: list[float], wide: float, s: Stroke, tags: tuple):
        """A stroke through these places, as Tk can draw it."""
        color = color_of(s.color, TEXT)
        if s.nib != BROAD:
            self.c.create_line(*row, fill=color, width=max(1.0, wide * .85), capstyle="round", joinstyle="round", tags=tags)
            return
        for x, y, x2, y2 in zip(row[0::2], row[1::2], row[2::2], row[3::2]):
            swept(self.c, x, y, x2, y2, wide, color, tags)

    def shifted(self):
        """The view was shifted: draw what has come into view, and let go of what's far out of it."""
        view = self.board.camera.view
        for (x, y), its in list(self._tiles.items()):
            if not (view[0] - 2 * TILE < x * TILE < view[2] + TILE and view[1] - 2 * TILE < y * TILE < view[3] + TILE):
                self.c.delete(its[0])
                del self._tiles[x, y]
        self._want = [t for t in self._want if t not in self._tiles]
        if Image is None:
            self.c.delete("plain")
        self.show_new(A_SHIFT)

    def changed(self, ids: Iterable[str]) -> set[str]:
        """These strokes were put on the graph, changed or taken off: draw where they are, and were. (Ids of what else was
        taken off can be among them.) The pads among those they're on that must be drawn again for it."""
        view, tiles, ids = self.board.camera.view, set(), list(ids)
        strokes = self.board.graph.strokes
        pads: dict[str, list[str]] = {}
        if len(ids) == 1 and Image is not None and ids[0] not in self.lifted:
            s = strokes.get(ids[0])                     # one that was just written, on top of the others?
            if s is not None and next(reversed(strokes)) == s.id and s.id not in self._seen and not self._pads_with(s.id):
                if s.pad:
                    return set() if self._on_pad(s) else {s.pad}
                b = self._seen[s.id] = self._on_canvas(s)
                wanted = set(self._want)
                self._let_go(b, view)
                self._on_top(s, [t for t in self._under(b, view) if t not in wanted])
                return set()
        for i in ids:
            s, was = strokes.get(i), self._seen.pop(i, None)
            for pad in self._pads_with(i):
                pads.setdefault(pad, []).append(i)
            if was is not None:
                tiles |= set(self._under(was, view))
                self._let_go(was, view)
            if s is None:
                self._curves.pop(i, None)
                self._boxes.pop(i, None)
            elif s.pad:
                its = pads.setdefault(s.pad, [])
                if i not in its:
                    its.append(i)
            else:
                b = self._seen[i] = self._on_canvas(s)
                tiles |= set(self._under(b, view))
                self._let_go(b, view)
        if Image is None:
            if tiles:
                self.c.delete("plain")
                self.show_new()
        elif tiles:
            self._want = sorted(tiles) + [t for t in self._want if t not in tiles]
            self._go_on(.05)
        return {pad for pad, its in pads.items() if not self._mend_pad(pad, its)}

    def _pads_with(self, i: str) -> list[str]:
        """The pads that a stroke has been drawn on."""
        return [pad for pad, got in self._pads.items() if i in got.on]

    def _let_go(self, b: Box, view: Box):
        """Something in this box is different: the tiles under it that are out of view aren't right any more."""
        far = 3 * TILE
        for at in self._under(b, (view[0] - far, view[1] - far, view[2] + far, view[3] + far), self._tiles):
            if not self._under((at[0] * TILE, at[1] * TILE, (at[0] + 1) * TILE - 1, (at[1] + 1) * TILE - 1), view):
                self.c.delete(self._tiles.pop(at)[0])

    def lift(self, ids: Iterable[str]):
        """Take strokes off the tiles, to be moved as lines; or with none, put them back."""
        ids, was = set(ids), self.lifted
        if ids == was:
            return
        self.lifted = ids
        self.c.delete("lifted")
        self.changed(ids | was)

    def show_lifted(self, strokes: Iterable[Stroke]):
        """Show the strokes that are being moved where they are now."""
        self.c.delete("lifted")
        self._plain(strokes, "lifted")

    # ------------------------------------------------------------ what's under the pointer
    def at(self, x: float, y: float, near: float) -> str:
        """The stroke on the surface that passes this near to a place of the canvas, in pixels: its id, or ""."""
        cam = self.board.camera
        if Image is not None and not self._want and not self.lifted and not self._under((x - near, y - near, x + near,
                                                                                         y + near),
                                                                                       cam.view, self._tiles):
            return ""                                   # (there's nothing written about here)
        px, py = cam.into(x, y)
        r = near / cam.k
        for s in reversed(self._free()):
            b = self.box(s)
            if b[0] - r < px < b[2] + r and b[1] - r < py < b[3] + r and touched(s, px, py, r):
                return s.id
        return ""

    # ------------------------------------------------------------ pads
    def pad(self, n: Node, box: Box, u: float) -> tuple | None:
        """A pad's paper with what's written on it: (its picture, where it goes: left, top). Only the part that's in view,
        or near it, if it's larger than the canvas. None if it can't be made (without Pillow). If it's much, it's written
        on it bit by bit, and meanwhile it's as it was, only larger or smaller."""
        if Image is None:
            return None
        view = self.board.camera.view
        whole = box[2] - box[0] <= view[2] - view[0] + CELL and box[3] - box[1] <= view[3] - view[1] + CELL
        if whole:
            part = tuple(round(v) for v in box)
        else:
            part = (max(round(box[0]), int(view[0] // CELL) * CELL), max(round(box[1]), int(view[1] // CELL) * CELL),
                    min(round(box[2]), (int(view[2] // CELL) + 1) * CELL), min(round(box[3]),
                                                                               (int(view[3] // CELL) + 1) * CELL))
        w, h = part[2] - part[0], part[3] - part[1]
        if w < 1 or h < 1:
            return None
        left, top = round(part[0] - box[0]), round(part[1] - box[1])
        key = (w, h, left, top, u, n.text, n.color)
        old = self._pads.get(n.id)
        if old is None or old.key != key:
            paper = Image.new("RGB", (w, h), paper_of(n))
            d = ImageDraw.Draw(paper)
            for y, strong in ruling(n, u, top, top + h):
                d.line((0, y - top, w, y - top), fill=line_of(n, strong))
            its = self.board.graph.on_pad(n.id)
            got = _PadPicture(n.id, key, left, top, u, paper, paper.copy(), its, {s.id: s for s in its})
            until = time.perf_counter() + A_PAD
            while got.left and time.perf_counter() < until:
                self._write_pad(got)
            meanwhile = got.picture
            if got.left and old is not None:
                k = old.u / u
                meanwhile = got.shown = (old.shown or old.picture).transform(
                    (w, h), Image.Transform.AFFINE, (k, 0, left * k - old.x, 0, k, top * k - old.y), Image.Resampling.BILINEAR,
                    fillcolor=paper_of(n))
            got.photo = ImageTk.PhotoImage(meanwhile, master=self.c)
            self._pads.pop(n.id, None)
            self._pads[n.id] = old = got
            self._again()
            if len(self._pads) > KEPT_PADS:
                shown = self.board.shown()
                for i in [i for i in self._pads if i not in shown and i != n.id][:len(self._pads) - KEPT_PADS]:
                    del self._pads[i]
        return old.photo, part[0], part[1]

    def _write_pad(self, got: _PadPicture):
        """Draw some more of what's written on a pad; and when that was the last of it, show it."""
        its, got.left = got.left[:AT_ONCE], got.left[AT_ONCE:]
        self._write(got, its, got.picture, (0, 0))
        if not got.left:
            got.shown = None
            if got.photo is not None:
                got.photo.paste(got.picture)

    def _write(self, got: _PadPicture, strokes: list[Stroke], picture, at: tuple[int, int]):
        """Draw strokes on a picture that's a part of a pad's, from this place."""
        its = [(row, s.x * got.u - got.x - at[0], s.y * got.u - got.y - at[1], color_of(s.color, TEXT), b, s.nib) for s in strokes
               for row, b in (self._curve(s, got.u),)]
        over = painted(its, *picture.size)
        picture.paste(over, (0, 0), over)

    def _on_pad(self, s: Stroke) -> bool:
        """Draw a new stroke on its pad, over what's there. Whether the pad needn't be drawn again."""
        got = self._pads.get(s.pad)
        if got is None:
            return False
        got.on[s.id] = s
        if got.left:                                    # there's more to come, below it
            got.left.append(s)
        for picture in (got.shown, got.picture if not got.left else None):
            if picture is not None:
                self._write(got, [s], picture, (0, 0))
        got.photo.paste(got.shown or got.picture)
        return True

    def _mend_pad(self, pad: str, ids: list[str]) -> bool:
        """These strokes have changed, of those that are or were on a pad: draw the part of it that they're in again.
        Whether the pad needn't be drawn again."""
        got = self._pads.get(pad)
        if got is None or got.left or pad not in self.board.graph.nodes:
            self._pads.pop(pad, None)
            return False
        boxes = []
        for i in ids:
            for s in (got.on.pop(i, None), self.board.graph.strokes.get(i)):
                if s is not None and s.pad == pad:
                    boxes.append(self._room(s))
            if s is not None and s.pad == pad:          # (what it is now)
                got.on[i] = s
            else:
                self._boxes.pop(i, None)
        if not boxes:
            return True
        w, h = got.picture.size
        x0, y0 = (max(0, int(min(b[n] for b in boxes) * got.u - (got.x, got.y)[n]) - 1) for n in (0, 1))
        x1, y1 = (min((w, h)[n], int(max(b[n + 2] for b in boxes) * got.u - (got.x, got.y)[n]) + 2) for n in (0, 1))
        if x1 <= x0 or y1 <= y0:
            return True                                 # (that part can't be seen)
        part = got.paper.crop((x0, y0, x1, y1))
        near = (x0 + got.x) / got.u, (y0 + got.y) / got.u, (x1 + got.x) / got.u, (y1 + got.y) / got.u
        its = [s for s in self.board.graph.on_pad(pad) for b in (self._room(s),)
               if b[0] < near[2] and b[2] > near[0] and b[1] < near[3] and b[3] > near[1]]
        self._write(got, its, part, (x0, y0))
        got.picture.paste(part, (x0, y0))
        got.photo.paste(got.picture)
        return True

    def plain_pad(self, n: Node, box: Box, u: float, tag: str):
        """What's written on a pad as Tk's own lines, without Pillow. (They aren't cut off at its sides.)"""
        for s in self.board.graph.on_pad(n.id):
            its = self._curve(s, u)[0]
            row = [v for q in its for v in (box[0] + s.x * u + q[0], box[1] + s.y * u + q[1])]
            self._lines(row, max(q[2] for q in its), s, (tag, "node", "drawn"))


def swept(c, x: float, y: float, x2: float, y2: float, wide: float, color: str, tags: tuple):
    """What a broad nib leaves on a canvas from one place to another."""
    dx, dy, thick = edge(wide)
    c.create_polygon(x - dx, y - dy, x + dx, y + dy, x2 + dx, y2 + dy, x2 - dx, y2 - dy, fill=color, outline=color,
                     width=max(1.0, thick), joinstyle="round", tags=tags)


def paper_of(n: Node) -> str:
    """The colour of a pad's paper."""
    its = color_of(n.color, "")
    return mix(PAPER, its, .10) if its else PAPER


def line_of(n: Node, strong: bool) -> str:
    """The colour of the lines on it."""
    return mix(paper_of(n), LINE if not strong else TEXT, .75 if not strong else .30)


def ruling(n: Node, u: float, top: float, bottom: float) -> list[tuple[float, bool]]:
    """The lines on a pad's paper: how far down each is, in pixels, and whether it's one to write on. Paper for letters
    has them in fours: how high a tall letter goes, how high a small one, where they stand, and how low a tail goes."""
    gap = {"ruled": RULED, "letters": LETTERS}.get(n.text, 0) * u
    if gap < 4:
        return []
    out, k = [], max(1, int(top // gap))
    while k * gap < bottom:
        of_four = k % 5
        if n.text == "ruled":
            out.append((k * gap, False))
        elif of_four:
            out.append((k * gap, of_four == 3))
        k += 1
    return [q for q in out if q[0] >= top and q[0] < n.h / n.scale * u - 1]


def painted(its: list[tuple[list, float, float, str, Box, str]], w: int, h: int):
    """A see-through picture of strokes, each (its curve, where it begins, its colour, the box the curve is in, its nib), the
    last on top."""
    out, n = Image.new("RGBA", (w, h)), 0
    while n < len(its):
        first = n                                       # (those of one colour that follow each other are drawn together)
        while n < len(its) and its[n][3] == its[first][3]:
            n += 1
        row = its[first:n]
        left, top = max(0, int(min(q[1] + q[4][0] for q in row))), max(0, int(min(q[2] + q[4][1] for q in row)))
        right, bottom = min(w, int(max(q[1] + q[4][2] for q in row)) + 1), min(h, int(max(q[2] + q[4][3] for q in row)) + 1)
        if right <= left or bottom <= top:
            continue
        size = right - left, bottom - top
        mask = Image.new("L", (size[0] * FINE, size[1] * FINE))
        d = ImageDraw.Draw(mask)
        for q in row:
            (_broad if q[5] == BROAD else _stroke)(d, q[0], q[1] - left, q[2] - top, *size)
        layer = Image.new("RGBA", size, row[0][3])
        layer.putalpha(mask.reduce(FINE))
        out.alpha_composite(layer, (left, top))
    return out


def shown(picture):
    """A see-through picture as Tk can show it quickly."""
    picture = picture.copy()
    picture.putalpha(picture.getchannel("A").point(SEE_THROUGH))
    return picture


def _stroke(d, pts: list[tuple[float, float, float]], x: float, y: float, w: int, h: int):
    """Draw one stroke, FINE times as large: rows of points where it's as wide, rounded where they bend."""
    run, wide = [], 0
    before = None
    for q in pts:
        px, py, half = x + q[0], y + q[1], q[2] / 2
        now = max(1, round(q[2] * FINE))
        out = before is not None and (max(px, before[0]) < -half or min(px, before[0]) > w + half or
                                      max(py, before[1]) < -half or min(py, before[1]) > h + half)
        p = px * FINE, py * FINE
        if out or now > WIDEST:                         # this bit can't be seen
            if len(run) > 1:
                d.line(run, fill=255, width=wide, joint="curve")
            run = [p]
        elif run and now != wide and len(run) > 1:
            run.append(p)
            d.line(run, fill=255, width=wide, joint="curve")
            if wide > 3:                                # (so that there's no nick where the next begins)
                r = wide / 2 - .5
                d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=255)
            run = [p]
        else:
            run.append(p)
        wide, before = now, (px, py)
    if len(run) > 1:
        d.line(run, fill=255, width=wide, joint="curve")
    for q in (pts[0], pts[-1]):
        px, py, r = (x + q[0]) * FINE, (y + q[1]) * FINE, q[2] * FINE / 2
        if -r < px < w * FINE + r and -r < py < h * FINE + r and r < WIDEST:
            d.ellipse((px - r, py - r, px + r, py + r), fill=255)


def _broad(d, pts: list[tuple[float, float, float]], x: float, y: float, w: int, h: int):
    """Draw one stroke of a broad nib, FINE times as large: what its edge passes over from each point to the next."""
    for a, b in zip(pts, pts[1:]):
        ax, ay, bx, by, half = x + a[0], y + a[1], x + b[0], y + b[1], a[2] / 2
        if max(ax, bx) < -half or min(ax, bx) > w + half or max(ay, by) < -half or min(ay, by) > h + half or half > WIDEST:
            continue                                    # this bit can't be seen
        dx, dy, thick = edge(a[2])
        its = [(x * FINE, y * FINE) for x, y in ((ax - dx, ay - dy), (ax + dx, ay + dy), (bx + dx, by + dy),
                                                 (bx - dx, by - dy))]
        d.polygon(its, fill=255)
        d.line([*its, its[0]], fill=255, width=max(1, round(thick * FINE)))
