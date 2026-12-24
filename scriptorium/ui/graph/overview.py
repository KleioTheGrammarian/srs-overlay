"""The little map at the bottom right: everything on the graph, and which part of it is seen. Click or drag in it to go
there."""
from __future__ import annotations

import tkinter as tk

from scriptorium.notebook.arrange import around
from scriptorium.notebook.graph import FRAME, HEADING
from scriptorium.ui.graph.board import Board
from scriptorium.ui.graph.colors import BOARD, color_of
from scriptorium.ui.theme import ACCENT_HI, LINE, MUTED, mix

SIZE = (180, 120)                                       # pixels


class Overview:
    """The map, in a corner of a Board's canvas."""

    def __init__(self, board: Board):
        self.board = board
        s = board.s
        self.size = int(SIZE[0] * s), int(SIZE[1] * s)
        self.on = False
        self.up = 0                                     # pixels it's higher than usual, over what's under it
        self._map = (0.0, 0.0, 1.0)                     # the plane's place at its top left, and how many pixels a unit takes
        self._job = self._view_job = None
        c = self.c = tk.Canvas(board.c, width=self.size[0], height=self.size[1], bg=mix(BOARD, LINE, .25),
                               highlightthickness=1,
                               highlightbackground=LINE)
        for seq in ("<ButtonPress-1>", "<B1-Motion>"):
            c.bind(seq, self._go)

    def show(self, on: bool):
        """Show the map, or put it away."""
        self.on = on
        self.place()
        self.draw()

    def place(self):
        """Be in its corner, if it's on and there's room for it: not where it would hide most of the graph."""
        (w, h), s = self.board.camera.size, self.board.s
        if self.on and w > 1.8 * self.size[0] and h > 1.8 * self.size[1]:
            if self.c.place_info().get("y") != str(-int(10 * s) - self.up):
                self.c.place(relx=1.0, rely=1.0, x=-int(10 * s), y=-int(10 * s) - self.up, anchor="se")
        else:
            self.c.place_forget()

    def draw_soon(self):
        """Draw it again when there's a moment."""
        if self.on and self._job is None:
            self._job = self.c.after(60, self.draw)

    def draw(self):
        """Draw everything on the graph."""
        if self._job is not None:
            self.c.after_cancel(self._job)
            self._job = None
        c, whole = self.c, self.board.extent()
        c.delete("all")
        if whole is None or not self.on:
            return
        view = self.board.camera.seen()
        if (view[2] - view[0]) < 40 * (whole[2] - whole[0] + 1):        # (from very far off, what's seen would leave no room)
            whole = around((whole, view))
        w, h = self.size
        k = min((w - 12) / max(whole[2] - whole[0], 1e-9), (h - 12) / max(whole[3] - whole[1], 1e-9))
        x0, y0 = (whole[0] + whole[2]) / 2 - w / 2 / k, (whole[1] + whole[3]) / 2 - h / 2 / k
        self._map = x0, y0, k
        nodes = sorted(self.board.graph.nodes.values(), key=lambda n: n.kind != FRAME)
        for n in nodes:
            its = color_of(n.color, MUTED)
            left, top = (n.x - x0) * k, (n.y - y0) * k
            box = left, top, max(left + n.w * k, left + 1.5), max(top + n.h * k, top + 1.5)
            c.create_rectangle(*box, outline=its if n.kind == FRAME else "", fill="" if n.kind == FRAME else
                               its if n.kind == HEADING else mix(BOARD, its, .6))
        for s in self.board.graph.strokes.values():
            if not s.pad:
                row = [v for n in range(0, len(s.points), 12) for v in ((s.x + s.points[n] - x0) * k,
                                                                        (s.y + s.points[n + 1] - y0) * k)]
                if len(row) >= 4:
                    c.create_line(*row, fill=color_of(s.color, MUTED))
        self.view()

    def view_soon(self):
        """Show which part is seen, when there's a moment: moving about shouldn't wait for it."""
        if self.on and self._view_job is None:
            self._view_job = self.c.after(80, self.view)

    def view(self):
        """Show which part is seen."""
        if self._view_job is not None:
            self.c.after_cancel(self._view_job)
            self._view_job = None
        self.c.delete("view")
        if not self.on or not self.board.graph.nodes:
            return
        x0, y0, k = self._map
        a = self.board.camera.seen()
        w, h = self.size
        box = [max(-2, min(limit + 2, v)) for v, limit in zip(((a[0] - x0) * k, (a[1] - y0) * k, (a[2] - x0) * k,
                                                               (a[3] - y0) * k),
                                                             (w, h, w, h))]
        self.c.create_rectangle(*box, outline=ACCENT_HI, width=max(1, 1.5 * self.board.s), tags="view")

    def _go(self, e):
        x0, y0, k = self._map
        self.board.camera.look_at((x0 + e.x / k, y0 + e.y / k))
        self.board.draw_soon()
        return "break"
