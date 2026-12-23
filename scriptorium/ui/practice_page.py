"""The Practice page of the manager: everything there is to practise with, a tab for each: sentences to
read from your texts (sentences_page.py), a typing test (mnemotype_page.py) and sentences of your own
(production_page.py).

A tab is a class made with (the manager, the frame it goes in), like the manager's own pages: it has a `frame`
and a `refresh()`, called when it's shown, and may have `languages_changed()` and `close()`. To add one, write its
class and give it a line in TABS. Each is made the first time it's shown, so tabs you don't use cost nothing.
"""
from __future__ import annotations

import tkinter as tk

from scriptorium.ui.mnemotype_page import MnemoTypePage
from scriptorium.ui.production_page import TITLE, ProductionPage
from scriptorium.ui.sentences_page import TITLE as SENTENCES, SentencesPage
from scriptorium.ui.theme import BG, F_LABEL, F_TITLE, TEXT, Chip

# {its key: (its name, its class)}, in the order they're shown
TABS = {
    "sentences": (SENTENCES, SentencesPage),
    "typing": ("MnemoType", MnemoTypePage),
    "production": (TITLE, ProductionPage),
}


class PracticePage:
    """The Practice page: `tab` is the key of the tab chosen, and `built` has the tabs made so far, by theirs."""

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
        tk.Label(top, text="Practice", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left", padx=(0, int(14 * s)))
        self.chips = {}
        for key, (name, _) in self.tabs.items():
            c = self.chips[key] = Chip(top, name, lambda k=key: self.show_tab(k), BG, font=F_LABEL,
                                       padx=int(12 * s), pady=int(5 * s))
            c.pack(side="left", padx=(0, 4), pady=(4, 0))
        self.tab = ""
        self.choose(self.app.store.setting("practice_tab"))

    def page(self, key: str):
        """A tab's own page, made now if it hasn't been."""
        if key not in self.built:
            self.built[key] = self.tabs[key][1](self.mgr, self.frame)
        return self.built[key]

    def choose(self, key: str):
        """Make this the tab that shows when the page does. (One there isn't, as from another version: the first.)"""
        self.tab = key if key in self.tabs else next(iter(self.tabs))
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
        for page in self.built.values():
            if hasattr(page, "languages_changed"):
                page.languages_changed()

    def close(self):
        """The app is ending: stop whatever a tab has running."""
        for page in self.built.values():
            if hasattr(page, "close"):
                page.close()
