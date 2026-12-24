"""Everything that can be put on a graph, in a panel beside it: the categories, one of them open, with what's in it as
small nodes to click or to drag over. It's there in place of the folders if Settings has it so (toolbar.py:
graph_nodes)."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import TYPE_CHECKING

from scriptorium.ui.graph.colors import CATEGORY_COLORS
from scriptorium.ui.graph.listed import LISTED, THINGS, Thing, ranked
from scriptorium.ui.icons import icon, shortened
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (ACCENT_HI, BG, F_LABEL, F_SMALL, F_UI, LINE, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM,
                                  entry,
                                  placeholder, typed)

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

STILL = 5                                               # pixels a press can move and still be a click
HIGH, STRIP = 36, 4                                     # of a small node, and of the colour at its top
HINT = "Click one, or drag it over to the graph."


class NodePanel(tk.Frame):
    """The panel. `open` is the category that's open, or ""."""

    def __init__(self, parent, pane: GraphPane):
        super().__init__(parent, bg=BG)
        self.pane, self.s = pane, pane.s
        s = self.s
        self.open = "texts"
        self.tiles: dict[str, tk.Canvas] = {}
        self._heads: dict[str, tk.Frame] = {}
        self._drag: dict | None = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.box = entry(self)
        self.box.grid(row=0, column=0, sticky="ew", ipady=round(4 * s), ipadx=round(4 * s), pady=(0, round(6 * s)))
        placeholder(self.box, "Find a node")
        self.box.bind("<KeyRelease>", lambda e: self.fill())
        self.box.bind("<Return>", lambda e: self._first())
        self.box.bind("<Escape>", lambda e: (self.box.delete(0, "end"), self.fill(), pane.board.c.focus_set()))
        self.scroller = Scroller(self)
        self.scroller.grid(row=1, column=0, sticky="nsew")
        tk.Frame(self, bg=LINE, height=1).grid(row=2, column=0, sticky="ew")
        self.about = wrapped(self, HINT, fg=MUTED, font=F_SMALL)
        self.about.grid(row=3, column=0, sticky="ew", pady=(round(6 * s), 0))
        self.f_name = tkfont.Font(self, font=F_UI)
        self._wide = 0
        self.scroller.body.bind("<Configure>", self._sized, add="+")
        self.fill()

    def _sized(self, e):
        if abs(e.width - self._wide) > 2:               # (narrower where there's a scroll bar)
            self._wide = e.width
            for kind, c in self.tiles.items():
                self._draw(c, THINGS[kind])

    # ------------------------------------------------------------ what's in it
    def fill(self):
        """Show the categories; or if something's typed, what goes with that."""
        body = self.scroller.body
        for w in body.winfo_children():
            w.destroy()
        self.tiles, self._heads = {}, {}
        text = typed(self.box)
        if text:
            its = ranked(text)
            self._tiles(body, its)
            if not its:
                tk.Label(body, text="Nothing goes by that name.", bg=BG, fg=MUTED, font=F_SMALL).pack(anchor="w")
        else:
            for key in LISTED:
                self._category(body, key)
        self.scroller.to_top()

    def _category(self, body: tk.Frame, key: str):
        s, (name, about, its) = self.s, LISTED[key]
        on = key == self.open
        f = self._heads[key] = tk.Frame(body, bg=BG, cursor="hand2")
        f.pack(fill="x", pady=(round(2 * s), 0))
        parts = [tk.Label(f, bg=BG, fg=MUTED, text="▾" if on else "▸", font=F_SMALL), tk.Label(f, bg=BG),
                 tk.Label(f, text=name, bg=BG, fg=TEXT if on else TEXT_DIM, font=F_LABEL),
                 tk.Label(f, text=str(len(its)), bg=BG, fg=MUTED, font=F_SMALL)]
        arrow, pic = icon(self, "down" if on else "right", round(13 * s), MUTED, 2.3), icon(self, key, round(17 * s),
                                                                                            CATEGORY_COLORS[key])
        if arrow is not None:
            parts[0].config(image=arrow)
            parts[1].config(image=pic)
        parts[3].pack(side="right", padx=round(4 * s))
        for w, room in zip(parts, ((0, 2), (2, 7), (0, 0))):
            w.pack(side="left", padx=tuple(round(v * s) for v in room), pady=round(5 * s))
        for w in (f, *parts):
            w.bind("<ButtonRelease-1>", lambda e: self.turn(key))
            w.bind("<Enter>", lambda e: self.about.config(text=f"{name}:  {about[:1].lower() + about[1:]}.", fg=TEXT_DIM))
        if on:
            self._tiles(body, its)

    def turn(self, key: str):
        """Open a category, or close it."""
        self.open = "" if self.open == key else key
        at = self.scroller.at
        self.fill()
        self.update_idletasks()
        self.scroller.move_to(at)

    def _tiles(self, body: tk.Frame, its: list[Thing]):
        s = self.s
        f = tk.Frame(body, bg=BG)
        f.pack(fill="x", pady=(round(2 * s), round(6 * s)))
        for col in range(2):
            f.columnconfigure(col, weight=1, uniform="tiles")
        for n, t in enumerate(its):
            c = self.tiles[t.kind] = tk.Canvas(f, bg=SURFACE, height=round(HIGH * s), width=round(60 * s),
                                               highlightthickness=1,
                                               highlightbackground=LINE, cursor="hand2")
            c.grid(row=n // 2, column=n % 2, sticky="ew", padx=(0, round(4 * s)) if n % 2 == 0 else (round(4 * s), 0),
                   pady=(0, round(7 * s)))
            c.bind("<Configure>", lambda e, c=c, t=t: self._draw(c, t))
            c.bind("<Enter>", lambda e, c=c, t=t: self._over(c, t))
            c.bind("<Leave>", lambda e, c=c: c.config(highlightbackground=LINE))
            c.bind("<ButtonPress-1>", lambda e, t=t: self._press(e, t))
            c.bind("<B1-Motion>", self._motion)
            c.bind("<ButtonRelease-1>", self._release)

    def _draw(self, c: tk.Canvas, t: Thing):
        s, wide = self.s, c.winfo_width()
        c.delete("all")
        c.create_rectangle(0, 0, wide + 2, round(STRIP * s), fill=CATEGORY_COLORS[t.category], outline="")
        c.create_text(round(8 * s), round((HIGH + STRIP) / 2 * s), anchor="w", font=F_UI, fill=TEXT,
                      text=shortened(self.f_name, t.name, wide - round(12 * s)))

    def _over(self, c: tk.Canvas, t: Thing):
        c.config(highlightbackground=ACCENT_HI)
        self.about.config(text=f"{t.name}:  {t.about[:1].lower() + t.about[1:]}.", fg=TEXT_DIM)

    def _first(self):
        """Enter, after typing: the first that goes with that."""
        if typed(self.box) and self.tiles:
            self._put(next(iter(self.tiles)))

    # ------------------------------------------------------------ putting one on the graph
    def _press(self, e, t: Thing):
        self._drag = {"thing": t, "x": e.x_root, "y": e.y_root, "ghost": None}

    def _motion(self, e):
        """One is dragged: its name goes with the pointer."""
        d, s, top = self._drag, self.s, self.pane.mgr.top
        if d is None:
            return
        if d["ghost"] is None:
            if abs(e.x_root - d["x"]) < STILL and abs(e.y_root - d["y"]) < STILL:
                return
            t = d["thing"]
            d["ghost"] = tk.Label(top, text=t.name, bg=SURFACE_HI, fg=TEXT, font=F_UI, padx=round(10 * s), pady=round(5 * s),
                                  highlightthickness=1, highlightbackground=CATEGORY_COLORS[t.category])
        d["ghost"].place(x=e.x_root - top.winfo_rootx() + round(12 * s), y=e.y_root - top.winfo_rooty() + round(8 * s))
        d["ghost"].lift()

    def _release(self, e):
        d, self._drag = self._drag, None
        if d is None:
            return
        t = d["thing"]
        if d["ghost"] is None:
            self._put(t.kind)
            return
        d["ghost"].destroy()
        c, b = self.pane.board.c, self.pane.board
        x, y = e.x_root - c.winfo_rootx(), e.y_root - c.winfo_rooty()
        if self.pane.path and 0 <= x < c.winfo_width() and 0 <= y < c.winfo_height():
            ox, oy = b.camera.origin
            self.pane.adder.put(t.kind, b.camera.into(x + ox, y + oy), spot=self.pane.adder.spot(x, y), here=True)

    def _put(self, kind: str):
        if self.pane.path:
            self.pane.adder.close()
            self.pane.adder.put(kind)
        else:
            self.pane.notes.say("Open a graph first, or make a new one.")
