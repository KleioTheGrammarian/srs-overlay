"""Add principal parts: for cards with a Greek verb alone on one side. A click writes its principal parts after it
(texts/principal_parts.py); then the button is Undo, until it's showing other cards."""
from __future__ import annotations

import tkinter as tk

from scriptorium.core.vocab import with_parts
from scriptorium.ui.theme import FlatButton

LABEL, UNDO = "Add principal parts", "Undo"


class PartsButton:
    """The button, for the cards it's given (show_for)."""

    def __init__(self, app, parent: tk.Misc, **look):
        self.app = app
        self.ids: list[int] = []
        self.new: list[tuple[int, str, str]] = []           # what a click will write: (card, front, back)
        self.undo: list[tuple[int, str, str]] = []          # the cards as they were, straight after a click
        self.button = FlatButton(parent, LABEL, self.click, **look)

    def show_for(self, ids) -> bool:
        """Be the button for these cards. Says whether it has anything to do."""
        ids = list(ids)
        if ids != self.ids:
            self.ids, self.undo = ids, []
        if self.undo:
            return True
        cards = [c for c in map(self.app.store.get, ids) if c is not None and c.kind == "word"]
        self.new = [(c.id, *parts) for c in cards if (parts := with_parts(c.front, c.back))]
        n = len(self.new)
        self.button.config(text=LABEL if len(ids) == 1 else f"{LABEL} to {n} verb{'' if n == 1 else 's'}")
        return bool(self.new)

    def click(self):
        """Write the parts, or, straight after, put the cards back as they were."""
        store = self.app.store
        if self.undo:
            store.set_texts(self.undo)
            self.undo = []
        else:
            self.undo = [(c.id, c.front, c.back) for c in (store.get(i) for i, _, _ in self.new) if c is not None]
            store.set_texts(self.new)
            self.button.config(text=UNDO)
        self.app.changed()
