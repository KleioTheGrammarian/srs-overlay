"""The pen and the eraser: what the mouse does while one of them is on. B turns the pen on and off, and E the eraser.

What's written on a handwriting pad is the pad's, and goes with it; anywhere else it's on the surface itself. A pen on a tablet
works as a mouse does: Tk doesn't say how hard it's pressed, so the line is thinner where the hand is quick instead."""
from __future__ import annotations

import json
import math
from typing import TYPE_CHECKING

from scriptorium.notebook import ink
from scriptorium.notebook.graph import FRAME, PAD, Node
from scriptorium.notebook.ink import BROAD, Stroke
from scriptorium.ui.graph.ink import swept
from scriptorium.ui.graph.painter import COLORS, color_of
from scriptorium.ui.theme import MUTED, TEXT

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

PEN, ERASER = "pen", "eraser"
SIZES = {"fine": 1.7, "medium": 2.8, "thick": 5.5}      # pixels, at the usual size: how wide the pen's line is
EDGES = {"fine": 6, "medium": 10, "thick": 18}          # and how wide the edge of a broad nib is
NIB_NAMES = {"": "Round", BROAD: "Broad edge"}
SIZE_NAMES = {"fine": "Fine", "medium": "Medium", "thick": "Thick"}
RUB = {False: 7, True: 12}                              # pixels: how far the eraser reaches, for whole lines and for parts


class Pen:
    """Which of the two is on (`tool`, "" for neither), and how they are: the pen's `color`, `size` and `nib` (NIB_NAMES), and
    whether the eraser takes only the `part` of a line that it's on. That's remembered."""

    def __init__(self, pane: GraphPane):
        self.pane, self.board, self.c = pane, pane.board, pane.board.c
        self.tool = ""
        try:
            its = json.loads(pane.app.store.setting("graph_pen") or "{}")
        except ValueError:
            its = {}
        its = its if isinstance(its, dict) else {}
        self.color, self.size, self.nib = (
            v if isinstance(v := its.get(key), str) and v in known else usual
            for key, known, usual in (("color", COLORS, ""), ("size", SIZES, "medium"), ("nib", NIB_NAMES, "")))
        self.part = its.get("part") is True
        self._raw: list[tuple[float, float, float]] = []            # where it has been, on the canvas, and when
        self._pad: Node | None = None
        self._last: tuple[float, float] | None = None
        self._strokes = 0                               # how often the eraser has been put down: each is a step to undo

    def turn(self, tool: str):
        """Turn the pen or the eraser on, or off if it was on."""
        if self.busy:
            self.release()
        self.tool = "" if self.tool == tool else tool
        self.c.delete("rubber")
        self.pane.tool_changed()

    def set(self, **its):
        """Change the pen or the eraser, and remember it."""
        for k, v in its.items():
            setattr(self, k, v)
        self.pane.app.store.set_setting("graph_pen", json.dumps({"color": self.color, "size": self.size, "nib": self.nib,
                                                                        "part": self.part}))
        self.c.delete("rubber")
        self.pane.tool_changed()

    @property
    def width(self) -> float:
        """How wide what it writes is, in pixels."""
        return (EDGES if self.nib else SIZES)[self.size] * self.board.s

    @property
    def busy(self) -> bool:
        """Whether something's being written or rubbed out just now."""
        return self._last is not None

    # ------------------------------------------------------------ the mouse
    def press(self, e, x: float, y: float):
        """The pen or the eraser was put down at this place of the canvas."""
        self._last = x, y
        if self.tool == ERASER:
            self._strokes += 1
            self._rub([(x, y)])
            return
        self.c.delete("rubber")
        self._pad = self.pad_at(x, y)
        self._raw = [(x, y, e.time)]
        self._dab(x, y, x + .1, y)

    def pad_at(self, x: float, y: float) -> Node | None:
        """The pad that's at a place of the canvas, if nothing lies over it."""
        p = self.board.camera.into(x, y)
        for n in reversed(self.board.graph.nodes.values()):
            if n.kind != FRAME and n.x <= p[0] <= n.x + n.w and n.y <= p[1] <= n.y + n.h:
                return n if n.kind == PAD else None
        return None

    def motion(self, e, x: float, y: float):
        """It moved, held down."""
        if self._last is None or (x, y) == self._last:
            return
        px, py = self._last
        self._last = x, y
        if self.tool == ERASER:
            far, step = math.hypot(x - px, y - py), RUB[self.part] * self.board.s * .8
            many = min(200, int(far / step) + 1)
            self._rub([(px + (x - px) * n / many, py + (y - py) * n / many) for n in range(1, many + 1)])
            self.show_rubber(x, y)
            return
        self._raw.append((x, y, e.time))
        self._dab(px, py, x, y)

    def _dab(self, x: float, y: float, x2: float, y2: float):
        """Show a bit of the line at once, until the whole of it is made smooth."""
        color, tags = color_of(self.color, TEXT), ("ink", "wet", "drawn")
        if self.nib:
            swept(self.c, x, y, x2, y2, self.width, color, tags)
        else:
            self.c.create_line(x, y, x2, y2, fill=color, width=max(1.0, self.width * .95), capstyle="round", tags=tags)

    def release(self):
        """It was taken up: what was written is made smooth, and is on the graph."""
        raw, self._raw, self._last = self._raw, [], None
        if self.tool == ERASER or not raw:
            return
        cam, pad = self.board.camera, self._pad
        unit = cam.k * (pad.scale if pad is not None else 1)
        x0, y0 = raw[0][:2]
        width = self.width
        its = ink.written([(x - x0, y - y0, t) for x, y, t in raw], width, unit, self.nib)
        if its is not None:
            x, y = cam.into(x0, y0)
            if pad is not None:
                x, y = (x - pad.x) / pad.scale, (y - pad.y) / pad.scale
            digits = max(0, math.ceil(-math.log10(width / unit / 40)))
            s = Stroke(ink.new_id(), round(x, digits), round(y, digits), its[2], self.color, pad.id if pad is not None else "",
                       self.nib)
            self.pane.change([s], name="write")
        self.c.delete("wet")

    # ------------------------------------------------------------ rubbing out
    def _rub(self, places: list[tuple[int, int]]):
        """Hold the eraser at these places of the canvas, one after the other."""
        cam, layer, graph = self.board.camera, self.board.ink, self.board.graph
        its = [cam.into(*p) for p in places]
        reach = RUB[self.part] * self.board.s / cam.k
        pads = {n.id: n for n in graph.nodes.values() if n.kind == PAD}
        put, gone = [], []
        for s in graph.strokes.values():
            pad = pads.get(s.pad)
            if s.pad and pad is None:
                continue
            at, r = its, reach
            if pad is not None:                         # (what's on a pad but outside its sides can't be seen)
                at = [((x - pad.x) / pad.scale, (y - pad.y) / pad.scale) for x, y in its
                      if pad.x <= x <= pad.x + pad.w and pad.y <= y <= pad.y + pad.h]
                r = reach / pad.scale
            b = layer.box(s)
            at = [(x, y) for x, y in at if b[0] - r < x < b[2] + r and b[1] - r < y < b[3] + r]
            if not at:
                continue
            if not self.part:
                if any(ink.touched(s, x, y, r) for x, y in at):
                    gone.append(s.id)
                continue
            parts, cut = [s], False
            for x, y in at:
                left = []
                for part in parts:
                    got = ink.rubbed(part, x, y, r)
                    cut = cut or got is not None
                    left += [part] if got is None else got
                parts = left
            if cut:
                gone.append(s.id)
                put += parts
        if gone:
            self.pane.change(put, gone, name=f"rub {self._strokes}", joined=True)

    def show_rubber(self, x: float, y: float):
        """Show how far the eraser reaches, or how the edge of a broad nib lies."""
        self.c.delete("rubber")
        if self.tool == PEN and self.nib:
            dx, dy, thick = ink.edge(self.width)
            self.c.create_line(x - dx, y - dy, x + dx, y + dy, fill=color_of(self.color, TEXT), width=max(1.0, thick),
                               tags="rubber")
        if self.tool == ERASER:
            r = RUB[self.part] * self.board.s
            self.c.create_oval(x - r, y - r, x + r, y + r, outline=MUTED, tags="rubber")
