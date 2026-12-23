"""The Practice page's First weeks tab: five steps for somebody who's new to a language, from its letters to a page of a
real text (core/first_weeks.py). The next one is open; any other opens when it's clicked. A step is done when you've done
it somewhere else in the app, or when you tick it."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import messagebox

from scriptorium.core.first_weeks import (FORMS, LEARNER, LETTERS, PAGE, SENTENCES, WANTED, WORDS, FirstWeeks, Step,
                                          words_known)
from scriptorium.lang.first_forms import FIRST_FORMS, GRAMMAR, Table
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.texts import reading_sets
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_UI, GOOD, MUTED, SURFACE, TEXT, TEXT_DIM,
                                  Chip, FlatButton, Flow, greek_family)

TITLE = "First weeks"
DECKS = {"grc": "Greek Top 1000", "la": "Latin Top 1000"}

# what each step is called, and what to say of it, by language where they differ
NAMES = {LETTERS: {"grc": "The letters", "la": "The sounds"}, WORDS: f"The first {WANTED[WORDS]} words", FORMS: "The first forms",
         SENTENCES: f"{WANTED[SENTENCES]} real sentences", PAGE: "A page of a real text"}
CARDS = ("They come as cards, a few new ones a day: they pop up while you do other things, and come back just before you'd "
         "forget them.")
ABOUT = {
    LETTERS: {"grc": "Twenty-four letters, half of which you know already. Learn the small ones, with their sounds, and the "
                     "breathings. The quiz on the alphabet finishes this step.",
              "la": "The letters are ours, but a few were said differently: c is always a k, and v is a w. The quiz on the "
                    "consonants finishes this step."},
    WORDS: {"grc": f"The fifty commonest words are about half of any Greek text. {CARDS}",
            "la": f"The fifty commonest words are about a third of any Latin text. {CARDS}"},
    FORMS: "The end of a word says what it does in the sentence. Read these tables through once or twice, and tick the step "
           "when they look familiar. You needn't know them by heart: you'll meet them in every sentence.",
    SENTENCES: "Whole sentences from your own texts, with no more new words in them than you choose. Click any word to see "
               "what it is, and show the translation when you've had a try.",
    PAGE: "Slowly, a word at a time: click any word you don't know. When you've read it, mark the page as finished at the end "
          "of it.",
}


def said(what: str | dict[str, str], lang: str) -> str:
    """A name or a text for one language."""
    return what if isinstance(what, str) else what[lang]


class FirstWeeksPage:
    """The tab. `steps` is how far you are, and `open` the step that's open."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.weeks = FirstWeeks(self.app.store)
        self.lang, self.open, self.steps = "", "", []
        self._drawn = None
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        bar = self.bar = Flow(f)
        bar.grid(row=0, column=0, sticky="ew")
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        self.lang_chips = {lang: Chip(bar, LANG_NAMES[lang], lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang in FIRST_FORMS}
        self.hide_btn = FlatButton(bar, "Hide this tab", self.hide, kind="ghost", **small)
        self.about = wrapped(f, fg=TEXT_DIM, font=F_UI)
        self.about.grid(row=1, column=0, sticky="ew", pady=(int(4 * s), int(8 * s)))
        self.scroller = Scroller(f)
        self.scroller.grid(row=2, column=0, sticky="nsew")

    # ------------------------------------------------------------ what's shown
    def refresh(self):
        """Called when the tab is shown, and when your cards or texts change."""
        if self.app.store.setting("first_weeks") == "":     # it's been seen now, so it doesn't go away by itself
            self.weeks.show(True)
        langs = [x for x in self.app.store.languages() if x in FIRST_FORMS] or list(FIRST_FORMS)
        lang = self.lang or self.app.store.setting("first_weeks_lang")
        if lang not in langs:                               # the first that's new to you
            lang = next((x for x in langs if words_known(self.app.vocab, x) < LEARNER), langs[0])
        if lang != self.lang:
            self.lang, self.open, self._drawn = lang, "", None
            for code, chip in self.lang_chips.items():
                chip.set(code == lang)
        self.bar.show(*([self.lang_chips[x] for x in langs] if len(langs) > 1 else []), self.hide_btn)
        steps = self.weeks.steps(lang, self.app.vocab, self.app.reading.texts() | self.app.finished.texts())
        if steps != self.steps:                         # one was done just now: on to the next
            was, self.steps = {x.key: x.done for x in self.steps}, steps
            if self.open and not was.get(self.open) and next(x.done for x in steps if x.key == self.open):
                self.open = ""
        left = [x for x in steps if not x.done]
        self.open = self.open or (left[0].key if left else "")
        name = LANG_NAMES[lang]
        self.about.config(text=(f"From the first letter to a page of real {name}, in five steps. Do them one after another, and "
                                "tick what you can do already." if left else
                                f"That's all five: you can read real {name} now. The Library's Recommended tab says what "
                                "to read next, and you can hide this tab."))
        self._draw()

    def choose_lang(self, lang: str):
        """Show the steps for this language. It's remembered."""
        self.app.store.set_setting("first_weeks_lang", lang)
        self.lang = ""
        self.refresh()

    def hide(self):
        """Take the tab off the Practice page, after saying how to get it back."""
        if messagebox.askyesno("Hide this tab", "Hide First weeks? You can bring it back in Settings, under Practice.",
                               parent=self.mgr.top):
            self.weeks.show(False)
            self.mgr.pages["practice"].tabs_changed()

    def show_step(self, key: str):
        """Open a step, or close it."""
        self.open = "" if key == self.open else key
        self._draw()

    def tick(self, key: str):
        """You can do a step already, or you can't after all."""
        step = next(x for x in self.steps if x.key == key)
        self.weeks.tick(self.lang, key, not step.ticked)
        if not step.ticked:
            self.open = ""
        self.refresh()

    # ------------------------------------------------------------ drawing it
    def _draw(self):
        drawn = (self.lang, self.open, self.steps, self._deck_on(), self._first_text())
        if drawn == self._drawn:
            return
        self._drawn, body = drawn, self.scroller.body
        for w in body.winfo_children():
            w.destroy()
        self.boxes, self.buttons = {}, {}
        for n, step in enumerate(self.steps, 1):
            self.boxes[step.key] = self._step(body, n, step)

    def _step(self, body: tk.Frame, n: int, step: Step) -> tk.Frame:
        """A step: its line, and under it, if it's open, what to do."""
        s, lang = self.s, self.lang
        box = tk.Frame(body, bg=SURFACE, padx=int(14 * s), pady=int(9 * s))
        box.pack(fill="x", pady=(0, int(6 * s)), padx=(0, int(8 * s)))
        head = tk.Frame(box, bg=SURFACE)
        head.pack(fill="x")
        mark = tk.Label(head, text="✓" if step.done else str(n), bg=SURFACE, fg=GOOD if step.done else MUTED, font=F_LABEL,
                        width=2, anchor="w")
        mark.pack(side="left")
        name = tk.Label(head, text=said(NAMES[step.key], lang), bg=SURFACE, fg=TEXT_DIM if step.done else TEXT, font=F_LABEL,
                        anchor="w")
        name.pack(side="left")
        far = tk.Label(head, text=f"{step.have} of {step.want}" if step.want and not step.done else "", bg=SURFACE, fg=MUTED,
                       font=F_SMALL)
        far.pack(side="right")
        for w in (box, head, mark, name, far):
            w.config(cursor="hand2")
            w.bind("<ButtonRelease-1>", lambda e, k=step.key: self.show_step(k))
        if step.key != self.open:
            return box
        inside = tk.Frame(box, bg=SURFACE, cursor="arrow")
        inside.pack(fill="x", padx=(int(22 * s), 0), pady=(int(4 * s), int(4 * s)))
        wrapped(inside, said(ABOUT[step.key], lang), fg=TEXT_DIM, font=F_UI).pack(fill="x")
        if step.key == FORMS:
            for table in FIRST_FORMS[lang]:
                self._table(inside, table)
        row = Flow(inside)
        row.pack(fill="x", pady=(int(10 * s), 0))
        small = {"font": F_SMALL, "padx": int(12 * s), "pady": int(5 * s)}
        its = [FlatButton(row, text, command, kind="normal" if k or step.done else "primary", **small)
               for k, (text, command) in enumerate(self._actions(step.key))]
        if not step.done or step.ticked:
            its.append(FlatButton(row, "I can't do this yet" if step.ticked else
                                  "I know these" if step.key != PAGE else "I've done this", lambda: self.tick(step.key),
                                  kind="ghost", **small))
        self.buttons[step.key] = its
        row.show(*its)
        return box

    def _table(self, parent: tk.Frame, table: Table):
        """A table of forms, with a line about it."""
        s, words = self.s, (greek_family(self.app.root), 13)
        tk.Label(parent, text=table.title, bg=SURFACE, fg=TEXT, font=F_LABEL, anchor="w").pack(fill="x", pady=(int(14 * s), 0))
        wrapped(parent, table.about, fg=TEXT_DIM, font=F_SMALL).pack(fill="x", pady=(0, int(5 * s)))
        grid = tk.Frame(parent, bg=SURFACE)
        grid.pack(anchor="w")
        plain = not table.section                       # (the one about the cases has English in it)
        for c, text in enumerate(table.head):
            tk.Label(grid, text=text, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, anchor="w").grid(
                row=0, column=c, sticky="w", padx=(0, int(18 * s)))
        for r, cells in enumerate(table.rows, 1):
            for c, text in enumerate(cells):
                english = c == 0 or plain and c < 2
                tk.Label(grid, text=text, bg=SURFACE, fg=MUTED if c == 0 else TEXT, font=F_SMALL if english else words,
                         anchor="w").grid(row=r, column=c, sticky="w", padx=(0, int(18 * s)))
            if cells[0].startswith("Plural"):           # (a little room before the plural)
                grid.rowconfigure(r, pad=int(12 * s))
        if table.section:
            more = tk.Label(parent, text="More about this in the grammar", bg=SURFACE, fg=TEXT_DIM, font=(*F_SMALL[:2], "underline"),
                            cursor="hand2", anchor="w")
            more.pack(anchor="w", pady=(int(4 * s), 0))
            more.bind("<ButtonRelease-1>", lambda e: self.open_grammar(table.section))

    # ------------------------------------------------------------ what to do
    def _actions(self, key: str) -> list[tuple[str, object]]:
        """The buttons of a step: what they say, and what they do."""
        name, there, title = LANG_NAMES[self.lang], *self._first_text()
        if key == LETTERS:
            return [("Go to the letters", lambda: self._practice("letters"))]
        if key == WORDS:
            return ([("Review now", self.app.review_now)] if self._deck_on() else
                    [(f"Start the {DECKS[self.lang]} deck", self.start_deck)])
        if key == SENTENCES:
            if any(lang_of_urn(w["urn"]) == self.lang for w in self.app.library.works()):
                return [("Go to the sentences", lambda: self._practice("sentences"))]
            return [(f"Get {title} first", self.get_text)] if title else []
        if key == PAGE:
            page = self.mgr.pages["library"]
            return ([(f"Read {title}", self.read_text) if there else (f"Get {title}", self.get_text)] if title else []) + [
                (f"Other {name} texts", lambda: (self.mgr.show_page("library"), page.show_tab("recommended")))]
        return []

    def _practice(self, tab: str):
        page = self.mgr.open_practice(tab)
        if hasattr(page, "choose_lang") and page.lang != self.lang:
            page.choose_lang(self.lang)

    def _deck_on(self) -> bool:
        """Whether the deck of the commonest words is being learned: it's there, and not turned off."""
        store, deck = self.app.store, DECKS[self.lang]
        off = store.paused()
        return any(d not in off for d in store.decks() if d == deck or d.startswith(deck + "::"))

    def start_deck(self):
        """Turn the deck of the commonest words on."""
        store, deck = self.app.store, DECKS[self.lang]
        if not any(d == deck or d.startswith(deck + "::") for d in store.decks()):
            messagebox.showinfo(TITLE, f"You've deleted the {deck} deck. Any other cards for words will do as well: they all "
                                       "count.", parent=self.mgr.top)
            return
        store.set_paused(deck, False)
        self.app.changed()
        self.refresh()
        if not store.due_count(time.time()):
            messagebox.showinfo(TITLE, f"{deck} is on. You've had today's new cards already, so the first of these come "
                                       "tomorrow (Settings, New cards, has how many there are a day).", parent=self.mgr.top)

    def _first_text(self) -> tuple[bool, str]:
        """(whether the text to begin with is in the library, its name): the first of the first reading set."""
        its = next(iter(reading_sets.sets_in(self.lang)), None)
        if its is None:
            return False, ""
        w = self.app.library.work(its.texts[0].urn)
        return w is not None, {"grc": "the Gospel of John", "la": "Nepos' Hannibal"}[self.lang]

    def get_text(self):
        """Download the text to begin with."""
        self.mgr.pages["library"].open_import(urns=[reading_sets.sets_in(self.lang)[0].texts[0].urn], at_once=True)

    def read_text(self):
        """Open the text to begin with."""
        self.app.open_reader(reading_sets.sets_in(self.lang)[0].texts[0].urn)

    def open_grammar(self, section: str):
        """Open the grammar at a section, by its number."""
        page = self.mgr.pages["grammars"]
        self.mgr.show_page("grammars")
        book = GRAMMAR[self.lang]
        ord_ = page.gram.find_number(book, section) if book in page.gram.books() else None
        if ord_ is not None:                        # (without the grammar, the page offers to get it)
            page.open_at(book, ord_)

    def languages_changed(self):
        """Settings changed the languages you study."""
        self.lang = ""
