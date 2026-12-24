"""The Practice page of the manager: everything there is to practise with, a tab for each: the first steps
in a language (first_weeks.py), sentences to read from your texts (sentences_page.py), the letters
(letters_page.py), drills on the forms of words (forms_page.py), lines of verse to scan (scansion_page.py), a typing test
(mnemotype_page.py), Greek and Latin together (both_page.py) and sentences of your own (production_page.py).

A tab is a class made with (the manager, the frame it goes in), like the manager's own pages: it has a `frame`
and a `refresh()`, called when it's shown, and may have `languages_changed()` and `close()`. To add one, write its
class and give it a line in TABS. Each is made the first time it's shown, so tabs you don't use cost nothing.
"""
from __future__ import annotations

import tkinter as tk

from scriptorium.core.first_weeks import FirstWeeks
from scriptorium.ui.both_page import TITLE as BOTH, BothPage
from scriptorium.ui.first_weeks import TITLE as FIRST_WEEKS, FirstWeeksPage
from scriptorium.ui.forms_page import TITLE as FORMS, FormsPage
from scriptorium.ui.letters_page import TITLE as LETTERS, LettersPage
from scriptorium.ui.mnemotype_page import MnemoTypePage
from scriptorium.ui.production_page import TITLE, ProductionPage
from scriptorium.ui.scansion_page import TITLE as SCANSION, ScansionPage
from scriptorium.ui.sentences_page import TITLE as SENTENCES, SentencesPage
from scriptorium.ui.theme import BG, F_LABEL, F_TITLE, TEXT, Chip, Flow

# {its key: (its name, its class)}, in the order they're shown
TABS = {
    "first_weeks": (FIRST_WEEKS, FirstWeeksPage),       # (this one can be hidden)
    "sentences": (SENTENCES, SentencesPage),
    "letters": (LETTERS, LettersPage),
    "forms": (FORMS, FormsPage),
    "scansion": (SCANSION, ScansionPage),
    "both": (BOTH, BothPage),                           # (this one is for those who study both)
    "typing": ("MnemoType", MnemoTypePage),
    "production": (TITLE, ProductionPage),
}


class PracticePage:
    """The Practice page: `tab` is the key of the tab chosen, `there` has those of the tabs that are shown, and `built`
    the tabs made so far, by theirs."""

    def __init__(self, mgr, parent, tabs=None):
        self.mgr, self.app = mgr, mgr.app
        s = mgr.s
        self.tabs = TABS if tabs is None else tabs
        self.built = {}
        whole = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        whole.columnconfigure(0, weight=1)
        whole.rowconfigure(1, weight=1)
        top = tk.Frame(whole, bg=BG)
        top.grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        tk.Label(top, text="Practice", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left", anchor="n", padx=(0, int(14 * s)))
        self.row = Flow(top, gap=4)
        self.row.pack(side="left", fill="x", expand=True, anchor="n", pady=(int(5 * s), 0))
        self.chips = {}
        for key, (name, _) in self.tabs.items():
            self.chips[key] = Chip(self.row, name, lambda k=key: self.show_tab(k), BG, font=F_LABEL,
                                   padx=int(10 * s), pady=int(5 * s))
        self.tab, self.there = "", []
        self._show_chips()
        self.choose(self.app.store.setting("practice_tab"))

    def _show_chips(self):
        """Show the tabs there are now: First weeks goes, and comes back, as you like."""
        there = [k for k in self.tabs if (k != "first_weeks" or FirstWeeks(self.app.store).shown(self.app.vocab))
                 and (k != "both" or BothPage.wanted(self.app))]
        if there != self.there:
            self.there = there
            self.row.show(*(self.chips[k] for k in there))

    def tabs_changed(self):
        """First weeks has been hidden, or brought back."""
        self._show_chips()
        self.choose(self.tab)
        if self.mgr.page == "practice":
            self.refresh()

    def page(self, key: str):
        """A tab's own page, made now if it hasn't been."""
        if key not in self.built:
            self.built[key] = self.tabs[key][1](self.mgr, self.frame)
        return self.built[key]

    def choose(self, key: str):
        """Make this the tab that shows when the page does. (One there isn't, as from another version: the first.)"""
        self.tab = key if key in self.there else self.there[0]
        for k, chip in self.chips.items():
            chip.set(k == self.tab)

    def show_tab(self, key: str):
        """Show a tab. It's remembered."""
        self.choose(key)
        self.app.store.set_setting("practice_tab", self.tab)
        self.refresh()

    def refresh(self):
        """Called when the page is shown: show the tab chosen, up to date."""
        page = self.page(self.tab)
        for other in self.built.values():
            if other is not page:
                other.frame.grid_remove()
        page.frame.grid(row=1, column=0, sticky="nsew")
        page.refresh()

    def languages_changed(self):
        """Settings changed the languages you study, or setup installed or removed something."""
        self._show_chips()
        self.choose(self.tab)
        for page in self.built.values():
            if hasattr(page, "languages_changed"):
                page.languages_changed()

    def close(self):
        """The app is ending: stop whatever a tab has running."""
        for page in self.built.values():
            if hasattr(page, "close"):
                page.close()
