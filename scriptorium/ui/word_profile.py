"""A word's profile: a window that says which of your texts use a word most, in which forms, and with which other words. It's
counted in the background (texts/word_profile.py). Double-click a line to see the places themselves."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import font as tkfont

from scriptorium.lang.languages import LANG_NAMES, lang_of
from scriptorium.lang.parses import asked_of
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts import word_profile
from scriptorium.texts.library import work_names
from scriptorium.texts.search import Part, Query
from scriptorium.texts.word_profile import NEAR, PER, Profile
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.places_window import PlacesWindow, SearchResults, plural
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.table import Column, Table
from scriptorium.ui.theme import (BG, F_SMALL, F_UI, MUTED, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, greek_family, ui_font,
                                  ui_semibold)

BAR = 12                    # the longest bar, in letters of a line
LISTS = {"uses": ("Who uses it", [Column("Text", 380, wide=True), Column("Times", 80, number=True),
                                  Column(f"In {PER:,} words", 130, number=True), Column("", 0)]),
         "forms": ("Its forms", [Column("Form", 220), Column("What it is", 390, wide=True), Column("Times", 80, number=True),
                                 Column("", 0)]),
         "beside": ("Words with it", [Column("Word", 200), Column("Meaning", 320, wide=True),
                                      Column("Together", 90, number=True), Column("By chance", 100, number=True)])}


def often(rate: float) -> str:
    """How often in PER words: "15", "1.4", "under 0.1"."""
    return f"{rate:,.0f}" if rate >= 10 else f"{rate:.1f}" if rate >= 0.1 else "under 0.1"


def bar(n: float, most: float) -> str:
    """A line this long, the greatest being BAR letters."""
    return "━" * max(1, round(BAR * n / most)) if most else ""


class WordProfile:
    """The window for one word. There's one for each: show(). `lists` are its three lists, and `profile` what was counted."""
    _open: dict = {}                            # (language, headword's key) -> its window

    @classmethod
    def show(cls, app, lemma: str, key: str, parent=None) -> WordProfile:
        """Open it for this headword, or bring it forward."""
        at = (lang_of(lemma), key)
        w = cls._open.get(at)
        if w is not None and w.top.winfo_exists():
            w.top.deiconify()
            bring_forward(w.top, w.top)
            return w
        w = cls._open[at] = cls(app, lemma, key, parent)
        return w

    def __init__(self, app, lemma: str, key: str, parent=None):
        self.app, self.lemma, self.key, self.lang = app, lemma, key, lang_of(lemma)
        self.profile: Profile | None = None
        self.stop, self.done, self.tab = threading.Event(), False, "uses"
        s, fam = app.scale, greek_family(app.root)
        self.names = {w["urn"]: ", ".join(x for x in work_names(w) if x) for w in app.library.works()}
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title(f"{lemma}: word profile")
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(5, weight=1)
        top.minsize(int(620 * s), int(480 * s))
        head = tk.Frame(top, bg=BG)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(head, text=lemma, bg=BG, fg=TEXT, font=(fam, 20, "bold")).pack(side="left")
        wrapped(head, app.lexicon.short(lemma) or "", fg=TEXT_DIM, font=ui_font(11)
                ).pack(side="left", fill="x", expand=True, padx=(int(12 * s), 0), pady=(int(6 * s), 0))
        self.said = wrapped(top, "Counting it in your texts…", fg=TEXT, font=F_UI)
        self.said.grid(row=1, column=0, sticky="ew", pady=(int(4 * s), 0))
        self.listed = wrapped(top, "", fg=MUTED, font=F_SMALL)
        self.listed.grid(row=2, column=0, sticky="ew", pady=(2, 0))
        chips = tk.Frame(top, bg=BG)
        chips.grid(row=3, column=0, sticky="w", pady=(int(12 * s), int(4 * s)))
        self.chips = {}
        for name, (label, _) in LISTS.items():
            c = self.chips[name] = FlatButton(chips, label, lambda n=name: self.show_tab(n), kind="ghost",
                                              font=ui_semibold(10), padx=int(12 * s), pady=int(5 * s))
            c.pack(side="left", padx=(0, int(4 * s)))
        self.about = wrapped(top, "", fg=MUTED, font=F_SMALL)
        self.about.grid(row=4, column=0, sticky="ew", pady=(int(2 * s), int(6 * s)))

        room = int(tkfont.Font(root=top, font=(fam, 12)).measure("━" * BAR) / s) + 14       # for the bars
        self.lists = {name: Table(top, [c if c.name else c._replace(width=room) for c in columns], s, fam, self.open_places)
                      for name, (_, columns) in LISTS.items()}
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=6, column=0, sticky="ew", pady=(int(10 * s), 0))
        self.open_btn = FlatButton(foot, "Show the places", self.open_places, kind="primary", font=F_SMALL, pady=4)
        self.open_btn.pack(side="left")
        FlatButton(foot, "Close", self.close, font=F_SMALL, pady=4).pack(side="right")
        send_button(foot, app, lambda: NODES["profile"].of(lemma), font=F_SMALL, pady=4).pack(side="right")
        top.bind("<Escape>", lambda e: self.close())
        bind_shortcut(top, "<Control-w>", lambda e: self.close())
        self.show_tab("uses")
        place_center(top, int(920 * s), int(640 * s), parent)
        style_window(top)
        bring_forward(top, top)
        if not app.library.available:
            self.said.config(text="There are no texts to look in yet: import one on the Library page.")
            self.done = True
            return
        parsed, path, q = app.vocab.parsed(self.lang), app.library.path, queue.Queue()

        def count():
            try:
                q.put(word_profile.profile(path, key, parsed, self.stop))
            except Exception as e:  # noqa: BLE001 — told in the window, not lost
                q.put(e)
        threading.Thread(target=count, name="word profile", daemon=True).start()
        self._wait = top.after(50, lambda: self._poll(q))

    def _poll(self, q: queue.Queue):
        try:
            got = q.get_nowait()
        except queue.Empty:
            self._wait = self.top.after(50, lambda: self._poll(q))
            return
        self.done = True
        if isinstance(got, Exception):
            self.said.config(text=f"It couldn't be counted: {type(got).__name__}: {got}")
        elif got is not None:
            self._fill(got)

    def _fill(self, p: Profile):
        self.profile, lang = p, LANG_NAMES[self.lang]
        if p.times:
            self.said.config(text=f"{plural(p.times, 'time')} in {len(p.uses)} of your {plural(p.texts, f'{lang} text')}: "
                                  f"{often(p.rate)} in every {PER:,} words of them.")
        else:
            self.said.config(text=f"None of your {lang} texts has it.")
        if p.out_of:
            text = f"Of the catalogue's {p.out_of:,} {lang} texts, {p.listed:,} have it (in a sample of each)."
            if p.most:
                text += " It's commonest in " + "; ".join(f"{author}, {title}" if author and title else author or title
                                                          for author, title, _ in p.most[:3]) + "."
            self.listed.config(text=text)
        most = max((u.rate for u in p.uses), default=0)
        self.lists["uses"].fill((self.names.get(u.urn, u.urn), f"{u.times:,}", often(u.rate),
                                 bar(u.rate, most)) for u in p.uses)
        most = max((f.times for f in p.forms), default=0)
        self.lists["forms"].fill((", ".join(form for form, _ in f.spelt), f.said, f"{f.times:,}", bar(f.times, most))
                                 for f in p.forms)
        self.lists["beside"].fill((b.lemma, self.app.lexicon.short(b.lemma) or "", f"{b.times:,}", often(b.chance))
                                  for b in p.beside)
        self.show_tab(self.tab)

    def show_tab(self, name: str):
        """Show one of the lists: "uses", "forms" or "beside"."""
        self.tab = name
        for n, box in self.lists.items():
            self.chips[n].config(fg=TEXT if n == name else MUTED, bg=SURFACE_HI if n == name else BG)
            if n == name:
                box.grid(row=5, column=0, sticky="nsew")
            else:
                box.grid_remove()
        self.about.config(text=self._about(name))

    def _about(self, name: str) -> str:
        p = self.profile
        if p is None or not p.times:
            return ""
        if name == "uses":
            return "The texts that use it most for their length come first."
        if name == "beside":
            return (f"Words found within {NEAR} words of it, in the same sentence, clearly more often than chance would have "
                    "them there. The surest come first." if p.beside else
                    "No word is near it so much more often than chance would have it that it says anything.")
        parts = []
        for label, its in p.shares:
            of = sum(n for _, n in its)
            parts.append(f"{label}: " + ", ".join(f"{what} {_percent(n, of)}" for what, n in its))
        return "  ·  ".join(parts)

    def query(self) -> Query | None:
        """The search that finds the places of the line chosen."""
        i, word = self.lists[self.tab].chosen(), Part(self.lemma)
        if i is None or self.profile is None:
            return None
        if self.tab == "uses":
            return Query(self.lang, (word,), scope=("text", self.profile.uses[i].urn))
        if self.tab == "beside":
            return Query(self.lang, (word, Part(self.profile.beside[i].lemma)), "within", NEAR)
        f = self.profile.forms[i]
        asked = asked_of(f.pos, f.feats, self.lang)
        if asked.get("pos") in ("NOUN", "PROPN"):
            asked.pop("gender", None)               # (it's not said, so all of them are meant)
        return Query(self.lang, (Part(self.lemma, False, tuple(asked.items())),))

    def open_places(self):
        """List the places of the line chosen."""
        q = self.query()
        if q is not None:
            where = self.names.get(q.scope[1], "") if q.scope[0] else ""
            return PlacesWindow.show(self.app, SearchResults(self.app, q, where), self.top)

    def close(self):
        """Close it, and stop counting."""
        self.stop.set()
        self._open.pop((self.lang, self.key), None)
        self.top.destroy()


def _percent(n: int, of: int) -> str:
    share = 100 * n / of
    return f"{share:.0f}%" if share >= 1 else "under 1%"
