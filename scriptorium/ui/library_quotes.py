"""The Library page's Saved Quotes tab: the passages you've saved in the reader (texts/quotes.py), in the
categories and the order you put them, with a search and filters, and the one chosen in full at the right, where its
words can be clicked (quote_words.py).

The list is dragged, sorted and folded like the list of texts: what they share is in library_shelf.py."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.lang.languages import LANG_NAMES, sort_key
from scriptorium.texts.quotes import Quote, found_words, narrow
from scriptorium.texts.shelf import natural_key
from scriptorium.ui.library_categories import CategoryButtons
from scriptorium.ui.library_shelf import ShelfList, panel_width
from scriptorium.ui.platform import CTRL, bind_right_click
from scriptorium.ui.quote_export_dialog import QuoteExportDialog
from scriptorium.ui.quote_words import QuoteWords
from scriptorium.ui.text_words import word_at
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_UI, LINE, MUTED, SELECT_BG, SURFACE,
                                  SURFACE_HI, TEXT, TEXT_DIM, Chip, FlatButton, FitLabel, Flow, entry, greek_family,
                                  menu, placeholder, typed, ui_semibold, wrap_inside)

if TYPE_CHECKING:
    from scriptorium.ui.library_page import LibraryPage

WORDS_WIDTH = 170               # the Quote column at its narrowest; it takes all the room there is
WORD_ROOM, SHORT_WORD_ROOM = 320, 260       # the height a word that's open has first call on, and in a short window
QUOTE_ROOM = 62                 # and the least the quote keeps, if it needs as much: two lines
LINE_MAX = 200                  # letters of a quote in its row: more wouldn't be seen
ANY_AUTHOR, ANY_TEXT = "Any author", "Any text"
FOUND_BG = pick("#4A3F86", "#CFC4FF")       # behind the words a search found
KINDS = {"Verse or prose": None, "Verse": True, "Prose": False}
WHENS = {"Saved any time": None, "Saved today": 0, "Last 7 days": 7, "Last 30 days": 30, "Last 12 months": 365}


def since(days: int | None, now: float | None = None) -> float:
    """When a filter of WHENS starts: None is the beginning of time, 0 the start of today, 7 a week ago."""
    now = time.time() if now is None else now
    if days is None:
        return 0.0
    if days:
        return now - days * 86400
    return datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def saved_on(quote: Quote) -> str:
    """The day a quote was saved: "13 Dec 2026"."""
    return f"{datetime.fromtimestamp(quote.created):%d %b %Y}".lstrip("0")


class QuoteList(ShelfList):
    """The quotes: how each starts, where it's from, and when it was saved."""
    COLUMNS = (("quote", "Quote", WORDS_WIDTH, True, False), ("from", "From", 170, False, False),
               ("cite", "Place", 76, False, False), ("saved", "Saved", 88, False, False))
    NAME, SUMMARY, FROM_A = "quote", "from", ("quote", "from", "cite")
    ONE, MANY, EXAMPLES = "quote", "quotes", "On virtue, Openings, To learn"
    KEPT, EMPTY = "stay saved", "empty: drag quotes here"

    def __init__(self, page: QuotesTab, wrap: tk.Frame):
        super().__init__(page, wrap, page.app.quotes)
        self.tree.column("quote", minwidth=int(WORDS_WIDTH * self.s))

    @property
    def items(self) -> dict:
        """The quotes the search and the filters leave, by their names on the Shelf."""
        return self.page.shown

    @property
    def narrowed(self) -> bool:
        """Whether there's a search or a filter on."""
        return self.page.narrowed()

    def row(self, item: str, indent: int | None = None) -> tuple:
        """A quote's row, with the start of it on one line."""
        q = self.items[item]
        return self.spaces(item, indent) + q.line[:LINE_MAX], q.source, q.cite, saved_on(q)

    def sort_value(self, item: str):
        """What a quote is sorted by, for the column in `sort`. Quotes from one text are in the text's order."""
        q = self.items[item]
        place = natural_key(q.cite)
        return {"quote": sort_key(q.line), "from": (sort_key(q.source), place), "cite": place,
                "saved": q.created}[self.sort]

    def open(self):
        """Open the chosen quote in its text."""
        self.page.open_quote()

    def add_to_menu(self, m, item: str):
        """Open in text, Open in Production, Copy, and Copy with its source, at the top of a quote's menu."""
        m.add_command(label="Open in text", command=self.page.open_quote)
        m.add_command(label="Open in Production", command=self.page.to_production)
        m.add_command(label="Copy", command=self.page.copy)
        m.add_command(label="Copy with its source", command=lambda: self.page.copy(cited=True))

    def add_to_menu_end(self, m, item: str):
        """Remove quote…, at the bottom of a quote's menu."""
        m.add_command(label="Remove quote…", command=self.page.remove)


class QuoteDetails:
    """The panel beside the list: the whole quote, with what was searched for lit up, or what's in a category. A word
    of the quote that's clicked opens in `area`, under the quote; `words` has a QuoteWords for each language."""

    def __init__(self, page: QuotesTab, parent: tk.Frame):
        self.page, self.app = page, page.app
        self.quote: Quote | None = None                 # the one that's shown
        self.words: dict[str, QuoteWords] = {}
        self.word: QuoteWords | None = None             # the one that's open, if a word is
        self._hover: int | None = None
        s = self.s = page.s
        d = self.detail = tk.Frame(parent, bg=SURFACE, width=int(440 * s), padx=int(18 * s), pady=int(14 * s))
        d.grid(row=3, column=1, sticky="ns", padx=(int(14 * s), 0))
        d.grid_propagate(False)
        d.columnconfigure(0, weight=1)
        d.rowconfigure(3, weight=1)

        def label(row, **kw):
            lbl = tk.Label(d, bg=SURFACE, anchor="w", justify="left", wraplength=int(400 * s), **kw)
            lbl.grid(row=row, column=0, sticky="ew")
            return lbl

        self.title = label(0, fg=TEXT, font=ui_semibold(13))
        self.place = label(1, fg=ACCENT_HI, font=F_SMALL_BOLD)
        self.about = label(2, fg=TEXT_DIM, font=F_SMALL)
        wrap = self.wrap = tk.Frame(d, bg=SURFACE)
        wrap.grid(row=3, column=0, sticky="nsew", pady=(int(14 * s), 0))
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        t = self.text = tk.Text(wrap, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", bd=0, width=10, height=4,
                                font=(greek_family(self.app.root), 14), spacing1=int(2 * s), spacing2=int(3 * s),
                                spacing3=int(2 * s), cursor="arrow", highlightthickness=0, insertwidth=0,
                                state="disabled")
        t.grid(row=0, column=0, sticky="nsew")
        t.tag_configure("found", background=FOUND_BG)
        t.tag_configure("line", lmargin2=int(24 * s))           # a line of verse too long for the panel
        t.tag_configure("hover", background=SURFACE_HI)
        t.tag_configure("word", background=SELECT_BG)
        t.tag_raise("sel")
        t.bind("<Motion>", lambda e: self._point(word_at(t, e.x, e.y, self.quote.words) if self.quote else None))
        t.bind("<Leave>", lambda e: self._point(None))
        t.bind("<ButtonRelease-1>", self._click)
        bind_right_click(t, self._right_click)
        t.bind("<Escape>", lambda e: self.close_word())
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        btns = self.buttons = Flow(d)
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        btns.show(FlatButton(btns, "Open in text", page.open_quote, kind="primary", **small),
                  FlatButton(btns, "Production", page.to_production, **small),
                  FlatButton(btns, "Copy", page.copy, **small),
                  FlatButton(btns, "Remove", page.remove, kind="ghost", **small))
        self.cat_btns = CategoryButtons(d, page)
        area = self.area = tk.Frame(d, bg=SURFACE)      # the word that's open
        area.grid(row=5, column=0, sticky="nsew", pady=(int(10 * s), 0))
        area.grid_propagate(False)                      # (it takes what room there is, however much is in it)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(1, weight=1)
        tk.Frame(area, bg=LINE, height=1).grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        area.grid_remove()
        parent.bind("<Configure>", self._fit)
        d.bind("<Configure>", lambda e: self._share_out() if e.widget is d else None)

    def _fit(self, e):
        """Be narrower in a narrow window, to leave room for the list."""
        width = panel_width(e.width, self.s)
        if width != int(self.detail.cget("width")):
            self.detail.config(width=width)
            for lbl in (self.title, self.place, self.about):
                lbl.config(wraplength=width - int(40 * self.s))

    def _lay_out(self, *shown):
        """Show these of the parts that come and go."""
        for w in (self.buttons, self.cat_btns):
            w.grid_remove()
            if w in shown:
                w.grid(row=4, column=0, sticky="ew", pady=(int(12 * self.s), 0))

    def show(self, item: str | None):
        """Show a quote, or a category, or with None, nothing. The word that's open stays open if it's the same
        quote."""
        self.page.selected = item
        rows, t = self.page.list, self.text
        quote = self.page.shown.get(item)
        same = quote is not None and self.quote is not None and quote.id == self.quote.id
        self.quote, self._hover = quote, None
        if not same:
            self.close_word()
            t.configure(state="normal")
            t.delete("1.0", "end")
            t.insert("end", quote.text if quote else "", ("line",) if quote and quote.verse else ())
            t.configure(state="disabled")
        t.tag_remove("found", "1.0", "end")
        if quote is not None:
            author, title = quote.names
            self.title.config(text=title)
            self.place.config(text=f"{author} {quote.cite}".strip())
            cid = self.app.quotes.category_of().get(item)
            self.about.config(text=f"Saved {saved_on(quote)}" + (f" · in {rows.cat_name(cid)}" if cid else ""))
            for a, b in found_words(quote, self.page.search_text()):
                t.tag_add("found", f"1.0+{a}c", f"1.0+{b}c")
            self._lay_out(self.buttons)
        elif rows.cat_id(item) is not None:
            summary = rows.summary_of(item) if rows.cat_id(item) else rows.cat_summary(rows.tree.get_children(item))
            self.title.config(text=rows.tree.set(item, rows.NAME).strip())
            self.place.config(text=f"CATEGORY · {summary.upper()}")
            self.about.config(text="Drag a quote onto a category to put it there, or right-click a quote. Drag a "
                                   "category onto another to put it inside. Click a category to fold it; "
                                   "right-click it to rename, move or delete it.")
            self._lay_out(*(self.cat_btns,) if rows.cat_id(item) else ())
        else:
            for lbl in (self.title, self.place, self.about):
                lbl.config(text="")
            self._lay_out()
        if self.word is not None:                       # your cards or the library may have changed
            self.word.set_quote(quote)
            self.mark_word()

    # ------------------------------------------------------------ the quote's words
    def _point(self, k: int | None):
        """Light up the word under the pointer."""
        if k != self._hover:
            self._hover = k
            self._mark("hover", *self.quote.words[k][:2] if k is not None else ())
            self.text.config(cursor="arrow" if k is None else "hand2")

    def _mark(self, tag: str, *ends: int):
        """Put a tag on one stretch of the quote only, or with no ends, on nothing."""
        self.text.tag_remove(tag, "1.0", "end")
        if ends:
            self.text.tag_add(tag, *(f"1.0+{n}c" for n in ends))

    def _word_under(self, e) -> int | None:
        """Where the word under the pointer starts in the quote."""
        k = word_at(self.text, e.x, e.y, self.quote.words) if self.quote is not None else None
        return None if k is None else self.quote.words[k][0]

    def _click(self, e):
        at = self._word_under(e)
        if at is not None and not self.text.tag_ranges("sel"):
            self.open_word(at)

    def _right_click(self, e):
        at = self._word_under(e)
        if at is None or not self.open_word(at):
            return
        m = menu(self.text)
        self.word.word_menu(m, self.word.sel)
        m.tk_popup(e.x_root, e.y_root)

    def open_word(self, at: int) -> bool:
        """Open the word at this letter of the quote: what's known of it, its dictionary entry, and what the
        grammar has on it. Whether there is one."""
        quote = self.quote
        words = self.words.get(quote.lang)
        if words is None:
            words = self.words[quote.lang] = QuoteWords(self, quote)
        else:
            words.set_quote(quote)
        k = words.word_from(at)
        if k is not None:
            words.select(k)
        return k is not None

    def word_opened(self, words: QuoteWords, start: int, end: int):
        """A word has been chosen: give it the room under the quote."""
        self._mark("word", start, end)
        if self.word is not words:
            for other in self.words.values():
                if other is not words:
                    other.panel.side.grid_remove()
            self.word = words
            words.panel.side.grid()
            self.area.grid()
            self.detail.rowconfigure(3, weight=0)
            self.detail.rowconfigure(5, weight=1)
            self._share_out()
        self.text.see(f"1.0+{start}c")

    def mark_word(self):
        """Light up the word that's open, if it's one of the quote's and not one that was looked up."""
        at = self.word.at if self.word is not None else None
        k = self.word.word_from(at) if at is not None else None
        self._mark("word", *self.word.spans[k][:2] if k is not None else ())

    def close_word(self):
        """Put the word away, and give the quote the whole panel again."""
        if self.word is None:
            return
        self.word.at = self.word.sel = None
        self.word = None
        self._mark("word")
        self.area.grid_remove()
        for part in (self.title, self.place, self.about, self.buttons):
            part.grid()
        self.detail.rowconfigure(3, weight=1)
        self.detail.rowconfigure(5, weight=0)
        self.wrap.grid_propagate(True)

    def _share_out(self):
        """While a word is open, share the panel's height between the quote and the word. In a short window the quote's
        title makes way, and then its buttons, until the word is put away."""
        if self.word is None:
            return
        s, t = self.s, self.text
        n = t.count("1.0", "end", "update", "ypixels")
        need = (n[0] if isinstance(n, tuple) else n or 0) + int(4 * s)
        least = min(need, int(QUOTE_ROOM * s))
        titles = (self.title, self.place, self.about)
        over = sum(lbl.winfo_reqheight() for lbl in titles)
        under = self.buttons.winfo_reqheight() + int(12 * s)
        room = self.detail.winfo_height() - 2 * int(self.detail.cget("pady")) - int((WORD_ROOM + 14) * s)
        if room - over - under < least:
            room += int((WORD_ROOM - SHORT_WORD_ROOM) * s)
        for parts, height in (((self.buttons,), under), (titles, over)):
            fits = room - height >= least
            for part in parts:
                part.grid() if fits else part.grid_remove()
            room -= height if fits else 0
        self.wrap.grid_propagate(False)
        if room < need <= room + 16 * s:                # (rather than have it scroll by less than a line)
            room = need
        self.wrap.config(height=max(least, min(need, room)))


class QuotesTab:
    """Everything on the tab: the search and filters, the list (`list`, a QuoteList) and the quote chosen
    (`details`, a QuoteDetails). `shown` has the quotes that pass the filters, by their names on the Shelf."""

    def __init__(self, page: LibraryPage, parent: tk.Frame):
        self.library, self.mgr, self.app = page, page.mgr, page.app
        s = self.s = page.s
        self.selected: str | None = None
        self.shown: dict[str, Quote] = {}
        self.lang, self.author, self.urn = "all", "", ""
        self._texts: list[str] = [""]                   # the urn of each choice of the Text filter
        self._search_job = None
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)

        bar = tk.Frame(f, bg=BG)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.sub = FitLabel(bar, bg=BG, fg=MUTED, font=F_UI)
        self.sub.pack(side="left")
        self.lang_bar = tk.Frame(bar, bg=BG)            # shown when there are quotes in both languages
        self.lang_chips = {}
        for key, name in (("all", "All"), *LANG_NAMES.items()):
            c = Chip(self.lang_bar, name, lambda k=key: self.set_lang(k), BG, font=F_SMALL_BOLD, padx=int(10 * s),
                     pady=int(3 * s))
            c.pack(side="left", padx=(0, 2))
            self.lang_chips[key] = c
        FlatButton(bar, "New category…", lambda: self.list.categories.new_category(), kind="ghost").pack(side="right")
        self.export_btn = FlatButton(bar, "Export…", lambda: QuoteExportDialog(self), kind="ghost")
        self.order_btn = FlatButton(bar, "Back to your order", lambda: self.list.your_order(), kind="ghost")
        hint = tk.Label(f, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left", text=(
            "To save a quote, drag over it in the reader, right-click it and choose Save quote. Put quotes and "
            "categories in any order: drag one above or below another, or onto a category to put it in there (Alt+↑ "
            "and Alt+↓ move the one picked). Double-click a quote to see it in its text, or click a word of it at the "
            "right to look it up."))
        hint.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        hint.bind("<Configure>", lambda e: hint.config(wraplength=max(200, e.width - 4)))
        self._build_filters()

        wrap = tk.Frame(f, bg=BG)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.list = QuoteList(self, wrap)
        self.empty = tk.Frame(wrap, bg=SURFACE, padx=int(24 * s), pady=int(20 * s))
        self.empty_title = tk.Label(self.empty, bg=SURFACE, fg=TEXT, font=ui_semibold(12))
        self.empty_title.pack(anchor="w")
        self.empty_lbl = tk.Label(self.empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left",
                                  wraplength=int(420 * s))
        wrap_inside(self.empty_lbl, wrap, int(420 * s), int(70 * s))
        self.empty_lbl.pack(anchor="w", pady=(4, 0))
        self.details = QuoteDetails(self, f)

    def _build_filters(self):
        s = self.s
        bar = self.filters = tk.Frame(self.frame, bg=BG)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, int(10 * s)))
        self.search = entry(bar, width=24)
        self.search.grid(row=0, column=0, sticky="ew", ipady=5, ipadx=6)
        placeholder(self.search, f"Search  ({CTRL}+F)")
        self.search.bind("<KeyRelease>", self._search_changed)
        self.search.bind("<Escape>", lambda e: (self.search.delete(0, "end"), self.refresh()))

        def choice(column, width, values, chosen):
            box = ttk.Combobox(bar, state="readonly", width=width, font=F_SMALL, values=values)
            box.set(values[0])
            box.grid(row=0, column=column, sticky="ew", padx=(int(8 * s), 0))
            box.bind("<<ComboboxSelected>>", lambda e: (box.selection_clear(), chosen(box.current())))
            return box

        self.author_box = choice(1, 17, [ANY_AUTHOR], self._author_chosen)
        self.text_box = choice(2, 17, [ANY_TEXT], self._text_chosen)
        self.kind_box = choice(3, 13, list(KINDS), lambda i: self.refresh())
        self.when_box = choice(4, 14, list(WHENS), lambda i: self.refresh())
        self.clear_btn = FlatButton(bar, "Clear", self.clear_filters, kind="ghost", font=F_SMALL, pady=4)
        self.clear_btn.grid(row=0, column=5, padx=(int(6 * s), 0))
        self.clear_btn.grid_remove()
        for column, weight in ((0, 3), (1, 2), (2, 2), (3, 1), (4, 1)):
            bar.columnconfigure(column, weight=weight)

    # ------------------------------------------------------------ search and filters
    def search_text(self) -> str:
        """What's typed in the search box."""
        return typed(self.search)

    def focus_search(self):
        """Put the cursor in the search box (Ctrl+F)."""
        self.search.focus_set()

    def _search_changed(self, _=None):
        if self._search_job:
            self.frame.after_cancel(self._search_job)
        self._search_job = self.frame.after(150, self.refresh)

    def narrowed(self) -> bool:
        """Whether there's a search, or a filter that leaves anything out."""
        return bool(self.search_text() or self.lang != "all" or self.author or self.urn
                    or self.kind_box.current() > 0 or self.when_box.current() > 0)

    def set_lang(self, lang: str):
        """Show one language's quotes, or "all"."""
        self.lang = lang
        self.refresh()

    def _author_chosen(self, i: int):
        self.author = self.author_box.cget("values")[i] if i > 0 else ""
        self.refresh()

    def _text_chosen(self, i: int):
        self.urn = self._texts[i] if i > 0 else ""
        self.refresh()

    def clear_filters(self):
        """Empty the search box, and put every filter back to showing everything."""
        if self.search_text():
            self.search.delete(0, "end")
            self.search.event_generate("<FocusOut>")        # the hint comes back
        self.lang, self.author, self.urn = "all", "", ""
        for box in (self.kind_box, self.when_box):
            box.current(0)
        self.list.tree.focus_set()
        self.refresh()

    def _choices(self, quotes: list[Quote]):
        """The authors and texts there are to choose from: those with quotes in the language picked, and the
        texts of the author picked."""
        quotes = [q for q in quotes if self.lang in ("all", q.lang)]
        authors = sorted({q.names[0] for q in quotes if q.names[0]}, key=sort_key)
        if self.author not in authors:
            self.author = ""
        texts = {q.urn: q.names[1] for q in quotes if self.author in ("", q.names[0])}
        if self.urn not in texts:
            self.urn = ""
        self._texts = ["", *sorted(texts, key=lambda u: sort_key(texts[u]))]
        self.author_box.config(values=[ANY_AUTHOR, *authors])
        self.author_box.set(self.author or ANY_AUTHOR)
        self.text_box.config(values=[ANY_TEXT, *(texts[u] for u in self._texts[1:])])
        self.text_box.set(texts.get(self.urn, ANY_TEXT))

    def mine(self) -> list[Quote]:
        """Every quote in the languages you study."""
        langs = self.app.store.languages()
        return [q for q in self.app.quotes.all() if q.lang in langs]

    def refresh(self):
        """Show the quotes that the search and the filters leave."""
        self._search_job = None
        quotes = self.mine()
        have = {q.lang for q in quotes}
        if self.lang not in have or len(have) < 2:
            self.lang = "all"
        if len(have) > 1:
            self.lang_bar.pack(side="left", padx=(16, 0))
        else:
            self.lang_bar.pack_forget()
        for k, c in self.lang_chips.items():
            c.set(k == self.lang)
        self._choices(quotes)
        self.export_btn.pack(side="right") if quotes else self.export_btn.pack_forget()
        left = narrow(quotes, self.search_text(), self.lang, self.author, self.urn,
                      KINDS[self.kind_box.get()], since(WHENS[self.when_box.get()]))
        self.shown = {q.item: q for q in left}
        n, texts = len(quotes), len({q.urn for q in quotes})
        if self.narrowed():
            self.sub.say(f"{len(left)} of {n} quote{'s' if n != 1 else ''}", f"{len(left)} of {n}")
            self.clear_btn.grid()
        else:
            said = f"{n} quote{'s' if n != 1 else ''}" if n else "No quotes yet"
            self.sub.say(*(f"{said} from {texts} text{'s' if texts != 1 else ''}",) if n else (), said)
            self.clear_btn.grid_remove()
        if left or not n and self.app.quotes.categories():      # (an empty category can be filled later)
            self.empty.place_forget()
        else:
            self.empty_title.config(text="No quotes match." if n else "No quotes yet.")
            self.empty_lbl.config(text="Clear takes away the search and the filters." if n else
                                  "Open a text from the Texts tab, drag over the passage you want, right-click it "
                                  "and choose Save quote.")
            self.empty.place(relx=0.5, rely=0.3, anchor="n")
        self.list.fill()

    # ------------------------------------------------------------ actions
    def chosen(self) -> Quote | None:
        """The quote that's chosen in the list, or None if it's a category or nothing."""
        return self.shown.get(self.selected)

    def open_quote(self):
        """Open the chosen quote's text in the reader, at the quote and with it selected; if the text isn't in the
        library any more, offer to import it again. A category is folded or unfolded instead."""
        quote = self.chosen()
        if quote is None:
            if self.list.cat_id(self.selected) is not None and self.list.tree.exists(self.selected):
                self.list.fold(self.selected, self.list.tree.item(self.selected, "open"))
            return
        if self.app.library.work(quote.urn) is None:
            if messagebox.askyesno("Open in text", f"{quote.source} isn't in your library any more, so the quote can't "
                                   "be shown in its place. Import the text again?", parent=self.mgr.top):
                self.library.open_import(urns=[quote.urn])
            return
        self.app.open_reader(quote.urn).show_quote(quote)

    def to_production(self):
        """Put the chosen quote's words in the box in Practice → Production, and have them looked over there."""
        quote = self.chosen()
        if quote is not None:
            self.mgr.open_practice("production").take(quote.lang, quote.plain)

    def copy(self, cited: bool = False):
        """Copy the chosen quote, with where it's from on a line under it if `cited`."""
        quote = self.chosen()
        if quote is not None:
            self.mgr.top.clipboard_clear()
            self.mgr.top.clipboard_append(quote.cited() if cited else quote.text)

    def remove(self):
        """Delete the chosen quote, after asking."""
        quote = self.chosen()
        if quote is None:
            return
        line = quote.line if len(quote.line) <= 120 else quote.line[:120].rstrip() + "…"
        if not messagebox.askyesno("Remove quote", f"Remove this quote from {quote.source}? It can't be brought "
                                   f"back, except by saving it again.\n\n{line}", parent=self.mgr.top):
            return
        self.app.quotes.remove(quote.item)
        self.selected = None
        self.library.quotes_changed()
