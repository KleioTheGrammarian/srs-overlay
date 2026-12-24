"""A list with columns, as the windows about words have it."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import NamedTuple

from scriptorium.ui.theme import ACCENT, ON_ACCENT, SURFACE, TEXT


class Column(NamedTuple):
    """A column: its heading, how wide it is, whether it takes the room that's left, and whether it's of numbers."""
    name: str
    width: int
    wide: bool = False
    number: bool = False


class Table(tk.Frame):
    """The list with its bar. `tree` is what's in it; open_row() is called for a line that's double-clicked, or for the chosen
    one on Enter."""

    def __init__(self, parent, columns: list[Column], s: float, family: str, open_row=lambda: None):
        super().__init__(parent, bg=SURFACE)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure("Words.Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                        rowheight=int(28 * s), font=(family, 12), borderwidth=0)
        style.map("Words.Treeview", background=[("selected", ACCENT)], foreground=[("selected", ON_ACCENT)])
        style.layout("Words.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        t = self.tree = ttk.Treeview(self, columns=[str(i) for i in range(len(columns))], show="headings", selectmode="browse",
                                     style="Words.Treeview", height=5)
        for i, c in enumerate(columns):
            side = "e" if c.number else "w"
            t.heading(str(i), text=c.name, anchor=side)
            t.column(str(i), width=int(c.width * s), minwidth=int(60 * s), stretch=c.wide, anchor=side)
        t.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.bind("<Double-1>", lambda e: t.identify_region(e.x, e.y) == "cell" and open_row())
        t.bind("<Return>", lambda e: open_row())

    def fill(self, rows):
        """List these rows, each its columns' texts, with the first one chosen."""
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(rows):
            self.tree.insert("", "end", iid=str(i), values=tuple(row))
        if self.tree.get_children():
            self.tree.selection_set("0")
            self.tree.focus("0")

    def choose(self, row: int):
        """Choose a line, by its number, and bring it into view."""
        self.tree.selection_set(str(row))
        self.tree.focus(str(row))
        self.tree.see(str(row))

    def chosen(self) -> int | None:
        """The number of the line chosen."""
        at = self.tree.selection()
        return int(at[0]) if at else None
