"""The name of the note or graph that's open, as a box it can be typed over in, with the folder it's in above."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from scriptorium.notebook.files import parent, title
from scriptorium.ui.theme import ACCENT, ACCENT_HI, BG, F_SMALL, MUTED, ON_ACCENT, TEXT, ui_semibold


class NameBox:
    """The box (`box`), and the folder's label (`where`): whoever makes this puts them in their places. `on_name(path, name)`
    renames, `on_done()` puts the keyboard back in what's open."""

    def __init__(self, parent_frame, where_frame, size: int, on_name: Callable[[str, str], None], on_done: Callable[[], None]):
        self.path = ""
        self.on_name = on_name
        self.quiet = False                              # what's shown is being changed: it wasn't typed
        self.where = tk.Label(where_frame, bg=BG, fg=MUTED, font=F_SMALL, anchor="w")
        b = self.box = tk.Entry(parent_frame, bg=BG, fg=TEXT, insertbackground=TEXT, relief="flat",
                                font=ui_semibold(size), bd=0,
                                highlightthickness=1, highlightbackground=BG, highlightcolor=ACCENT_HI,
                                selectbackground=ACCENT,
                                selectforeground=ON_ACCENT, width=10)
        b.bind("<Return>", lambda e: (self.typed(), on_done(), "break")[2])
        b.bind("<FocusOut>", lambda e: self.typed())
        b.bind("<Escape>", lambda e: (self.show(self.path), on_done(), "break")[2])
        b.bind("<Down>", lambda e: (on_done(), "break")[1])

    def show(self, path: str):
        """Show a path's name."""
        self.path = path
        self.box.delete(0, "end")
        self.box.insert(0, title(path))
        self.where.config(text=parent(path).replace("/", "  ›  "))

    def typed(self):
        """If the name was typed over, give it that."""
        if not self.quiet and self.path and self.box.get().strip() != title(self.path):
            self.on_name(self.path, self.box.get())
            self.show(self.path)

    def focus(self):
        """Have the name ready to be typed over."""
        self.box.focus_set()
        self.box.select_range(0, "end")
