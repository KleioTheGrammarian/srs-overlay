"""The Library page of the manager, with six tabs: Texts, the Greek and Latin texts and how much
of each one's vocabulary you know, with the window for importing more; Recommended, what you could
read next (library_recommended.py); Saved Quotes, what you've picked out of your texts
(library_quotes.py); Notes, your highlights and notes in them (library_notes.py); Cutouts, what
you've cut out of their manuscripts' pages (library_cutouts.py); and Search, for words near each
other in them (library_search.py)."""
from __future__ import annotations

import tkinter as tk
from collections import Counter
from collections.abc import Callable
from tkinter import messagebox

from scriptorium.importing import vulgate
from scriptorium.jobs.models import can_read_again, check_models, model_ok
from scriptorium.lang import grade
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES, bare, lang_of_urn
from scriptorium.texts import old_copies, own
from scriptorium.texts.greek_and_latin import models_of
from scriptorium.texts.library import work_names
from scriptorium.ui import keys
from scriptorium.ui.across_line import to_other
from scriptorium.ui.borrowed_words import MENU, BorrowedWords
from scriptorium.ui.both_bibles import BothBibles
from scriptorium.ui.finished_dialog import FinishedDialog
from scriptorium.ui.import_dialog import ImportDialog
from scriptorium.ui.library_cutouts import CutoutsTab
from scriptorium.ui.language_ui import UI
from scriptorium.ui.library_details import TextDetails
from scriptorium.ui.library_list import TextList
from scriptorium.ui.library_notes import NotesTab
from scriptorium.ui.library_quotes import QuotesTab
from scriptorium.ui.library_recommended import RecommendedTab
from scriptorium.ui.library_search import SearchTab
from scriptorium.ui.library_shelf import nudges
from scriptorium.ui.own_text_dialog import OwnTextDialog
from scriptorium.ui.rare_words import RareWordsWindow
from scriptorium.ui.text_export_dialog import TextExportDialog
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_SMALL_BOLD, F_TITLE, F_UI, MUTED, SURFACE, SURFACE_HI, TEXT,
                                  TEXT_DIM, Chip, Clickable, FitLabel, FlatButton, entry, retype, typed, ui_semibold,
                                  wrap_inside)

ENGINE_NAMES = {"odycy": "with OdyCy", "lookup": "by lookup table", "whitaker": "with Whitaker's Words",
                "latincy": "with LatinCy"}
# what reading a copy again brings back, by what the version that made it got wrong (see Library.outdated)
GOT_BACK = {old_copies.SPEECHES: "the speeches it left out of plays", old_copies.PASSAGES: "passages it left out",
            old_copies.NUMBERS: "missing line and section numbers",
            old_copies.LETTERS: "every section letter inside a paragraph (173b, 173c…)"}


class LibraryPage:
    """The Library page. On its Texts tab, the list of texts (`list`, a TextList), and at its right the one
    chosen (`details`, a TextDetails); words and levels not yet known are worked out a text at a time, so the
    window never waits. The other tabs are `recommended`, a RecommendedTab, `quotes`, a QuotesTab, `notes`, a NotesTab (Highlights),
    `cutouts`, a CutoutsTab, and `search`, a SearchTab. `tab` is the one showing: "texts", "recommended", "quotes",
    "notes", "cutouts" or "search"."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.selected: str | None = None
        self.works: dict[str, dict] = {}
        self.covs = {}
        self.cores: dict[str, set[str]] = {}
        self.grades: dict[str, dict | None] = {}
        self.finished: dict[str, float] = {}    # how much you've finished of each text you've finished any of
        self._todo: list[tuple[str, str]] = []  # ("count" | "grade", urn): work still to do, one per tick
        self._gen = 0
        whole = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        whole.columnconfigure(0, weight=1)
        whole.rowconfigure(1, weight=1)
        top = tk.Frame(whole, bg=BG)
        top.grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        tk.Label(top, text="Library", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left", padx=(0, int(14 * s)))
        self.tab_chips = {}
        for key, name in (("texts", "Texts"), ("recommended", "Recommended"), ("quotes", "Saved Quotes"),
                          ("notes", "Highlights"), ("cutouts", "Cutouts"), ("search", "Search")):
            c = self.tab_chips[key] = Chip(top, name, lambda k=key: self.show_tab(k), BG, font=F_LABEL,
                                           padx=int(12 * s), pady=int(5 * s))
            c.pack(side="left", padx=(0, 4), pady=(4, 0))

        f = self.texts = tk.Frame(whole, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)
        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.sub = FitLabel(head, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left")
        # Greek, Latin or both: shown when the library has texts in both languages
        self.lang_bar = tk.Frame(head, bg=BG)
        self.lang_chips = {}
        for key, name in (("all", "All"), *LANG_NAMES.items()):
            c = Clickable(self.lang_bar, text=name, bg=BG, fg=MUTED, font=F_SMALL_BOLD, cursor="hand2",
                         padx=int(10 * s), pady=int(3 * s))
            c.pack(side="left", padx=(0, 2))
            c.bind("<ButtonRelease-1>", lambda e, k=key: self.show_lang(k))
            self.lang_chips[key] = c
        FlatButton(head, "Import texts…", self.open_import, kind="primary").pack(side="right")
        FlatButton(head, "New category…", lambda: self.list.categories.new_category(), kind="ghost").pack(side="right", padx=(0, 8))
        # sorted by a column: this goes back to the order you've put things in
        self.order_btn = FlatButton(head, "Back to your order", lambda: self.list.your_order(), kind="ghost")
        about = tk.Frame(f, bg=BG)
        about.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        # finding a text by its author or its title, in either language
        self.find_box = entry(about, width=22)
        self.find_box.pack(side="left", anchor="n", ipady=int(4 * s), ipadx=6, padx=(0, int(14 * s)), pady=(3, 0))
        keys.search_hint(self.find_box)
        self.find_box.bind("<KeyRelease>", self._find_changed)
        self.find_box.bind("<Escape>", lambda e: self.find(""))
        self.find_box.bind("<Return>", lambda e: self.list.tree.focus_set())
        self._find_job = None
        self.found: dict[str, dict] = {}        # the works listed: all of them, or those that are found
        self._said: tuple[str, ...] = ("",)
        hint = self.hint = tk.Label(about, text=self._hint_text(self.app.store.languages()),
                                    bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        hint.pack(side="left", fill="x", expand=True)
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        self.banner = tk.Frame(f, bg=SURFACE, padx=int(14 * s), pady=int(8 * s))
        self.banner_lbl = tk.Label(self.banner, bg=SURFACE, fg=TEXT, font=F_UI, anchor="w", justify="left")
        self.banner_lbl.pack(side="left")
        self.banner_btn = FlatButton(self.banner, "", lambda: None, font=F_SMALL, pady=4)
        self.banner_btn.pack(side="right")

        # list of works
        wrap = tk.Frame(f, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.list = TextList(self, wrap)
        self.empty = tk.Frame(wrap, bg=SURFACE, padx=int(24 * s), pady=int(20 * s))
        tk.Label(self.empty, text="No texts yet.", bg=SURFACE, fg=TEXT, font=ui_semibold(12)
                 ).pack(anchor="w")
        self.empty_lbl = tk.Label(self.empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left",
                                  wraplength=int(460 * s))
        wrap_inside(self.empty_lbl, wrap, int(460 * s), int(70 * s))
        self.empty_lbl.pack(anchor="w", pady=(4, 12))
        self.empty_btns = tk.Frame(self.empty, bg=SURFACE)
        self.empty_btns.pack(anchor="w")

        # details
        self.details = TextDetails(self, f)

        self.recommended = RecommendedTab(self, whole)
        self.quotes = QuotesTab(self, whole)
        self.notes = NotesTab(self, whole)
        self.cutouts = CutoutsTab(self, whole)
        self.search = SearchTab(self, whole)
        self.tab = self.app.store.setting("library_tab")
        self._raise_tab()

    # ------------------------------------------------------------ tabs
    def _raise_tab(self):
        if self.tab not in self.tab_chips:
            self.tab = "texts"
        frames = {"texts": self.texts, "recommended": self.recommended.frame, "quotes": self.quotes.frame,
                  "notes": self.notes.frame, "cutouts": self.cutouts.frame, "search": self.search.frame}
        for key, chip in self.tab_chips.items():
            chip.set(key == self.tab)
            if key == self.tab:
                frames[key].grid(row=1, column=0, sticky="nsew")
            else:
                frames[key].grid_remove()

    def show_tab(self, key: str):
        """Show the "texts", what's "recommended", the "quotes", the "notes", the "cutouts" or the "search". It's
        remembered."""
        self.tab = key
        self.app.store.set_setting("library_tab", key)
        self._raise_tab()
        self.refresh()

    def quotes_changed(self):
        """A quote was saved or removed: count them again on the tab, and show it if the quotes are showing."""
        n = len(self.quotes.mine())
        self.tab_chips["quotes"].config(text=f"Saved Quotes · {n}" if n else "Saved Quotes")
        if self.tab == "quotes":
            self.quotes.refresh()

    def notes_changed(self):
        """A highlight or a note was made, changed or removed in a text: count them again on the tab, and show it if the
        notes are showing."""
        n = len(self.notes.mine())
        self.tab_chips["notes"].config(text=f"Highlights · {n}" if n else "Highlights")
        if self.tab == "notes":
            self.notes.refresh()

    def _count_finished(self):
        done = self.app.finished
        self.finished = {u: done.share(self.app.library, u) for u in done.texts() & set(self.works)}

    def reading_changed(self):
        """Something was marked as finished, or its mark taken back: show it, if the texts are showing."""
        if self.tab == "texts":
            before = self.finished
            self._count_finished()
            for u in {*before, *self.finished}:
                if before.get(u) != self.finished.get(u) and self.list.tree.exists(u):
                    self.list.tree.item(u, values=self.list.row(u))
            self.details.show_finished()
        elif self.tab == "recommended":
            self.recommended.refresh()

    def mark_finished(self):
        """Open the window for marking the chosen text, or some of its books, as finished."""
        if self.selected in self.works:
            return FinishedDialog(self.app, self.mgr.top, self.selected)

    def rare_words(self):
        """Open the list of the chosen text's rare words."""
        if self.selected in self.works:
            return RareWordsWindow(self.app, self.selected, self.mgr.top)

    def of_both(self) -> list[tuple[str, Callable]]:
        """What the chosen text's menu has for those who learn both languages: [(what it says, what it does)]."""
        urn = self.selected
        if urn not in self.works or to_other(self.app, lang_of_urn(urn)) is None:
            return []
        out = [(MENU[lang_of_urn(urn)], lambda: BorrowedWords(self.app, urn, self.mgr.top))]
        if models_of(urn):
            out.append(("Its models and echoes…", lambda: self.mgr.open_practice("both").show("texts").choose(urn)))
        book = next((b for b in vulgate.books().values() if urn in (b.urn, vulgate.beside(b.urn))), None)
        if book is not None:
            out.append(("In Greek and Latin side by side…",
                        lambda: BothBibles.show(self.app, book.code, "1.1", self.mgr.top)))
        return out

    def compare_editions(self):
        """Show the chosen text beside another edition of it."""
        if self.selected in self.works:
            from scriptorium.ui.compare_window import CompareWindow
            return CompareWindow.show(self.app, self.selected, self.mgr.top)

    def export_text(self):
        """Open the window for exporting the chosen text with its headwords and parses."""
        if self.selected in self.works:
            return TextExportDialog(self.app, self.selected, self.mgr.top)

    def cutouts_changed(self):
        """A cutout was saved, changed or removed: count them again on the tab, and show it if the cutouts are
        showing."""
        n = len(self.cutouts.mine())
        self.tab_chips["cutouts"].config(text=f"Cutouts · {n}" if n else "Cutouts")
        if self.tab == "cutouts":
            self.cutouts.refresh()

    # ------------------------------------------------------------ data
    def _empty_text(self, langs: list[str]):
        """What an empty library offers: the starter texts of the languages you study."""
        blurbs = [UI[l].starters for l in langs]
        self.empty_lbl.config(text=f"Start with {' or '.join(blurbs)}, or pick from the full catalog.")
        for w in self.empty_btns.winfo_children():
            w.destroy()
        for l in langs:
            label = "Import the starter texts" if len(langs) == 1 else f"Import the {LANG_NAMES[l]} starter texts"
            FlatButton(self.empty_btns, label, lambda l=l: self.starter(l),
                       kind="primary").pack(side="left", padx=(0, 8))

    def starter(self, lang: str):
        """The starter texts; if the language's dictionaries aren't set up, those first."""
        if self.app.lexicon.available_for(lang):
            self.open_import(starter=lang)
        else:
            from scriptorium.ui.setup_window import SetupWindow
            SetupWindow(self.app, [("dicts", lang), ("texts", lang)])

    def languages_changed(self):
        """Settings changed the languages you study: list only their texts."""
        self.refresh()

    def show_lang(self, lang: str):
        """Show one language's texts, or "all". It's remembered."""
        self.app.store.set_setting("library_lang", lang)
        self.refresh()

    def _lang_bar(self, have: set[str], pick: str):
        if len(have) < 2:
            self.lang_bar.pack_forget()
            return
        for k, c in self.lang_chips.items():
            on = k == pick
            c.config(bg=SURFACE_HI if on else BG, fg=TEXT if on else MUTED)
        self.lang_bar.pack(side="left", padx=(16, 0), pady=(6, 0))

    @staticmethod
    def _hint_text(langs) -> str:
        if len(langs) == 1:
            scale = UI[langs[0]].levels_alone
        else:
            scale = f"1 to 10 ({'; '.join(f'{LANG_NAMES[l]}: {UI[l].levels}' for l in langs)})"
        return (f"Level: how hard a text is, from {scale}, judged by its vocabulary, sentence length and "
                "style. Percentages count different words, leaving out names. Known: words whose card "
                "you've passed (young, growing or known). In cards: any card, even one not studied yet, that isn't turned off. "
                "Running text counts every word as you'd read it, repeats included. (A narrow window has no room "
                "for the last columns.) Put texts and "
                "categories in any order: drag one above or below another, or onto a category to put it "
                f"in there{nudges()}. Click a column's heading to sort by it; "
                "click a category to fold it.")

    def refresh(self):
        """Read everything again for the tab that's showing. For the texts, that's those of the languages you
        study, their levels, and how much of each you know; what has to be counted is left for after the page
        is drawn."""
        self.quotes_changed()
        self.notes_changed()
        self.cutouts_changed()
        if self.tab == "recommended":
            self.recommended.refresh()
        elif self.tab == "search":
            self.search.refresh()
        if self.tab != "texts":
            return
        lib = self.app.library
        langs = self.app.store.languages()
        self.hint.config(text=self._hint_text(langs))
        # only the languages you study; of those, the one picked above the list
        works = [w for w in lib.works() if lang_of_urn(w["urn"]) in langs]
        have = {lang_of_urn(w["urn"]) for w in works}
        pick = self.app.store.setting("library_lang")
        pick = pick if pick in have and len(have) > 1 else "all"
        self._lang_bar(have, pick)
        if pick != "all":
            works = [w for w in works if lang_of_urn(w["urn"]) == pick]
        self._empty_text(langs)
        vocab = self.app.vocab
        vocab.refresh()
        self.works = {w["urn"]: w for w in works}
        self._count_finished()
        # texts counted before are quick; the rest are counted one per tick, so the
        # window draws at once and stays responsive (a cold start after a reboot is slow)
        self.covs = {u: vocab.coverage(u) for u in self.works if vocab.counted(u)}
        first = lambda u: (u != self.selected, self.works[u]["n_tokens"] or 0)   # noqa: E731
        self._todo = [("count", u) for u in sorted((u for u in self.works if u not in self.covs), key=first)]
        # levels: works imported before there were levels get one now (once: it's kept)
        # each language's texts are measured against its own core vocabulary
        lex = self.app.lexicon
        self.cores = {l: lex.core(l) for l in LANGUAGES if lex.available_for(l)}
        self.grades = {u: grade.load(w["grade_info"]) for u, w in self.works.items()}
        self._todo += [("grade", u) for u in sorted(
            (u for u in self.works if (self.grades[u] is None or grade.stale(self.grades[u]))
             and lang_of_urn(u) in self.cores), key=first)]
        self._gen += 1
        if works or pick != "all":
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.3, anchor="n")
        total_words = sum(w["n_tokens"] or 0 for w in works)
        eng = Counter(w["engine"] for w in works)
        eng_txt = ENGINE_NAMES
        if len(eng) == 1:
            how = f" · lemmatized {eng_txt.get(next(iter(eng)), next(iter(eng)))}"
        else:
            how = " · " + ", ".join(f"{n} lemmatized {eng_txt.get(e, e)}" for e, n in sorted(eng.items()))
        said = f"{len(works)} texts · {total_words:,} words"
        self._said = (*((said + how,) if works else ()), said, f"{len(works)} texts")
        self._narrow()
        self._banner()
        if self._todo:
            gen = self._gen
            self.app.root.after(20, lambda: self._count_next(gen))

    # ------------------------------------------------------------ finding one
    def focus_search(self):
        """Put the cursor in the search box of the tab that's showing (Ctrl+F). Recommended has none."""
        if self.tab == "texts":
            self.find_box.focus_set()
        elif self.tab != "recommended":
            getattr(self, self.tab).focus_search()

    def finding(self) -> str:
        """What's being looked for in the list of texts, or ""."""
        return typed(self.find_box)

    def find(self, text: str):
        """List only the texts with this in their author or title; with nothing, all of them."""
        retype(self.find_box, text)
        self._narrow()

    def _find_changed(self, _=None):
        if self._find_job:
            self.frame.after_cancel(self._find_job)
        self._find_job = self.frame.after(150, self._narrow)

    def _narrow(self):
        """Fill the list with what's looked for, or everything."""
        self._find_job = None
        wanted = bare(self.finding()).split()
        self.found = {u: w for u, w in self.works.items() if all(x in self._names(w) for x in wanted)} if wanted else self.works
        n = len(self.works)
        self.sub.say(*((f"{len(self.found)} of {n} text{'s' if n != 1 else ''}",) if wanted else self._said))
        self.list.fill()

    @staticmethod
    def _names(work: dict) -> str:
        """What a text can be found by: its author and title, in English and in its own language."""
        return bare(" ".join(str(work.get(k) or "") for k in ("author", "title", "author_grc", "title_grc")))

    def _count_next(self, gen):
        if gen != self._gen or not self._todo or not self.frame.winfo_exists():
            return
        task, urn = self._todo.pop(0)
        if urn in self.works:
            try:
                if task == "count":
                    self.covs[urn] = self.app.vocab.coverage(urn)
                else:
                    lang = lang_of_urn(urn)
                    self.grades[urn] = self.app.library.compute_grade(urn, self.cores[lang], lang)
            except Exception:  # noqa: BLE001  (e.g. the database busy with an import: try next time)
                import traceback
                traceback.print_exc()
                if task == "grade":
                    self.grades[urn] = {}
            if self.list.tree.exists(urn):
                self.list.tree.item(urn, values=self.list.row(urn))
                parent = self.list.tree.parent(urn)
                while parent:                     # the categories it's in, all the way up
                    self.list.tree.set(parent, "title", self.list.summary_of(parent) if parent != "cat:0" else
                                  self.list.cat_summary(self.list.tree.get_children(parent)))
                    parent = self.list.tree.parent(parent)
            if urn == self.selected:
                self.details.show(urn)
        if self._todo:
            self.app.root.after(1, lambda: self._count_next(gen))
        elif self.list.sort not in ("author", "title", "custom"):
            self.list.fill()                  # every number is in: sort by them now

    def _banner(self):
        lib = self.app.library
        langs = self.app.store.languages()
        works = {w["urn"]: w for w in lib.works() if lang_of_urn(w["urn"]) in langs}
        best = lambda u: works[u]["engine"] == LANGUAGES[lang_of_urn(u)].model.engine       # noqa: E731
        loads = lambda u: model_ok(self.app, lang_of_urn(u))     # noqa: E731
        outdated = {u: wrong for u, wrong in lib.outdated().items() if u in works}      # read by an older version

        def show(ok):
            if not self.frame.winfo_exists():
                return
            busy = getattr(self.app, "import_job", None)
            old = [u for u in works if loads(u) and not best(u)]        # read without the model there is now
            again = [u for u in outdated if can_read_again(self.app, works[u])]
            if old and not busy:
                names = " and ".join(LANGUAGES[lang].model.name for lang in langs if any(lang_of_urn(u) == lang for u in old))
                self.banner_lbl.config(text=f"{names} {'are' if ' and ' in names else 'is'} installed. Re-read "
                                            f"{len(old)} text{'s' if len(old) != 1 else ''} with "
                                            f"{'them' if ' and ' in names else 'it'} for more accurate "
                                            "word counts and parses.")
                self.banner_btn.config(text=f"Re-read with {names}")
                self.banner_btn.command = lambda: self.open_import(urns=old)
                self.banner.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 10))
            elif again and not busy:
                n = len(again)
                wrong = {outdated[u] for u in again}
                *some, last = [GOT_BACK[x] for x in GOT_BACK if x in wrong] or [""]
                why = ["to get back " + ", ".join(some) + " and " * bool(some) + last] if last else []
                why += ["to take out words that are there twice"] if old_copies.TWICE in wrong else []
                self.banner_lbl.config(text=f"Re-read {n} text{'s' if n != 1 else ''} that an older version of "
                                            f"Scriptorium imported, {', and '.join(why)}.")
                self.banner_btn.config(text="Re-read")
                self.banner_btn.command = lambda: self.open_import(urns=again)
                self.banner.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 10))
            else:
                self.banner.grid_remove()

        check_models(self.app, show)

    # ------------------------------------------------------------ categories
    # ------------------------------------------------------------ actions
    def read(self):
        """Open the chosen text in the reader. A category is folded or unfolded instead."""
        if self.selected in self.works:
            self.app.open_reader(self.selected)
        elif self.list.cat_id(self.selected) is not None and self.list.tree.exists(self.selected):
            self.list.fold(self.selected, self.list.tree.item(self.selected, "open"))

    def preread(self, urn: str = "", part: str = ""):
        """Offer cards for the words in a text (the chosen one, if it isn't said which), or in one of its books, that you
        have none for."""
        urn = urn or self.selected
        w = self.app.library.work(urn) if urn else None
        if w is None:
            return None
        from scriptorium.ui.reader_dialogs import Offer, PreReadDialog
        vocab = self.app.vocab

        def offer(part: str | None) -> Offer:
            name, deck = work_names(w)[1], f"Pre-read::{w['title']}"
            if part is None:
                return Offer(f"Most common new words in {name}", "the text", vocab.to_learn(urn), deck)
            return Offer(f"Most common new words in {name} {part}", "this part", vocab.to_learn(urn, part),
                         f"{deck}::{part}")

        if not vocab.to_learn(urn).words:
            messagebox.showinfo("Pre-read", "Every word in this text is already in your cards.",
                                parent=self.frame)
            return None
        dialog = PreReadDialog(self.app, self.mgr.top, offer, self.app.library.parts(urn), on_done=self.refresh)
        if part:
            dialog.part.set(part)
            dialog.choose_part(part)
        return dialog

    def remove(self):
        """Take the chosen text out of the library, after asking, and close its reader if it's open."""
        if self.selected not in self.works:
            return
        w = self.works[self.selected]
        after = ("Your cards stay as they are, but this is a text you added yourself, so it can't be downloaded again: "
                 "you'd need to have it somewhere else." if own.is_own(self.selected) else
                 "Your cards stay as they are; you can import the text again later.")
        if not messagebox.askyesno("Remove text", f"Remove {work_names(w)[1]} from the library? {after}",
                                   parent=self.frame):
            return
        self._take_out(self.selected)
        if own.is_own(self.selected):
            own.OwnTexts(self.app.store).remove(self.selected)
        self.selected = None
        self.refresh()

    def _take_out(self, urn: str, by: str = ""):
        """by: another takes its place."""
        r = self.app.readers.pop(urn, None)
        if r:
            r.top.destroy()
        if by:
            self.app.library.replace_work(urn, by)
        else:
            self.app.library.delete_work(urn)

    def change_own(self):
        """Open the chosen text, one of your own, to be changed; then it's imported again."""
        text = own.OwnTexts(self.app.store).get(self.selected or "")
        if text is None:
            return

        def done(new: own.OwnText):
            if new.urn != text.urn:                 # it's in the other language now, and has another name
                self._take_out(text.urn, by=new.urn)
                self.app.quotes.read_again()
            self.open_import(urns=[new.urn])
            self.app.import_dialog.import_own(new)

        OwnTextDialog(self.app, self.mgr.top, self.app.store.languages(), done, text)

    def colors_changed(self):
        """Your reader colours were changed in Settings."""
        self.details.colors_changed()

    def open_import(self, starter: bool | str = False, urns: list[str] | None = None, at_once: bool = False):
        """Open the window for importing texts, with the starter texts or these urns ticked. at_once: begin, if there's
        nothing you'd want to install first."""
        ImportDialog(self.app, self.mgr.top, on_done=self.refresh, starter=starter, urns=urns, at_once=at_once)
