"""Places in your texts, each shown in its sentence with the words in [brackets]:
  CardWord      Cards page → Find in texts: every place a card's word is (concordance.py)
  TopicWords    Grammars page: every word a section of a grammar is about (grammar/links.py)
  QuotedPlaces  Grammars page: the passages of your texts a section quotes
  SearchResults  Library page → Search: words near each other (texts/search.py)

Double-click a sentence (or press Enter) to open the text in the reader at that word;
Ctrl+C copies the sentences you've selected, and right-click has more ways to copy. The
search runs in the background, so the window never waits for it; all your texts at once
list the first concordance.LIMIT sentences, and choosing one text lists all of its own.
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk

from scriptorium.core.vocab import parse_unit
from scriptorium.grammar import links as grammar_links
from scriptorium.lang.languages import LANGUAGES, lang_of
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts import concordance, search
from scriptorium.texts.library import work_names
from scriptorium.texts.search import Part, Query, in_scope
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.platform import CTRL, bind_right_click, bind_shortcut
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, F_UI, LINE, MUTED, ON_ACCENT, SURFACE, TEXT, TEXT_DIM,
                                  FlatButton, greek_family, menu, ui_font, ui_semibold)

LEAD = 70                   # letters of a long sentence the list shows before the word
HINT = f"Double-click a sentence to read it in its place  ·  {CTRL}+C copies  ·  right-click for more"


def plural(n: int, word: str) -> str:
    """"1 place", "1,204 places"."""
    return f"{n:,} {word}{'' if n == 1 else 's'}"


class CardWord:
    """What the window shows: where a card's word is.

    Each kind has the same: key (a window each), heading and note (at the top), greek (the
    heading is in Greek or Latin), none (when there's nothing), and job(), which gives what
    to call in the background for the places."""
    greek = True

    def __init__(self, app, unit: str):
        self.app, self.key, lib = app, unit, app.library
        key, self.form = parse_unit(unit)
        lid = lib.lemma_keys().get(key) if lib.available else None
        self.lemma = lib.lemmas()[lid][0] if lid is not None else key
        self.title = f"{self.lemma} in your texts"
        self.heading = self.form or self.lemma
        self.note = f"just this form of {self.lemma}" if self.form else "every form of the word"
        self.none = f"{self.heading} isn't in any of your texts."

    def of(self) -> dict | None:
        """What a graph's node is of that shows the same; None if there's none."""
        return NODES["search"].of(Query(lang_of(self.lemma), (Part(self.form or self.lemma, bool(self.form)),)))

    def job(self, urns, limit, stop):
        """What to call in the background to find the word. Everything it needs from the app is read now, as
        databases can't be shared between threads."""
        v, lib = self.app.vocab, self.app.library
        v.refresh()
        args = dict(path=lib.path, unit=self.key, lemmas=lib.lemmas(), morphs=lib.morphs(), fixes=dict(v.fixes),
                    fixes_here=dict(v.fixes_here), urns=urns, limit=limit, stop=stop)
        return lambda: concordance.search(**args)


class TopicWords:
    """The words a section of a grammar is about: every optative with ἄν."""
    greek, form = False, None

    def __init__(self, app, search: "grammar_links.Search"):
        self.app, self.search, self.key = app, search, search.key()
        self.heading = search.title[:1].upper() + search.title[1:]
        self.title = f"{self.heading} in your texts"
        lang = grammar_links.grammar_rules.LANG[search.book]
        self.note = f"{grammar_links.BOOK_NAME[search.book]} {search.number}"
        if LANGUAGES[lang].many_forms and not search.topic.by_word and not search.entry.loose:
            self.note += "  ·  without words that could also be another form"
        self.none = "None of your texts has any."

    def of(self) -> dict | None:
        """See CardWord.of()."""
        return NODES["examples"].of(self.search)

    def job(self, urns, limit, stop):
        """What to call in the background to find the words; see CardWord.job()."""
        lib = self.app.library
        lang = grammar_links.grammar_rules.LANG[self.search.book]
        parsed = self.app.vocab.parsed(lang)
        data, lemmas, morphs, path = self.app.dir, lib.lemmas(), lib.morphs(), lib.path
        return lambda: grammar_links.find(path, self.search, grammar_links.morph_for(lang, data), lemmas, morphs, urns,
                                          limit, stop, parsed)


class QuotedPlaces:
    """The passages of your texts that a section of a grammar quotes."""
    greek, form = False, None

    def __init__(self, app, book: str, ord_: int, cites: list, label: str):
        self.app, self.book, self.cites = app, book, cites
        self.key = ("quoted", book, ord_)
        self.heading = f"Quoted in {label}"
        self.title = f"{self.heading}: your texts"
        self.note = ""
        self.none = "The passages quoted weren't found in your texts."

    def of(self) -> dict | None:
        """See CardWord.of()."""
        return None

    def job(self, urns, limit, stop):
        """What to call in the background to find the passages; see CardWord.job()."""
        path, lang = self.app.library.path, grammar_links.grammar_rules.LANG[self.book]
        return lambda: grammar_links.quoted(path, self.cites, lang, urns, limit, stop)


class SearchResults:
    """What a search on the Library page's Search tab finds. where: the texts it looks in, in words."""
    greek, form = False, None

    def __init__(self, app, query: Query, where: str):
        self.app, self.query, self.key = app, query, ("search", query)
        self.heading = query.said()
        self.title = f"{self.heading}: your texts"
        self.note = f"in {where}" if query.scope[0] else ""
        self.nothing = self.none = "None of the texts searched has that."

    def of(self) -> dict | None:
        """See CardWord.of()."""
        return NODES["search"].of(self.query)

    def job(self, urns, limit, stop):
        """What to call in the background for the search; see CardWord.job()."""
        q, lib, self.none = self.query, self.app.library, self.nothing
        parsed, path = self.app.vocab.parsed(q.lang), lib.path
        urns = urns or in_scope(lib, q.scope)

        def look():
            try:
                yield from search.find(path, q, parsed, urns, limit, stop)
            except search.Unknown as e:
                self.none = (f"None of your {LANGUAGES[q.lang].name} texts has the word {e}. To look for part of a word, "
                             f"put * for the rest: {e}*")
        return look


class PlacesWindow:
    """The window itself, for any of these. There's one for each thing looked for: asking again brings it
    forward."""
    _open: dict = {}                            # what it shows (its key) -> its window

    @classmethod
    def show(cls, app, what, parent=None) -> "PlacesWindow":
        """what: a card's word ("L:λογοσ"), TopicWords, QuotedPlaces or SearchResults"""
        source = CardWord(app, what) if isinstance(what, str) else what
        w = cls._open.get(source.key)
        if w is not None and w.top.winfo_exists():
            w.top.deiconify()
            bring_forward(w.top, w.tree)
            return w
        w = cls._open[source.key] = cls(app, source, parent)
        return w

    def __init__(self, app, source, parent=None):
        self.app, self.source, self.lib = app, source, app.library
        s = self.s = app.scale
        self.names: dict[str, str] = {}
        self.counts: dict[str, int] = {}        # urn -> how often the word is there
        self.found: list[str] = []              # the texts it's in, in order
        self.cache: dict[str | None, tuple[list, bool]] = {}    # finished searches: (places, more)
        self.places: list[concordance.Place] = []
        self.scope: str | None = None           # the text shown, None for all of them
        self.q: queue.Queue | None = None
        self.stop: threading.Event | None = None
        self.running = self.more = False
        self.error = ""
        self.stamp = None
        self._note_job = self._poll_job = None

        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title(source.title)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(1, weight=1)
        top.minsize(int(640 * s), int(420 * s))
        fam = self.family = greek_family(app.root)
        pad = int(18 * s)

        head = tk.Frame(top, bg=BG, padx=pad, pady=int(12 * s))
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        line = tk.Frame(head, bg=BG)
        line.grid(row=0, column=0, sticky="w")
        self.word_lbl = tk.Label(line, text=source.heading, bg=BG, fg=TEXT,
                                 font=(fam, 18, "bold") if source.greek else ui_semibold(14))
        self.word_lbl.pack(side="left")
        tk.Label(line, text=source.note, bg=BG, fg=MUTED, font=F_UI if source.greek else F_SMALL
                 ).pack(side="left", padx=(12, 0), pady=(6, 0))
        self.count_lbl = tk.Label(head, bg=BG, fg=TEXT_DIM, font=F_UI, anchor="w", justify="left")
        self.count_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))
        pick = tk.Frame(head, bg=BG)
        pick.grid(row=0, column=1, rowspan=2, sticky="e")
        tk.Label(pick, text="Text", bg=BG, fg=MUTED, font=F_SMALL).pack(side="left", padx=(0, 6))
        self.combo = ttk.Combobox(pick, state="disabled", width=38, font=F_UI)
        self.combo.pack(side="left")
        self.combo.bind("<<ComboboxSelected>>", self._scope_chosen)

        st = ttk.Style(top)
        st.configure("Places.Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                     rowheight=int(30 * s), font=(fam, 12), borderwidth=0)
        st.map("Places.Treeview", background=[("selected", ACCENT)], foreground=[("selected", ON_ACCENT)])
        st.layout("Places.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        box = tk.Frame(top, bg=SURFACE)
        box.grid(row=1, column=0, sticky="nsew", padx=pad)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(box, columns=("where", "sentence"), show="headings",
                                     selectmode="extended", style="Places.Treeview")
        t.heading("where", text="Where", anchor="w")
        t.heading("sentence", text="Sentence", anchor="w")
        t.column("where", width=int(320 * s), minwidth=int(120 * s), stretch=False, anchor="w")
        t.column("sentence", width=int(700 * s), minwidth=int(200 * s), stretch=True, anchor="w")
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(box, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        self.empty = tk.Label(box, bg=SURFACE, fg=MUTED, font=ui_font(10, "italic"))
        t.bind("<<TreeviewSelect>>", lambda e: self._preview())
        t.bind("<Double-1>", self._double)
        t.bind("<Return>", lambda e: self.open_selected())
        bind_shortcut(t, "<Control-c>", lambda e: (self.copy(), "break")[1])
        keys.bind(t, "every.all", lambda e: (t.selection_set(t.get_children()), "break")[1])
        bind_right_click(t, self._right_click)

        pv = tk.Frame(top, bg=SURFACE, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE)
        pv.grid(row=2, column=0, sticky="ew", padx=pad, pady=(int(10 * s), 0))
        self.preview = tk.Text(pv, height=4, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", bd=0,
                               font=(fam, 13), padx=int(12 * s), pady=int(8 * s), highlightthickness=0,
                               cursor="arrow", insertwidth=0, selectbackground=ACCENT,
                               selectforeground=ON_ACCENT, spacing1=2, spacing2=2)
        self.preview.pack(fill="x")
        self.preview.tag_configure("w", foreground=ACCENT_HI, font=(fam, 13, "bold"))
        self.preview.tag_configure("where", foreground=MUTED, font=F_SMALL, spacing1=int(6 * s))
        self.preview.configure(state="disabled")

        bar = tk.Frame(top, bg=BG, padx=pad, pady=int(12 * s))
        bar.grid(row=3, column=0, sticky="ew")
        FlatButton(bar, "Open in the reader", self.open_selected, kind="primary", font=F_SMALL, pady=4
                   ).pack(side="left")
        FlatButton(bar, "Copy", self.copy, font=F_SMALL, pady=4).pack(side="left", padx=(8, 0))
        if isinstance(source, CardWord):
            FlatButton(bar, "Word profile", self.word_profile, font=F_SMALL, pady=4).pack(side="left", padx=(8, 0))
        if source.of() is not None:
            send_button(bar, app, source.of, font=F_SMALL, pady=4).pack(side="left", padx=(8, 0))
        self.note = tk.Label(bar, text=HINT, bg=BG, fg=MUTED, font=F_SMALL)
        self.note.pack(side="right")

        top.bind("<Escape>", lambda e: self.close())
        keys.bind(top, "every.close", lambda e: self.close())
        place_center(top, int(1120 * s), int(680 * s), parent)
        style_window(top)
        bring_forward(top, t)
        self._preview()
        if not self.lib.available:
            self.count_lbl.config(text="There are no texts to look in yet: import one on the Library page.")
            self._empty("No texts yet.")
            return
        self.search(None)

    def word_profile(self):
        """Open the profile of a card's word: who uses it, in which forms and with which words."""
        from scriptorium.ui.word_profile import WordProfile         # (which opens this window for its places)
        return WordProfile.show(self.app, self.source.lemma, parse_unit(self.source.key)[0], self.top)

    # ------------------------------------------------------------ searching
    def search(self, urn: str | None):
        """List the sentences of one text (urn), or of all of them (None)."""
        if self.stop is not None:
            self.stop.set()
        if self.stamp != self.lib.stamp:            # a text was imported or removed: start afresh
            self.stamp = self.lib.stamp
            self.cache, self.counts, self.found = {}, {}, []
            self.names = {w["urn"]: ", ".join(x for x in work_names(w) if x) for w in self.lib.works()}
        self.scope = urn
        self.tree.delete(*self.tree.get_children())
        self.places, self.error = [], ""
        self._preview()
        if urn in self.cache:
            places, self.more = self.cache[urn]
            self._add(places)
            self._finished()
            return
        self.running, self.more = True, False
        self.combo.config(state="disabled")
        self._summary()
        self._empty("")
        self.stop, q = threading.Event(), queue.Queue()
        job = self.source.job(None if urn is None else [urn], concordance.LIMIT if urn is None else None, self.stop)
        self.q = q
        threading.Thread(target=self._work, args=(q, job), name="word search", daemon=True).start()
        self._poll_job = self.top.after(30, lambda: self._poll(q))

    @staticmethod
    def _work(q: queue.Queue, job):
        try:
            for ev in job():
                q.put(ev)
        except Exception as e:  # noqa: BLE001 — told in the window, not lost
            q.put(("error", f"{type(e).__name__}: {e}"))
        q.put(("done",))

    def _poll(self, q: queue.Queue):
        if q is not self.q or not self.top.winfo_exists():
            return                                  # a search given up for another one
        new, done = [], False
        try:
            for _ in range(400):                    # a few at a time: the window keeps answering
                ev = q.get_nowait()
                if ev[0] == "place":
                    new.append(ev[1])
                elif ev[0] == "work":
                    if self.scope is None:
                        self.counts[ev[1]] = ev[2]
                        self.found.append(ev[1])
                    else:
                        self.counts.setdefault(ev[1], ev[2])
                elif ev[0] == "more":
                    self.more = True
                elif ev[0] == "error":
                    self.error = ev[1]
                elif ev[0] == "done":
                    done = True
                    break
        except queue.Empty:
            pass
        self._add(new)
        if done:
            self.running = False
            if not self.error:
                self.cache[self.scope] = (list(self.places), self.more)
            self._finished()
            return
        self._summary()
        self._poll_job = self.top.after(40, lambda: self._poll(q))

    def _finished(self):
        if self.scope is None:
            total = sum(self.counts.values())
            self.combo.config(values=[f"All texts ({total:,})"] + [
                f"{self.names.get(u, u)} ({self.counts[u]:,})" for u in self.found])
        self.combo.current(0 if self.scope is None else self.found.index(self.scope) + 1
                           if self.scope in self.found else 0)
        self.combo.config(state="readonly" if self.found else "disabled")
        self._summary()
        if not self.places:
            self._empty("Something went wrong while searching." if self.error else "Not found in your texts.")
        children = self.tree.get_children()
        if children and not self.tree.selection():
            self.tree.selection_set(children[0])
            self.tree.focus(children[0])

    def _summary(self):
        if self.running:
            text = f"Searching your texts…  {plural(len(self.places), 'sentence')} so far"
        elif self.error:
            text = f"The search stopped: {self.error}"
        elif self.scope is None:
            total = sum(self.counts.values())
            if not total:
                text = self.source.none
            else:
                text = f"{plural(total, 'place')} in {plural(len(self.found), 'text')}"
                if self.more:
                    text += (f"  ·  the first {len(self.places):,} sentences are listed: choose a text "
                             "to see all of its own")
        else:
            text = f"{plural(self.counts.get(self.scope, 0), 'place')} in {self.names.get(self.scope, self.scope)}"
        self.count_lbl.config(text=text)

    def _scope_chosen(self, _=None):
        i = self.combo.current()
        urn = None if i <= 0 else self.found[i - 1]
        if urn != self.scope:
            self.search(urn)

    # ------------------------------------------------------------ the list
    def _add(self, places):
        for p in places:
            if self.source.form and len(self.places) == 0 and self.scope is None:
                self.word_lbl.config(text=p.form)            # the form as it's written
            i = len(self.places)
            self.places.append(p)
            self.tree.insert("", "end", iid=str(i), values=(self.where(p), self.row_text(p)))
        if self.places:
            self._empty(None)

    def where(self, p) -> str:
        """Where a place is, in words: the text's name and the citation."""
        return f"{self.names.get(p.urn, p.urn)} {p.cite}".strip()

    @staticmethod
    def row_text(p) -> str:
        """The sentence as one line, starting near the word if it's far in."""
        t = p.text().replace("\n", " ").replace("\t", " ")
        at = p.words[0][0] if p.words else 0
        if at > LEAD:
            cut = at - LEAD
            space = t.find(" ", cut, cut + 15)
            t = "…" + t[(space + 1 if space >= 0 else cut):]
        return t

    def _empty(self, msg: str | None):
        if msg:
            self.empty.config(text=msg)
            self.empty.place(relx=0.5, rely=0.4, anchor="center")
        else:
            self.empty.place_forget()

    def selected(self) -> list:
        """The places chosen in the list, in its order."""
        return [self.places[int(i)] for i in sorted(self.tree.selection(), key=int)]

    def _preview(self):
        sel = self.selected() if self.places else []
        pv = self.preview
        pv.configure(state="normal")
        pv.delete("1.0", "end")
        if sel:
            p = sel[0]
            text, at = p.sentence, 0
            for s0, e0 in sorted(p.words):
                pv.insert("end", text[at:s0])
                pv.insert("end", f"[{text[s0:e0]}]", ("w",))
                at = e0
            pv.insert("end", text[at:])
            pv.insert("end", "\n" + self.where(p), ("where",))
        pv.configure(state="disabled")

    # ------------------------------------------------------------ doing things
    def _double(self, e):
        if self.tree.identify_region(e.x, e.y) == "cell":
            row = self.tree.identify_row(e.y)
            if row:
                self.open(self.places[int(row)])
        return "break"

    def open_selected(self):
        """Open the first of the chosen places in the reader."""
        sel = self.selected()
        if sel:
            self.open(sel[0])

    def open(self, p):
        """The text in the reader, turned to the word and with it selected."""
        if self.stamp != self.lib.stamp or self.lib.work(p.urn) is None:
            self.flash("Your library has changed since this search: searching again…")
            self.stamp = None
            self.search(None)
            return
        r = self.app.open_reader(p.urn)
        if r is not None:
            r.go_to(p.pidx, p.start)

    def copy(self, how: str = "shown"):
        """The selected sentences, one a line: as shown, "plain" (no brackets) or "cited"
        (with where each is from)."""
        sel = self.selected()
        if not sel:
            return
        lines = []
        for p in sel:
            t = p.text(brackets=how != "plain")
            lines.append(f"{t} — {self.where(p)}" if how == "cited" else t)
        self.top.clipboard_clear()
        self.top.clipboard_append("\n".join(lines))
        self.flash("Copied." if len(sel) == 1 else f"Copied {len(sel)} sentences.")

    def flash(self, text: str):
        """Say something at the bottom for a moment, in place of the hint."""
        self.note.config(text=text, fg=TEXT)
        if self._note_job:
            self.top.after_cancel(self._note_job)
        self._note_job = self.top.after(2500, lambda: self.note.winfo_exists() and self.note.config(
            text=HINT, fg=MUTED))

    def _right_click(self, e):
        row = self.tree.identify_row(e.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
            self.tree.focus(row)
        n = len(self.tree.selection())
        m = menu(self.top)
        what = "sentence" if n == 1 else f"{n} sentences"
        m.add_command(label=f"Copy {what}", command=self.copy)
        m.add_command(label=f"Copy {what} without brackets", command=lambda: self.copy("plain"))
        m.add_command(label=f"Copy {what} with where {'it is' if n == 1 else 'each is'} from",
                      command=lambda: self.copy("cited"))
        m.add_separator()
        m.add_command(label="Open in the reader", command=self.open_selected)
        m.tk_popup(e.x_root, e.y_root)

    def close(self):
        """Close the window and stop its search."""
        if self.stop is not None:
            self.stop.set()
        self.q = None
        for job in (self._poll_job, self._note_job):
            if job:
                self.top.after_cancel(job)
        if self._open.get(self.source.key) is self:
            self._open.pop(self.source.key, None)
        self.top.destroy()
