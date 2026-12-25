"""The Library page's Search tab: up to three words near each other in your texts, each a word in all its forms, a form as
it's typed, or anything with a certain parse (texts/search.py). What's found opens in the list of places that Find in texts
uses (places_window.py). Searches can be saved, and the last one is there when you come back."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of_urn, sort_key
from scriptorium.lang.parses import describe_asked
from scriptorium.texts import search
from scriptorium.texts.library import work_names
from scriptorium.texts.search import MOST, Part, Query
from scriptorium.ui.dialogs import ask_text
from scriptorium.ui.parse_picker import ParseWindow
from scriptorium.ui.places_window import PlacesWindow, SearchResults
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, WARN, Chip,
                                  FlatButton, Flow, entry, greek_family, placeholder, retype, typed, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.library_page import LibraryPage

NEAR = (("next", "Next to each other"), ("within", "Within"), ("sentence", "In one sentence"))
HINT = "any word"
ALL = ("", "")


def _q(lang, *parts, near="within", words=5, ordered=False) -> Query:
    return Query(lang, tuple(Part(t, x, tuple(asked.items())) for t, x, asked in parts), near, words, ordered)


SUB, ABL = {"mood": "Sub"}, {"case": "Abl"}
EXAMPLES = {            # what's offered to try: what it finds, in words, and the search
    "grc": (("Prohibitions and fears: μή with an aorist subjunctive close by",
             _q("grc", ("μή", False, {}), ("", False, {**SUB, "tense": "aorist"}))),
            ("Potential optatives: ἄν near an optative", _q("grc", ("ἄν", False, {}), ("", False, {"mood": "Opt"}))),
            ("Genitive absolutes: a noun and a participle, both genitive, side by side",
             _q("grc", ("", False, {"pos": "NOUN", "case": "Gen"}), ("", False, {"mood": "Part", "case": "Gen"}), near="next")),
            ("Every aorist participle of λαμβάνω", _q("grc", ("λαμβάνω", False, {"tense": "aorist", "mood": "Part"}))),
            ("Forms that end in -έβαλε, whatever is in front", _q("grc", ("*έβαλε", True, {})))),
    "la": (("ut with a subjunctive within ten words", _q("la", ("ut", False, {}), ("", False, SUB), words=10)),
           ("cum with an imperfect subjunctive after it, within ten words",
            _q("la", ("cum", False, {}), ("", False, {**SUB, "tense": "imperfect"}), words=10, ordered=True)),
           ("Ablative absolutes: a noun and a participle, both ablative, side by side",
            _q("la", ("", False, {"pos": "NOUN", **ABL}), ("", False, {"mood": "Part", **ABL}), near="next")),
           ("res publica, in any case", _q("la", ("res", False, {}), ("publicus", False, {}), near="next")),
           ("Superlatives in -issimus", _q("la", ("*issimus", True, {})))),
}


class PartRow(tk.Frame):
    """One of the words of the search: what's typed, whether every form of it counts, and its parse (`asked`)."""

    def __init__(self, tab: SearchTab, n: int):
        s = tab.s
        super().__init__(tab.parts_box, bg=SURFACE, padx=int(12 * s), pady=int(8 * s))
        self.tab, self.n = tab, n
        self.exact, self.asked = False, {}
        self.columnconfigure(1, weight=1)
        tk.Label(self, text=str(n + 1), bg=SURFACE, fg=MUTED, font=ui_semibold(12), width=2, anchor="w"
                 ).grid(row=0, column=0, sticky="w")
        flow = self.flow = Flow(self, gap=int(8 * s))
        flow.grid(row=0, column=1, sticky="ew")
        box = self.box = entry(flow, width=20)
        box.config(font=(tab.family, 13), bg=BG)
        placeholder(box, HINT)
        box.bind("<Return>", lambda e: tab.search())
        small = {"font": F_SMALL, "padx": int(9 * s), "pady": int(5 * s)}
        self.every = Chip(flow, "Every form", lambda: self.set_exact(False), SURFACE, **small)
        self.just = Chip(flow, "As it's typed", lambda: self.set_exact(True), SURFACE, **small)
        self.parse_btn = FlatButton(flow, "", self.choose_parse, **small)
        self.off_btn = FlatButton(flow, "Remove", lambda: tab.remove_part(self.n), kind="ghost", **small)
        self.show_state()

    def show_state(self):
        """Show what's chosen."""
        self.every.set(not self.exact)
        self.just.set(self.exact)
        said = describe_asked(self.asked, self.tab.lang)
        self.parse_btn.config(text=f"{said}  ▾" if said else "Any parse  ▾")
        self.flow.show(self.box, self.every, self.just, self.parse_btn, *([self.off_btn] if self.tab.count > 1 else []))

    def set_exact(self, exact: bool):
        """Look for just the form that's typed, or for every form of the word."""
        self.exact = exact
        self.show_state()

    def choose_parse(self):
        """Open the window for choosing its parse."""
        def done(asked):
            self.asked = asked
            self.show_state()
        ParseWindow(self.tab.app, self.tab.mgr.top, self.tab.lang, self.asked, done)

    def part(self) -> Part:
        """What it says now."""
        return Part(typed(self.box), self.exact and bool(typed(self.box)), tuple(self.asked.items()))

    def fill(self, part: Part):
        """Say this."""
        retype(self.box, part.text)
        self.exact, self.asked = part.exact, dict(part.asked)
        self.show_state()


class SearchTab:
    """The tab. `rows` are its words, of which the first `count` are shown."""

    def __init__(self, page: LibraryPage, parent: tk.Frame):
        self.page, self.mgr, self.app = page, page.mgr, page.app
        s = self.s = page.s
        self.family = greek_family(self.app.root)
        self.lang, self.count = self.app.store.languages()[0], 2
        self.near, self.ordered = "within", False
        self.scopes: list[tuple[str, str]] = [ALL]          # what the box "in" offers, in its order
        self.scope = ALL
        self._drawn, self._begun = None, False

        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.scroller = Scroller(f)
        self.scroller.grid(row=0, column=0, sticky="nsew")
        body = self.scroller.body
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        bar = self.bar = Flow(body)
        bar.pack(fill="x")
        self.lang_chips = {lang: Chip(bar, name, lambda lang=lang: self.choose_lang(lang), BG, **small)
                           for lang, name in LANG_NAMES.items()}
        wrapped(body, "Find up to three words near each other in your texts. Each can be a word in all its forms, a form just "
                      "as it's typed (* stands for any letters: *έβαλε), or any word with the parse you choose.",
                fg=TEXT_DIM, font=F_UI).pack(fill="x", pady=(int(4 * s), int(8 * s)))
        self.parts_box = tk.Frame(body, bg=BG)
        self.parts_box.pack(fill="x")
        self.rows = [PartRow(self, n) for n in range(MOST)]

        how = self.how = Flow(body)
        how.pack(fill="x", pady=(int(8 * s), 0))
        self.add_btn = FlatButton(how, "+ Another word", self.add_part, kind="ghost", **small)
        self.near_chips = {k: Chip(how, name, lambda k=k: self.choose_near(k), BG, **small) for k, name in NEAR}
        self.words = entry(how, width=3)
        self.words.config(justify="center")
        self.words.insert(0, "10")
        self.words.bind("<FocusIn>", lambda e: self.choose_near("within"), add="+")
        self.words.bind("<Return>", lambda e: self.search())
        self.words_lbl = tk.Label(how, text="words", bg=BG, fg=MUTED, font=F_SMALL, pady=int(5 * s))
        self.order_chip = Chip(how, "In this order", self.toggle_order, BG, **small)

        go = self.go = Flow(body)
        go.pack(fill="x", pady=(int(10 * s), 0))
        self.in_lbl = tk.Label(go, text="In", bg=BG, fg=MUTED, font=F_UI, pady=int(6 * s))
        self.combo = ttk.Combobox(go, state="readonly", width=36, font=F_UI)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self._scope_chosen())
        self.search_btn = FlatButton(go, "Search", self.search, kind="primary")
        self.save_btn = FlatButton(go, "Save this search…", self.save, kind="ghost")
        self.clear_btn = FlatButton(go, "Start again", self.clear, kind="ghost")
        go.show(self.in_lbl, self.combo, self.search_btn, self.save_btn, self.clear_btn)
        self.status = wrapped(body, fg=WARN, font=F_SMALL)
        self.status.pack(fill="x", pady=(int(4 * s), 0))
        self.lists = tk.Frame(body, bg=BG)
        self.lists.pack(fill="x", pady=(int(8 * s), int(10 * s)))

    # ------------------------------------------------------------ what's shown
    def refresh(self):
        """Called when the tab is shown, and when your texts change."""
        langs = self.app.store.languages()
        if not self._begun:                                 # as you left it
            self._begun = True
            last = search.from_text(self.app.store.setting("search_query"))
            if last and last.lang in langs:
                self.fill(last)
                return
        lang = self.lang if self.lang in langs else langs[0]
        if lang != self.lang:
            self.lang, self.scope = lang, ALL
        for code, chip in self.lang_chips.items():
            chip.set(code == lang)
        self.bar.show(*([self.lang_chips[x] for x in langs] if len(langs) > 1 else []))
        self._show_scopes()
        self._show_rows()
        self._show_lists()

    def choose_lang(self, lang: str):
        """Search another language's texts. The words are kept, but not what's asked of their parses."""
        if lang != self.lang:
            self.lang, self.scope = lang, ALL
            for row in self.rows:
                row.asked = {}
        self.status.config(text="")
        self.refresh()

    def _show_rows(self):
        for row in self.rows:
            if row.n < self.count:
                row.pack(fill="x", pady=(0, int(6 * self.s)))
            else:
                row.pack_forget()
            row.show_state()
        for k, chip in self.near_chips.items():
            chip.set(k == self.near)
        self.order_chip.set(self.ordered)
        near = [self.near_chips["next"], self.near_chips["within"], self.words, self.words_lbl, self.near_chips["sentence"],
                self.order_chip] if self.count > 1 else []
        self.how.show(*near, *([self.add_btn] if self.count < MOST else []))

    def _show_scopes(self):
        """What the box "in" offers: all your texts of the language, the authors, your categories, and each text."""
        lib = self.app.library
        works = [w for w in lib.works() if lang_of_urn(w["urn"]) == self.lang]
        its = [(ALL, f"all your {LANGUAGES[self.lang].name} texts")]
        authors = {w["author"]: work_names(w)[0] for w in works if w["author"]}
        its += [(("author", a), f"by {name}") for a, name in sorted(authors.items(), key=lambda x: sort_key(x[1]))]
        its += [(("category", str(c["id"])), f"{'    ' * depth}category: {c['name']}") for c, depth in lib.category_tree()]
        its += [(("text", w["urn"]), ", ".join(filter(None, work_names(w)))) for w in works]
        self.scopes = [scope for scope, _ in its]
        if self.scope not in self.scopes:
            self.scope = ALL
        self.combo.config(values=[name for _, name in its])
        self.combo.current(self.scopes.index(self.scope))

    def _scope_chosen(self):
        self.scope = self.scopes[self.combo.current()]
        self.combo.selection_clear()

    def _show_lists(self):
        """The searches you've saved, and some to try."""
        s, saved = self.s, self.app.store.searches()
        now = self.lang, [tuple(r) for r in saved]
        if now == self._drawn:
            return
        self._drawn = now
        for w in self.lists.winfo_children():
            w.destroy()

        def heading(text):
            tk.Label(self.lists, text=text, bg=BG, fg=MUTED, font=F_SMALL_BOLD, anchor="w"
                     ).pack(fill="x", pady=(int(12 * s), int(2 * s)))

        def line(name, q, said="", forget=None):
            row = tk.Frame(self.lists, bg=BG)
            row.pack(fill="x")
            row.columnconfigure(0, weight=1)
            lbl = wrapped(row, name, fg=ACCENT_HI, font=F_UI, cursor="hand2", pady=int(3 * s))
            lbl.grid(row=0, column=0, sticky="ew")
            for event, fg in (("<Enter>", TEXT), ("<Leave>", ACCENT_HI)):
                lbl.bind(event, lambda e, fg=fg: e.widget.config(fg=fg))
            lbl.bind("<ButtonRelease-1>", lambda e: self.run(q))
            if said and said != name:
                wrapped(row, said, fg=MUTED, font=F_SMALL).grid(row=1, column=0, sticky="ew")
            if forget:
                FlatButton(row, "Forget", forget, kind="ghost", font=F_SMALL, padx=int(8 * s), pady=int(2 * s)
                           ).grid(row=0, column=1, sticky="ne")

        its = [(r, q) for r in saved if (q := search.from_text(r["query"]))]
        if its:
            heading("YOUR SEARCHES")
            for r, q in its:
                line(r["name"], q, f"{LANG_NAMES[q.lang]} · {q.said()}", lambda i=r["id"]: self.forget(i))
        heading("SOME TO TRY")
        for name, q in EXAMPLES[self.lang]:
            line(name, q)

    # ------------------------------------------------------------ what can be done
    def focus_search(self):
        """Put the cursor in the box for the first word (Ctrl+F)."""
        self.rows[0].box.focus_set()

    def add_part(self):
        """One more word."""
        self.count = min(MOST, self.count + 1)
        self._show_rows()
        self.rows[self.count - 1].box.focus_set()

    def remove_part(self, n: int):
        """One word fewer: this one goes, and the ones after it move up."""
        parts = [r.part() for r in self.rows]
        del parts[n]
        self.count -= 1
        for row, part in zip(self.rows, parts + [Part()]):
            row.fill(part)
        self._show_rows()

    def choose_near(self, near: str):
        """How near the words have to be."""
        if near != self.near:
            self.near = near
            self._show_rows()

    def toggle_order(self):
        """Whether they have to come in the order they're in here."""
        self.ordered = not self.ordered
        self._show_rows()

    def clear(self):
        """Start with nothing asked for."""
        self.fill(Query(self.lang, (Part(), Part())))
        self.app.store.set_setting("search_query", "")
        self.rows[0].box.focus_set()

    def query(self) -> Query | None:
        """The search as it is now. None, with a word about what's missing, if there's nothing to look for."""
        parts = tuple(p for p in (r.part() for r in self.rows[:self.count]) if p.text or p.asked)
        self.status.config(text="")
        if not parts:
            self.status.config(text="Type a word, or choose a parse, to look for.")
            return None
        if any(p.exact and not p.text.replace("*", "") for p in parts):
            self.status.config(text="* needs some letters beside it.")
            return None
        if any("*" in p.text and not p.exact for p in parts):       # they can only have meant the letters
            parts = tuple(p._replace(exact="*" in p.text or p.exact) for p in parts)
        words = self.words.get().strip()
        n = min(search.FURTHEST, int(words)) if words.isdecimal() and int(words) else 10
        if self.near == "within" and str(n) != words:
            self.words.delete(0, "end")
            self.words.insert(0, str(n))
        return Query(self.lang, parts, self.near, n, self.ordered, self.scope)

    def fill(self, q: Query):
        """Show a search."""
        self.lang, self.near, self.ordered, self.scope = q.lang, q.near, q.ordered, q.scope
        self.count = max(1, len(q.parts))
        self.words.delete(0, "end")
        self.words.insert(0, str(q.words))
        for i, row in enumerate(self.rows):
            row.fill(q.parts[i] if i < len(q.parts) else Part())
        self.status.config(text="")
        self.refresh()

    def run(self, q: Query):
        """Show a search and look for it."""
        self.fill(q)
        return self.search()

    def search(self):
        """Look for it, in a window of its own."""
        q = self.query()
        if q is None:
            return None
        self.app.store.set_setting("search_query", q.text())
        return PlacesWindow.show(self.app, SearchResults(self.app, q, self.scope_name()), self.mgr.top)

    def scope_name(self) -> str:
        """Where it's looking, as the box "in" has it."""
        return self.combo.get().strip()

    def save(self):
        """Save the search as it is now, by a name."""
        q = self.query()
        if q is None:
            return
        name = ask_text(self.app, self.mgr.top, "Save this search", "Name", q.said())
        if name:
            self.app.store.save_search(name, q.text())
            self._show_lists()

    def forget(self, search_id: int):
        """Take one of your searches off the list."""
        self.app.store.delete_search(search_id)
        self._show_lists()
