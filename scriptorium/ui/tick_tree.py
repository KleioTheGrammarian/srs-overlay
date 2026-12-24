"""A list with tick boxes and things inside other things, as the decks are in the sidebar: ticking one ticks everything in
it."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable
from tkinter import ttk
from typing import NamedTuple

from scriptorium.ui import keys
from scriptorium.ui.theme import F_UI, SURFACE, SURFACE_HI, TEXT, check_images, ui_semibold


class Row(NamedTuple):
    """A line: its id, the line it's in ("" for none), what it says, what's said at the right, and whether it stands for
    something itself, and isn't only there for what's in it."""
    id: str
    inside: str
    text: str
    note: str = ""
    real: bool = True


class TickTree(tk.Frame):
    """The list, with its bar. `on` is what's ticked: the ids of the real ones."""

    def __init__(self, parent, s: float, on_change: Callable[[], None], height: int = 10):
        super().__init__(parent, bg=SURFACE)
        self.on: set[str] = set()
        self.real: set[str] = set()
        self.on_change = on_change
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure("Tick.Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, rowheight=int(27 * s),
                        font=F_UI, indent=int(18 * s), borderwidth=0)
        style.map("Tick.Treeview", background=[("selected", SURFACE_HI)], foreground=[("selected", TEXT)])
        style.layout("Tick.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        self.boxes = check_images(self, s)
        t = self.tree = ttk.Treeview(self, columns=("note",), show="tree", selectmode="browse", style="Tick.Treeview",
                                     height=height)
        t.column("#0", width=int(360 * s), minwidth=int(120 * s), stretch=True)
        t.column("note", width=int(110 * s), minwidth=int(60 * s), anchor="e", stretch=False)
        t.tag_configure("heading", font=ui_semibold(10))
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.bind("<Button-1>", self._click)
        keys.bind(t, "list.toggle", lambda e: self._toggle(t.focus()))

    def fill(self, rows: Iterable[Row], on: Iterable[str] = (), opened: Iterable[str] = ()):
        """List these, each after the one it's in, with some ticked and some open."""
        t, opened = self.tree, set(opened)
        t.delete(*t.get_children())
        self.real = set()
        for r in rows:
            t.insert(r.inside, "end", iid=r.id, text=f" {r.text}", values=(r.note,), open=r.id in opened,
                     tags=() if r.inside else ("heading",))
            if r.real:
                self.real.add(r.id)
        self.on = set(on) & self.real
        self._draw()

    def below(self, its_id: str) -> list[str]:
        """A line and everything in it."""
        out = [its_id]
        for child in self.tree.get_children(its_id):
            out += self.below(child)
        return out

    def _draw(self):
        def state(its_id: str) -> tuple[bool, bool]:            # (whether anything in it is ticked, and unticked)
            some, others = its_id in self.on, its_id in self.real and its_id not in self.on
            for child in self.tree.get_children(its_id):
                a, b = state(child)
                some, others = some or a, others or b
            self.tree.item(its_id, image=self.boxes["mixed" if some and others else "on" if some else "off"])
            return some, others
        for top in self.tree.get_children():
            state(top)

    def _click(self, e):
        t = self.tree
        row = t.identify_row(e.y)
        if row and "indicator" not in t.identify_element(e.x, e.y).lower():        # (its arrow opens it)
            if t.get_children(row) and t.identify_element(e.x, e.y) != "image":
                t.item(row, open=not t.item(row, "open"))
            else:
                self._toggle(row)

    def _toggle(self, its_id: str):
        """Tick a line and everything in it, or if it all is already, untick it."""
        if not its_id:
            return
        its = {i for i in self.below(its_id) if i in self.real}
        self.on = self.on - its if its <= self.on else self.on | its
        self._draw()
        self.on_change()
