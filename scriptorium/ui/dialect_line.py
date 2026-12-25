"""The line under a word that says what it is in Attic, if it's a form of another dialect: "Ionic. In Attic: πόλεως"."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import font as tkfont
from typing import Callable

from scriptorium.lang import dialect
from scriptorium.lang.dialect import Dialect
from scriptorium.ui.theme import ACCENT_HI, F_SMALL, GOLD, MUTED, SURFACE, TEXT, Flow, ui_semibold

ASK_AGAIN = 40                  # ms between looks for the answer


class DialectLine(Flow):
    """What a Greek word is in Attic, with the section of Smyth. It takes no room when there's nothing to say. The forms
    are made in the background, as a verb has hundreds. open_section(number) shows a section."""

    def __init__(self, app, parent: tk.Widget, family: str, size: int, open_section: Callable[[str], None]):
        super().__init__(parent, gap=int(6 * app.scale))
        self.app, self.open_section = app, open_section
        self.greek = (family, size)
        self.top = tkfont.Font(root=app.root, font=self.greek).metrics("ascent")
        self.said: Dialect | None = None
        self._asked = 0
        self._answers: queue.Queue = queue.Queue()
        self._turn = threading.Lock()

    def look_up(self, info: dict | None, lang: str, urn: str):
        """Say it of a word of a text (None: of nothing)."""
        self._asked += 1
        self.say(None)
        if info is None or lang not in dialect.OF or not info["lemma"] or not self.app.forms.available(lang):
            return
        asked = (self._asked, info["lemma"], info["form"], info["pos"], info["feats"], urn)
        threading.Thread(target=self._think, args=asked, daemon=True, name="dialect").start()
        self._watch(self._asked)

    def _think(self, asked: int, *word: str):
        """In the background: what the word is in Attic. One at a time, so that of many words clicked fast, only the last
        is worked out."""
        said = None
        try:
            with self._turn:
                if asked == self._asked:
                    said = self.app.forms.dialect(*word)
        finally:
            self._answers.put((asked, said))

    def _watch(self, asked: int):
        """Show the answer when it's there, if it's still about the word that's chosen."""
        if asked != self._asked or not self.winfo_exists():
            return
        while not self._answers.empty():
            for_, said = self._answers.get()
            if for_ == asked:
                self.say(said)
                return
        self.app.root.after(ASK_AGAIN, lambda: self._watch(asked))

    def say(self, said: Dialect | None):
        """Show what a form is in Attic, or nothing."""
        self.said = said
        self.show()
        for w in self.winfo_children():
            w.destroy()
        if said is None:
            return
        its = [self._label(f"{said.name}. In Attic:", GOLD, ui_semibold(9)),
               self._label(said.attic, TEXT, self.greek)]
        if said.why:
            its.append(self._label(said.why, MUTED, F_SMALL))
        for number in said.sections:
            its.append(self._label(f"Smyth {number}", ACCENT_HI, F_SMALL, number))
        self.update_idletasks()                     # (so that they know how wide they are)
        self.show(*its)

    def _label(self, text: str, color: str, font, number: str = "") -> tk.Frame:
        """Some words of the line, as low as the Greek stands. number: the section a click on them opens."""
        box = tk.Frame(self, bg=SURFACE)
        lbl = tk.Label(box, text=text, bg=SURFACE, fg=color, font=font, padx=0, pady=0, bd=0)
        lbl.pack(pady=(max(0, self.top - tkfont.Font(root=self.app.root, font=font).metrics("ascent")), 0))
        if number:
            lbl.config(cursor="hand2")
            lbl.bind("<ButtonRelease-1>", lambda e: self.open_section(number))
        return box
