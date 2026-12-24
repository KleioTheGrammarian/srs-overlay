"""A text's rare words, from its details in the Library: what's in none of your other texts, and what hardly any text of the
catalogue has (texts/rare.py)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Iterator

from scriptorium.core.vocab import parse_unit
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.library import work_names
from scriptorium.texts.rare import FEW, Rare, RareWords, rare_words
from scriptorium.texts.search import Part, Query
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.places_window import PlacesWindow, SearchResults
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.table import Column, Table
from scriptorium.ui.theme import BG, F_SMALL, F_UI, MUTED, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, greek_family, ui_semibold
from scriptorium.ui.word_profile import WordProfile

COLUMNS = [Column("Word", 190), Column("Meaning", 300, wide=True), Column("Times here", 95, number=True),
           Column("Your other texts", 130, number=True), Column("The catalogue's", 130, number=True)]
MOST = 2000             # words listed


class RareWordsWindow:
    """The window for one text. `rare` is what was found, and `tab` which list is shown: "only" or "few"."""

    def __init__(self, app, urn: str, parent=None):
        self.app, self.urn, self.lang = app, urn, lang_of_urn(urn)
        self.rare: RareWords | None = None
        self.tab = "only"
        s, fam = app.scale, greek_family(app.root)
        author, self.title = work_names(app.library.work(urn))
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title(f"Rare words: {self.title}")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        top.minsize(int(620 * s), int(440 * s))
        tk.Label(top, text="Rare words", bg=BG, fg=TEXT, font=ui_semibold(15), anchor="w").grid(row=0, column=0, sticky="ew")
        self.said = wrapped(top, "Comparing it with your other texts…", fg=TEXT_DIM, font=F_UI)
        self.said.grid(row=1, column=0, sticky="ew", pady=(int(2 * s), 0))
        head = tk.Frame(top, bg=BG)
        head.grid(row=2, column=0, sticky="ew", pady=(int(12 * s), int(6 * s)))
        chips = tk.Frame(head, bg=BG)
        chips.pack(anchor="w")
        self.chips = {}
        for name, label in (("only", "Only in this text"), ("few", "Rare anywhere")):
            c = self.chips[name] = FlatButton(chips, label, lambda n=name: self.show_tab(n), kind="ghost",
                                              font=ui_semibold(10),
                                              padx=int(12 * s), pady=int(5 * s))
            c.pack(side="left", padx=(0, int(4 * s)))
        self.about = wrapped(head, "", fg=MUTED, font=F_SMALL)
        self.about.pack(fill="x", pady=(int(6 * s), 0))
        self.table = Table(top, COLUMNS, s, fam, self.open_places)
        self.table.grid(row=3, column=0, sticky="nsew")
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=4, column=0, sticky="ew", pady=(int(10 * s), 0))
        FlatButton(foot, "Show the places", self.open_places, kind="primary", font=F_SMALL, pady=4).pack(side="left")
        FlatButton(foot, "Word profile", self.word_profile, font=F_SMALL, pady=4).pack(side="left", padx=(int(8 * s), 0))
        FlatButton(foot, "Close", top.destroy, font=F_SMALL, pady=4).pack(side="right")
        send_button(foot, app, lambda: NODES["rare"].of(urn, which=self.tab), font=F_SMALL, pady=4).pack(side="right")
        top.bind("<Escape>", lambda e: top.destroy())
        bind_shortcut(top, "<Control-w>", lambda e: top.destroy())
        place_center(top, int(920 * s), int(640 * s), parent)
        style_window(top)
        bring_forward(top, top)
        self._steps = self._count()
        top.after(20, self._step)

    def _count(self) -> Iterator[None]:
        """Count your texts' words, one text at a time, so the window keeps answering. (Mostly the Library has already.)"""
        vocab, counts = self.app.vocab, []
        mine = vocab.coverage(self.urn)
        for w in self.app.library.works():
            if w["urn"] != self.urn and lang_of_urn(w["urn"]) == self.lang:
                yield
                counts.append(vocab.coverage(w["urn"]).counts)
        self.lemmas = {parse_unit(u)[0]: lemma for u, (lemma, _, _) in mine.sample.items()}
        self.rare = rare_words(self.urn, mine.counts, counts)

    def _step(self):
        if not self.top.winfo_exists():
            return
        if next(self._steps, self) is self:
            self._show()
        else:
            self.top.after(1, self._step)

    def _show(self):
        r = self.rare
        name = LANG_NAMES[self.lang]
        if r.others:
            said = f"Of the words in {self.title}, {len(r.only):,} are in none of your {r.others} other {name} texts."
        else:
            said = f"{self.title} is your only {name} text, so there's nothing of yours to compare it with."
        if r.out_of:
            said += f" {len(r.few):,} are in no more than {int(FEW * r.out_of)} of the catalogue's {r.out_of:,} others."
        self.said.config(text=said)
        self.show_tab("only" if r.only else "few")

    def rows(self) -> list[Rare]:
        """What's listed."""
        return [] if self.rare is None else (self.rare.only if self.tab == "only" else self.rare.few)[:MOST]

    def word(self, w: Rare) -> str:
        """The headword, as it's written."""
        key = parse_unit(w.unit)[0]
        return self.lemmas.get(key) or key

    def show_tab(self, name: str):
        """List the words "only" this text of yours has, or the "few" that are rare anywhere."""
        self.tab = name
        for n, chip in self.chips.items():
            chip.config(fg=TEXT if n == name else MUTED, bg=SURFACE_HI if n == name else BG)
        its, lex = self.rows(), self.app.lexicon
        ready = lex.available_for(self.lang)
        self.table.fill((self.word(w), (lex.short(self.word(w)) or lex.gloss(self.word(w))) if ready else "", f"{w.times:,}",
                         f"{w.yours:,}", f"{w.listed:,}") for w in its)
        if self.rare is not None:
            first = "The ones it has most often come first." if name == "only" else "The rarest come first."
            self.about.config(text=f"{first} The catalogue is counted in a sample of each text. A word can also be here because "
                                   "it was read as the wrong headword: look at the place to see." if its else "There are none.")

    def _chosen(self) -> Rare | None:
        i = self.table.chosen()
        return None if i is None else self.rows()[i]

    def open_places(self):
        """List where the word chosen is in the text."""
        w = self._chosen()
        if w is not None:
            q = Query(self.lang, (Part(self.word(w)),), scope=("text", self.urn))
            return PlacesWindow.show(self.app, SearchResults(self.app, q, self.title), self.top)

    def word_profile(self):
        """Open the profile of the word chosen."""
        w = self._chosen()
        if w is not None:
            return WordProfile.show(self.app, self.word(w), parse_unit(w.unit)[0], self.top)
