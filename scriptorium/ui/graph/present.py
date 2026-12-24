"""Presenting a graph: the whole screen goes from one frame to the next, as slides would (notebook/present.py says which,
and in what order). A question's answer comes before the next frame does."""
from __future__ import annotations

import math
import time
import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.notebook.graph import FRAME, HEADING, TEXT, Node
from scriptorium.notebook.markdown import parse
from scriptorium.notebook.present import box_of, stops
from scriptorium.ui import keys
from scriptorium.ui.graph.board import Board
from scriptorium.ui.graph.colors import BOARD
from scriptorium.ui.graph.contents import Contents
from scriptorium.ui.graph.miniature import called
from scriptorium.ui.graph.pictures import GraphPictures
from scriptorium.ui.theme import F_SMALL, MUTED

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

SECONDS, LARGEST = .45, 6.0                             # how long going to the next takes, and how far it's zoomed in at most


def said() -> str:
    """What the keys do, while all of it is shown."""
    its = [keys.said("present.next", after=" or a click goes on") or "a click goes on",
           keys.said("present.back", after=" goes back"),
           keys.said("present.all", after=" shows all of it"), "Esc ends it"]
    return ", ".join(x for x in its if x)


class Present:
    """The window. `its` is what's shown, one after another, and `at` which of them is: -1 is the whole graph."""

    def __init__(self, pane: GraphPane):
        self.pane, s = pane, pane.s
        self.its: list[Node] = stops(pane.graph)
        self.at = -1
        self._job = None
        self._drag: tuple | None = None
        top = self.top = tk.Toplevel(pane.mgr.top, bg=BOARD)
        top.title("Presenting")
        # (on the screen the app is on)
        top.geometry(f"900x600+{pane.mgr.top.winfo_x() + 40}+{pane.mgr.top.winfo_y() + 40}")
        self.contents = Contents(pane.desk, GraphPictures(top), pane.sources.things)
        self.contents.graph, self.contents.at = pane.graph, pane.path
        b = self.board = Board(top, s, pane.desk.family, self.contents, lambda: None)
        b.graph = pane.graph
        b._grid = lambda: None                          # (a slide has no lines behind it)
        b.c.pack(fill="both", expand=True)
        self.said = tk.Label(top, bg=BOARD, fg=MUTED, font=F_SMALL, text=said())
        self.said.place(relx=1.0, rely=1.0, x=-int(18 * s), y=-int(12 * s), anchor="se")
        for action, do in (("next", self.next), ("back", self.back), ("all", lambda: self.show(-1)),
                           ("last", lambda: self.show(len(self.its) - 1))):
            keys.bind(top, f"present.{action}", lambda e, do=do: (do(), "break")[1])
        top.bind("<Return>", lambda e: (self.next(), "break")[1])
        top.bind("<Escape>", lambda e: (self.close(), "break")[1])
        c = b.c
        c.bind("<ButtonPress-1>", lambda e: setattr(self, "_drag", (e.x, e.y, False)))
        c.bind("<B1-Motion>", self._move)
        c.bind("<ButtonRelease-1>", self._let_go)
        c.bind("<ButtonPress-3>", lambda e: self.back())
        for key in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            c.bind(key, self._wheel)
        top.protocol("WM_DELETE_WINDOW", self.close)
        self._full()
        top.update_idletasks()
        top.focus_force()
        c.bind("<Configure>", self._sized, add="+")
        self.show(-1, at_once=True)

    def _full(self):
        """Take up the whole screen."""
        self.top.attributes("-fullscreen", True)

    # ------------------------------------------------------------ going on, and back
    def _hidden(self) -> list[Node]:
        """The questions that are in view whose answers haven't been shown."""
        if not 0 <= self.at < len(self.its):
            return []
        n = self.its[self.at]
        x0, y0, x1, y1 = box_of(n)
        its = [m for m in self.pane.graph.nodes.values() if x0 <= m.x + m.w / 2 <= x1 and y0 <= m.y + m.h / 2 <= y1]
        return sorted((m for m in its if m.kind == TEXT and self.contents.covered(m) and any(
            b.kind == "rule" and k for k, b in enumerate(parse(m.text)))), key=lambda m: (m.y, m.x))

    def next(self):
        """The next answer that's hidden, or if there's none here, the next frame."""
        hidden = self._hidden()
        if hidden:
            self.turn(hidden[0])
        elif self.at < len(self.its) - 1:
            self.show(self.at + 1)

    def back(self):
        """The one before."""
        if self.at >= 0:
            self.show(self.at - 1)

    def turn(self, n: Node):
        """Show a question's answer, or hide it again."""
        self.contents.turn(n)
        self.board.redraw({n.id})

    def show(self, at: int, at_once: bool = False):
        """Go to one of them; -1 is the whole graph."""
        self.at = max(-1, min(len(self.its) - 1, at))
        cam = self.board.camera
        if self.at < 0:
            box = self.board.extent()
            self.said.config(text=said() if self.its else "There's nothing on this graph yet. Esc goes back.")
        else:
            n = self.its[self.at]
            box = box_of(n)
            name = n.text if n.kind in (FRAME, HEADING) else self.contents.name(n) or called(n)
            self.said.config(text=f"{name}   {self.at + 1} / {len(self.its)}" if name else f"{self.at + 1} / {len(self.its)}")
        if box is None:
            self.board.draw()
            return
        was = cam.center, cam.zoom
        cam.fit(box, LARGEST)
        to = cam.center, cam.zoom
        if at_once or not self.board.shown():
            self._stop()
            self.board.draw()
            return
        self._go(was, to)

    def _go(self, was: tuple, to: tuple):
        """Move there: slowly at first and at the end, and going back a little on the way if it's far."""
        self._stop()
        began, cam = time.perf_counter(), self.board.camera
        (x0, y0), z0 = was
        (x1, y1), z1 = to
        far = math.hypot(x1 - x0, y1 - y0) * min(z0, z1) * cam.s / max(1, min(cam.size))
        dip = min(1.0, max(0.0, far - 1) * .35)

        def step():
            self._job = None
            t = min(1.0, (time.perf_counter() - began) / SECONDS)
            k = t * t * (3 - 2 * t)
            zoom = math.exp(math.log(z0) * (1 - k) + math.log(z1) * k - dip * math.sin(math.pi * k))
            # (the place moves as fast on the screen however far it's zoomed)
            j = k if abs(z1 / z0 - 1) < .01 else (1 - (z0 / z1) ** k) / (1 - z0 / z1)
            cam.look_at((x0 + (x1 - x0) * j, y0 + (y1 - y0) * j) if t < 1 else (x1, y1), zoom if t < 1 else z1)
            self.board.draw()
            if t < 1:
                self._job = self.top.after(8, step)
        step()

    def _stop(self):
        if self._job is not None:
            self.top.after_cancel(self._job)
            self._job = None

    def _sized(self, e):
        """The window has another size: what's shown fits it again."""
        if self._job is None:
            self.top.after_idle(lambda: self.top.winfo_exists() and self.show(self.at, at_once=True))

    # ------------------------------------------------------------ the mouse
    def _move(self, e):
        """Drag the view about."""
        if self._drag is None:
            return
        x, y, moved = self._drag
        if moved or math.hypot(e.x - x, e.y - y) > 6 * self.pane.s:
            self._stop()
            self.board.pan(e.x - x, e.y - y)
            self._drag = e.x, e.y, True

    def _let_go(self, e):
        """A click goes on, or shows the answer of the question it's on."""
        was, self._drag = self._drag, None
        if was is None or was[2]:
            return
        ox, oy = self.board.camera.origin
        what, i = self.board.at(e.x + ox, e.y + oy)
        n = self.pane.graph.nodes.get(i) if what == "node" else None
        if n is not None and n.kind == TEXT and n.cover:
            self.turn(n)
        else:
            self.next()

    def _wheel(self, e):
        """Zoom, to look closer at something."""
        self._stop()
        up = e.num == 4 or getattr(e, "delta", 0) > 0
        ox, oy = self.board.camera.origin
        self.board.zoom_at(e.x + ox, e.y + oy, 1.15 if up else 1 / 1.15)

    def close(self):
        """Go back to the graph, where you were."""
        self._stop()
        self.top.destroy()
        self.pane.presenting = None
        if self.pane.frame.winfo_exists():
            self.pane.board.c.focus_set()
