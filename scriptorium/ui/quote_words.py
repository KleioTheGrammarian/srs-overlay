"""The words of a saved quote, on the Library page's Saved Quotes tab: click one, and what's known of it opens under the
quote, with its dictionary entry and what the grammar has on it, as in the reader.

QuoteWords finds the quote in its text, so a word has the headword and parse it has there, with your fixes, and the
grammar knows the passage. If the text has gone from the library, or isn't the same any more, the quote is read by
itself, with the headwords that were saved with it."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.core.vocab import LEVEL_NAMES, level_colors
from scriptorium.lang.languages import match_key
from scriptorium.lang.lemmafix import shared_feats
from scriptorium.texts.library import work_names
from scriptorium.texts.passages import paginate
from scriptorium.texts.quotes import Quote, by_itself, in_text
from scriptorium.ui.forget_button import ForgetButton
from scriptorium.ui.terms_window import ParseLine
from scriptorium.ui.text_words import TextWords
from scriptorium.ui.theme import F_SMALL, F_UI, SURFACE, TEXT, TEXT_DIM, FlatButton, Flow
from scriptorium.ui.word_panel import WordPanel

if TYPE_CHECKING:
    from scriptorium.ui.library_quotes import QuoteDetails


class QuoteWords(TextWords):
    """The words of the quote that's chosen (`quote`). There's one of these for each language, with the panel for
    its words, and it goes from quote to quote. `spans` has where each word is in the quote."""
    PAGE, TEXT = "this passage", "the quote"

    def __init__(self, details: QuoteDetails, quote: Quote):
        self.details, self.quote = details, quote
        self.at: int | None = None                      # where in the quote the chosen word starts
        self.part = ((0, 0), (0, 0))                    # where the quote is in the passages
        self._text = None                               # which text was read, and as the library had it when
        super().__init__(details.app, quote.urn)
        self.top = details.page.mgr.top
        self.panel = QuotePanel(self, details)

    def _now(self) -> tuple:
        """What's shown of a quote depends on these: your cards and fixes, and the library."""
        return self.quote.id, self.app.store.version, self.lib.stamp

    # ------------------------------------------------------------ the quote
    def read(self):
        """Find the quote in its text, and see what's known of each of its words. The text is only read from the
        library if it isn't the one read last."""
        quote = self.quote
        if (quote.urn, self.lib.stamp) != self._text:
            self.urn = quote.urn
            super().read()
            self._text = quote.urn, self.lib.stamp
        found = in_text(quote, self.passages, self.sections)
        self.can_fix = found is not None
        if found is None:
            self._read_by_itself()
            words, self.part = own_words(self.passages)
        else:
            words, self.part = found
        self.vocab.refresh()
        self.spans = [(a, b, self.token_info(k, *tok, self.passages[k][3])) for a, b, (k, tok) in words]
        self.level_colors = level_colors(self.app.store)
        self._shown = self._now()

    def _read_by_itself(self):
        """Read the quote without its text."""
        quote, morph, known, lemmas = self.quote, self.lex.part(self.lang).morph, self.lib.lemma_keys(), self.lib.lemmas()
        self.urn, self._text = "", None                 # (no fix or quotation of a place in the text fits it)
        self.work = {**quote.work, "urn": quote.urn}
        self.author_name, self.title_name = work_names(self.work)
        self.passages, self.sections = by_itself(quote), {}
        self.pages, self.page = paginate(self.passages), 0
        self.lemmas, self.morphs = {}, {}
        for k, (a, b, headword) in enumerate(quote.words):
            form, key = quote.text[a:b], match_key(headword)
            pos = "PROPN" if headword[:1].isupper() else next(
                (p for l, p in morph.headwords(form) if p and match_key(l) == key),
                lemmas[known[key]][2] if key in known else "X")
            tags = [t for l, t in morph.analyses(form, loose=True) if match_key(l) == key]
            self.lemmas[k], self.morphs[k] = (headword, key, pos), (pos, shared_feats(tags))

    def set_quote(self, quote: Quote):
        """Go to another quote, with no word chosen; or if it's the same one, show its word as it is now."""
        if quote.id != self.quote.id:
            self.at = self.sel = None
        self.quote = quote
        if self._now() == self._shown:
            return
        before = self.passages
        self.read()
        if self.passages is not before:
            self.panel.grammar.new_text()
        self.panel.grammar.changed()
        if self.at is not None:
            k = self.word_from(self.at)
            if k is None:
                self.details.close_word()
                return
            self.sel = self.spans[k][2]
            self.panel.show_word(self.sel, keep_dict=True)

    def word_from(self, at: int) -> int | None:
        """The word that has this letter of the quote in it, as its number in `spans`, or None."""
        return next((k for k, (a, b, _) in enumerate(self.spans) if a <= at < b), None)

    # ------------------------------------------------------------ what a panel asks of a text
    def shows(self, q) -> bool:
        """Whether a passage that the grammar quotes has any of this quote in it."""
        first, last = self.part
        return (q.pidx, q.start) < last and (q.pidx2, q.end) > first

    def select(self, k: int):
        """Choose a word, by its number in `spans`, and open the panel on it."""
        a, b, self.sel = self.spans[k]
        self.at = a
        # (the lines around a word, for the sentence it's in, are its page's)
        self.page = next((n for n, (lo, hi) in enumerate(self.pages) if lo <= self.sel["pidx"] < hi), 0)
        self.details.word_opened(self, a, b)
        self.panel.show_word(self.sel)

    def clear_selection(self):
        """Choose no word. The panel stays open, for a word that's looked up from an entry."""
        self.at = self.sel = None
        self.details.mark_word()
        self.panel.show_word(None)

    def cards_changed(self):
        """Cards were added, edited or reviewed, or a headword fixed: show the word as it is now."""
        self.set_quote(self.quote)

    def go_to(self, pidx: int, start: int):
        """Choose a word of the quote, by its passage and where it starts there. One that's outside it is shown in
        the reader."""
        k = self.find(pidx, start)
        if k is not None:
            self.select(k)
        elif self.urn:
            self.app.open_reader(self.urn).go_to(pidx, start)

    def go_to_citation(self, cite):
        """Open the reader at what a grammar quotes from this text, or at the place it names."""
        if self.urn:
            self.app.open_reader(self.urn).go_to_citation(cite)


def own_words(passages) -> tuple[list, tuple]:
    """What in_text() gives for a quote, for one that by_itself() made into a text."""
    words, at = [], 0
    for k, (_, _, _, line, toks) in enumerate(passages):
        words += [(at + t[0], at + t[1], (k, t)) for t in toks]
        at += len(line) + 1
    return words, ((0, 0), (len(passages) - 1, len(passages[-1][3])))


class QuotePanel(WordPanel):
    """A word of the quote and its Dictionary and Grammar tabs, under the quote. It says what the reader's panel does, in
    less room."""
    PAD, OVER_TABS = 0, 8
    FIX = {"unrec": "Choose its headword…", "name": "Not a name?", "word": "Wrong headword?"}

    def __init__(self, words: QuoteWords, details: QuoteDetails):
        self.close = details.close_word
        super().__init__(words, details.area)
        for w in (self.dict_wrap, self.dict_text, self.grammar.frame, self.grammar.lt.t):
            w.config(padx=0)                            # in line with the quote

    def frame_in(self, area: tk.Frame) -> tk.Frame:
        """The panel's frame, which fills the area under the quote."""
        side = tk.Frame(area, bg=SURFACE)
        side.grid(row=1, column=0, sticky="nsew")
        return side

    def word_head(self, side: tk.Frame):
        """What's over the tabs: the word and its headword on one line, its parse and meaning, and its buttons."""
        s = self.s
        head = self.word_box = tk.Frame(side, bg=SURFACE)
        head.grid(row=1, column=0, sticky="ew")
        top = tk.Frame(head, bg=SURFACE)
        top.pack(fill="x")
        FlatButton(top, "✕", self.close, kind="ghost", font=F_SMALL, padx=int(6 * s),
                   pady=int(2 * s)).pack(side="right", anchor="n")
        self.w_form = tk.Label(top, bg=SURFACE, fg=TEXT, font=(self.family, 16, "bold"), anchor="w")
        self.w_form.pack(side="left")
        self.w_lemma = tk.Label(top, bg=SURFACE, fg=TEXT_DIM, font=(self.family, 12), anchor="w")
        self.w_lemma.pack(side="left", anchor="s", padx=(int(8 * s), 0), pady=(0, int(3 * s)))

        def line(**kw):
            lbl = tk.Label(head, bg=SURFACE, anchor="w", justify="left", **kw)
            lbl.pack(fill="x")
            lbl.bind("<Configure>", lambda e: lbl.config(wraplength=max(100, e.width - 4)))
            return lbl

        self.w_parse = ParseLine(self.app, head, self.lang, F_SMALL)
        self.w_parse.pack(fill="x", padx=(2, 0))
        self.w_gloss = line(fg=TEXT, font=F_UI)
        row = self.buttons = Flow(head, gap=int(4 * s))
        row.pack(fill="x", pady=(int(4 * s), 0))
        state = self.state = tk.Frame(row, bg=SURFACE)
        self.w_dot = tk.Label(state, text="●", bg=SURFACE, font=F_SMALL, pady=int(3 * s))
        self.w_dot.pack(side="left", anchor="n")
        self.w_status = tk.Label(state, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL, justify="left", pady=int(3 * s))
        self.w_status.pack(side="left", padx=(int(2 * s), 0))
        row.bind("<Configure>", self._fit, add="+")
        small = {"font": F_SMALL, "pady": int(3 * s)}
        self.card_btn = FlatButton(row, "Add to cards", self.r.add_selected, kind="primary", padx=int(8 * s), **small)
        self.split_btn = FlatButton(row, "", self.r.toggle_split, kind="ghost", padx=int(5 * s), **small)
        self.forget = ForgetButton(self.app, row, lambda text: self.r.sel and self.show_word(self.r.sel, True),
                                   padx=int(5 * s), **small)
        self.fix_btn = FlatButton(row, "", self.r.fix_headword, kind="ghost", padx=int(5 * s), **small)

    def _fit(self, e):
        """Wrap what's said about the word's card in the width there is."""
        self.w_status.config(wraplength=max(100, e.width - self.w_dot.winfo_reqwidth() - int(6 * self.s)))
        self.state.update_idletasks()
        self.buttons.show(*self.buttons.shown)

    def card_status(self, lvl: int, ids: list[int], info) -> str:
        """How well you know a word. (Where its card is and when it's due is in the card.)"""
        return LEVEL_NAMES[lvl] if ids else "Not in your cards"

    def show_buttons(self, *buttons: FlatButton):
        """Show these of the word's buttons, and not the others. Counting a form on its own is left to the right-click
        menu."""
        self.state.update_idletasks()
        state = [self.state] if self.w_status.cget("text") else []
        self.buttons.show(*state, *(b for b in (self.card_btn, self.forget.button, self.fix_btn) if b in buttons))
