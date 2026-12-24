"""The Dictionaries page: a shelf of the dictionaries the app has, Greek and
Latin, and a browser for each one: every headword in alphabetical order,
search by headword (Greek, Beta Code or Latin) or by English meaning, and
entries in which every Greek word, and every word of a Latin quotation, is a
link to its own entry."""
from __future__ import annotations

import bisect
import re
import tkinter as tk

from scriptorium.lang.languages import LANGUAGES, LANG_NAMES, bare, lang_of, match_key
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.across import SIDES, Word
from scriptorium.ui import keys
from scriptorium.ui.across_line import to_other
from scriptorium.ui.bookview import (SUPERSCRIPT, History, LinkText, VirtualList, book_styles, chip, clean_word,
                                     set_chip, shelf_card, to_greek)
from scriptorium.ui.both_page import BothPage
from scriptorium.ui.graph.send import of_headword, send_button
from scriptorium.ui.language_ui import UI
from scriptorium.ui.scroller import Scroller
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_TITLE, GOLD, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM,
                                  FlatButton, entry, greek_family, ui_font, ui_semibold)
from scriptorium.ui.translators_window import TranslatorsWindow
from scriptorium.ui.word_profile import WordProfile

DICT_INFO = {
    "ml": {
        "lang": "grc",
        "title": "Middle Liddell · An Intermediate Greek–English Lexicon",
        "by": "Liddell and Scott (1889)",
        "about": "The shorter Liddell and Scott made for students: clearer than LSJ, covering the authors "
                 "usually read.",
        "credit": "Perseus Digital Library, CC BY-SA 4.0; Unicode edition by Helma Dik (Logeion)",
    },
    "lsj": {
        "lang": "grc",
        "title": "LSJ · A Greek–English Lexicon",
        "by": "Liddell, Scott and Jones, 9th edition (1940)",
        "about": "The great unabridged dictionary of Ancient Greek, from Homer to the early Byzantine "
                 "period, with the passages each meaning is found in.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
    },
    "lewis": {
        "lang": "la",
        "title": "Lewis · An Elementary Latin Dictionary",
        "by": "Charlton T. Lewis (1890)",
        "about": "The shorter Lewis and Short, made for students: the words of the authors usually read "
                 "in school and college, with every long vowel marked.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
    },
    "ls": {
        "lang": "la",
        "title": "Lewis & Short · A Latin Dictionary",
        "by": "Charlton T. Lewis and Charles Short (1879)",
        "about": "The great Latin–English dictionary, from the earliest Latin to the Church Fathers, "
                 "with the passages each meaning is found in.",
        "credit": "Perseus Digital Library, Tufts University, CC BY-SA 4.0",
    },
}
ACROSS = {
    "gl": {
        "lang": "grc",
        "title": "Greek → Latin",
        "by": "Made for Scriptorium",
        "about": "The Latin for a Greek word, and how each pair is known: the usual word, one a dictionary gives, a word Latin took "
                 "from Greek, or the one translators used in the Bible. Guesses are marked as guesses.",
        "credit": "From Middle Liddell, LSJ, Lewis, Lewis & Short, the Greek Bible and the Vulgate; CC BY-SA 4.0",
    },
    "lg": {
        "lang": "la",
        "title": "Latin → Greek",
        "by": "Made for Scriptorium",
        "about": "The same the other way round: the Greek for a Latin word.",
        "credit": "From Middle Liddell, LSJ, Lewis, Lewis & Short, the Greek Bible and the Vulgate; CC BY-SA 4.0",
    },
}
DICT_INFO |= ACROSS                 # (after the others, on the shelf as in the bar)
ACROSS_INTRO = ("Pick a headword on the left, or type a word above it, in either language: a word of the other one opens the other "
                "dictionary. Click any word to go across to it, and use ← and → to go back and forward.\n\n"
                "Under each word is how it’s known. “The usual word” is chosen by hand, for the commonest words of both languages. "
                "“In the Bible 236 of 386 times” is how often translators used it, counted in the New Testament and the Psalms, "
                "which were put into Latin from Greek, or in the rest of the Old Testament. That’s late Latin, and a program "
                "matched the words, so a small number can be a slip. “Of like meaning” is only a guess, from the English.")
ENGLISH_HINT = "Type an English meaning (horse, to persuade)"


def or_keys() -> str:
    """The keys for back and forward, for what a dictionary says before anything's looked up: "(or Alt+← and Alt+→) "."""
    its = [k for k in (keys.said("book.back"), keys.said("book.forward")) if k]
    return f"(or {' and '.join(its)}) " if its else ""


class DictionaryPage:
    """The Dictionaries page: either the shelf or one dictionary is showing (`showing`: "shelf" or "view").
    The search box takes headwords or English meanings (`mode`: "greek", which is Latin's too, or
    "english")."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        self.lex = self.app.lexicon
        s = self.s = mgr.s
        self.family = greek_family(self.app.root)
        self.dict: str | None = None
        self.lists: dict[str, dict] = {}
        self.hist = History()
        self.shown: dict | None = None          # {"dict", "ids", "note"}
        self.mode = "greek"
        self._counts: dict[str, int] | None = None
        self._jobs: dict[str, str] = {}
        self.res_ids: list[int] = []
        self.showing = "shelf"
        book_styles(self.app.root, s)

        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.scroller = Scroller(f)
        self.scroller.grid(row=0, column=0, sticky="nsew")
        self.shelf = self.scroller.body
        self.view = tk.Frame(f, bg=BG)
        self.view.grid(row=0, column=0, sticky="nsew")
        self._build_view()
        self._shelf_built = False
        self.scroller.tkraise()

    # ------------------------------------------------------------ shelf
    def counts(self) -> dict[str, int]:
        """{dictionary: how many entries it has}, counted once."""
        if self._counts is None:
            self._counts = {}
            for lang in LANGUAGES:
                part = self.lex.part(lang)
                if part.available:
                    self._counts.update(part.db.execute("SELECT dict, COUNT(*) FROM entries GROUP BY dict"))
            for its in self._across().values():
                self._counts.update(its.db.execute("SELECT dict, COUNT(*) FROM entries GROUP BY dict"))
        return self._counts

    def _across(self) -> dict:
        """The dictionaries from one language to the other, by the language of their headwords: none if you don't study
        both."""
        its = {lang: to_other(self.app, lang) for lang in getattr(self.lex, "across", {})}
        return {lang: d for lang, d in its.items() if d is not None}

    def ready(self, d: str) -> bool:
        """Whether a dictionary can be opened."""
        lang = DICT_INFO[d]["lang"]
        return lang in self._across() if d in ACROSS else self.lex.available_for(lang)

    def lang(self) -> str:
        """Language of the dictionary open now."""
        return DICT_INFO[self.dict]["lang"] if self.dict else "grc"

    def query(self, text: str, whole: bool = False) -> str:
        """What's typed, as a headword: Beta Code becomes Greek in a Greek dictionary. `whole`: it's all there, so in the
        one to Latin it may be Latin, if it's no Greek word."""
        greek = to_greek(text) if LANGUAGES[self.lang()].beta_code else text.strip()
        if whole and self.dict in ACROSS and greek != text.strip() and not self.resolve(self.dict, greek)[0]:
            return text.strip()
        return greek

    def refresh(self):
        """Called when the page is shown: fill the shelf if it hasn't been yet."""
        if self.showing == "shelf" and not self._shelf_built:
            self._fill_shelf()

    def languages_changed(self):
        """Settings changed the languages you study, or setup built some dictionaries:
        the shelf shows what's there now."""
        self._shelf_built = False
        self._counts = None
        if self.showing == "shelf":
            self._fill_shelf()

    def _fill_shelf(self):
        self._shelf_built = True
        s = self.s
        for w in self.shelf.winfo_children():
            w.destroy()
        head = tk.Frame(self.shelf, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Dictionaries", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        hint = tk.Label(self.shelf, text="Every dictionary the app has. Open one to browse it from beginning to "
                                         "end, search it by headword or by English meaning, and click any Greek "
                                         "word, or any word of a Latin quotation, to jump to that word's own "
                                         "entry.",
                        bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        hint.pack(fill="x", pady=(2, int(14 * s)))
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        counts = self.counts()
        langs = self.app.store.languages()
        for lang in langs:
            if len(langs) > 1:
                tk.Label(self.shelf, text=LANG_NAMES[lang], bg=BG, fg=TEXT_DIM, font=ui_semibold(12),
                         anchor="w").pack(fill="x", pady=(int(4 * s), int(6 * s)))
            if not self.lex.available_for(lang):
                self._setup_card(lang).pack(fill="x", pady=(0, int(10 * s)))
                continue
            for key, info in DICT_INFO.items():
                n = counts.get(key, 0)
                if info["lang"] != lang or not n or key in ACROSS:
                    continue
                card = shelf_card(self.shelf, s, info["title"], info["by"], info["about"],
                                  f"{n:,} entries  ·  {info['credit']}",
                                  [("Open", lambda k=key: self.open_dict(k), "primary")])
                card.pack(fill="x", pady=(0, int(10 * s)))
                for w in [card] + card.winfo_children():
                    if isinstance(w, tk.Label):
                        w.bind("<Double-1>", lambda e, k=key: self.open_dict(k))

        if self._across():
            tk.Label(self.shelf, text="From one to the other", bg=BG, fg=TEXT_DIM, font=ui_semibold(12),
                     anchor="w").pack(fill="x", pady=(int(4 * s), int(6 * s)))
            for key, info in ACROSS.items():
                shelf_card(self.shelf, s, info["title"], info["by"], info["about"],
                           f"{counts.get(key, 0):,} words  ·  {info['credit']}",
                           [("Open", lambda k=key: self.open_dict(k), "primary")]).pack(fill="x", pady=(0, int(10 * s)))

    def _setup_card(self, lang: str):
        """A language whose dictionaries aren't built: what they are, and a button that sets them up."""
        from scriptorium.jobs.setup import STEPS
        from scriptorium.ui.setup_window import SetupWindow
        st = ("dicts", lang)
        info = STEPS[st]
        setup = getattr(self.app, "setup", None)
        if setup is not None and setup.state.get(st) in ("waiting", "running"):
            details = "Setting up now…" if setup.state[st] == "running" else "Waiting its turn to be set up…"
            buttons = [("Show progress", lambda: SetupWindow(self.app), "primary")]
        else:
            details = f"Not set up yet: {info['size']}, then works offline."
            buttons = [("Download and set up", lambda: SetupWindow(self.app, [st]), "primary")]
        return shelf_card(self.shelf, self.s, f"{LANG_NAMES[lang]} dictionaries", info["what"],
                          "Downloaded once from the Perseus Digital Library and other open sources, and built "
                          "into one file the app searches. Clicking a word in any text looks it up here.",
                          details, buttons)

    def show_shelf(self):
        """Go back to the shelf, filled again in case a dictionary has been built since."""
        self.showing = "shelf"
        self._fill_shelf()
        self.scroller.tkraise()

    # ------------------------------------------------------------ viewer
    def _build_view(self):
        s, v = self.s, self.view
        v.columnconfigure(1, weight=1)
        v.rowconfigure(1, weight=1)
        bar = tk.Frame(v, bg=BG)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(10 * s)))
        FlatButton(bar, "‹ All dictionaries", self.show_shelf, kind="ghost", padx=8, pady=4).pack(side="left")
        self.back_btn = FlatButton(bar, "←", self.back, kind="ghost", padx=8, pady=2, font=ui_font(12))
        self.back_btn.pack(side="left", padx=(int(8 * s), 0))
        self.fwd_btn = FlatButton(bar, "→", self.forward, kind="ghost", padx=8, pady=2, font=ui_font(12))
        self.fwd_btn.pack(side="left")
        self.title = tk.Label(bar, bg=BG, fg=TEXT, font=ui_semibold(15))
        self.title.pack(side="left", padx=(int(10 * s), 0))
        self.profile_btn = FlatButton(bar, "Word profile", self.word_profile, kind="ghost", padx=8, pady=4)
        self.profile_btn.pack(side="right")
        self.send_btn = send_button(bar, self.app, self._to_send, padx=8, pady=4)
        self.send_btn.pack(side="right")
        self.dict_chips = {}
        self.chip_bar = bar
        bar.bind("<Configure>", lambda e: self._fit_bar())
        for key in DICT_INFO:
            self.dict_chips[key] = chip(bar, getattr(self.lex, "names", self.lex.DICTS).get(key, key),
                                        lambda k=key: self.switch(k), bg=BG,
                                        s=s, font=ui_semibold(10))

        left = tk.Frame(v, bg=SURFACE, width=int(300 * s))
        left.grid(row=1, column=0, sticky="nsew", padx=(0, int(12 * s)))
        left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(3, weight=1)
        pad = int(12 * s)
        self.search = entry(left)
        self.search.configure(font=(self.family, 13))
        self.search.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, 0), ipady=4, ipadx=6)
        self.search.bind("<KeyRelease>", self._typed)
        self.search.bind("<Return>", lambda e: self._enter())
        self.search.bind("<Down>", lambda e: self._into_list(1))
        self.search.bind("<Up>", lambda e: self._into_list(-1))
        self.search.bind("<Escape>", lambda e: self.search.delete(0, "end"))
        self.hint = tk.Label(left, text=UI["grc"].look_up_hint, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w")
        self.hint.grid(row=1, column=0, sticky="ew", padx=pad, pady=(3, 0))
        modes = tk.Frame(left, bg=SURFACE)
        modes.grid(row=2, column=0, sticky="ew", padx=pad - 4, pady=(int(6 * s), int(6 * s)))
        tk.Label(modes, text="Search by", bg=SURFACE, fg=MUTED, font=F_SMALL).pack(side="left", padx=(4, 4))
        self.mode_chips = {}
        for key, text in (("greek", "Headword"), ("english", "English meaning")):
            c = chip(modes, text, lambda k=key: self.set_mode(k), bg=SURFACE, s=s)
            c.pack(side="left", padx=(0, 2))
            self.mode_chips[key] = c
        self.stack = tk.Frame(left, bg=SURFACE)
        self.stack.grid(row=3, column=0, sticky="nsew")
        self.stack.rowconfigure(0, weight=1)
        self.stack.columnconfigure(0, weight=1)
        self.results = VirtualList(self.stack, ui_font(10), s, on_select=lambda i: self._picked("results", i),
                                   on_enter=lambda: self._open_index("results", self.results.sel))
        self.results.box.grid(row=0, column=0, sticky="nsew")
        self.count_lbl = tk.Label(left, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w")
        self.count_lbl.grid(row=4, column=0, sticky="ew", padx=pad, pady=(4, int(8 * s)))

        fam = self.family
        styles = {
            "": {"font": ui_font(11), "foreground": TEXT_DIM},
            "h": {"font": (fam, 19, "bold"), "foreground": TEXT},
            "g": {"font": (fam, 13), "foreground": TEXT},
            "gb": {"font": (fam, 14, "bold"), "foreground": TEXT},
            "lab": {"font": (fam, 14, "bold"), "foreground": TEXT},
            "f": {"font": (fam, 13), "foreground": MUTED},
            "la": {"font": (fam, 12, "italic"), "foreground": TEXT},
            "tr": {"font": ui_semibold(11), "foreground": GOLD},
            "b": {"font": ui_font(9), "foreground": MUTED},
            "n": {"font": ui_semibold(11), "foreground": ACCENT_HI},
            "note": {"font": ui_font(10), "foreground": MUTED},
            "noteg": {"font": (fam, 13), "foreground": ACCENT_HI},
            "r": {"font": ui_semibold(10), "foreground": ACCENT_HI},
            "rule": {"font": ui_font(4), "foreground": SURFACE_HI},
        }
        self.text = LinkText(v, styles, s, bg=BG, on_word=self._word, on_ref=lambda target: getattr(self, target)())
        self.text.frame.grid(row=1, column=1, sticky="nsew")
        self.text.t.tag_raise("hover")
        self.text.t.tag_configure("sep", spacing1=int(14 * s), spacing3=int(14 * s))
        self.text.t.tag_configure("intro", spacing3=int(6 * s))
        for w in (self.text.t, self.search, self.results.lb):
            keys.bind(w, "book.back", lambda e: self.back() or "break")
            keys.bind(w, "book.forward", lambda e: self.forward() or "break")
        set_chip(self.mode_chips["greek"], True)

    def _fit_bar(self):
        """In a narrow window the dictionary's name makes room for the chips, as the one that's lit says it too."""
        need = sum(w.winfo_reqwidth() + int(8 * self.s) for w in self.chip_bar.winfo_children()
                   if w.winfo_manager() or w is self.title)
        if need > self.chip_bar.winfo_width() > 1:
            self.title.pack_forget()
        elif not self.title.winfo_manager():
            self.title.pack(side="left", padx=(int(10 * self.s), 0), after=self.fwd_btn)

    def _list(self, d: str) -> dict:
        """Every headword of a dictionary in alphabetical order, in a list box."""
        if d not in self.lists:
            rows = self.lex.for_dict(d).db.execute("SELECT id, head, hom, bare FROM entries WHERE dict=? "
                                                   "ORDER BY bare, hom, id", (d,)).fetchall()
            ids = [r[0] for r in rows]
            labels = [r[1] + (str(r[2]).translate(SUPERSCRIPT) if r[2] else "") for r in rows]
            vl = VirtualList(self.stack, (self.family, 13), self.s, on_select=lambda i, k=d: self._picked(k, i),
                             on_enter=lambda k=d: self._open_index(k, self.lists[k]["lb"].sel))
            vl.box.grid(row=0, column=0, sticky="nsew")
            vl.set_items(labels)
            keys.bind(vl.lb, "book.back", lambda e: self.back() or "break")
            keys.bind(vl.lb, "book.forward", lambda e: self.forward() or "break")
            self.lists[d] = {"ids": ids, "bares": [r[3] for r in rows], "lb": vl,
                             "pos": {i: n for n, i in enumerate(ids)}}
        return self.lists[d]

    def focus_search(self):
        """Put the cursor in the search box (Ctrl+F), if a dictionary is open."""
        if self.showing == "view":
            self.search.focus_set()
            self.search.select_range(0, "end")

    def open_dict(self, d: str, show_intro: bool = True):
        """Open a dictionary, if it's been built, with its headwords at the left. The first time, or on
        changing languages, it starts with a few words on how to use it."""
        if d not in DICT_INFO or not self.ready(d):
            return
        self.showing = "view"
        self.view.tkraise()
        first = self.dict is None or DICT_INFO[self.dict]["lang"] != DICT_INFO[d]["lang"] or (d in ACROSS) != (self.dict in ACROSS)
        self.dict = d
        self.title.config(text=DICT_INFO[d]["title"].split(" · ")[0])
        lang = DICT_INFO[d]["lang"]
        for k in reversed(list(DICT_INFO)):         # the chips of this dictionary's language
            c = self.dict_chips[k]
            c.pack_forget()
            if DICT_INFO[k]["lang"] == lang and self.ready(k):
                c.pack(side="right", padx=(4, 0))
            set_chip(c, k == d)
        self._fit_bar()
        if self.mode == "greek":
            self.hint.config(text=self._hint())
        lst = self._list(d)
        if self.mode == "greek":
            lst["lb"].box.tkraise()
            self.count_lbl.config(text=f"{len(lst['ids']):,} headwords")
        else:
            self.english_search(show_first=False)
        if show_intro and (first or self.shown is None):
            self._intro()
        self._nav_state()

    def _hint(self) -> str:
        """What's under the search box, for headwords."""
        return "Type Greek or Latin, and press Enter" if self.dict in ACROSS else UI[self.lang()].look_up_hint

    def _intro(self):
        lt = self.text
        lt.clear()
        lt.write(DICT_INFO[self.dict]["title"] + "\n", "s_h", "intro")
        lt.write(DICT_INFO[self.dict]["by"] + "\n\n", "s_note")
        lt.write(ACROSS_INTRO if self.dict in ACROSS else UI[self.lang()].dictionary_intro.replace("{keys} ", or_keys()), "s_")
        lt.done()

    def _shown_head(self) -> str:
        """The headword whose entry is shown, or ""."""
        if not self.shown or not self.shown["ids"]:
            return ""
        row = self.lex.for_dict(self.shown["dict"]).db.execute("SELECT head FROM entries WHERE id=?",
                                                               (self.shown["ids"][0],)).fetchone()
        return row[0] if row else ""

    def switch(self, d: str):
        """The same headword in the other dictionary."""
        head = self._shown_head()
        self.open_dict(d, show_intro=not head)
        if head:
            self.look_up(head, d)

    # ------------------------------------------------------------ search
    def set_mode(self, mode: str):
        """Search by headword ("greek", for Latin too) or by English meaning."""
        if mode != self.mode:
            self.search.delete(0, "end")          # a headword typed means nothing in English
        self.mode = mode
        for k, c in self.mode_chips.items():
            set_chip(c, k == mode)
        self.hint.config(text=self._hint() if mode == "greek" else ENGLISH_HINT)
        self.search.configure(font=(self.family, 13) if mode == "greek" else ui_font(11))
        if mode == "greek" and self.dict:
            self.lists[self.dict]["lb"].box.tkraise()
            self.count_lbl.config(text=f"{len(self.lists[self.dict]['ids']):,} headwords")
        else:
            self.results.box.tkraise()
            self.results.set_items([])
            self.res_ids = []
            self.count_lbl.config(text="")
            if self.search.get().strip():
                self.english_search()
        self.search.focus_set()

    def _later(self, name: str, ms: int, fn):
        job = self._jobs.pop(name, None)
        if job:
            self.frame.after_cancel(job)
        self._jobs[name] = self.frame.after(ms, lambda: (self._jobs.pop(name, None), fn()))

    def _typed(self, e):
        if e.keysym in ("Return", "Up", "Down", "Escape", "Left", "Right", "Home", "End", "Tab") or not self.dict:
            return
        if self.mode == "greek":
            self._later("jump", 120, self._jump)

    def _jump(self):
        """Move the headword list to what's typed, like opening a paper dictionary at it."""
        b = bare(self.query(self.search.get()))
        if not b or not self.dict:
            return
        lst = self._list(self.dict)
        i = min(bisect.bisect_left(lst["bares"], b), len(lst["ids"]) - 1)
        lst["lb"].select(i)
        if lst["bares"][i].startswith(b):
            d = self.dict
            self._later("open", 300, lambda: self._open_index(d, i))

    def _enter(self):
        q = self.search.get().strip()
        if not q or not self.dict:
            return
        if self.mode == "english":
            self.english_search()
            return
        job = self._jobs.pop("open", None)
        if job:
            self.frame.after_cancel(job)
        self.look_up(self.query(q, True), self.dict)

    def _into_list(self, step: int):
        vl = self.results if self.mode == "english" else (self.lists[self.dict]["lb"] if self.dict else None)
        if vl is None or not vl.size():
            return "break"
        vl.focus_set()
        return vl.move(step)

    def english_search(self, show_first: bool = True):
        """List the entries whose meaning has this text in it, those that mean just that first, and open the
        best one."""
        q = self.search.get().strip().lower()
        self.results.set_items([])
        self.res_ids = []
        if not q or not self.dict:
            self.count_lbl.config(text="")
            return
        rows = self.lex.for_dict(self.dict).db.execute(
            "SELECT id, head, hom, gloss FROM entries WHERE dict=? AND gloss != '' "
            "AND instr(lower(gloss), ?) > 0 LIMIT 5000", (self.dict, q)).fetchall()
        word = re.compile(rf"(?<![a-z]){re.escape(q)}(?![a-z])")

        def rank(r):
            g = r[3].lower()
            m = word.search(g)
            first = re.split(r"[,;:(]", g, 1)[0].strip()
            return (m is None, first not in (q, "to " + q, "a " + q, "the " + q),
                    (m.start() if m else g.find(q)) > 0, len(g))

        rows.sort(key=rank)
        rows = rows[:400]
        labels = []
        for r in rows:
            gloss = r[3] if len(r[3]) <= 70 else r[3][:69] + "…"
            labels.append(f"{r[1]}{str(r[2]).translate(SUPERSCRIPT) if r[2] else ''}  —  {gloss}")
        self.results.set_items(labels)
        self.res_ids = [r[0] for r in rows]
        self.count_lbl.config(text=f"{len(rows)}{'+' if len(rows) >= 400 else ''} entries mention “{q}”"
                              if rows else f"No entry's meaning mentions “{q}”.")
        if rows and show_first:
            self.results.select(0)
            self.show(self.dict, [self.res_ids[0]])

    def _picked(self, which: str, i: int):
        self._later("open", 40, lambda: self._open_index(which, i))

    def _open_index(self, which: str, i):
        """Open row i of a dictionary's headword list, or of the English results."""
        if i is None or not self.dict:
            return
        ids = self.res_ids if which == "results" else self.lists[which]["ids"]
        if 0 <= i < len(ids):
            if self.shown and self.shown["ids"] == [ids[i]] and self.shown["dict"] == self.dict:
                return
            self.show(self.dict, [ids[i]])

    # ------------------------------------------------------------ entries
    def look_up(self, word: str, d: str | None = None):
        """Show a Greek or Latin word: its own entry, or the headword it's a form of.
        Without a dictionary named (or one of the other language): the one open, if
        it's of the word's language, else that language's first."""
        lang = lang_of(clean_word(word) or "x")
        if not d or DICT_INFO.get(d, {}).get("lang") != lang:
            part = self.lex.part(lang)
            if (d or self.dict) in ACROSS:                  # across, to the other of the two
                d = self.lex.across[lang].SMALL
            elif not self.dict:
                d = part.LOOKED_UP_IN
            else:
                d = self.dict if DICT_INFO[self.dict]["lang"] == lang else part.SMALL
        if self.showing != "view" or self.dict != d:
            self.open_dict(d, show_intro=False)
        word = clean_word(word)
        if not word:
            return
        ids, note = self.resolve(d, word)
        self.show(d, ids, note)

    def resolve(self, d: str, word: str) -> tuple[list[int], list]:
        """What to show for a word in a dictionary, as (entry ids, a note for the top). If it has no entry of
        its own, then the entry of the word it's a form of; failing that, only a note with headwords close
        to it."""
        lex = self.lex
        ents = lex.entries(word, d)
        exact = [e for e in ents if match_key(e["head"]) == match_key(word)] or ents
        if exact:
            return [e["id"] for e in exact[:8]], []
        name = DICT_INFO[d]["title"].split(" · ")[0]
        found: list[tuple[str, list[int]]] = []
        seen = set()
        for lemma, _pos, _gloss in lex.candidates(word):
            k = match_key(lemma)
            if k in seen:
                continue
            seen.add(k)
            es = lex.entries(lemma, d)
            if es:
                found.append((es[0]["head"], [e["id"] for e in es[:8]]))
        if found:
            note = [[word, "noteg"], [" is a form of ", "note"], [found[0][0], "noteg"]]
            if len(found) > 1:
                note.append(["; it could also come from ", "note"])
                for n, (head, _) in enumerate(found[1:5]):
                    if n:
                        note.append([", ", "note"])
                    note.append([head, "noteg"])
            note.append([".\n", "note"])
            return found[0][1], note
        if d in ACROSS:
            its = lang_of(word)
            return [], [[f"There’s no {SIDES[its].name} here yet for the {LANG_NAMES[its]} word ", "note"],
                        [word, "noteg"], [".\n", "note"]]
        note = [[f"{name} has no entry for ", "note"], [word, "noteg"], [".", "note"]]
        part = self.lex.for_dict(d)
        other = part.SMALL if d == part.BIG else part.BIG
        if lex.entries(word, other):
            note.append([f" {DICT_INFO[other]['title'].split(' · ')[0]} has one: use the button at the top right.",
                         "note"])
        near = lex.search(word[:max(2, len(word) - 2)], 16, DICT_INFO[d]["lang"])
        if near:
            note.append(["\n\nHeadwords close to it:\n", "note"])
            for n, h in enumerate(near):
                note.append([("   " if n else "") + h, "noteg"])
        note.append(["\n", "note"])
        return [], note

    def show(self, d: str, ids: list[int], note: list | None = None, push: bool = True, y: float | None = None):
        """Show these entries, one under another, with a note above them if there is one. `push` makes it a
        new place to come back to, and `y` is how far down to start."""
        cur = self.hist.current
        if cur is not None:
            cur["y"] = self.text.t.yview()[0]
        if push:
            self.hist.push({"dict": d, "ids": list(ids), "note": note, "y": None})
        if d != self.dict:
            self.open_dict(d, show_intro=False)
        self.shown = {"dict": d, "ids": list(ids), "note": note}
        lt = self.text
        lt.clear()
        if note:
            lt.runs(note)
            lt.write("\n", "s_note")
        for n, eid in enumerate(ids):
            if n:
                lt.write("\n", "sep")
            for run in self.lex.runs(eid):
                lt.runs([run])
            lt.write("\n")
        links = [("How translators put it…", "translators")] if self._translated() is not None else []
        if d in ACROSS and ids and BothPage.wanted(self.app) and self._beside() is not None:
            links.append(("Their forms side by side…", "forms_beside"))
        for n, (says, target) in enumerate(links):
            lt.write("     " if n else "\n")
            lt.link(says, target)
        lt.done()
        lt.t.update_idletasks()
        lt.t.yview_moveto(y or 0)
        if ids:
            lst = self._list(d)
            i = lst["pos"].get(ids[0])
            if i is not None and self.mode == "greek" and lst["lb"].sel != i:
                lst["lb"].select(i)
        self._nav_state()

    def _translated(self) -> Word | None:
        """The word whose entry is shown, if it's in the Bible that translators put into the other language."""
        if not self.shown or self.shown["dict"] not in ACROSS or not self.shown["ids"]:
            return None
        its = self.lex.across[self.lang()].across.word(self._shown_head())
        return its if its and its.greek + its.hebrew else None

    def _beside(self) -> tuple[str, str] | None:
        """The word whose entry is shown and its usual translation, the Greek one first, if both have forms to show."""
        its = self.lex.across[self.lang()].across
        word = its.word(self._shown_head())
        said = its.said_of(word, 1) if word is not None else []
        pair = {word.lang: word.head, SIDES[word.lang].other: said[0]} if said else {}
        forms = self.app.forms
        return tuple(pair[lang] for lang in SIDES) if pair and all(
            forms.available(lang) and forms.letters(lang, w) for lang, w in pair.items()) else None

    def forms_beside(self):
        """Open the word's forms beside those of its usual translation."""
        if (pair := self._beside()) is not None:
            self.mgr.open_practice("both").show("forms").show(*pair)

    def translators(self):
        """Open the window that shows how translators put the word."""
        if (word := self._translated()) is not None:
            return TranslatorsWindow.show(self.app, word, self.mgr.top)

    def _word(self, word: str, e):
        if word and self.dict:
            self.look_up(word, self.dict)      # a Greek word in Lewis & Short opens Middle Liddell

    def back(self):
        """Back to the entry before, where you were in it."""
        cur = self.hist.current
        if cur is not None:
            cur["y"] = self.text.t.yview()[0]
        item = self.hist.back()
        if item:
            self.show(item["dict"], item["ids"], item["note"], push=False, y=item["y"])

    def forward(self):
        """Forward again, after Back."""
        cur = self.hist.current
        if cur is not None:
            cur["y"] = self.text.t.yview()[0]
        item = self.hist.forward()
        if item:
            self.show(item["dict"], item["ids"], item["note"], push=False, y=item["y"])

    def _to_send(self) -> list | None:
        """What there is to send to a graph of the entries that are shown."""
        its = self.shown if self.shown and self.shown["ids"] else None
        if its is None:
            return None
        head = self.lex.for_dict(its["dict"]).db.execute("SELECT head FROM entries WHERE id=?", (its["ids"][0],)).fetchone()[0]
        shown = [e for e in self.lex.entries(head, its["dict"]) if e["id"] in its["ids"]]
        out = [("The entry" + (f", {e['gloss'][:40]}" if len(shown) > 1 and e["gloss"] else ""), NODES["entry"].of(e))
               for e in shown]
        if self.lex.gloss(head):
            out.append(("The word and its meaning", NODES["meaning"].of(head)))
        lang = lang_of(head)
        if its["dict"] in ACROSS:
            across = self.lex.across[lang].across
            pairs = [{lang: head, SIDES[lang].other: x} for x in across.said_of(across.word(head), 6)]
            out += [(f"With {p[SIDES[lang].other]}, and how they’re linked", NODES["across"].of(*(p[x] for x in SIDES)))
                    for p in pairs]
        if self.app.forms.available(lang) and self.app.forms.letters(lang, head):
            out.append(("Its forms", NODES["forms"].of(lang, head)))
        return out + of_headword(self.app, head)

    def word_profile(self):
        """Open the profile of the word whose entry is shown: who uses it, in which forms and with which words."""
        lemma = self._shown_head()
        if lemma:
            return WordProfile.show(self.app, lemma, match_key(lemma), self.mgr.top)

    def _nav_state(self):
        h = self.hist
        self.back_btn.config(fg=TEXT if h.i > 0 else SURFACE_HI)
        self.fwd_btn.config(fg=TEXT if h.i < len(h.items) - 1 else SURFACE_HI)
