"""What the tabs of the Statistics page are made of: a row of numbers, and panels with a chart or a list."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.ui.charts import BarChart
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, MUTED, SURFACE, TEXT, ui_semibold


class Tiles(tk.Frame):
    """A row of big numbers, each with what it is under it."""

    def __init__(self, parent, s: float, keys: tuple[str, ...]):
        super().__init__(parent, bg=BG)
        self.its = {}
        for i, key in enumerate(keys):
            self.columnconfigure(i, weight=1, uniform="tile")
            t = tk.Frame(self, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else int(10 * s), 0))
            val = tk.Label(t, bg=SURFACE, fg=TEXT, font=ui_semibold(20), anchor="w")
            val.pack(fill="x")
            lbl = tk.Label(t, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
            lbl.pack(fill="x")
            lbl.bind("<Configure>", lambda e: e.widget.config(wraplength=max(60, e.width - 4)))
            self.its[key] = (val, lbl)

    def say(self, key: str, value, label: str):
        """Show a number, and what it is."""
        val, lbl = self.its[key]
        val.config(text=f"{value:,}" if isinstance(value, int) else value)
        lbl.config(text=label)


class Panel(tk.Frame):
    """A box with a heading, in a grid of two columns. More can go at the right of the heading (`head`)."""

    def __init__(self, parent, s: float, row: int, col: int, title: str, span: int = 1):
        super().__init__(parent, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
        self.grid(row=row, column=col, columnspan=span, sticky="nsew",
                  padx=(0 if col == 0 else int(10 * s), 0), pady=(0, int(12 * s)))
        self.s = s
        self.head = tk.Frame(self, bg=SURFACE)
        self.head.pack(fill="x")
        self.title = tk.Label(self.head, text=title, bg=SURFACE, fg=TEXT, font=F_LABEL, anchor="w")
        self.title.pack(side="left")

    def sends(self, app, which: str, deck: Callable[[], str | None] = lambda: None):
        """Put a button at its right that sends what it shows to a graph: one of nodes/learning.py's Statistic.WHICH, of
        the deck that's chosen."""
        send_button(self.head, app, lambda: NODES["stats"].of(which, deck=deck() or ""), font=F_SMALL, padx=int(6 * self.s),
                    pady=0).pack(side="right")

    def chart(self, height: int = 170) -> BarChart:
        """Put a chart in it, as high as there's room for."""
        chart = BarChart(self, self.s, height=height)
        chart.pack(fill="both", expand=True, pady=(int(6 * self.s), 0))
        return chart

    def rows(self, columns, height: int = 4, **kw) -> ttk.Treeview:
        """Put a list in it, with these columns: (key, heading, width, whether it takes the room left over, whether it's
        numbers). say_empty() tells why there's nothing in it."""
        wrap = tk.Frame(self, bg=SURFACE)
        wrap.pack(fill="both", expand=True, pady=(int(6 * self.s), 0))
        t = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings", height=height, **kw)
        for key, name, width, takes, number in columns:
            t.heading(key, text=name, anchor="e" if number else "w")
            t.column(key, width=int(width * self.s), minwidth=int(40 * self.s), stretch=takes, anchor="e" if number else "w")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        self.empty = tk.Label(t, bg=SURFACE, fg=MUTED, font=F_SMALL, justify="left", anchor="nw")
        t.bind("<Configure>", lambda e: self.empty.config(wraplength=max(120, e.width - int(24 * self.s))), add="+")
        self.tree = t
        return t

    def say_empty(self, text: str):
        """What to say in place of the list, or "" when there's something in it."""
        self.empty.config(text=text)
        if text:
            self.empty.place(x=int(8 * self.s), y=int(36 * self.s))
        else:
            self.empty.place_forget()
