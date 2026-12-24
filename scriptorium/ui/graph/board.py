"""The canvas a graph is on: what's in view is drawn and the rest isn't, so a graph can be of any size. Moving about
shifts what's there and adds what comes into view; zooming draws it again.

What lies on what, from the bottom: the grid, frames (larger ones lower), lines, everything else in the graph's order, and
over them what shows what's chosen."""
from __future__ import annotations

import re
import time
import tkinter as tk
from bisect import bisect_right
from collections.abc import Callable, Iterable
from dataclasses import replace

from scriptorium.notebook.arrange import Box, around, curve, nearest_sides, on_side, routed, within
from scriptorium.notebook.graph import APP, FRAME, HEADING, Edge, Graph, Node
from scriptorium.notebook.layout import Page
from scriptorium.notebook.nodes import Shown
from scriptorium.ui.graph.camera import Camera
from scriptorium.ui.graph.colors import BOARD
from scriptorium.ui.graph.contents import Contents
from scriptorium.ui.graph.ink import InkLayer
from scriptorium.ui.graph.painter import GRID, HEAD, PADDING, ROW_HIGH, Painter
from scriptorium.ui.theme import ACCENT, ACCENT_HI, SELECT_BG

CHART_HIGH, SHARE_HIGH, LEGEND_HIGH = 118, 34, 40       # units: room for a chart; for one that lies on its side, and its names
A_FRAME, A_SLICE = 0.030, 0.012                         # seconds spent on setting text while drawing, and at a time afterwards
GRID_LEAST = 45                                         # pixels between the grid's lines, at least
DOT, DOT_OUT = 5, 13                                    # pixels: the dots that lines are pulled from, and how far out they are


LETTER = r"(?:[^\W_]|[\u0300-\u036f])"
WORD = re.compile(rf"{LETTER}+(?:[’'ʼ-]{LETTER}+)*[’ʼ]?")       # as a line can be from one


def word_side(word: Box, its: Box, other: Box) -> str:
    """Whether a line should leave a word from its top or its bottom: toward what it goes to, if that's over or under the
    box the word is in, or else the shorter way out of that box."""
    if other[1] >= its[3]:
        return "bottom"
    if other[3] <= its[1]:
        return "top"
    return "top" if word[1] - its[1] < its[3] - word[3] else "bottom"


def words_sides(a: Box, its_a: Box, b: Box, its_b: Box) -> tuple[str, str]:
    """The same of two words. If their boxes stand beside each other the line goes over both, or under both, whichever crosses
    less of what's in them."""
    if its_b[1] >= its_a[3]:
        return "bottom", "top"
    if its_a[1] >= its_b[3]:
        return "top", "bottom"
    over, under = a[1] - its_a[1] + b[1] - its_b[1], its_a[3] - a[3] + its_b[3] - b[3]
    return ("top", "top") if over <= under else ("bottom", "bottom")


class Board:
    """The canvas `c`, with the `graph` on it as the `camera` sees it. `chosen` has the ids of the nodes and lines that are
    chosen. `on_seen()` is called when something else has come into view, or its size has changed."""

    def __init__(self, parent, s: float, family: str, contents: Contents, on_seen: Callable[[], None]):
        self.s, self.contents, self.on_seen = s, contents, on_seen
        self.graph = Graph()
        self.camera = Camera(s)
        self.covered = (0, 0)                           # pixels at its left and its bottom that the tools are over
        self.chosen: set[str] = set()
        self.moving: dict[str, Node] = {}               # nodes as they'd be if they were let go of now
        c = self.c = tk.Canvas(parent, bg=BOARD, highlightthickness=0, takefocus=1, width=200, height=120, confine=False,
                               xscrollincrement=1, yscrollincrement=1)
        self.painter = Painter(self, family)
        self.ink = InkLayer(self)
        self.held: Callable[[], bool] = lambda: False   # whether to wait with drawing it all again: the pen is down
        self._tags: dict[str, str] = {}
        self._ids: dict[str, str] = {}
        self._shown: set[str] = set()                   # the ids of what's drawn
        self._large: set[str] = set()                   # and of what's cut off, which is drawn again when it's shifted
        self._places: dict[str, int] = {}               # where each node is in the order of the graph,
        self._places_of: Graph | None = None            # and of which graph that is
        self._to_set: set[str] = set()                  # nodes whose text isn't set yet
        self._job = self._draw_job = None
        self.guides: list = []
        self.hovered = ""
        self.word: tuple | None = None                  # the word that's open: (node, block, start, end)
        self._budget = 0.0
        self._paths: dict[str, tuple] = {}              # {a line's id: (its two boxes, its curve, the box it's in, its sides)}
        c.bind("<Configure>", self._sized)

    # ------------------------------------------------------------ what's where
    def tag(self, i: str) -> str:
        """The canvas tag of a node or a line. (An id from another program could have anything in it.)"""
        got = self._tags.get(i)
        if got is None:
            got = self._tags[i] = f"g{len(self._tags)}"
            self._ids[got] = i
        return got

    def node(self, i: str) -> Node | None:
        """A node as it's shown: while it's being moved, that's not where the graph has it."""
        return self.moving.get(i) or self.graph.nodes.get(i)

    def nodes(self) -> list[Node]:
        """Every node as it's shown, the lowest first."""
        return [self.moving.get(i, n) for i, n in self.graph.nodes.items()] if self.moving else list(self.graph.nodes.values())

    def order(self) -> dict[str, int]:
        """Each node's place in what lies on what."""
        if self._places_of is not self.graph or len(self._places) != len(self.graph.nodes):
            self._places, self._places_of = {i: k for k, i in enumerate(self.graph.nodes)}, self.graph
        return self._places

    def extent(self) -> Box | None:
        """The box round everything, or None if there's nothing."""
        its = [n.box for n in self.graph.nodes.values()] + [self.ink.box(s) for s in self.graph.strokes.values() if not s.pad]
        return around(its) if its else None

    def inside(self, frame: Node) -> list[str]:
        """What's in a frame, other frames too."""
        return [n.id for n in self.graph.nodes.values() if n.id != frame.id and within(n.box, frame.box)]

    def carried(self, ids: Iterable[str]) -> set[str]:
        """The nodes that move when these do: they themselves, and what's in the frames among them. (carried_ink() has the
        strokes.)"""
        out = {i for i in ids if i in self.graph.nodes}
        for i in list(out):
            if self.graph.nodes[i].kind == FRAME:
                out |= set(self.inside(self.graph.nodes[i]))
        return out

    def carried_ink(self, ids: Iterable[str]) -> set[str]:
        """The strokes on the surface that move when these do."""
        ids, strokes = set(ids), self.graph.strokes
        out = {i for i in ids if i in strokes and not strokes[i].pad}
        frames = [n.box for i in ids if (n := self.graph.nodes.get(i)) is not None and n.kind == FRAME]
        if frames:
            out |= {i for i, s in strokes.items() if not s.pad and any(within(self.ink.box(s), f) for f in frames)}
        return out

    # ------------------------------------------------------------ drawing
    def may_read(self, n: Node, path: str) -> bool:
        """Whether a picture can be shown now: it has been read, or there's time to. Otherwise that's done shortly."""
        if self.contents.pictures.ready(path) or self._budget > 0:
            began = time.perf_counter()
            self.contents.pictures.size(path)
            self._budget -= .008 + time.perf_counter() - began
            return True
        self._to_set.add(n.id)
        if self._job is None:
            self._job = self.c.after(1, self._catch_up)
        return False

    def page_of(self, n: Node) -> Page | None:
        """What's in a node, set in its width: at once if there's time, or else None, and it's done shortly."""
        got = self.contents.ready(n)
        if got is not None:
            return got
        if self._budget > 0 or n.id in self.moving:
            began = time.perf_counter()
            got = self.contents.page(n, self.painter.measure)
            self._budget -= time.perf_counter() - began
            return got
        self._to_set.add(n.id)
        if self._job is None:
            self._job = self.c.after(1, self._catch_up)
        return None

    def _catch_up(self):
        """Set some of the text that there wasn't time for, and draw it."""
        self._job = None
        its = [i for i in self._to_set if i in self._shown]
        self._to_set.clear()
        self._budget = A_SLICE
        if its:
            self.redraw(its, keep_budget=True)
        if self._to_set and self._job is None:
            self._job = self.c.after(1, self._catch_up)

    def draw_soon(self):
        """Draw everything again when there's a moment, and nothing's being written by hand: once, however often this is
        called."""
        if self._draw_job is None:
            self._draw_job = self.c.after_idle(self._draw_now)

    def _draw_now(self):
        if self.held():
            self._draw_job = self.c.after(80, self._draw_now)
        else:
            self.draw()

    def draw(self):
        """Draw everything that's in view."""
        if self._draw_job is not None:
            self.c.after_cancel(self._draw_job)
            self._draw_job = None
        self.c.delete("drawn")
        self.c.xview_moveto(0)
        self.c.yview_moveto(0)
        self.camera.origin = 0, 0
        self._shown.clear()
        self._large.clear()
        self.painter.pieces.clear()
        self._to_set.clear()
        self._budget = A_FRAME
        self._grid()
        self._add(self._in_view())
        self.ink.draw()
        self.show_chosen()
        self.on_seen()

    def shown(self) -> set[str]:
        """The ids of the nodes and lines that are drawn."""
        return self._shown

    def _in_view(self) -> set[str]:
        """The ids of the nodes and lines that can be seen."""
        view = self.camera.seen(30 * self.s)
        k = self.camera.k
        out = set()
        for n in self.nodes():
            x0, y0, x1, y1 = n.box
            if n.kind == HEADING:                       # (it's drawn larger than it is from afar)
                x1 += 400 * self.s / k
            elif n.kind == FRAME:                       # (and its title is over it)
                y0 -= 20 * self.s / k + 24 * n.scale
            if x0 < view[2] and x1 > view[0] and y0 < view[3] and y1 > view[1]:
                out.add(n.id)
        for e in self.graph.edges.values():
            reach = self._path(e)[3]
            if reach[0] < view[2] and view[0] < reach[2] and reach[1] < view[3] and view[1] < reach[3]:
                out.add(e.id)
        return out

    def _path(self, e: Edge) -> tuple:
        """(the nodes a line is between, itself, its curve on the plane, the box that's in, the sides it goes from and to)"""
        a, b = self.node(e.a), self.node(e.b)
        got = self._paths.get(e.id)
        pages = [self.contents.ready(n) if word else None for n, word in ((a, e.a_word), (b, e.b_word))]
        if got is None or got[0][0] is not a or got[0][1] is not b or got[1] is not e or \
                any(p is not q for p, q in zip(pages, got[5])):
            words = [self.word_box(n, word) if p is not None else None for n, word, p in zip((a, b), (e.a_word, e.b_word),
                                                                                             pages)]
            p, q = words[0] or a.box, words[1] or b.box
            near = nearest_sides(p, q)
            sides = e.a_side or near[0], e.b_side or near[1]
            if words[0] is not None and words[1] is not None:
                sides = words_sides(words[0], a.box, words[1], b.box)
            elif words[0] is not None:                  # (a word is left over or under it: beside it are others)
                sides = word_side(words[0], a.box, b.box), sides[1]
            elif words[1] is not None:
                sides = sides[0], word_side(words[1], b.box, a.box)
            ends = on_side(p, sides[0]), sides[0], on_side(q, sides[1]), sides[1]
            chosen = (e.a_side or e.b_side) and not any(words)
            its = routed(*ends, a.box, b.box) if chosen else curve(*ends)
            got = self._paths[e.id] = ((a, b), e, its, (min(its[0::2]), min(its[1::2]), max(its[0::2]), max(its[1::2])), sides,
                                       pages, [w for w in words if w is not None])
        return got

    # ------------------------------------------------------------ words that lines are from
    def _its_words(self, n: Node) -> Iterable[tuple]:
        """(a piece of what's in a node, the line it's on, where a word starts in it, where it ends) for every word, in
        order."""
        page = self.contents.ready(n)
        for line in page.lines if page is not None else ():
            for p in line.pieces:
                if p.look != "picture":
                    for m in WORD.finditer(p.text):
                        yield p, line, m.start(), m.end()

    def word_box(self, n: Node, word: tuple) -> Box | None:
        """Where a word of what's in a node is on the plane; None if it isn't there any more, or is below what can be seen."""
        its = [w for w in self._its_words(n) if w[0].text[w[2]:w[3]] == word[0]]
        if not its:
            return None
        p, line, a, z = its[min(word[1], len(its) - 1)]
        measure = self.painter.measure
        left = p.x + (measure(p.text[:a], p.level, p.style, p.greek) if a else 0)
        wide = measure(p.text[a:z], p.level, p.style, p.greek)
        top = ((HEAD + PADDING * .7) if self.contents.name(n) else PADDING * .8) + line.y
        x, y = n.x + (PADDING + left) * n.scale, n.y + top * n.scale
        if y + line.h * n.scale > n.y + n.h:
            return None
        return x, y + line.h * .12 * n.scale, x + wide * n.scale, y + line.h * .95 * n.scale

    def word_at(self, x: float, y: float) -> tuple[str, tuple] | None:
        """The word at a pixel: (the id of the node it's in, (the word, how many of the same are before it)), or None."""
        got = self.piece_at(x, y)
        if got is None or got[1].look == "picture":
            return None
        i, piece, letter = got
        n = self.node(i)
        its = [w for w in self._its_words(n)] if n is not None else []
        for k, (p, _, a, z) in enumerate(its):
            if p is piece and a <= letter < z:
                word = p.text[a:z]
                return i, (word, sum(q.text[b:c] == word for q, _, b, c in its[:k]))
        return None

    def path(self, e: Edge) -> tuple[float, ...]:
        """A line's curve on the plane."""
        return self._path(e)[2]

    def sides(self, e: Edge) -> tuple[str, str]:
        """The sides a line goes from and to."""
        return self._path(e)[4]

    def _add(self, ids: Iterable[str]):
        """Draw these, each where it lies among what's there."""
        ids = set(ids) - self._shown
        nodes = [n for i in ids if (n := self.node(i)) is not None]
        frames = sorted((n for n in nodes if n.kind == FRAME), key=lambda n: -n.w * n.h)
        others = sorted((n for n in nodes if n.kind != FRAME), key=lambda n: self.order()[n.id])
        for n in frames:
            self._one(n)
        for i in ids:
            e = self.graph.edges.get(i)
            if e is not None:
                self._line(e)
        before = sorted(self.order()[i] for i in self._shown if i in self.graph.nodes and self.graph.nodes[i].kind != FRAME)
        names = list(self.graph.nodes) if before and others else []
        for n in others:
            self._one(n)
            for k in before[bisect_right(before, self.order()[n.id]):]:
                over = self.tag(names[k])
                # (it was there already, and lies over this one; but from afar a heading may have nothing drawn)
                if self.c.find_withtag(over):
                    if self.c.find_withtag(self.tag(n.id)):
                        self.c.tag_lower(self.tag(n.id), over)
                    break
        self._shown |= {i for i in ids if i in self.graph.nodes or i in self.graph.edges}
        self._layers(bool(frames))

    def _one(self, n: Node):
        self.painter.node(n, self.tag(n.id))
        b, (w, h) = self.camera.box(n.box), self.camera.size
        if b[2] - b[0] > 2 * w or b[3] - b[1] > 1.2 * h:
            self._large.add(n.id)
        if self.word is not None and self.word[0] == n.id:
            self._show_word()

    def _line(self, e: Edge):
        for n, word in ((self.node(e.a), e.a_word), (self.node(e.b), e.b_word)):
            if word:                                    # (where its word is, is only known once that has been set)
                self.contents.page(n, self.painter.measure)
        (a, b), _, its, reach, _, _, words = self._path(e)
        self.painter.edge(e, self.tag(e.id), its, min(a.scale, b.scale), words)
        if max(reach[2] - reach[0], reach[3] - reach[1]) * self.camera.k > 2900:
            self._large.add(e.id)

    def _layers(self, frames: bool = True):
        """Put each kind of thing on the layer it's on."""
        c = self.c
        if frames:
            its = sorted((n for i in self._shown if (n := self.node(i)) is not None and n.kind == FRAME),
                         key=lambda n: n.w * n.h)
            for n in its:
                c.tag_lower(self.tag(n.id))
        if c.find_withtag("edge"):
            if c.find_withtag("node"):
                c.tag_lower("edge", "node")
            if c.find_withtag("frame"):
                c.tag_raise("edge", "frame")
            if c.find_withtag("inword") and c.find_withtag("node"):         # (over what the words are in)
                c.tag_raise("inword", "node")
        c.tag_lower("grid")
        c.tag_raise("ink")
        c.tag_raise("over")

    def redraw(self, ids: Iterable[str], keep_budget: bool = False):
        """Draw these nodes and lines again, with the lines of the nodes; and these strokes, with the pads they're on."""
        ids = set(ids)
        ids |= self.ink.changed(i for i in ids if i not in self.graph.nodes and i not in self.graph.edges)
        ids |= {e.id for e in self.graph.edges_of(ids)}
        for i in ids:
            self.c.delete(self.tag(i))
        self._shown -= ids
        self._large -= ids
        if not keep_budget:
            self._budget = A_FRAME
        self._places = {}
        self._drop_pieces()
        self._add(ids & self._in_view())
        self.show_chosen()

    def _drop_pieces(self):
        """Forget the text items that aren't there any more."""
        if len(self.painter.pieces) > 4000:
            there = set(self.c.find_withtag("node"))
            self.painter.pieces = {k: v for k, v in self.painter.pieces.items() if k in there}

    def _grid(self):
        """Lines behind it all, so that moving about can be seen."""
        c, cam = self.c, self.camera
        c.delete("grid")
        step = 20.0
        while step * cam.k < GRID_LEAST * self.s:
            step *= 5
        while step * cam.k > 5 * GRID_LEAST * self.s:
            step /= 5
        w, h = cam.size
        gap = step * cam.k
        ox, oy = cam.origin
        x, y = ox - (cam.x % step) * cam.k, oy - (cam.y % step) * cam.k
        while x < ox + w:
            c.create_line(x, oy, x, oy + h, fill=GRID, tags=("grid", "drawn"))
            x += gap
        while y < oy + h:
            c.create_line(ox, y, ox + w, y, fill=GRID, tags=("grid", "drawn"))
            y += gap
        c.tag_lower("grid")

    def _sized(self, e):
        if (e.width, e.height) != self.camera.size:
            self.camera.size = e.width, e.height
            self.draw_soon()

    # ------------------------------------------------------------ moving about
    def pan(self, dx: float, dy: float):
        """Shift the view by so many pixels."""
        c, dx, dy = self.c, round(dx), round(dy)
        self.camera.shift(dx, dy)
        c.xview_scroll(-dx, "units")
        c.yview_scroll(-dy, "units")
        now = self._in_view()
        gone = (self._shown - now) | self._large
        for i in gone:
            c.delete(self.tag(i))
        self._shown -= gone
        self._large -= gone
        self._budget = A_FRAME
        self._drop_pieces()
        self._grid()
        self._add(now - self._shown)
        self.ink.shifted()
        self.show_chosen()
        self.on_seen()

    def zoom_at(self, x: float, y: float, by: float):
        """Zoom in or out, with what's at this place of the canvas staying there."""
        self.camera.zoom_at(x, y, by)
        self.draw_soon()

    def fit(self, box: Box | None = None, most: float = 1.0):
        """Show everything, or all of this box."""
        box = box or self.extent()
        if box is None:
            self.camera.look_at((0, 0), 1.0)
        else:
            self.camera.fit(box, most, covered=self.covered)
        self.draw_soon()

    def show_node(self, n: Node):
        """Have a node in view, large enough to read."""
        cam = self.camera
        zoom = cam.zoom * n.scale
        b = cam.box(n.box)
        w, h = cam.size
        if .7 <= zoom <= 3 and within(b, cam.view):
            return
        best = min(1.0, .9 * w / self.s / (n.w / n.scale), max(.8, .9 * h / self.s / (n.h / n.scale))) / n.scale
        x, y = (n.x + n.w / 2, n.y + n.h / 2)
        cam.look_at((x, y), max(best, .5 / n.scale) if not .7 <= zoom <= 3 else None)
        if n.h * cam.k > h:                             # its top, if there isn't room for all of it
            cam.y = n.y - 20 * self.s / cam.k
        self.draw()

    # ------------------------------------------------------------ what's chosen, and other things over it
    def choose(self, ids: Iterable[str]):
        """Choose these nodes, lines and strokes, and nothing else."""
        g = self.graph                                  # (what's written on a pad goes with it, and isn't chosen by itself)
        ids = {i for i in ids if i in g.nodes or i in g.edges or i in g.strokes and not g.strokes[i].pad}
        if ids != self.chosen:
            changed, self.chosen = ids ^ self.chosen, ids
            its = changed & self._shown
            for i in its:
                self.c.delete(self.tag(i))
            self._shown -= its
            self._budget = A_FRAME
            self._add(its)
        self.show_chosen()

    def show_chosen(self):
        """Show the dots that lines are pulled from, the ends of a line that's chosen, and the guides."""
        c = self.c
        c.delete("over")
        r = DOT * self.s
        for i, side, (x, y) in self.dots():
            c.create_oval(x - r, y - r, x + r, y + r, fill=BOARD, outline=ACCENT_HI, width=max(1, 1.5 * self.s),
                          tags=("over", "drawn"))
        for _, (x, y) in self.ends():
            c.create_oval(x - r, y - r, x + r, y + r, fill=ACCENT, outline=BOARD, tags=("over", "drawn"))
        strokes = self.graph.strokes
        ink = [self.ink.box(strokes[i]) for i in self.chosen if i in strokes and i not in self.ink.lifted]
        if ink:
            b, near = self.camera.box(around(ink)), 5 * self.s
            c.create_rectangle(b[0] - near, b[1] - near, b[2] + near, b[3] + near, outline=ACCENT_HI, dash=(4, 3),
                               tags=("over", "drawn"))
        for p, q in self.guides:
            c.create_line(*self.camera.out(p), *self.camera.out(q), fill=ACCENT_HI, dash=(3, 3), tags=("over", "drawn"))

    def dots(self) -> list[tuple[str, str, tuple[float, float]]]:
        """The dots around a node that lines are pulled from: (its id, the side, where)."""
        i = self.hovered or (next(iter(self.chosen)) if len(self.chosen) == 1 else "")
        n = self.node(i)
        if n is None or self.moving:
            return []
        b = self.camera.box(n.box)
        if b[2] - b[0] < 46 * self.s or b[3] - b[1] < 22 * self.s:
            return []
        return [(i, side, p) for side, p in self.dots_of(n)]

    def dots_of(self, n: Node) -> list[tuple[str, tuple[float, float]]]:
        """Where the dots of a node are: (the side, where)."""
        b, out = self.camera.box(n.box), DOT_OUT * self.s
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return [("top", (x, b[1] - out)), ("right", (b[2] + out, y)), ("bottom", (x, b[3] + out)), ("left", (b[0] - out, y))]

    def ends(self) -> list[tuple[str, tuple[float, float]]]:
        """The two ends of the line that's chosen, which can be pulled elsewhere: ("a" or "b", where)."""
        e = self.graph.edges.get(next(iter(self.chosen))) if len(self.chosen) == 1 else None
        if e is None:
            return []
        its = self.path(e)
        return [("a", self.camera.out(its[:2])), ("b", self.camera.out(its[6:]))]

    # ------------------------------------------------------------ what's under the pointer
    def at(self, x: float, y: float) -> tuple[str, str]:
        """What's at a pixel: ("dot", side), ("end", "a" or "b"), ("ink", id), ("node", id), ("edge", id), or ("", "")."""
        near = (DOT + 4) * self.s
        for _, side, p in self.dots():
            if abs(p[0] - x) <= near and abs(p[1] - y) <= near:
                return "dot", side
        for end, p in self.ends():
            if abs(p[0] - x) <= near and abs(p[1] - y) <= near:
                return "end", end
        stroke = self.ink.at(x, y, 4 * self.s)
        if stroke:
            return "ink", stroke
        for item in reversed(self.c.find_overlapping(x - 3, y - 3, x + 3, y + 3)):
            tags = self.c.gettags(item)
            i = next((self._ids[t] for t in tags if t in self._ids), "")
            if not i or "over" in tags:
                continue
            if "edge" in tags:
                return "edge", i
            if "frame" in tags and "title" not in tags and not self._on_border(i, x, y):
                continue                                # (inside a frame is as good as beside it)
            return "node", i
        # a heading can be taken hold of anywhere in its box, and a frame along its top, not only by the letters
        p = self.camera.into(x, y)
        for n in reversed(self.nodes()):
            if n.kind == HEADING and n.x <= p[0] <= n.x + n.w and n.y <= p[1] <= n.y + n.h:
                return "node", n.id
        strip = 20 * self.s / self.camera.k
        for n in sorted((n for n in self.nodes() if n.kind == FRAME), key=lambda n: n.w * n.h):
            if n.x <= p[0] <= n.x + n.w and n.y - max(strip, 30 * n.scale) <= p[1] <= n.y:
                return "node", n.id
        return "", ""

    def _on_border(self, i: str, x: float, y: float) -> bool:
        b, near = self.camera.box(self.node(i).box), 6 * self.s
        return not (b[0] + near < x < b[2] - near and b[1] + near < y < b[3] - near)

    def handle_at(self, i: str, x: float, y: float) -> str:
        """Which corner or side of a node is at a pixel, to pull it larger or smaller: "se", "e", …, or ""."""
        b, near = self.camera.box(self.node(i).box), 6 * self.s
        close = b[0] - near < x < b[2] + near and b[1] - near < y < b[3] + near
        if not close or b[2] - b[0] < 5 * near or b[3] - b[1] < 3 * near:
            return ""
        corner = 2 * near
        up = "n" if y < b[1] + near else "s" if y > b[3] - near else ""
        side = "w" if x < b[0] + near else "e" if x > b[2] - near else ""
        if up and not side:
            side = "w" if x < b[0] + corner else "e" if x > b[2] - corner else ""
        elif side and not up:
            up = "n" if y < b[1] + corner else "s" if y > b[3] - corner else ""
        return up + side

    def item_at(self, x: float, y: float, name: str) -> bool:
        """Whether an item with this tag is at a pixel."""
        return any(name in self.c.gettags(i) for i in self.c.find_overlapping(x - 1, y - 1, x + 1, y + 1))

    def piece_at(self, x: float, y: float) -> tuple | None:
        """The text at a pixel: (the node's id, the Piece, which of its letters), or None."""
        for item in reversed(self.c.find_overlapping(x - 1, y - 1, x + 1, y + 1)):
            got = self.painter.pieces.get(item)
            if got is None:
                continue
            i, piece, its_font = got
            if piece.look == "picture":
                return i, piece, 0
            left = self.c.coords(item)[0]
            lo, hi = 0, len(piece.text)
            while lo < hi:                              # the first letter that ends past it
                mid = (lo + hi) // 2
                lo, hi = (mid + 1, hi) if left + self.painter.width(its_font, piece.text[:mid + 1]) < x else (lo, mid)
            return i, piece, min(lo, len(piece.text) - 1)
        return None

    def source_at(self, n: Node, x: float, y: float) -> int:
        """The place in a node's Markdown that's nearest to a pixel."""
        page = self.contents.ready(n)
        if page is None or not page.lines:
            return 0
        u = self.camera.k * n.scale
        left, top = self.text_corner(n)
        down, across = (y - top) / u, (x - left) / u
        its = [line for line in page.lines if line.pieces]
        if not its:
            return 0
        line = next((q for q in its if down < q.y + q.h), its[-1])
        pieces = [p for p in line.pieces if p.look != "muted" or p.at] or line.pieces
        p = next((q for q in reversed(pieces) if q.x <= across), pieces[0])
        k = 0
        while k < len(p.text) and p.x + self.painter.measure(p.text[:k + 1], p.level, p.style, p.greek) <= across:
            k += 1
        return p.at + k

    def text_corner(self, n: Node) -> tuple[float, float]:
        """Where the text in a node begins, in pixels."""
        b, u = self.camera.box(n.box), self.camera.k * n.scale
        return b[0] + PADDING * u, b[1] + ((HEAD + PADDING * .7) if self.contents.name(n) else PADDING * .8) * u

    def full_height(self, n: Node) -> float:
        """How high a node must be for all that's in it."""
        page = self.contents.page(n, self.painter.measure)
        return self.height_for(n, page, self.contents.shown(n) if n.kind == APP else None)

    def height_for(self, n: Node, page: Page, its: Shown | None) -> float:
        """How high a node must be for this."""
        chart = its.chart if its is not None else None
        more = 0 if chart is None else SHARE_HIGH + LEGEND_HIGH * bool(chart.bars[0][0]) if chart.share else \
            8 + ROW_HIGH * len(chart.bars) if chart.rows else CHART_HIGH
        over = HEAD + PADDING * .7 if self.contents.name(n) else PADDING * .8
        return (page.height + over + PADDING * .9 + more) * n.scale

    def show_place(self, x0: float, y0: float, x1: float, y1: float):
        """Shift the view so that this part of the canvas can be seen, if it can't."""
        v, near = self.camera.view, 16 * self.s
        dx = v[0] + near - x0 if x0 < v[0] + near else min(0, max(v[2] - near - x1, v[0] + near - x0))
        dy = v[1] + near - y0 if y0 < v[1] + near else min(0, max(v[3] - near - y1, v[1] + near - y0))
        if dx or dy:
            self.pan(dx, dy)

    # ------------------------------------------------------------ the word that's open
    def mark_word(self, word: tuple | None):
        """Light up a word: (the node's id, which paragraph of it, from which letter to which), or none. With None in place of
        the paragraph, they're letters of what the node quotes."""
        self.word = word
        self.c.delete("word")
        if word is not None:
            self._show_word()

    def _show_word(self):
        node, block, start, end = self.word
        tag = self.tag(node)
        for item, (i, p, its_font) in list(self.painter.pieces.items()):
            at = p.start if block is not None else p.at
            if i != node or block not in (None, p.block) or at >= end or at + len(p.text) <= start or p.link is not None:
                continue
            b = self.c.bbox(item)
            if not b:
                continue
            a, z = max(0, start - at), min(len(p.text), end - at)
            left = self.c.coords(item)[0]
            wide = self.painter.width
            back = self.c.create_rectangle(left + wide(its_font, p.text[:a]), b[1], left + wide(its_font, p.text[:z]), b[3],
                                           fill=SELECT_BG, outline="", tags=("word", tag, "node", "drawn"))
            self.c.tag_lower(back, item)

    # ------------------------------------------------------------ while things are being moved
    def show_moving(self, nodes: Iterable[Node], shift: tuple[float, float] | None = None):
        """Show nodes as they'd be if they were let go of now. `shift` is how many pixels they've gone since the last time, if
        that's all that's different about them."""
        nodes = list(nodes)
        self.moving = {n.id: n for n in nodes}
        if shift is None:
            self.redraw(self.moving)
            return
        ids = set(self.moving)
        for i in ids & self._shown - self._large:
            self.c.move(self.tag(i), *shift)
        lines = {e.id for e in self.graph.edges_of(ids)}
        again = lines | (ids & self._large)
        for i in again:
            self.c.delete(self.tag(i))
        self._shown -= again
        self._large -= again
        now = self._in_view()
        for i in ids & self._shown - now:
            self.c.delete(self.tag(i))
            self._shown.discard(i)
        self._budget = A_FRAME
        self._add((again | ids) & now)
        self.show_chosen()

    def stop_moving(self):
        """Show them where the graph has them."""
        its, self.moving, self.guides = set(self.moving), {}, []
        self.redraw(its)

    def scaled(self, n: Node, box: Box, scale: float | None = None) -> Node:
        """A node with another box, and what's in it larger or smaller by as much as `scale` says."""
        return replace(n, x=box[0], y=box[1], w=box[2] - box[0], h=box[3] - box[1],
                       scale=n.scale if scale is None else n.scale * scale)
