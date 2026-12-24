"""Which of your notes and graphs have a word in them, in a line of the side panel: "In your notes: Anger, Iliad 1". Click
it to open one. It can be turned off in Settings."""
from __future__ import annotations

import os
import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.notebook.files import is_graph, title
from scriptorium.notebook.in_notes import forms_of, having, named
from scriptorium.ui.theme import ACCENT_HI, F_SMALL, SURFACE, TEXT_DIM, menu

if TYPE_CHECKING:
    from scriptorium.ui.notes_desk import Desk

SOON, AGAIN = 40, 500                                   # thousandths of a second: a click on a word doesn't wait for this


class InNotesLine(tk.Label):
    """The line. say() fills it for a headword, a moment later, and shows it with `place()`; `but()` gives the note that
    the panel itself belongs to, if it's a note's."""

    def __init__(self, app, parent, wrap: int, place, but=lambda: "", bg=SURFACE):
        super().__init__(parent, bg=bg, fg=TEXT_DIM, font=F_SMALL, anchor="w", justify="left", wraplength=wrap, cursor="hand2")
        self.app, self.place_it, self.but = app, place, but
        self.word, self.found = "", []
        self._job = None
        self._forms: tuple[str, set[str]] = ("", set())
        self.bind("<ButtonRelease-1>", self._clicked)
        self.bind("<Enter>", lambda e: self.config(fg=ACCENT_HI))
        self.bind("<Leave>", lambda e: self.config(fg=TEXT_DIM))

    def _desk(self) -> Desk | None:
        """The notes, if there are any."""
        pages = getattr(getattr(self.app, "manager", None), "pages", {})
        page = pages.get("notes")
        desk = getattr(page, "desk", None)
        return desk if desk is not None and os.path.isdir(desk.book.folder) else None

    def say(self, word: str):
        """Look for a headword; nothing's shown till it's found somewhere."""
        self.word, self.found = word, []
        self.config(text="")
        self.pack_forget()
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        if word and self.app.store.setting("notes_line") == "1" and self._desk() is not None:
            self._job = self.after(SOON, self._look)

    def _look(self):
        self._job, desk = None, self._desk()
        if desk is None:
            return
        if not desk.looked_through:                     # (the notes haven't been opened since the app was: they're read first)
            desk.look()
            self._job = self.after(AGAIN, self._look)
            return
        if self._forms[0] != self.word:
            self._forms = self.word, forms_of(getattr(self.app, "forms", None), self.word)
        self.found, more = having(desk.index, self.word, self._forms[1], desk.knows, self.but())
        if self.found:
            self.config(text=f"In your notes: {named(self.found, more)}")
            self.place_it(self)

    def _clicked(self, e):
        """Open the note, or if there are several, ask which."""
        if len(self.found) == 1:
            self.open(self.found[0])
        elif self.found:
            m = menu(self)
            for f in self.found:
                kind = "  (graph)" if is_graph(f.path) else f"      {f.line[:70]}" if f.line else ""
                m.add_command(label=f"{title(f.path)}{kind}", command=lambda f=f: self.open(f))
            m.tk_popup(e.x_root, e.y_root)

    def open(self, found):
        """Open a note at the line, or a graph where the word is."""
        self.app.open_manager()
        manager = self.app.manager
        manager.show_page("notes")
        page = manager.pages["notes"]
        page.open(found.path, "read", -1 if is_graph(found.path) else found.number)
        if is_graph(found.path):
            page.graph.find(self.word)
