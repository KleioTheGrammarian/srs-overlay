"""The words of a text that have to do with the other language, from its details in the Library: those that Latin took
over from Greek (or Greek from Latin), those of one origin, and how the sounds changed on the way
(texts/greek_and_latin.py)."""
from __future__ import annotations

import tkinter as tk
from typing import NamedTuple

from scriptorium.core.vocab import lemma_unit
from scriptorium.lang.languages import lang_of_urn
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.across import FROM_GREEK, FROM_LATIN, KIN, SIDES
from scriptorium.texts.greek_and_latin import Change, Taken, changes, related
from scriptorium.texts.library import work_names
from scriptorium.texts.search import Part, Query
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.places_window import PlacesWindow, SearchResults
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.table import Column, Table
from scriptorium.ui.theme import BG, F_SMALL, F_UI, MUTED, TEXT, TEXT_DIM, Chip, FlatButton, Flow, greek_family, ui_semibold


class Kind(NamedTuple):
    """One of the window's lists. how: the mark of its pairs (across.py). about: what it is, with {title}."""
    name: str
    how: int
    about: str


# what the Library's menu calls the window, and what it says at its top
MENU = {"la": "Greek words in it…", "grc": "Words Latin has too…"}
TITLES = {"la": "The Greek behind its words", "grc": "Words that Latin has too"}
SOUNDS = "How the sounds changed"
FROM = Kind("From Greek", FROM_GREEK,
            "Latin took these from Greek, by Lewis and Short. A few of those are doubted now, and a word "
                                       "that's spelled like another can be counted with it.")
KINDRED = Kind("Of one origin", KIN,
               "Neither took these from the other: both have them from the language before them. The list has only "
                                     "the surest and commonest ones.")
KINDS = {"la": (FROM, KINDRED), "grc": (FROM._replace(name="Taken into Latin",
                                                      about="Latin took these over, by Lewis and Short, so "
                                                      "you know them there too."),
                                        Kind("From Latin", FROM_LATIN, "Greek took these from Latin."), KINDRED)}


class BorrowedWords:
    """The window for one text. `tab` is the name of the list that's shown, and `lists` has the words of each."""

    def __init__(self, app, urn: str, parent=None):
        self.app, self.urn, self.lang = app, urn, lang_of_urn(urn)
        across = app.lexicon.across[self.lang].across
        self.across, self.side = across, SIDES[self.lang]
        coverage = app.vocab.coverage(urn)
        self.words = sum(n for u, n in coverage.counts.items() if u.startswith("L:"))
        self.lists: dict[str, list[Taken]] = {k.name: related(across, self.lang, coverage.counts, k.how, lemma_unit)
                                              for k in KINDS[self.lang]}
        self.kinds = {k.name: k for k in KINDS[self.lang] if self.lists[k.name] or k.how == FROM_GREEK}
        self.sounds = self._sounds()
        s, fam = app.scale, greek_family(app.root)
        _, self.title = work_names(app.library.work(urn))
        other = self.side.name
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title(f"{self.title}: {TITLES[self.lang]}")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(3, weight=1)
        top.minsize(int(620 * s), int(440 * s))
        tk.Label(top, text=TITLES[self.lang], bg=BG, fg=TEXT, font=ui_semibold(15), anchor="w").grid(row=0, column=0,
                                                                                                     sticky="ew")
        self.said = wrapped(top, "", fg=TEXT_DIM, font=F_UI)
        self.said.grid(row=1, column=0, sticky="ew", pady=(int(2 * s), 0))
        head = tk.Frame(top, bg=BG)
        head.grid(row=2, column=0, sticky="ew", pady=(int(12 * s), int(6 * s)))
        bar = Flow(head, gap=4)
        bar.pack(fill="x")
        names = [*self.kinds, *([SOUNDS] if self.sounds else [])]
        self.chips = {n: Chip(bar, f"{n} · {len(self.lists[n]):,}" if n in self.lists else n, lambda n=n: self.show_tab(n), BG,
                              font=F_SMALL, padx=int(12 * s), pady=int(5 * s)) for n in names}
        bar.show(*self.chips.values())
        self.about = wrapped(head, "", fg=MUTED, font=F_SMALL)
        self.about.pack(fill="x", pady=(int(6 * s), 0))
        self.table = Table(top, [Column("Word", 140), Column(other, 140), Column("Meaning", 200, wide=True),
                                 Column("Times here", 90, number=True)], s, fam, self.open_places)
        self.changed = Table(top, [Column("Greek", 80), Column("Latin", 80), Column("Words", 70, number=True),
                                   Column("For example", 340, wide=True)], s, fam)
        for t in (self.table, self.changed):
            t.tree.bind("<<TreeviewSelect>>", lambda e: self._note(), add="+")
        self.note = wrapped(top, "", fg=TEXT_DIM, font=F_UI)
        self.note.grid(row=4, column=0, sticky="ew", pady=(int(8 * s), 0))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=5, column=0, sticky="ew", pady=(int(10 * s), 0))
        self.places_btn = FlatButton(foot, "Show the places", self.open_places, kind="primary", font=F_SMALL, pady=4)
        self.places_btn.pack(side="left")
        FlatButton(foot, "Dictionary entry", self.look_up, font=F_SMALL, pady=4).pack(side="left", padx=(int(8 * s), 0))
        FlatButton(foot, "Close", top.destroy, font=F_SMALL, pady=4).pack(side="right")
        send_button(foot, app, self._to_send, font=F_SMALL, pady=4).pack(side="right")
        top.bind("<Escape>", lambda e: top.destroy())
        bind_shortcut(top, "<Control-w>", lambda e: top.destroy())
        self.show_tab(next((n for n in self.kinds if self.lists[n]), next(iter(self.kinds))))
        place_center(top, int(920 * s), int(640 * s), parent)
        style_window(top)
        bring_forward(top, top)

    def _pair(self, t: Taken) -> tuple[str, str]:
        """(the Greek word, the Latin one)"""
        its = {self.lang: t.word, self.side.other: t.other}
        return its["grc"], its["la"]

    def _sounds(self) -> list[tuple[Change, list[tuple[str, str]]]]:
        """Each change of a sound or an ending in the words that Latin took over, with the words it's in: the commonest
        first."""
        found: dict[Change, list[tuple[str, str]]] = {}
        for k in KINDS[self.lang]:
            for t in self.lists[k.name] if k.how == FROM_GREEK else ():
                pair = self._pair(t)
                for c in changes(*pair):
                    found.setdefault(c, []).append(pair)
        return sorted(found.items(), key=lambda x: -len(x[1]))

    # ------------------------------------------------------------ what's shown
    def show_tab(self, name: str):
        """Show one of the lists, or how the sounds changed."""
        self.tab = name
        for n, chip in self.chips.items():
            chip.set(n == name)
        its = self.lists.get(name)
        for t in (self.table, self.changed):
            t.grid_remove()
        shown = self.table if its is not None else self.changed
        shown.grid(row=3, column=0, sticky="nsew")
        if its is None:
            self.about.config(text="What became of the Greek sounds and endings in these words. What's commonest comes first.")
            self.changed.fill((c.greek, c.latin, f"{len(pairs):,}", ", ".join(f"{a} {b}" for a, b in pairs[:4]))
                              for c, pairs in self.sounds)
        else:
            running = sum(t.times for t in its)
            self.about.config(text=self.kinds[name].about)
            self.said.config(text=f"{len(its):,} different words of {self.title}, {running / max(1, self.words):.1%} of its running "
                                  "words." if its else f"There are none in {self.title}.")
            self.table.fill((t.word, t.other, t.gloss, f"{t.times:,}") for t in its)
        self._note()

    def _chosen(self) -> Taken | None:
        i = self.table.chosen() if self.tab in self.lists else None
        return None if i is None else self.lists[self.tab][i]

    def _note(self):
        """Under the list: how the word chosen changed, or why the sound did."""
        text = ""
        if self.tab not in self.lists:
            i = self.changed.chosen()
            if i is not None:
                change = self.sounds[i][0]
                text = f"{change.greek} → {change.latin}: {change.why or 'one letter for the other'}."
        elif (t := self._chosen()) is not None:
            pair = self._pair(t)
            text = f"{pair[0]} → {pair[1]}" if self.kinds[self.tab].how == FROM_GREEK else f"{pair[0]} and {pair[1]}"
            its = changes(*pair) if self.kinds[self.tab].how == FROM_GREEK else []
            text += ":  " + ";  ".join(f"{c.greek} to {c.latin}" for c in its) if its else ""
        self.note.config(text=text)

    # ------------------------------------------------------------ what's done with a word
    def open_places(self):
        """List where the word chosen is in the text."""
        t = self._chosen()
        if t is not None:
            q = Query(self.lang, (Part(t.word),), scope=("text", self.urn))
            return PlacesWindow.show(self.app, SearchResults(self.app, q, self.title), self.top)

    def look_up(self):
        """Open the entry of the word chosen, in the dictionary to the other language."""
        t = self._chosen()
        if t is not None:
            self.app.manager.show_page("dicts")
            self.app.manager.pages["dicts"].look_up(t.word, self.side.dictionary)
            bring_forward(self.app.manager.top, self.app.manager.top)

    def _to_send(self):
        t = self._chosen()
        return NODES["across"].of(*self._pair(t)) if t is not None else None
