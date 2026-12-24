"""The Latin for a Greek word, or the Greek for a Latin one, in a line of the side panel: "Latin: verbum, sermō, ratiō".
It's for those who study both, and can be turned off in Settings. Click it for the entry (texts/across.py)."""
from __future__ import annotations

import tkinter as tk

from scriptorium.lang.languages import lang_of
from scriptorium.texts.across import AcrossDictionary
from scriptorium.ui.theme import ACCENT_HI, SURFACE, TEXT_DIM

MOST = 4                                                # words in the line


def to_other(app, lang: str) -> AcrossDictionary | None:
    """The dictionary from this language to the other, or None for somebody who doesn't study both."""
    its = getattr(app.lexicon, "across", {}).get(lang)
    if its is None or not its.available:
        return None
    return its if set(app.lexicon.across) <= set(app.store.languages()) else None


class AcrossLine(tk.Label):
    """The line. say() fills it for a headword, and open_it() is called with the word when it's clicked."""

    def __init__(self, app, parent, family: str, wrap: int, open_it, bg=SURFACE,
                 size: int = 12):
        super().__init__(parent, bg=bg, fg=TEXT_DIM, font=(family, size), anchor="w", justify="left", wraplength=wrap,
                         cursor="hand2")
        self.app, self.open_it, self.word = app, open_it, ""
        self.bind("<ButtonRelease-1>", lambda e: self.word and self.open_it(self.word))
        self.bind("<Enter>", lambda e: self.config(fg=ACCENT_HI))
        self.bind("<Leave>", lambda e: self.config(fg=TEXT_DIM))

    def say(self, word: str) -> bool:
        """Show what the other language has for a headword; False if it's nothing that's sure, or isn't wanted."""
        self.word = ""
        self.config(text="")
        if not word or self.app.store.setting("across_line") != "1":
            return False
        its = to_other(self.app, lang_of(word))
        found = its.across.word(word) if its is not None else None
        said = its.across.said_of(found, MOST) if found else []
        if said:
            self.word = found.head
            self.config(text=f"{next(iter(its.DICTS.values()))}: {', '.join(said)}")
        return bool(said)
