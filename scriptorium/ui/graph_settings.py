"""Settings → Notes graph: where the graph's buttons are and how something's added to it (graph/choices.py), each choice with a
small drawing of what it's like. It works at once, on the graph that's open too."""
from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from scriptorium.ui.graph.choices import CHOICES, TICKS
from scriptorium.ui.graph.colors import BOARD, CARD, CATEGORY_COLORS, EDGE, PANEL
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT, BG, F_SMALL, F_SMALL_BOLD, F_UI, LINE, MUTED, ON_ACCENT, SURFACE, SURFACE_HI,
                                  TEXT, TEXT_DIM, Flow, by_key, mix)

WIDE, HIGH = 156, 98                                    # of a drawing
COLORS = list(CATEGORY_COLORS.values())[:7]             # (as many as there is room for in so small a picture)


class GraphSettings(tk.Frame):
    """The category's page. on_change() is called when something was chosen."""

    def __init__(self, parent, store, scale: float, on_change: Callable[[], None]):
        super().__init__(parent, bg=BG)
        self.store, self.s, self.on_change = store, scale, on_change
        s = self.s
        self.columnconfigure(0, weight=1)
        self.cards: dict[str, dict[str, Card]] = {}
        self.abouts: dict[str, tk.Label] = {}
        self.ticks: dict[str, tk.BooleanVar] = {}
        for key, name, its in CHOICES:
            tk.Label(self, text=name.upper(), bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(sticky="w", pady=(round(16 * s),
                                                                                                         round(6 * s)))
            row = Flow(self, gap=round(10 * s))
            row.grid(sticky="ew")
            self.cards[key] = {value: Card(row, s, value, said, lambda k=key, v=value: self.choose(k, v),
                                           lambda text, k=key: self._say(k, text)) for value, (said, _) in its.items()}
            row.show(*self.cards[key].values())
            self.abouts[key] = wrapped(self, fg=TEXT_DIM, font=F_SMALL)
            self.abouts[key].grid(sticky="ew", pady=(round(2 * s), 0))
        tk.Label(self, text="ON THE GRAPH", bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(sticky="w", pady=(round(18 * s),
                                                                                                       round(4 * s)))
        for key, name, about in TICKS:
            var = self.ticks[key] = tk.BooleanVar(self)
            ttk.Checkbutton(self, text=name, variable=var, command=lambda k=key, v=var: self.choose(k, "1" if v.get() else "0")
                            ).grid(sticky="w", pady=(round(6 * s), 0))
            wrapped(self, f"{about}.", fg=MUTED, font=F_SMALL).grid(sticky="ew", padx=(round(25 * s), 0))
        wrapped(self, "These are in the graph's own menu too: the three dots at the top right.", fg=MUTED, font=F_SMALL
                ).grid(sticky="ew", pady=(round(16 * s), 0))
        self.show()

    def choose(self, key: str, value: str):
        """Choose one, and have the graph be so."""
        self.store.set_setting(key, value)
        self.show()
        self.on_change()

    def show(self):
        """Show what's chosen now."""
        for key, _, its in CHOICES:
            now = self.store.setting(key)
            now = now if now in its else next(iter(its))
            for value, card in self.cards[key].items():
                card.set(value == now)
            self._say(key, "")
        for key, var in self.ticks.items():
            var.set(self.store.setting(key) == "1")

    def _say(self, key: str, value: str):
        """What the one under the pointer is like, or the one that's chosen."""
        its = next(x for k, _, x in CHOICES if k == key)
        chosen = value or next((v for v, card in self.cards[key].items() if card.on), "")
        name, about = its[chosen] if chosen else ("", "")
        self.abouts[key].config(text=f"{name}:  {about[:1].lower() + about[1:]}." if chosen else "")


class Card(tk.Frame):
    """A drawing with its name under it, to choose. on_over("" or its value) is told whether the pointer is on it."""

    def __init__(self, parent, s: float, value: str, name: str, do: Callable[[], None], on_over: Callable[[str], None]):
        super().__init__(parent, bg=BG, cursor="hand2")
        self.on = False
        c = self.c = tk.Canvas(self, width=round(WIDE * s), height=round(HIGH * s), bg=BOARD, highlightthickness=2,
                               highlightbackground=LINE)
        c.pack()
        self.name = tk.Label(self, text=name, bg=BG, fg=TEXT_DIM, font=F_UI, pady=round(4 * s), wraplength=round(WIDE * s))
        self.name.pack()
        Drawing(c, s).draw(value)
        for w in (self, c, self.name):
            w.bind("<ButtonRelease-1>", lambda e: do())
            w.bind("<Enter>", lambda e: on_over(value))
            w.bind("<Leave>", lambda e: on_over(""))
        by_key(c, do, TEXT)

    def set(self, on: bool):
        """Whether it's the one that's chosen."""
        self.on = on
        self.c.config(highlightbackground=ACCENT if on else LINE)
        self.name.config(fg=TEXT if on else TEXT_DIM)


class Drawing:
    """Draws what a choice is like, on a small canvas: a graph with three nodes, and on it the buttons or the menu."""

    def __init__(self, c: tk.Canvas, s: float):
        self.c, self.s = c, s

    def box(self, x: float, y: float, w: float, h: float, fill: str, line: str = ""):
        """A box, in units of the drawing."""
        s = self.s
        self.c.create_rectangle(x * s + 2, y * s + 2, (x + w) * s + 2, (y + h) * s + 2, fill=fill, outline=line)

    def line(self, *places: float, fill: str = LINE, width: float = 1):
        """A line through some places."""
        self.c.create_line(*(v * self.s + 2 for v in places), fill=fill, width=max(1, width * self.s))

    def text(self, x: float, y: float, w: float, color: str = MUTED):
        """What stands for words."""
        self.line(x, y, x + w, y, fill=color, width=2)

    def graph(self, left: float = 0):
        """The graph itself."""
        for x, y, color in ((left + 40, 22, COLORS[1]), (left + 94, 30, COLORS[2]), (left + 62, 60, COLORS[3])):
            if x + 34 < WIDE:
                self.box(x, y, 34, 20, CARD, LINE)
                self.box(x, y, 34, 5, mix(CARD, color, .5))
                self.text(x + 4, y + 11, 22, LINE)
        self.line(left + 74, 32, left + 94, 38, fill=MUTED)

    def draw(self, value: str):
        """Draw the one that a setting can be."""
        getattr(self, value)()

    def side(self):
        self.graph(6)
        self.box(6, 10, 13, 66, PANEL, EDGE)
        self.box(8, 12, 9, 9, ACCENT)
        for y in (27, 38, 49, 60):
            self.box(10, y, 5, 5, MUTED)

    def bottom(self):
        self.graph()
        self.box(34, 80, 88, 14, PANEL, EDGE)
        for n in range(6):
            self.box(40 + 12 * n, 84, 5, 5, MUTED)
        self.box(110, 82, 10, 10, ACCENT)

    def top(self):
        self.box(0, 0, WIDE, 14, BG)
        for n in range(4):
            self.box(8 + 11 * n, 5, 5, 5, MUTED)
        self.box(56, 2, 26, 10, ACCENT)
        for n in range(3):
            self.box(118 + 11 * n, 5, 5, 5, MUTED)
        self.graph()

    def menus(self):
        self.graph()
        self.box(0, 0, WIDE, 14, BG)
        for n, color in enumerate(COLORS):
            self.box(6 + 21 * n, 5, 4, 4, color)
            self.text(12 + 21 * n, 7, 9)
        self.box(27, 14, 58, 48, PANEL, EDGE)
        for n in range(4):
            self.box(31, 20 + 10 * n, 2, 6, COLORS[1])
            self.text(37, 23 + 10 * n, (22, 30, 18, 26)[n], TEXT_DIM)

    def panel(self):
        self.box(0, 0, 50, HIGH, BG)
        self.line(50, 0, 50, HIGH)
        self.text(6, 10, 24, TEXT_DIM)
        for n in range(6):
            x, y = 5 + 22 * (n % 2), 17 + 15 * (n // 2)
            self.box(x, y, 19, 11, SURFACE, LINE)
            self.box(x, y, 19, 3, COLORS[2])
        for n in range(3):
            self.box(6, 68 + 9 * n, 4, 4, COLORS[3 + n])
            self.text(14, 70 + 9 * n, 20)
        self.graph(26)

    def button(self):
        self.graph()
        self.box(8, 10, 15, 15, ACCENT)
        self.line(15.5, 13, 15.5, 22, fill=ON_ACCENT, width=1.5)
        self.line(11, 17.5, 20, 17.5, fill=ON_ACCENT, width=1.5)

    def search(self):
        self.graph()
        self.box(26, 14, 104, 66, PANEL, EDGE)
        self.c.create_oval(*(v * self.s for v in (33, 20, 40, 27)), outline=MUTED, width=max(1, self.s))
        self.text(46, 25, 34, TEXT)
        self.line(26, 33, 130, 33)
        self.box(27, 36, 102, 12, SURFACE_HI)
        for n in range(4):
            self.box(32, 40 + 11 * n, 4, 4, COLORS[(1, 2, 2, 3)[n]])
            self.text(42, 42 + 11 * n, (26, 34, 22, 30)[n], TEXT_DIM)
            self.text(108, 42 + 11 * n, 14)

    def menu(self):
        self.graph()
        self.box(18, 12, 46, 68, PANEL, EDGE)
        self.box(19, 23, 44, 10, SURFACE_HI)
        for n, color in enumerate(COLORS):
            self.box(23, 17 + 9 * n, 4, 4, color)
            self.text(31, 19 + 9 * n, (18, 16, 20, 24, 26, 14, 20)[n], TEXT_DIM)
        self.box(64, 22, 66, 52, PANEL, EDGE)
        for n in range(5):
            self.box(68, 27 + 9 * n, 2, 5, COLORS[1])
            self.text(74, 29 + 9 * n, (22, 16, 30, 24, 28)[n], TEXT_DIM)

    def all(self):
        self.box(8, 10, 140, 74, PANEL, EDGE)
        for n in range(6):
            color = COLORS[n + (n > 3)]
            self.text(14 + 22.5 * n, 18, 13, color)
            for k in range((6, 7, 7, 4, 5, 6)[n]):
                self.text(14 + 22.5 * n, 26 + 7.5 * k, 10 + (n * 3 + k * 5) % 7, TEXT_DIM)

    def wheel(self):
        self.graph()
        x, y = WIDE / 2, HIGH / 2
        self.line(x, y, x + 34, y - 18, fill=COLORS[1], width=2)
        self.c.create_oval(*(v * self.s + 2 for v in (x - 6, y - 6, x + 6, y + 6)), fill=PANEL, outline=EDGE)
        for n, color in enumerate(COLORS):
            turn = 2 * math.pi * n / 7 - math.pi / 2
            a, b = x + 44 * math.cos(turn), y + 34 * math.sin(turn)
            self.box(a - 13, b - 5, 26, 10, mix(PANEL, color, .3) if n == 1 else PANEL, color if n == 1 else EDGE)
            self.box(a - 9, b - 2, 4, 4, color)
            self.text(a - 2, b, 10, TEXT_DIM)
