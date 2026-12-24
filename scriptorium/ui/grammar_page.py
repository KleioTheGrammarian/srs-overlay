"""The Grammars page: a shelf of reference grammars (Smyth) and a reader for
them with contents, search, and links between sections.

A citation of a text you have (Xenophon's Anabasis in Smyth) opens it in the reader at what
was quoted, and under a section is what can be looked for in your texts: its topic ("optatives
in a sentence with ἄν") and the passages it quotes (grammar/links.py). For those who learn both
languages, it says where the other grammar has the same rule (texts/greek_and_latin.py)."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk

from scriptorium.grammar import books as grammar, links as grammar_links
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.notebook.nodes.learning import BOOKS
from scriptorium.texts import greek_and_latin
from scriptorium.texts.across import SIDES
from scriptorium.ui import keys
from scriptorium.ui.across_line import to_other
from scriptorium.ui.bookview import (History, LinkText, WordPopup, book_styles, grammar_styles, shelf_card,
                                     write_section)
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.terms_window import TermsWindow
from scriptorium.ui.theme import (BG, F_SMALL, F_TITLE, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FitLabel, FlatButton,
                                  entry, greek_family, ui_font, ui_semibold)

SEARCH_HINT = "Search: a § number, or English, Greek or Latin words"


class GrammarPage:
    """The Grammars page: either the shelf or one grammar is showing (`showing`: "shelf" or "view"), with its
    contents or the search results at the left."""

    def __init__(self, mgr, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        self.family = greek_family(self.app.root)
        self.gram = grammar.Grammar(os.path.join(self.app.dir, "grammar.db"))
        self.book: str | None = None
        self.page_no: int | None = None
        self.n_pages = 0
        self.toc_rows: list[dict] = []
        self.page_item: dict[int, str] = {}       # page -> its deepest contents row
        self.item_page: dict[str, int] = {}       # contents row -> page
        self.sec_range: dict[int, tuple[str, str]] = {}
        self.hist = History()
        self.terms: list[str] = []
        self.popup: WordPopup | None = None
        self.installing: str | None = None
        self.install_msg = ""
        self.install_err = ""
        self._q: queue.Queue = queue.Queue()
        self._shelf_sig = None
        self._quiet = False                         # selecting a contents row without opening it
        self.cites: dict[str, object] = {}          # link -> the citation on this page it stands for
        self.searches: list = []                    # what this page offers to look for in your texts
        self._lib_stamp = None
        self._langs_texts: set[str] = set()         # your texts in the language of the open grammar
        book_styles(self.app.root, s)

        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.shelf = tk.Frame(f, bg=BG)
        self.shelf.grid(row=0, column=0, sticky="nsew")
        self.view = tk.Frame(f, bg=BG)
        self.view.grid(row=0, column=0, sticky="nsew")
        self._build_view()
        self.shelf.tkraise()
        self.showing = "shelf"

    # ------------------------------------------------------------ shelf
    def refresh(self):
        """Called when the page is shown or something has changed. The page you're on is drawn again only if
        your library has changed, as that decides which citations are links."""
        if self.showing == "shelf":
            self._fill_shelf()
        elif self.page_no is not None and self._lib_stamp != self.app.library.stamp:
            y = self.text.t.yview()[0]              # a text came or went: its citations are links
            self._render(self.page_no)
            self.text.highlight(self.terms)
            self.text.t.yview_moveto(y)

    def _fill_shelf(self, force=False):
        books = self.gram.books()
        sig = (tuple(sorted(books)), self.installing, self.install_msg, self.install_err,
               tuple(self.app.store.languages()))
        if sig == self._shelf_sig and not force:
            return
        self._shelf_sig = sig
        s = self.s
        for w in self.shelf.winfo_children():
            w.destroy()
        head = tk.Frame(self.shelf, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Grammars", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        FlatButton(head, "Grammar terms…", lambda: TermsWindow.show(self.app, self.frame)).pack(side="right")
        hint = tk.Label(self.shelf, text="Reference grammars of Ancient Greek and Latin. Section numbers (§) "
                                         "are links to the section; click any Greek or Latin word to see what "
                                         "it means and open it in the dictionaries.",
                        bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        hint.pack(fill="x", pady=(2, int(14 * s)))
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        langs = self.app.store.languages()
        shown = [(bid, info) for lang in langs for bid, info in grammar.SOURCES.items()
                 if info.get("lang", "grc") == lang]
        last_lang = None
        for bid, info in shown:
            lang = info.get("lang", "grc")
            if len(langs) > 1 and lang != last_lang:
                tk.Label(self.shelf, text=LANG_NAMES[lang], bg=BG, fg=TEXT_DIM,
                         font=ui_semibold(12), anchor="w").pack(fill="x", pady=(int(4 * s), int(6 * s)))
            last_lang = lang
            have = books.get(bid)
            status = ""
            if have:
                details = f"{have['sections']:,} numbered sections  ·  {info['credit']}"
                buttons = [("Open", lambda b=bid: self.open_book(b), "primary")]
            else:
                details = f"Not set up yet: downloads about {info['size_mb']} MB once, then works offline.  ·  " \
                          f"{info['credit']}"
                if self.installing == bid:
                    buttons, status = [], self.install_msg or "Starting…"
                else:
                    buttons = [("Download and set up", lambda b=bid: self.install(b), "primary")]
                    status = self.install_err
            card = shelf_card(self.shelf, s, f"{info['short']} · {info['title']}",
                              f"{info['author']}, {info['year']}", info["about"], details, buttons, status)
            card.pack(fill="x", pady=(0, int(10 * s)))
            if have:
                for w in [card] + card.winfo_children():
                    if isinstance(w, tk.Label):
                        w.bind("<Double-1>", lambda e, b=bid: self.open_book(b))

    def install(self, bid: str):
        """Download a grammar and build it, in the background, with its progress on the shelf."""
        if self.installing:
            return
        self.installing, self.install_msg, self.install_err = bid, "Starting…", ""
        self._fill_shelf()
        self.gram.close()
        data = self.app.dir

        def work():
            try:
                grammar.install(bid, data, os.path.join(data, "sources"), log=lambda m: self._q.put(("log", m)))
                self._q.put(("done", ""))
            except Exception as e:  # noqa: BLE001 - shown to the user
                self._q.put(("error", f"Couldn't set it up: {e}"))

        threading.Thread(target=work, daemon=True).start()
        self.frame.after(150, self._poll)

    def _poll(self):
        finished = None
        while not self._q.empty():
            kind, msg = self._q.get()
            if kind == "log":
                self.install_msg = msg.strip()
            else:
                finished = (kind, msg)
        if finished is None:
            if self.showing == "shelf":
                self._fill_shelf()
            self.frame.after(200, self._poll)
            return
        bid = self.installing
        self.installing = None
        self.gram.reload()
        if finished[0] == "error":
            self.install_err = finished[1]
            self._fill_shelf()
        else:
            self.install_msg = ""
            self._fill_shelf()
            if self.mgr.page == "grammars" and self.showing == "shelf":
                self.open_book(bid)

    def languages_changed(self):
        """Settings changed the languages you study: the shelf shows theirs, and a page what the other grammar has."""
        if self.showing == "shelf":
            self._fill_shelf()
        if self.book is not None and self.page_no is not None:
            y = self.text.t.yview()[0]
            self._render(self.page_no)
            self.text.t.update_idletasks()
            self.text.t.yview_moveto(y)

    def show_shelf(self):
        """Go back to the shelf."""
        self._close_popup()
        self.showing = "shelf"
        self._fill_shelf(force=True)
        self.shelf.tkraise()

    # ------------------------------------------------------------ viewer
    def _build_view(self):
        s, v = self.s, self.view
        v.columnconfigure(1, weight=1)
        v.rowconfigure(1, weight=1)
        bar = tk.Frame(v, bg=BG)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(10 * s)))
        FlatButton(bar, "‹ All grammars", self.show_shelf, kind="ghost", padx=8, pady=4).pack(side="left")
        self.back_btn = FlatButton(bar, "←", self.back, kind="ghost", padx=8, pady=2, font=ui_font(12))
        self.back_btn.pack(side="left", padx=(int(8 * s), 0))
        self.fwd_btn = FlatButton(bar, "→", self.forward, kind="ghost", padx=8, pady=2, font=ui_font(12))
        self.fwd_btn.pack(side="left")
        self.title = FitLabel(bar, bg=BG, fg=TEXT, font=ui_semibold(15))
        self.title.pack(side="left", padx=(int(10 * s), 0))
        self.search = entry(bar, width=40)
        self.search.pack(side="right", ipady=4, ipadx=6)
        self._placeholder(self.search, SEARCH_HINT)
        self.search.bind("<Return>", lambda e: self.do_search())
        self.search.bind("<Escape>", lambda e: self.clear_search())

        # left: contents, or search results
        left = self.left = tk.Frame(v, bg=SURFACE, width=int(330 * s))
        left.grid(row=1, column=0, sticky="nsew", padx=(0, int(12 * s)))
        left.grid_propagate(False)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)
        lh = tk.Frame(left, bg=SURFACE, padx=int(12 * s), pady=int(8 * s))
        lh.grid(row=0, column=0, sticky="ew")
        self.left_title = tk.Label(lh, text="Contents", bg=SURFACE, fg=MUTED, font=ui_semibold(9),
                                   anchor="w", justify="left")
        self.left_title.pack(side="left", fill="x", expand=True)
        self.clear_btn = FlatButton(lh, "Back to contents", self.clear_search, kind="ghost", font=F_SMALL,
                                    padx=6, pady=1)
        stack = tk.Frame(left, bg=SURFACE)
        stack.grid(row=1, column=0, sticky="nsew")
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        self.toc_box = tk.Frame(stack, bg=SURFACE)
        self.res_box = tk.Frame(stack, bg=SURFACE)
        for box in (self.toc_box, self.res_box):
            box.grid(row=0, column=0, sticky="nsew")
            box.rowconfigure(0, weight=1)
            box.columnconfigure(0, weight=1)
        t = self.toc = ttk.Treeview(self.toc_box, style="Book.Treeview", columns=("range",), show="tree",
                                    selectmode="browse")
        t.column("#0", width=int(226 * s), stretch=True)
        t.column("range", width=int(82 * s), stretch=False, anchor="e")
        t.tag_configure("top", foreground=TEXT, font=ui_semibold(10))
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(self.toc_box, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<<TreeviewSelect>>", lambda e: self._toc_pick())
        r = self.results = ttk.Treeview(self.res_box, style="Book.Treeview", columns=("snip",), show="tree",
                                        selectmode="browse")
        r.column("#0", width=int(62 * s), stretch=False)
        r.column("snip", width=int(230 * s), stretch=True)
        r.grid(row=0, column=0, sticky="nsew")
        rsb = ttk.Scrollbar(self.res_box, orient="vertical", command=r.yview)
        rsb.grid(row=0, column=1, sticky="ns")
        r.configure(yscrollcommand=rsb.set)
        r.bind("<<TreeviewSelect>>", lambda e: self._result_pick())
        self.toc_box.tkraise()

        # right: the page
        right = tk.Frame(v, bg=BG)
        right.grid(row=1, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        nav = tk.Frame(right, bg=BG)
        nav.grid(row=0, column=0, sticky="ew", pady=(0, int(4 * s)))
        self.toc_btn = FlatButton(nav, "Hide contents", self.toggle_contents, kind="ghost", font=F_SMALL,
                                  padx=8, pady=3)
        self.toc_btn.pack(side="left")
        self.prev_btn = FlatButton(nav, "‹ Previous", lambda: self.turn(-1), kind="ghost", font=F_SMALL,
                                   padx=8, pady=3)
        self.prev_btn.pack(side="left")
        self.next_btn = FlatButton(nav, "Next ›", lambda: self.turn(1), kind="ghost", font=F_SMALL,
                                   padx=8, pady=3)
        self.next_btn.pack(side="right")
        self.send_btn = send_button(nav, self.app, self._to_send, font=F_SMALL, padx=8, pady=3)
        self.send_btn.pack(side="right")
        self.where = tk.Label(nav, bg=BG, fg=MUTED, font=F_SMALL)
        self.where.pack(side="left", fill="x", expand=True)
        fam = self.family
        self.text = LinkText(right, grammar_styles(fam, s), s, bg=BG, on_word=self._word, on_ref=self._ref)
        self.text.frame.grid(row=1, column=0, sticky="nsew")
        tx = self.text.t
        tx.tag_configure("mine", spacing1=int(2 * s), spacing3=int(14 * s))
        tx.tag_raise("hover")
        tx.tag_raise("sel")
        tx.bind("<MouseWheel>", lambda e: self._close_popup(), add="+")
        tx.bind("<ButtonPress-1>", lambda e: self._close_popup(), add="+")
        for w in (tx, self.toc, self.results, self.search):
            keys.bind(w, "book.back", lambda e: self.back() or "break")
            keys.bind(w, "book.forward", lambda e: self.forward() or "break")
            w.bind("<Escape>", lambda e: self._close_popup(), add="+")

    def toggle_contents(self):
        """More room for the page (and its wide tables)."""
        if self.left.winfo_ismapped():
            self.left.grid_remove()
            self.toc_btn.config(text="Show contents")
        else:
            self.left.grid()
            self.toc_btn.config(text="Hide contents")

    def _placeholder(self, e: tk.Entry, text: str):
        def show(_=None):
            if not e.get():
                e.insert(0, text)
                e.config(fg=MUTED)

        def hide(_=None):
            if e.get() == text:
                e.delete(0, "end")
            e.config(fg=TEXT)
        e.bind("<FocusIn>", hide, add="+")
        e.bind("<FocusOut>", show, add="+")
        show()

    def focus_search(self):
        """Put the cursor in the search box (Ctrl+F), if a grammar is open."""
        if self.showing == "view":
            self.search.focus_set()
            self.search.select_range(0, "end")

    def open_book(self, bid: str, ord_: int | None = None):
        """Open a grammar at a section; without one, at its first page, or where you were if it's the one that was open."""
        if not self.gram.books().get(bid):
            return
        self.showing = "view"
        self.view.tkraise()
        new = self.book != bid
        if new:
            self._change_to(bid)
        if ord_ is not None:
            self.show_section(ord_)
        elif new:
            self.show_page(0)
        self._nav_state()

    def _change_to(self, bid: str):
        """Take up another grammar, with no page of it shown yet. Back still leads to the one before."""
        self.book, self.page_no = bid, None
        info = self.gram.books()[bid]
        self.title.say(f"{info['short']} · {info['title']}", info["short"])
        self.n_pages = self.gram.page_count(bid)
        self._fill_toc()
        self.clear_search()

    def _fill_toc(self):
        t = self.toc
        t.delete(*t.get_children())
        self.toc_rows = self.gram.toc(self.book)
        self.page_item, self.item_page = {}, {}
        parents: list[str] = []
        for e in self.toc_rows:
            depth = e["depth"]
            parents = parents[:depth]
            parent = parents[-1] if parents else ""
            rng = ""
            if e["first"]:
                rng = e["first"] if e["first"] == e["last"] else f"{e['first']}–{e['last']}"
            iid = t.insert(parent, "end", text=e["title"], values=(rng,), tags=("top",) if depth == 0 else ())
            parents.append(iid)
            self.page_item[e["page"]] = iid            # the deepest heading on a page wins
            self.item_page[iid] = e["page"]

    # ------------------------------------------------------------ pages
    def show_page(self, page: int, ord_: int | None = None, terms: list[str] | None = None, push: bool = True,
                  y: float | None = None):
        """Show a page of the grammar: from a section (`ord_`), which is lit up for a moment, or from the
        first of the words searched for (`terms`), or how far down `y` says. `push` makes it a new place to
        come back to."""
        if self.book is None or not (0 <= page < self.n_pages):
            return
        self._close_popup()
        cur = self.hist.current
        if cur is not None:
            cur["y"] = self.text.t.yview()[0]
        if push:
            self.hist.push({"book": self.book, "page": page, "ord": ord_, "terms": terms or [], "y": None})
        self.terms = terms or []
        if page != self.page_no:
            self._render(page)
        hit = self.text.highlight(self.terms)
        if y is not None:
            self.text.t.update_idletasks()
            self.text.t.yview_moveto(y)
        elif ord_ is not None and ord_ in self.sec_range:
            a, b = self.sec_range[ord_]
            self.text.scroll_to(a, above=1)
            self.text.flash(a, b)
        elif hit:
            self.text.scroll_to(hit, above=2)
        else:
            self.text.t.yview_moveto(0)
        self._sync_toc(page)
        self._nav_state()

    def _to_send(self) -> list:
        """What there is to send to a graph: the sections on the page, and examples of what they're about."""
        out, seen, book = [(f"§ {n}", NODES["section"].of(self.book, n)) for n in self.numbers[:30]], set(), \
            grammar_links.opened(self.app.dir, self.book)
        for n in self.numbers[:30] if book is not None and self.app.library.available else ():
            ord_ = book.resolve(n)
            for it in book.searches(ord_) if ord_ is not None else ():
                if it.key() not in seen and len(seen) < 8:
                    seen.add(it.key())
                    out.append((f"Examples: {it.title}", NODES["examples"].of(it)))
        if to_other(self.app, grammar_links.grammar_rules.LANG[self.book]) is not None:
            its = dict.fromkeys(r for n in self.numbers[:30] for r in greek_and_latin.rules_of(self.book, n)[:2])
            out += [(f"In both languages: {r.name}", NODES["counterpart"].of(r)) for r in list(its)[:8]]
        return out

    def _render(self, page: int):
        self.page_no = page
        heads, crumbs, secs = self.gram.page(self.book, page)
        lt = self.text
        lt.clear()
        self.sec_range, self.cites, self.searches, searched = {}, {}, [], set()
        self.others, compared = [], set()
        self.numbers = [sec["n"] for sec in secs if sec["n"]]
        lib = self.app.library
        self._lib_stamp = lib.stamp
        lang = grammar_links.grammar_rules.LANG[self.book]
        urns = self._langs_texts = {w["urn"] for w in lib.works() if lang_of_urn(w["urn"]) == lang}
        if crumbs:
            lt.write(" › ".join(crumbs) + "\n", "s_crumb")
        for depth, title in heads:
            lt.runs([[title, f"h{min(depth, 3)}"]])
            lt.write("\n", f"s_h{min(depth, 3)}")
        for sec in secs:
            blocks, cites = sec["blocks"], {}
            if urns:
                blocks, cites = grammar_links.with_links(self.book, sec["ord"], blocks, urns)
                self.cites.update(cites)
            start, end = write_section(lt, sec["n"], blocks, self.s)[:2]
            self.sec_range[sec["ord"]] = (start, end)
            self._in_your_texts(sec["ord"], cites, searched)
            self._in_the_other(sec["n"], compared)
        # previous / next
        lt.write("\n", "foot")
        if page > 0:
            lt.link("‹ " + self._page_title(page - 1), "prev")
        if page < self.n_pages - 1:
            if page > 0:
                lt.write("      ")
            lt.link(self._page_title(page + 1) + " ›", "next")
        lt.write("\n")
        lt.done()
        heads_txt = heads[-1][1] if heads else (crumbs[-1] if crumbs else "")
        nums = [x["n"].split(" ")[0] for x in secs if x["n"]]
        span = ""
        if nums:
            span = f"§ {nums[0]}" if nums[0] == nums[-1] else f"§§ {nums[0]}–{nums[-1]}"
        self.where.config(text="   ·   ".join(x for x in (heads_txt, span) if x))

    def _in_your_texts(self, ord_: int, cites: dict, searched: set):
        """The line under a section: what to look for in your texts. What a run of sections
        is about is offered once, under the first of them."""
        if not self._langs_texts:
            return
        links = []
        book = grammar_links.opened(self.app.dir, self.book)
        for s in (book.searches(ord_) if book else [])[:3]:
            if s.title not in searched:
                searched.add(s.title)
                links.append((s.title, f"s{len(self.searches)}"))
                self.searches.append(s)
        if len(cites) > 1:
            links.append((f"the {len(cites)} passages quoted here", f"q{len(self.searches)}"))
            self.searches.append((ord_, list(cites.values())))
        if not links:
            return
        lt = self.text
        lt.write("In your texts:  ", "s_c", "mine")
        for i, (text, target) in enumerate(links):
            if i:
                lt.write("   ·   ", "s_c", "mine")
            lt.write(text, "s_c", "mine", "s_x", "ref", f"R{target}")
        lt.write("\n", "mine")

    def _in_the_other(self, number: str, compared: set):
        """The line under a section that says where the other language's grammar has the same rule, and how the two compare:
        for those who learn both. A rule that several sections are about is offered once, under the first of them."""
        lang = grammar_links.grammar_rules.LANG[self.book]
        if to_other(self.app, lang) is None:
            return
        other = greek_and_latin.OTHER_BOOK[self.book]
        lt, book = self.text, grammar_links.opened(self.app.dir, other)
        for rule in greek_and_latin.rules_of(self.book, number)[:2]:
            if rule in compared:
                continue
            compared.add(rule)
            label = f"{BOOKS[other][0]} {rule.label(other)}, {rule.name}"
            ord_ = book.resolve(rule.ref(other)) if book is not None else None
            lt.write(f"In {SIDES[lang].name}:  ", "s_c", "mine")
            lt.write(label, "s_c", "mine", *(("s_x", "ref", f"Ro{len(self.others)}") if ord_ is not None else ()))
            self.others.append((other, ord_))
            if rule.note:
                lt.write(f"\n{rule.note}", "s_c", "mine")
            lt.write("\n", "mine")

    def _page_title(self, page: int) -> str:
        heads, crumbs, secs = self.gram.page(self.book, page)
        title = heads[-1][1] if heads else (crumbs[-1] if crumbs else "")
        nums = [x["n"].split(" ")[0] for x in secs if x["n"]]
        return f"{title} (§ {nums[0]})" if nums and title else (title or (f"§ {nums[0]}" if nums else ""))

    def _sync_toc(self, page: int):
        iid = self.page_item.get(page)
        if iid is None:                    # a page of sections without a heading of its own
            for p in range(page, -1, -1):
                if p in self.page_item:
                    iid = self.page_item[p]
                    break
        if iid and self.toc.selection() != (iid,):
            self._quiet = True
            self.toc.selection_set(iid)
            self.toc.see(iid)
            self.toc.after_idle(lambda: setattr(self, "_quiet", False))

    def _toc_pick(self):
        if self._quiet:
            return
        sel = self.toc.selection()
        if not sel:
            return
        page = self.item_page.get(sel[0])
        if page is not None and page != self.page_no:
            self.show_page(page)

    def turn(self, step: int):
        """Go some pages on, or back if it's negative."""
        if self.page_no is not None:
            self.show_page(self.page_no + step)

    def show_section(self, ord_: int, terms=None):
        """Show the page a section is on, from that section."""
        page = self.gram.page_of(self.book, ord_)
        if page is not None:
            self.show_page(page, ord_, terms)

    def back(self):
        """Back to the page before, where you were on it."""
        cur = self.hist.current
        if cur is not None:
            cur["y"] = self.text.t.yview()[0]
        self._return_to(self.hist.back())

    def _return_to(self, item: dict | None):
        """Show a place that you've been at, which may be in the other grammar."""
        if item:
            if item["book"] != self.book:
                self._change_to(item["book"])
            self.show_page(item["page"], item["ord"], item["terms"], push=False, y=item["y"])

    def forward(self):
        """Forward again, after Back."""
        cur = self.hist.current
        if cur is not None:
            cur["y"] = self.text.t.yview()[0]
        self._return_to(self.hist.forward())

    def _nav_state(self):
        h = self.hist
        self.back_btn.config(fg=TEXT if h.i > 0 else SURFACE_HI)
        self.fwd_btn.config(fg=TEXT if h.i < len(h.items) - 1 else SURFACE_HI)
        p = self.page_no or 0
        self.prev_btn.config(fg=MUTED if p > 0 else BG)
        self.next_btn.config(fg=MUTED if p < self.n_pages - 1 else BG)

    # ------------------------------------------------------------ links
    def _ref(self, target: str):
        if target == "prev":
            self.turn(-1)
        elif target == "next":
            self.turn(1)
        elif target in self.cites:
            c = self.cites[target]
            r = self.app.open_reader(c.urn)
            if r is not None:
                r.go_to_citation(c)
        elif target[0] == "o":
            self.open_at(*self.others[int(target[1:])])
        elif target[0] in "sq":
            from scriptorium.ui.places_window import PlacesWindow, QuotedPlaces, TopicWords
            what = self.searches[int(target[1:])]
            source = TopicWords(self.app, what) if target[0] == "s" else QuotedPlaces(
                self.app, self.book, *what, label=self._section_name(what[0]))
            PlacesWindow.show(self.app, source, self.mgr.top)
        else:
            try:
                self.show_section(int(target))
            except ValueError:
                pass

    def _section_name(self, ord_: int) -> str:
        """"Smyth § 1824", or the last number before a section without one"""
        short = self.gram.books()[self.book]["short"]
        book = grammar_links.opened(self.app.dir, self.book)
        n = (book.n.get(ord_, "") if book else "").split(" ")[0]
        return f"{short} § {n}" if n else short

    def open_at(self, bid: str, ord_: int):
        """One section of a grammar (from the reader)."""
        self.open_book(bid, ord_)

    def search_for(self, bid: str, word: str):
        """Open a grammar and search it for a word, as if it had been typed there."""
        self.open_book(bid)
        if self.book == bid:
            self.search.config(fg=TEXT)
            self.search.delete(0, "end")
            self.search.insert(0, word)
            self.do_search()

    def _word(self, word: str, e):
        self._close_popup()
        if not word:
            return
        self.popup = WordPopup(self.view, self.text.t, self.app.lexicon, word, e.x, e.y, self.family, self.s,
                               self.open_dictionary)

    def _close_popup(self):
        if self.popup is not None:
            self.popup.close()
            self.popup = None

    def open_dictionary(self, word: str, dict_name: str | None):
        """Look a word up on the Dictionaries page."""
        page = self.mgr.pages.get("dicts")
        if page is None:
            return
        self.mgr.show_page("dicts")
        page.look_up(word, dict_name)

    # ------------------------------------------------------------ search
    def do_search(self):
        """Search for what's typed. The number of a section goes straight to it; anything else lists the
        sections that have it and opens the first."""
        q = self.search.get().strip()
        if not q or q == SEARCH_HINT or self.book is None:
            self.clear_search()
            return
        ord_ = self.gram.find_number(self.book, q)
        if ord_ is not None:
            self.clear_search()
            self.show_section(ord_)
            return
        hits = self.gram.search(self.book, q)
        terms = self.gram.terms(q)
        r = self.results
        r.delete(*r.get_children())
        self._hits = {}
        for h in hits:
            label = f"§ {h['n']}" if h["n"] else "·"
            iid = r.insert("", "end", text=label, values=(h["snippet"],))
            self._hits[iid] = (h, terms)
        more = "+" if len(hits) >= 400 else ""
        self.left_title.config(text=f"{len(hits)}{more} sections with “{q}”" if hits else f"Nothing found for “{q}”")
        self.clear_btn.pack(side="right")
        self.res_box.tkraise()
        if hits:
            first = r.get_children()[0]
            r.selection_set(first)
            r.focus(first)

    def _result_pick(self):
        sel = self.results.selection()
        if not sel or sel[0] not in getattr(self, "_hits", {}):
            return
        h, terms = self._hits[sel[0]]
        self.show_section(h["ord"], terms)

    def clear_search(self):
        """Put the contents back in place of the search results."""
        self.left_title.config(text="Contents")
        self.clear_btn.pack_forget()
        self.toc_box.tkraise()
        if self.terms:
            self.terms = []
            self.text.highlight([])
        return "break"
