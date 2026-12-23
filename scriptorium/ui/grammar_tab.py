"""The reader's Grammar tab: what Smyth, or Allen and Greenough, has on the word you clicked.

Beside the dictionaries in the side panel. A word's page lists, surest first:
  - sections that quote this very passage
  - sections on the word itself (ἄν, ὥστε, a verb that takes the genitive), and on the
    preposition it goes with
  - sections on its form: "The genitive", with the uses a grammar distinguishes. Which one a
    word is isn't claimed; where something in the sentence points to one, it's marked ●
  - its place in the grammar's list of verbs
Click one to read it here. With no word chosen the tab lists what the grammar quotes from
the page you're on. grammar/links.py does the finding; this only shows it.
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk

from scriptorium.grammar import links as grammar_links
from scriptorium.lang.languages import match_key
from scriptorium.texts import citations
from scriptorium.ui.bookview import LinkText, WordPopup, grammar_styles, write_section
from scriptorium.ui.theme import ACCENT_HI, F_SMALL, GOLD, MUTED, SURFACE, TEXT, FlatButton, ui_font, ui_semibold

SHOWN = 6               # sections listed under a topic before "all of them"
MOST = 12               # sections shown at once


class GrammarTab:
    """The Grammar tab in the side panel (WordPanel). The page for a word, or a section opened from it, is in
    `lt`."""

    def __init__(self, reader, parent):
        self.r = reader
        self.book_id = grammar_links.BOOK_FOR[reader.lang]
        self.name = grammar_links.BOOK_NAME[self.book_id]
        self.short = grammar_links.BOOK_SHORT[self.book_id]
        self.info: dict | None = None               # the word shown
        self.found: list = []                       # its topics
        self.open_topics: set[int] = set()          # those listed in full
        self.trail: list[tuple] = []                # sections opened from the word's page, the last one shown
        self.links: dict[str, object] = {}
        self.quotes: list | None = None             # where the book quotes this text; None until it's known
        self.text: citations.Text | None = None
        self._words: grammar_links.Words | None = None
        self._looking = False
        self._q: queue.Queue = queue.Queue()
        self.popup: WordPopup | None = None
        s = self.s = reader.s

        f = self.frame = tk.Frame(parent, bg=SURFACE, padx=int(8 * s))
        f.rowconfigure(1, weight=1)
        f.columnconfigure(0, weight=1)
        bar = self.bar = tk.Frame(f, bg=SURFACE)
        bar.grid(row=0, column=0, sticky="ew", pady=(int(6 * s), 0))
        FlatButton(bar, "‹ Back", self.back, kind="ghost", font=F_SMALL, padx=8, pady=3).pack(side="left")
        FlatButton(bar, "Open on the Grammars page", self.open_page, kind="ghost", font=F_SMALL, padx=8, pady=3
                   ).pack(side="right")
        lt = self.lt = LinkText(f, grammar_styles(reader.family, s, 1), s, bg=SURFACE, on_word=self._word,
                                on_ref=self._ref, padx=10, pady=8)
        lt.frame.grid(row=1, column=0, sticky="nsew")
        t = lt.t
        t.tag_configure("topic", font=ui_semibold(10), foreground=TEXT, spacing1=int(10 * s),
                        spacing3=int(3 * s))
        t.tag_configure("maybe", font=ui_font(9), foreground=MUTED)
        t.tag_configure("line", lmargin1=int(16 * s), lmargin2=int(30 * s), spacing3=int(2 * s))
        t.tag_configure("first", spacing1=int(5 * s), spacing3=0)
        t.tag_configure("under", lmargin1=int(30 * s), lmargin2=int(44 * s))
        t.tag_configure("here", foreground=GOLD)
        t.tag_configure("note", font=ui_font(9), foreground=MUTED, spacing1=int(4 * s))
        t.tag_configure("printed", font=(reader.family, 12), foreground=TEXT)
        t.tag_configure("go", foreground=ACCENT_HI)
        t.tag_raise("hit")
        t.tag_raise("flash")
        t.tag_raise("sel")
        for ev in ("<MouseWheel>", "<ButtonPress-1>"):
            t.bind(ev, lambda e: self._close_popup(), add="+")

    # ------------------------------------------------------------ the grammar and the text
    def book(self) -> grammar_links.Book | None:
        """The grammar, if it's set up; its quotations of this text are looked up in the
        background the first time."""
        b = grammar_links.opened(self.r.app.dir, self.book_id)
        if b is not None and self.quotes is None and not self._looking:
            self._looking = True
            r, q = self.r, self._q
            urn, passages, sections = r.urn, r.passages, r.sections

            def work():
                try:
                    text = citations.Text(r.lang, passages, sections)
                    q.put((text, b.quotes(urn, text)))
                except Exception:  # noqa: BLE001 - the rest of the tab still works
                    q.put((None, []))

            threading.Thread(target=work, name="grammar quotations", daemon=True).start()
            self._poll(q)
        return b

    def new_text(self):
        """It's beside another text now, or the same one read again: forget what was found in the last."""
        self.quotes = self.text = self._words = None
        self._looking, self._q = False, queue.Queue()

    def _poll(self, q: queue.Queue):
        if q is not self._q or not self.frame.winfo_exists():
            return
        try:
            self.text, self.quotes = q.get_nowait()
        except queue.Empty:
            self.r.app.root.after(80, lambda: self._poll(q))
            return
        self._looking = False
        if self.showing and not self.trail:
            self._fill(keep=True)

    def cited_text(self) -> citations.Text:
        """This text as the citation finder wants it. Made once, when it's first needed."""
        if self.text is None:
            self.text = citations.Text(self.r.lang, self.r.passages, self.r.sections)
        return self.text

    def changed(self):
        """Your headword fixes may have changed."""
        self._words = None

    def words(self) -> grammar_links.Words:
        """This text's words as the grammar's rules see them, with your headword fixes. Made once, when
        they're first needed."""
        if self._words is None:
            r = self.r
            engine = (r.lib.work(r.urn) or {}).get("engine")
            self._words = grammar_links.Words(
                r.lang, r.passages, r.lemmas, r.morphs, r.lex.part(r.lang).morph,
                grammar_links.fixed_keys(r.urn, r.passages, r.vocab.fixes, r.vocab.fixes_here),
                grammar_links.read_in_context(r.lang, engine))
        return self._words

    def topics(self, info: dict) -> list:
        """What the grammar has on a word of the text."""
        toks = self.r.passages[info["pidx"]][4]
        k = next((k for k, t in enumerate(toks) if t[0] == info["start"] and t[2] is not None), None)
        if k is None or info["pos"] == "X":
            return []
        return grammar_links.topics(self.book_id, self.words(), info["pidx"], k)

    def quoting(self, info: dict) -> list:
        """The grammar's quotations of this text that have the word in them. None until the search for them is
        finished."""
        return [q for q in self.quotes or () if q.covers(info["pidx"], info["start"], info["end"])]

    def pointer(self, info: dict) -> str:
        """For the line under the text: "Smyth § 1814: the optative" """
        b = self.book()
        if b is None:
            return ""
        quoting = self.quoting(info)
        if quoting:
            n = b.n[quoting[0].cite.ord].split(" ")[0]
            return f"quoted in {self.short} § {n}"
        at = grammar_links.pointer(self.topics(info))
        return f"{self.short} {b.number_label(at[1])}: {at[0]}" if at else ""

    # ------------------------------------------------------------ showing
    @property
    def showing(self) -> bool:
        """Whether this is the tab that's showing in the panel."""
        return self.r.panel.side_tab == "grammar"

    def show(self, info: dict | None, keep: bool = False):
        """What there is on a word, or on the page you're on when none is chosen. keep:
        the same word again, so stay in the section being read."""
        same = keep and info is not None and self.info is not None and \
            (info["pidx"], info["start"]) == (self.info["pidx"], self.info["start"])
        self.info = info
        if same and self.trail:
            return
        if not same:
            self.open_topics = set()
        self.trail = []
        self._fill(keep=same)

    def _start(self) -> LinkText:
        self._close_popup()
        self.links = {}
        self.lt.clear()
        if self.trail:
            self.bar.grid()
        else:
            self.bar.grid_remove()
        return self.lt

    def _link(self, text: str, what, *tags):
        target = f"k{len(self.links)}"
        self.links[target] = what
        self.lt.write(text, *tags, "go", "ref", f"R{target}")

    def _fill(self, keep: bool = False):
        b = self.book()
        y = self.lt.t.yview()[0] if keep else 0.0
        lt = self._start()
        if b is None:
            lt.write(f"{self.name}'s grammar isn't set up yet. ", "s_")
            self._link("Download it on the Grammars page", ("setup",), "s_")
            lt.write(".", "s_")
        elif self.info is None:
            self._page_quotes(b)
        else:
            self._about_word(b)
        lt.done()
        lt.t.yview_moveto(y)

    def _section_link(self, b, ord_: int, what: tuple, *tags):
        """§ 1824 Genitive absolute, for one that quotes the text"""
        n = b.n[ord_].split(" ")[0]
        heads = b.headings(ord_)
        self._link(f"§ {n}", what, "s_", "line", *tags)
        self.lt.write(f"  {heads[-1] if heads else ''}", "s_", "line", *tags)

    def _page_quotes(self, b):
        lt, r = self.lt, self.r
        lt.write(f"Quoted in {self.name} from {r.PAGE}\n", "topic")
        here = [q for q in self.quotes or () if r.shows(q)]
        if self.quotes is None:
            lt.write("Looking…\n", "note")
        elif not here:
            total = len(self.quotes)
            lt.write(f"Nothing on {r.PAGE}" + (f"; {total:,} passages in the whole text.\n" if total > 1 else ".\n"),
                     "note")
        last = None
        for q in here:
            at = (q.pidx, q.start, q.pidx2, q.end)
            if at != last:                          # one passage can be quoted in several sections
                self._link(self._passage(q), ("word", q.pidx, q.start), "printed", "line", "first")
                lt.write("\n", "line", "first")
            last = at
            self._section_link(b, q.cite.ord, ("quote", q), "under")
            lt.write("\n", "line", "under")
        lt.write(f"\nClick a word in {r.TEXT} for what {self.name} has on it.\n", "note")

    def _passage(self, q, most: int = 60) -> str:
        p = self.r.passages
        words = p[q.pidx][3][q.start:q.end] if q.pidx == q.pidx2 else " ".join(
            [p[q.pidx][3][q.start:]] + [p[i][3] for i in range(q.pidx + 1, q.pidx2)] + [p[q.pidx2][3][:q.end]])
        words = " ".join(words.split())
        return words if len(words) <= most else words[:words.rfind(" ", 0, most)] + " …"

    def _about_word(self, b):
        lt, info = self.lt, self.info
        quoting = self.quoting(info)
        if quoting:
            lt.write(f"{self.name} quotes this passage\n", "topic")
            seen = set()
            for q in quoting:
                if q.cite.ord not in seen:
                    seen.add(q.cite.ord)
                    self._section_link(b, q.cite.ord, ("quote", q))
                    lt.write("\n", "line")
        self.found = self.topics(info)
        pointed = False
        for i, f in enumerate(self.found):
            entries = [(e, met) for e, met in f.entries if b.resolve(e.ref) is not None]
            if not entries:
                continue
            lt.write(f.topic.title, "topic")
            if not f.sure:
                lt.write("   it could be", "topic", "maybe")
            lt.write("\n", "topic")
            met = sum(m for _, m in entries)
            most = len(entries) if i in self.open_topics or len(entries) <= SHOWN + 1 else max(SHOWN, met)
            for e, met in entries[:most]:
                pointed = pointed or met
                lt.write("● " if met else "", "line", "here")
                self._link(b.number_label(e.ref), ("ref", e.ref), "s_", "line")
                what = "in general" if e.text == "overview" else e.text
                lt.write(f"  {what}\n", "s_", "line")
            if most < len(entries):
                self._link(f"all {len(entries)}…", ("all", i), "s_", "line")
                lt.write("\n", "line")
        lemma = info["lemma"] or info["form"]
        verb = b.verb(match_key(lemma)) if info["pos"] in ("VERB", "AUX") else None
        if verb:
            ord_, name, itself = verb
            lt.write("Principal parts\n", "topic")
            self._link(name, ("ord", ord_), "printed", "line")
            lt.write("  in the list of verbs" + ("" if itself else f": {lemma} is made from it") + "\n", "s_", "line")
        if not (quoting or self.found or verb):
            lt.write(f"Nothing in {self.name} is tied to this word.\n", "s_")
        if pointed:
            lt.write("● something in the sentence points to it\n", "note")
        lt.write("\n", "note")
        self._link(f"Search {self.name} for {lemma}", ("search", lemma), "note")
        lt.write("\n")

    def _show_section(self):
        """The last section of the trail: ("ref", ref), ("ord", section) or ("quote", Quote)"""
        b = self.book()
        if b is None:
            return
        kind, what = self.trail[-1]
        if kind == "ref":
            a, z = b.span(what)
            ords = [o for o in b.ords if a <= o <= z]
        else:
            ords = b.after(what.cite.ord if kind == "quote" else what, 1 if kind == "ord" else 4)
        lt = self._start()
        heads = b.headings(ords[0])
        if heads:
            lt.write(heads[-1] + "\n", "s_h3")
        mark = None
        mine = {w["urn"] for w in self.r.lib.works()}
        for ord_, n, blocks in b.blocks(ords[:MOST]):
            shown, cites = grammar_links.with_links(self.book_id, ord_, blocks, mine)
            self.links.update(cites)
            _, _, at = write_section(lt, n, shown, self.s)
            if kind == "ref" and "=" in what and mark is None:      # one preposition's paragraph
                i = grammar_links.paragraph(blocks, what.partition("=")[2])
                if i in at:
                    mark = (at[i], f"{at[i]} lineend")
            if kind == "quote" and ord_ == what.cite.ord and what.cite.block in at:
                s0, e0 = citations.printed(blocks[what.cite.block][1], what.cite, b.lang)
                mark = (f"{at[what.cite.block]}+{s0}c", f"{at[what.cite.block]}+{e0}c")
        if len(ords) > MOST:
            self._link(f"and {len(ords) - MOST} more sections on the Grammars page", ("page",), "note")
            lt.write("\n")
        lt.done()
        if mark:
            if kind == "quote":
                lt.t.tag_add("hit", *mark)
            else:
                lt.flash(*mark)
            lt.scroll_to(mark[0], above=3)
        else:
            lt.t.yview_moveto(0)

    # ------------------------------------------------------------ doing things
    def _ref(self, target: str):
        what = self.links.get(target)
        if isinstance(what, citations.Cite):        # a citation in a section
            r = self.r if what.urn == self.r.urn else self.r.app.open_reader(what.urn)
            if r is self.r:
                trail = list(self.trail)            # the section stays, with the passage beside it
                r.go_to_citation(what)
                if trail and trail != self.trail:
                    self.trail = trail
                    self._show_section()
            elif r is not None:
                r.go_to_citation(what)
        elif what is None:                          # a § in a section
            if target.isdigit():
                self._open(("ord", int(target)))
        elif what[0] in ("ref", "ord", "quote"):
            self._open(what)
        elif what[0] == "all":
            self.open_topics.add(what[1])
            self._fill(keep=True)
        elif what[0] == "word":
            self.r.go_to(*what[1:])
        elif what[0] == "page":
            self.open_page()
        elif what[0] == "search":
            self._grammars(lambda page: page.search_for(self.book_id, what[1]))
        elif what[0] == "setup":
            self._grammars(lambda page: page.show_shelf())

    def _open(self, what: tuple):
        self.trail.append(what)
        self._show_section()

    def open_number(self, number: str):
        """A section by its number, as "268 D". Without the grammar, the tab offers to get it."""
        b = self.book()
        ord_ = b.number.get(number) if b is not None else None
        if ord_ is not None:
            self._open(("ord", ord_))

    def back(self):
        """Back to the section before, or to the word's page from the first one."""
        if self.trail:
            self.trail.pop()
        if self.trail:
            self._show_section()
        else:
            self._fill()

    def open_page(self):
        """The section being read, on the Grammars page."""
        b = self.book()
        if b is None or not self.trail:
            return
        kind, what = self.trail[-1]
        ord_ = b.resolve(what) if kind == "ref" else what.cite.ord if kind == "quote" else what
        self._grammars(lambda page: page.open_at(self.book_id, ord_))

    def _grammars(self, then):
        app = self.r.app
        app.open_manager()
        app.manager.show_page("grammars")
        then(app.manager.pages["grammars"])

    def _word(self, word: str, e):
        self._close_popup()
        if word:
            self.popup = WordPopup(self.frame, self.lt.t, self.r.lex, word, e.x, e.y, self.r.family, self.s,
                                   self._look_up)

    def _look_up(self, word: str, dict_name: str | None):
        if dict_name:
            self.r.panel.dict_name = dict_name
        self.r.panel.lookup(word)

    def _close_popup(self):
        if self.popup is not None:
            self.popup.close()
            self.popup = None
