"""The words of a note: a Greek or Latin one that's clicked opens under the note as a word of a saved quote does
(quote_words.py), with its dictionary entry, your card for it and what the grammar has on it.

The paragraph it's in is given to a QuoteWords as if it were a quote from a text that isn't in the library, with the
likeliest headword for the word. The right-click menu has the others it could have."""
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
    from scriptorium.ui.notes_page import NotesPage

MOST_OTHERS = 5                 # headwords offered in the menu, besides the one it's given


class NoteWords(ClickableQuote):
    """The word that's open under a note, in `area` (a frame in `parent`, in this row). `view` is where the note is shown."""
    WHAT = "the note"

    def __init__(self, page: NotesPage, view: NoteView, parent: tk.Frame, row: int):
        super().__init__(page)
        self.view, self.text = view, view.t
        self.base = "1.0"                               # where the paragraph starts in the view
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

    def open_at(self, index: str, path: str, any_letters: bool = False) -> bool:
        """Open the word at an index of the view. Whether there is one."""
        word = self.view.word_at(index, any_letters)
        if word is None:
            return False
        start, end = self.view.around(index)
        text = self.text.get(start, end)
        form = self.text.get(*word)
        at = len(self.text.get(start, word[0]))
        self.path, self.base = path, start
        lang = lang_of(form)
        words = [(m.start(), m.end(), self._headword(form) if m.start() <= at < m.end() else m.group())
                 for m in word_re(lang).finditer(text)]
        its = LANGUAGES[lang]
        self.quote = Quote(id=(path, text, self._headword(form), at), urn=f"urn:cts:{its.namespace}:note.{its.file_code}",
                           work={"author": "", "title": title(path), "author_grc": "", "title_grc": ""}, cite="",
                           verse="\n" in text, text=text, words=words, start=(0, 0), end=(0, 0), opening="", created=0.0)
        return self.open_word(at)

    def _headword(self, form: str) -> str:
        return self.chosen.get(form) or headwords(self.app.lexicon, form, self.app.vocab.cards)[0]

    def add_to_menu(self, m, index: str) -> bool:
        """Put what can be done with the word at an index in a menu, and open it. Whether there is one."""
        if not self.open_at(index, self.page.path, any_letters=True):
            return False
        word = self.view.word_at(index, True)
        form = self.text.get(*word)
        self.word.word_menu(m, self.word.sel)
        others = [h for h in headwords(self.app.lexicon, form, self.app.vocab.cards) if h != self._headword(form)]
        if others:
            sub = menu(self.text)
            for head in others[:MOST_OTHERS]:
                gloss = self.app.lexicon.gloss(head)
                sub.add_command(label=f"{head}  {gloss[:60]}".rstrip(), command=lambda h=head: self._choose(form, h, index))
            m.add_cascade(label="It's a form of another word", menu=sub)
        return True

    def _choose(self, form: str, head: str, index: str):
        self.chosen[form] = head
        self.open_at(index, self.path, any_letters=True)

    def _mark(self, tag: str, *ends: int):
        self.text.tag_remove(tag, "1.0", "end")
        if ends:
            self.text.tag_add(tag, *(f"{self.base}+{n}c" for n in ends))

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
        self.text.update_idletasks()
        self.text.see(f"{self.base}+{start}c")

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
