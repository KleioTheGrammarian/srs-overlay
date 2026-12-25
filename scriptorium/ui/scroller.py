"""A part of a page that scrolls when there's no room for all of it."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from scriptorium.ui.platform import notches
from scriptorium.ui.theme import BG, Clickable, edges

STEP = 60               # pixels that a notch of the wheel scrolls


class Scroller(tk.Frame):
    """Put what's to scroll in `body`. It's as wide as there's room for; the bar is only there when it's needed. The wheel
    scrolls it wherever the mouse is over it.

    (It's a frame moved about inside another. In a canvas, which is the usual way, what's inside isn't always made as
    narrow as the canvas when it's first shown.)"""

    def __init__(self, parent, bg: str = BG):
        super().__init__(parent, bg=bg)
        self.at = 0                                     # how far down it is, in pixels
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.view = tk.Frame(self, bg=bg, width=10, height=10)
        self.view.grid(row=0, column=0, sticky="nsew")
        self.body = tk.Frame(self.view, bg=bg)
        self.body.place(x=0, y=0, relwidth=1)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.scroll)
        self.body.bind("<Configure>", lambda e: self._fit())
        self.view.bind("<Configure>", lambda e: self._fit())
        self.view.bind_all("<MouseWheel>", self._wheel, add="+")

    def _sizes(self) -> tuple[int, int]:
        """(how high it all is, how much of it can be seen)"""
        return max(1, self.body.winfo_reqheight()), self.view.winfo_height()

    def _fit(self):
        height, room = self._sizes()
        if height > room > 1:
            self.bar.grid(row=0, column=1, sticky="ns")
        elif self.bar.winfo_manager():
            self.bar.grid_remove()
        self.move_to(self.at)

    def move_to(self, y: int):
        """Scroll to this many pixels from the top, or as far as it goes."""
        height, room = self._sizes()
        self.at = max(0, min(int(y), height - room))
        self.body.place_configure(y=-self.at)
        self.bar.set(self.at / height, min(1.0, (self.at + room) / height))

    def scroll(self, how: str, n, what: str = "units"):
        """What the bar asks for: ("moveto", a part of the whole) or ("scroll", how many, "units" or "pages")."""
        height, room = self._sizes()
        self.move_to(float(n) * height if how == "moveto" else self.at + int(n) * (room if what == "pages" else STEP))

    def _wheel(self, e):
        if not self.view.winfo_exists() or not isinstance(e.widget, tk.Misc):
            return
        path, mine = str(e.widget), str(self.view)
        if (path == mine or path.startswith(mine + ".")) and self.bar.winfo_ismapped():
            self.move_to(self.at - int(notches(e)) * STEP)

    def to_top(self):
        """Go back to the start."""
        self.move_to(0)


def wrapped(parent, text: str = "", **kw) -> tk.Label:
    """A label that wraps its text at its own width."""
    kw.setdefault("bg", parent.cget("bg"))
    lbl = (Clickable if kw.get("cursor") == "hand2" else tk.Label)(parent, text=text, anchor="w", justify="left", **kw)
    lbl.bind("<Configure>", lambda e: lbl.config(wraplength=max(120, e.width - edges(lbl))))
    return lbl
