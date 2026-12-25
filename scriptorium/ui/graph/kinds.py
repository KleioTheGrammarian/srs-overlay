"""The kinds of line there are, such as "alludes to": what a line says, its colour and how it's drawn, kept for the next time.
A new line can be made of one, and one that's there made into one. They're for every graph."""
from __future__ import annotations

import json
import tkinter as tk
from collections.abc import Callable

from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.colors import BOARD, COLORS
from scriptorium.ui.graph.painter import DASHES
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, LINE, MUTED, TEXT, Chip, Clickable, FlatButton, entry, ui_font,
                                  ui_semibold)

USUAL = [{"name": "alludes to", "color": "6"}, {"name": "contrasts with", "color": "2", "line": "dashed"},
         {"name": "supports", "color": "4"}, {"name": "is an example of", "color": "5"},
         {"name": "goes with", "line": "dotted", "arrow": False}]
MOST = 30                                               # kinds that are kept
LINES = {"": "Solid", "dashed": "Dashed", "dotted": "Dotted"}


def kinds(store) -> list[dict]:
    """The kinds of line you have: {"name", "color", "line", "arrow"}, the last three where they aren't the usual."""
    try:
        its = json.loads(store.setting("graph_kinds") or "null")
    except ValueError:
        its = None
    if not isinstance(its, list):
        return list(USUAL)
    return [k for k in its if isinstance(k, dict) and isinstance(k.get("name"), str) and k["name"]][:MOST]


def keep(store, its: list[dict]):
    """Keep these as your kinds of line."""
    store.set_setting("graph_kinds", json.dumps(its[:MOST], ensure_ascii=False))


class KindsWindow:
    """The window where a kind of line is made, or changed or removed. `on_made(kind)` is called with one that's made."""

    def __init__(self, app, parent, on_made: Callable[[dict], None] | None = None):
        self.app, self.on_made = app, on_made
        s = self.s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Kinds of line")
        top.transient(parent)
        top.resizable(False, False)
        tk.Label(top, text="Kinds of line", bg=BG, fg=TEXT, font=ui_semibold(13)).pack(anchor="w")
        tk.Label(top, text="Each says how two things are connected. They're there for every graph.", bg=BG, fg=MUTED,
                 font=F_SMALL,
                 justify="left", wraplength=int(350 * s)).pack(anchor="w", pady=(0, int(8 * s)))
        self.list = tk.Frame(top, bg=BG)
        self.list.pack(fill="x")
        tk.Frame(top, bg=LINE, height=1).pack(fill="x", pady=int(12 * s))
        tk.Label(top, text="Add one", bg=BG, fg=MUTED, font=F_LABEL).pack(anchor="w")
        self.name = entry(top, width=34)
        self.name.config(font=ui_font(11))
        self.name.pack(fill="x", ipady=int(4 * s), pady=(int(4 * s), int(8 * s)))
        self.name.bind("<Return>", lambda e: self.add())
        self.color, self.line, self.arrow = "", "", True
        row = tk.Frame(top, bg=BG)
        row.pack(anchor="w")
        self.dots = {}
        for key in ("", *COLORS):
            dot = Clickable(row, text="●", bg=BG, fg=COLORS.get(key, MUTED), font=ui_font(15), cursor="hand2", padx=int(3 * s))
            dot.pack(side="left")
            dot.bind("<ButtonRelease-1>", lambda e, k=key: self.pick(color=k))
            self.dots[key] = dot
        row = tk.Frame(top, bg=BG)
        row.pack(anchor="w", pady=(int(4 * s), int(12 * s)))
        self.chips = {}
        for key, text in LINES.items():
            c = self.chips[key] = Chip(row, text, lambda k=key: self.pick(line=k), BG, font=F_SMALL, padx=int(9 * s),
                                       pady=int(3 * s))
            c.pack(side="left")
        self.arrow_chip = Chip(row, "Arrow", lambda: self.pick(arrow=not self.arrow), BG, font=F_SMALL, padx=int(9 * s),
                               pady=int(3 * s))
        self.arrow_chip.pack(side="left", padx=(int(12 * s), 0))
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x")
        FlatButton(bar, "Add", self.add, kind="primary").pack(side="right")
        FlatButton(bar, "Close", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Escape>", lambda e: top.destroy())
        self.pick()
        self.fill()
        style_window(top)
        top.update_idletasks()
        place_center(top, int(400 * s), top.winfo_reqheight(), parent)
        bring_forward(top, self.name)

    def pick(self, color: str | None = None, line: str | None = None, arrow: bool | None = None):
        """Choose the look of the one that's being added."""
        self.color = self.color if color is None else color
        self.line = self.line if line is None else line
        self.arrow = self.arrow if arrow is None else arrow
        for key, dot in self.dots.items():
            dot.config(text="◉" if key == self.color else "●")
        for key, chip in self.chips.items():
            chip.set(key == self.line)
        self.arrow_chip.set(self.arrow)

    def fill(self):
        """Show the kinds there are."""
        for w in self.list.winfo_children():
            w.destroy()
        s = self.s
        for n, kind in enumerate(kinds(self.app.store)):
            row = tk.Frame(self.list, bg=BG)
            row.pack(fill="x", pady=1)
            c = tk.Canvas(row, width=int(54 * s), height=int(16 * s), bg=BOARD, highlightthickness=0)
            c.pack(side="left")
            c.create_line(6 * s, 8 * s, 48 * s, 8 * s, fill=COLORS.get(kind.get("color", ""), MUTED), width=max(1, 1.6 * s),
                          arrow="last" if kind.get("arrow", True) else "none",
                          **{"dash": DASHES[kind["line"]]} if kind.get("line") in DASHES else {})
            tk.Label(row, text=kind["name"], bg=BG, fg=TEXT, font=ui_font(10), anchor="w").pack(side="left", padx=int(8 * s))
            FlatButton(row, "Remove", lambda n=n: self.remove(n), kind="ghost", font=F_SMALL, padx=int(6 * s),
                       pady=0).pack(side="right")

    def remove(self, n: int):
        """Forget a kind. The lines that are there stay as they are."""
        its = kinds(self.app.store)
        del its[n]
        keep(self.app.store, its)
        self.fill()

    def add(self):
        """Keep the one that's been described."""
        name = " ".join(self.name.get().split())
        if not name:
            self.name.focus_set()
            return
        kind = {"name": name} | ({"color": self.color} if self.color else {}) | ({"line": self.line} if self.line else {}) | (
            {} if self.arrow else {"arrow": False})
        its = [k for k in kinds(self.app.store) if k["name"].casefold() != name.casefold()]
        keep(self.app.store, [*its, kind])
        self.name.delete(0, "end")
        self.fill()
        if self.on_made is not None:
            self.on_made(kind)
            self.top.destroy()
