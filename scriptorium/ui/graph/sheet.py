"""A graph made into shapes, to be saved as a picture (notebook/drawing.py). It's drawn on a canvas that's never shown, just as
it is on the screen, but all of it and as large as is wanted, and then read off that: so what's saved looks like what's seen.
Only handwriting is taken from the strokes themselves, as on the canvas it's made of dots."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable

from scriptorium.core import look
from scriptorium.notebook.arrange import Box
from scriptorium.notebook.drawing import Shape, arrowhead
from scriptorium.notebook.graph import PAD, Graph, Node
from scriptorium.notebook.ink import Stroke, curve
from scriptorium.ui.graph import ink
from scriptorium.ui.graph.board import Board
from scriptorium.ui.graph.colors import color_of
from scriptorium.ui.graph.contents import Contents
from scriptorium.ui.theme import TEXT

try:
    from PIL import ImageTk
except ImportError:                                     # run from the sources without Pillow
    ImageTk = None

ROOM = 24                                               # units left round what's drawn
LEFT_OUT = {"grid", "over", "ink", "plain", "word"}     # what's on a canvas and not on the graph


def part_of(graph: Graph, ids: Iterable[str]) -> Graph:
    """Some of a graph: these nodes and strokes, the lines between them, and what's on the pads among them."""
    ids, out = set(ids), Graph()
    out.nodes = {i: n for i, n in graph.nodes.items() if i in ids}
    out.edges = {i: e for i, e in graph.edges.items() if e.a in ids and e.b in ids}
    out.strokes = {i: s for i, s in graph.strokes.items() if i in ids or s.pad in ids}
    return out


class Sheet(Board):
    """A graph on a canvas that isn't shown: `box` is the part of the plane that's on it, and `scale` how many pixels a unit
    takes."""

    def __init__(self, parent: tk.Misc, family: str, contents: Contents, graph: Graph, box: Box, scale: float):
        super().__init__(parent, scale, family, contents, lambda: None)
        self.graph, cam = graph, self.camera
        cam.k = scale
        cam.x, cam.y = box[0] - ROOM, box[1] - ROOM
        cam.size = self.size = (max(1, round((box[2] - box[0] + 2 * ROOM) * scale)),
                                max(1, round((box[3] - box[1] + 2 * ROOM) * scale)))

    def shapes(self) -> list[Shape]:
        """Everything that's on it."""
        self.draw()
        while self._to_set or self._job is not None:    # (what there wasn't time for)
            if self._job is not None:
                self.c.after_cancel(self._job)
            self._catch_up()
        out, pads = [], set()
        for item in self.c.find_all():
            tags = set(self.c.gettags(item))
            i = next((self._ids[t] for t in tags if t in self._ids), "")
            n = self.graph.nodes.get(i)
            if tags & LEFT_OUT:
                continue
            if n is not None and n.kind == PAD:         # (its paper, and what's written on it, once and as shapes)
                if i not in pads:
                    pads.add(i)
                    out += self._pad(n)
                if self.c.type(item) != "rectangle" or self.c.itemcget(item, "fill"):
                    continue
            out += self._item(item)
        return out + [self._stroke(s, *self.camera.out((s.x, s.y)),
                                   self.camera.k) for s in self.graph.strokes.values() if not s.pad]

    def close(self):
        """It's done with."""
        for job in (self._job, self._draw_job, self.ink._job):
            if job is not None:
                self.c.after_cancel(job)
        self.c.destroy()

    # ------------------------------------------------------------ handwriting
    @staticmethod
    def _stroke(s: Stroke, x: float, y: float, k: float, clip: Box | None = None) -> Shape:
        return Shape("ink", tuple(v for px, py, w in curve(s.points, k, 4.0) for v in (px + x, py + y, w)),
                     color_of(s.color, TEXT),
                     nib=s.nib, clip=clip)

    def _pad(self, n: Node) -> list[Shape]:
        b, u = self.camera.box(n.box), self.camera.k * n.scale
        out = [Shape("box", b, ink.paper_of(n))]
        out += [Shape("line", (b[0], b[1] + y, b[2], b[1] + y), ink.line_of(n, strong), width=max(1.0, .6 * u))
                for y, strong in ink.ruling(n, u, 0, b[3] - b[1])]
        return out + [self._stroke(s, b[0] + s.x * u, b[1] + s.y * u, u, b) for s in self.graph.on_pad(n.id)]

    # ------------------------------------------------------------ what's on the canvas
    def _item(self, item: int) -> list[Shape]:
        c, kind, p = self.c, self.c.type(item), tuple(self.c.coords(item))

        def get(name: str) -> str:
            return c.itemcget(item, name)
        if kind in ("rectangle", "oval", "polygon"):
            line = get("outline")
            width = float(get("width"))
            what = {"rectangle": "box", "oval": "oval", "polygon": "area"}[kind]
            return [Shape(what, p, get("fill"), line if width else "", width, _dash(get("dash"), width))]
        if kind == "line":
            return self._line_shapes(p, get)
        if kind == "text":
            return self._text(p, get)
        if kind == "image" and ImageTk is not None:
            photo = next((x for x in self._photos() if str(x) == get("image")), None)
            if photo is not None:
                return [Shape("picture", (*p, p[0] + photo.width(), p[1] + photo.height()), picture=ImageTk.getimage(photo))]
        return []

    def _photos(self) -> Iterable:
        pictures = self.contents.pictures
        return list(pictures._made.values()) if pictures is not None else []

    @staticmethod
    def _line_shapes(p: tuple[float, ...], get: Callable[[str], str]) -> list[Shape]:
        """A line, with its arrowheads as shapes of their own."""
        fill, width, curved, arrow = get("fill"), float(get("width")), get("smooth") == "raw" and len(p) >= 8, get("arrow")
        its, heads = list(p), []
        size = float(get("arrowshape").split()[0])
        for end in ("first", "last"):
            if arrow in (end, "both"):
                tip, back = (p[:2], p[2:4]) if end == "first" else (p[-2:], p[-4:-2])
                corners = arrowhead(tip, back, size, width)
                heads.append(Shape("area", corners, fill))
                into = corners[4:6]
                if end == "first":
                    its[:2] = into
                else:
                    its[-2:] = into
        return [Shape("line", tuple(its), fill, width=width, dash=_dash(get("dash"), width), curved=curved), *heads]

    def _text(self, p: tuple[float, ...], get: Callable[[str], str]) -> list[Shape]:
        """A text, a shape for each of its lines: where it's broken is worked out as Tk does it."""
        words, room, anchor = get("text"), float(get("width")), get("anchor").replace("center", "")
        family, size, *how = self.c.tk.splitlist(get("font"))
        its = (family, int(size), *(w for part in how for w in part.split()))
        px, measure = abs(int(size)), lambda t: self.painter.width(its, t)
        lines: list[str] = []
        for row in words.split("\n"):
            while room and measure(row) > room and " " in row.strip():
                cut = next((k for k in range(len(row) - 1, 0, -1) if row[k] == " " and measure(row[:k]) <= room),
                           row.find(" ", 1))
                lines.append(row[:cut])
                row = row[cut + 1:]
            lines.append(row)
        font = self.painter.made(its)
        ascent, high = font.metrics("ascent"), font.metrics("linespace")
        whole = max(map(measure, lines), default=0)
        x = p[0] - (whole if "e" in anchor else 0 if "w" in anchor else whole / 2)
        y = p[1] - (0 if "n" in anchor else high * len(lines) if "s" in anchor else high * len(lines) / 2)
        middle = get("justify") == "center"
        return [Shape("text", (x + ((whole - measure(t)) / 2 if middle else 0), y + n * high + ascent), get("fill"), text=t,
                      font=(family, px, *its[2:]), wide=measure(t)) for n, t in enumerate(lines) if t.strip()]


def _dash(its: str, width: float) -> tuple[float, ...]:
    """A line's gaps, as Tk says them: numbers, or signs that stand for some."""
    if not its:
        return ()
    if its[0].isdigit():
        return tuple(float(x) for x in its.split())
    k = max(1.0, width)
    return tuple(v * k for sign in its for v in ({".": 2, "-": 6, "_": 8, ",": 4}.get(sign, 4), 4))


def in_light(color: str) -> str:
    """The colour that the light theme has in place of one of the dark theme's."""
    return look.light_for(color)
