"""The words of a note: a Greek or Latin one that's clicked opens under the note as a word of a saved quote does
(quote_words.py), with its dictionary entry, your card for it and what the grammar has on it.

The paragraph it's in is given to a QuoteWords as if it were a quote from a text that isn't in the library, with the
likeliest headword for the word. The right-click menu has the others it could have. A note on the graph uses LooseWords too
(graph/words.py)."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.lang.languages import LANGUAGES, lang_of, word_re
from scriptorium.notebook.files import title
from scriptorium.notebook.words import headwords
from scriptorium.texts.quotes import Quote
from scriptorium.ui.quote_words import ClickableQuote, QuoteWords
from scriptorium.ui.theme import SURFACE, menu

if TYPE_CHECKING:
    from scriptorium.ui.note_view import NoteView

MOST_OTHERS = 5                 # headwords offered in the menu, besides the one it's given


class LooseWords(ClickableQuote):
    """The word that's open under a text of your own, in `area`: a frame in `parent`, in this row, that shows while there's a
    word. What's made from this lights the word up where the text is, with _mark(). `page` has the app (`app`), the manager
    (`mgr`) and the size of its text (`s`)."""
    WHAT = "the note"

    def __init__(self, page, parent: tk.Frame, row: int):
        super().__init__(page)
        self.path = ""
        self.chosen: dict[str, str] = {}                # headwords you chose for words, until the app ends
        s = page.s
        area = self.area = tk.Frame(parent, bg=SURFACE, height=int(270 * s), padx=int(14 * s), pady=int(8 * s))
        area.grid(row=row, column=0, sticky="ew", pady=(int(8 * s), 0))
        area.grid_propagate(False)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(1, weight=1)
        area.grid_remove()
        self.parent = parent
        parent.bind("<Configure>", lambda e: self._share_out() if e.widget is parent else None, add="+")

    def _share_out(self):
        """The word has half of the room, and more in a small window, where the note keeps a few lines."""
        s, room = self.page.s, self.parent.winfo_height()
        self.area.config(height=max(int(120 * s), min(int(340 * s), max(room // 2, min(int(270 * s), room - int(90 * s))))))

    def open_in(self, text: str, at: int, path: str) -> bool:
        """Open the word that has this letter of a paragraph in it. `path` is the note's. Whether there is one."""
        form, _, _ = self._form(text, at)
        if not form:
            return False
        self.path = path
        lang, head = lang_of(form), self._headword(form)
        words = [(m.start(), m.end(), head if m.start() <= at < m.end() else m.group()) for m in word_re(lang).finditer(text)]
        its = LANGUAGES[lang]
        self.quote = Quote(id=(path, text, head, at), urn=f"urn:cts:{its.namespace}:note.{its.file_code}",
                           work={"author": "", "title": title(path), "author_grc": "", "title_grc": ""}, cite="",
                           verse="\n" in text, text=text, words=words, start=(0, 0), end=(0, 0), opening="", created=0.0)
        return self.open_word(at)

    def open_quote(self, quote: Quote, at: int) -> bool:
        """Open the word that has this letter of a quote in it, as it was read in its text. Whether there is one."""
        self.path, self.quote = "", quote
        return self.open_word(at)

    @staticmethod
    def _form(text: str, at: int) -> tuple[str, int, int]:
        """The word that has this letter in it, and where it starts and ends; ("", 0, 0) if none has."""
        for lang in LANGUAGES:
            for m in word_re(lang).finditer(text):
                if m.start() <= at < m.end() and lang_of(m.group()) == lang:
                    return m.group(), m.start(), m.end()
        return "", 0, 0

    def _headword(self, form: str) -> str:
        return self.chosen.get(form) or headwords(self.app.lexicon, form, self.app.vocab.cards)[0]

    def add_word(self, m, text: str, at: int, path: str) -> bool:
        """Put what can be done with the word there in a menu, and open it. Whether there is one."""
        if not self.open_in(text, at, path):
            return False
        form = self._form(text, at)[0]
        self.word.word_menu(m, self.word.sel)
        others = [h for h in headwords(self.app.lexicon, form, self.app.vocab.cards) if h != self._headword(form)]
        if others:
            sub = menu(self.area)
            for head in others[:MOST_OTHERS]:
                gloss = self.app.lexicon.gloss(head)
                sub.add_command(label=f"{head}  {gloss[:60]}".rstrip(),
                                command=lambda h=head: (self.chosen.__setitem__(form, h), self.open_in(text, at, path)))
            m.add_cascade(label="It's a form of another word", menu=sub)
        return True

    def word_opened(self, words: QuoteWords, start: int, end: int):
        """A word has been chosen: show its panel under the note."""
        self._mark("word", start, end)
        if self.word is not words:
            for other in self.words.values():
                if other is not words:
                    other.panel.side.grid_remove()
            self.word = words
            words.panel.side.grid()
            self._share_out()
            self.area.grid()

    def close_word(self):
        """Put the word's panel away."""
        if self.word is not None:
            self.word.at = self.word.sel = None
            self.word = None
        self._mark("word")
        self.area.grid_remove()

    def cards_changed(self):
        """Your cards changed: show the word as it is now."""
        if self.word is not None and self.quote is not None:
            self.word.set_quote(self.quote)


class NoteWords(LooseWords):
    """The words of the note that `view` shows."""

    def __init__(self, page, view: NoteView, parent: tk.Frame, row: int):
        super().__init__(page, parent, row)
        self.view, self.text = view, view.t
        self.base = "1.0"                               # where the paragraph starts in the view

    def _at(self, index: str, any_letters: bool) -> tuple[str, int] | None:
        """The paragraph an index of the view is in, and which letter of it its word starts with, or None if there's none."""
        word = self.view.word_at(index, any_letters)
        if word is None:
            return None
        self.base, end = self.view.around(index)
        return self.text.get(self.base, end), len(self.text.get(self.base, word[0]))

    def open_at(self, index: str, path: str, any_letters: bool = False) -> bool:
        """Open the word at an index of the view. Whether there is one."""
        at = self._at(index, any_letters)
        return at is not None and self.open_in(*at, path)

    def add_to_menu(self, m, index: str) -> bool:
        """Put what can be done with the word at an index in a menu, and open it. Whether there is one."""
        at = self._at(index, True)
        return at is not None and self.add_word(m, *at, self.page.path)

    def _mark(self, tag: str, *ends: int):
        self.text.tag_remove(tag, "1.0", "end")
        if ends:
            self.text.tag_add(tag, *(f"{self.base}+{n}c" for n in ends))

    def word_opened(self, words: QuoteWords, start: int, end: int):
        """A word has been chosen: show its panel, and keep the word in view."""
        super().word_opened(words, start, end)
        self.text.update_idletasks()
        self.text.see(f"{self.base}+{start}c")
