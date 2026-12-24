"""How translators put a word: every Latin word that stands for a Greek one in the Bible, or every Greek word that a Latin one
stands for, how often, and the verses. They come with the program (texts/across.py), so it needs no text and no internet."""
from __future__ import annotations

import re
import tkinter as tk

from scriptorium.importing import vulgate
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.texts.across import SIDES, SURE, Across, Link, Word
from scriptorium.ui.bookview import LinkText
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.table import Column, Table
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_UI, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton,
                                  greek_family,
                                  ui_font, ui_semibold)

BAR = 10                                                # the longest bar, in letters of a line
MOST = 60                                               # verses listed at first
BOOKS = {"greek": "New Testament and Psalms", "hebrew": "The rest of the Old Testament"}
ABOUT = {"greek": "These books were put into Latin from the Greek, so this is what translators made of the word.",
         "hebrew": "Here the Greek and the Latin were each put from the Hebrew: the two words only stand for the same thing."}
A_WORD = re.compile(r"[῾᾿]?[^\W\d_]+(?:[’'᾽ʼ])?")


def open_verse(app, top, lang: str, code: str, cite: str):
    """Open a verse of the Bible in the reader, in Greek or Latin, by eBible's name for its book; or, if the book isn't in the
    library, the window that imports it."""
    book = next(b for b in vulgate.books().values() if b.code == code)
    urn, cite = {"la": (book.urn, cite), "grc": (vulgate.beside(book.urn), vulgate.greek_cite(code, cite))}[lang]
    if any(w["urn"] == urn for w in app.library.works()):
        reader = app.open_reader(urn)
        for i, (_, at, kind, _, toks) in enumerate(reader.passages):
            if at == cite and kind not in ("h", "sp") and toks:
                reader.go_to(i, toks[0][0])
                break
        return
    from scriptorium.ui.import_dialog import ImportDialog
    ImportDialog(app, top, urns=[urn])


class TranslatorsWindow:
    """The window for one word. There's one for each: show(). `side` is which books are counted, "greek" or "hebrew", and
    `rows` the words listed."""
    _open: dict = {}                                    # a word's number -> its window

    @classmethod
    def show(cls, app, word: Word, parent=None) -> "TranslatorsWindow":
        """Open it for a word of the dictionaries, or bring it forward."""
        w = cls._open.get(word.id)
        if w is not None and w.top.winfo_exists():
            w.top.deiconify()
            bring_forward(w.top, w.top)
            return w
        w = cls._open[word.id] = cls(app, word, parent)
        return w

    def __init__(self, app, word: Word, parent=None):
        self.app, self.word = app, word
        self.across: Across = next(iter(app.lexicon.across.values())).across
        self.links = self.across.links(word, unsure=True)
        self.rows: list[Link] = []
        self.other = SIDES[word.lang].other
        s, fam = app.scale, greek_family(app.root)
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title(f"How translators put {word.head}")
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(1, weight=1)
        top.rowconfigure(3, weight=1)
        top.minsize(int(720 * s), int(460 * s))
        head = tk.Frame(top, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(head, text=word.head, bg=BG, fg=TEXT, font=(fam, 20, "bold")).pack(side="left")
        wrapped(head, word.gloss, fg=TEXT_DIM, font=ui_font(11)).pack(side="left", fill="x", expand=True,
                                                                     padx=(int(12 * s), 0), pady=(int(6 * s), 0))
        chips = tk.Frame(top, bg=BG)
        chips.grid(row=1, column=0, columnspan=2, sticky="w", pady=(int(10 * s), int(4 * s)))
        self.chips = {}
        for side, name in BOOKS.items():
            c = self.chips[side] = FlatButton(chips, f"{name}  {getattr(word, side):,}", lambda x=side: self.show_side(x),
                                              kind="ghost", font=ui_semibold(10), padx=int(12 * s), pady=int(5 * s))
            c.pack(side="left", padx=(0, int(4 * s)))
        self.about = wrapped(top, "", fg=MUTED, font=F_SMALL)
        self.about.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, int(8 * s)))
        self.table = Table(top, [Column(LANG_NAMES[self.other], 170), Column("Times", 60, number=True), Column("", 130,
                                                                                                               wide=True)],
                           s, fam, self.look_up)
        self.table.grid(row=3, column=0, sticky="nsew", padx=(0, int(12 * s)))
        self.table.tree.bind("<<TreeviewSelect>>", lambda e: self.show_verses())
        styles = {"": {"font": F_UI, "foreground": TEXT_DIM}, "g": {"font": (fam, 13), "foreground": TEXT},
                  "la": {"font": (fam, 13, "italic"), "foreground": TEXT}, "b": {"font": ui_semibold(10),
                                                                                 "foreground": TEXT_DIM},
                  "r": {"font": F_SMALL, "foreground": ACCENT_HI}, "note": {"font": F_SMALL, "foreground": MUTED}}
        self.text = LinkText(top, styles, s, bg=SURFACE, on_word=self._word, on_ref=self._ref, padx=16, pady=12)
        self.text.frame.grid(row=3, column=1, sticky="nsew")
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(int(10 * s), 0))
        FlatButton(foot, "Close", self.close, font=F_SMALL, pady=4).pack(side="right")
        self.entry_btn = FlatButton(foot, "Dictionary entry", self.look_up, kind="ghost", font=F_SMALL, pady=4)
        self.entry_btn.pack(side="right", padx=(0, int(6 * s)))
        self.said = wrapped(foot, "", fg=MUTED, font=F_SMALL)
        self.said.pack(side="left", fill="x", expand=True)
        top.bind("<Escape>", lambda e: self.close())
        bind_shortcut(top, "<Control-w>", lambda e: self.close())
        self.show_side("greek" if word.greek else "hebrew")
        place_center(top, int(1040 * s), int(660 * s), parent)
        style_window(top)
        bring_forward(top, top)

    def show_side(self, side: str):
        """Count the books put into Latin from the Greek, or the rest."""
        self.side = side
        for k, c in self.chips.items():
            c.config(fg=TEXT if k == side else MUTED, bg=SURFACE_HI if k == side else BG)
        self.about.config(text=ABOUT[side])
        rows = [x for x in self.links if getattr(x, side)]
        # one that turns up once, and that nothing else speaks for, is as often as not a slip in the matching
        self.rows = sorted(rows, key=lambda x: (getattr(x, side) < 2 and not x.how & SURE, -getattr(x, side)))
        most = max((getattr(x, side) for x in rows), default=1)
        self.table.fill((x.spelled, f"{getattr(x, side):,}",
                         "━" * max(1, round(BAR * getattr(x, side) / most))) for x in self.rows)
        times = getattr(self.word, side)
        found = sum(getattr(x, side) for x in rows)
        name = LANG_NAMES[self.other]
        self.said.config(text=f"{times:,} time{'' if times == 1 else 's'}. A {name} word was matched to {found:,}: the matching is "
                              "done by a program, so words listed once are often a slip.")
        self.show_verses()

    def chosen(self) -> Link | None:
        """The word that's chosen in the list."""
        i = self.table.chosen()
        return self.rows[i] if i is not None and i < len(self.rows) else None

    def show_verses(self, most: int = MOST):
        """List the verses that have the word chosen."""
        lt, link = self.text, self.chosen()
        lt.clear()
        if link is None:
            lt.write("It isn't in these books.", "s_note")
            lt.done()
            return
        places = self.across.places(self.word, link.word)
        verses = self.across.verses({n for n, _, _ in places})
        places = [p for p in places if bool(verses[p[0]].by) == (self.side == "greek")]
        places.sort(key=lambda p: verses[p[0]].book == "PSA")                   # (the New Testament first)
        titles = {b.code: b for b in vulgate.books().values()}
        at: dict[int, tuple[list, list]] = {}                   # a verse, and where the word is in its Greek and its Latin
        for n, g, l in places:
            for where, place in zip(at.setdefault(n, ([], [])), (g, l)):
                where.append(place)
        for n in list(at)[:most]:
            v = verses[n]
            book = titles.get(v.book)
            lt.write(f"{book.title if book else v.book} {v.cite.replace('.', ':')}   ", "s_b")
            for lang in SIDES:
                lt.link(f"{LANG_NAMES[lang]} text", f"{lang}|{v.book}|{v.cite}")
                lt.write("   ", "s_")
            lt.link("Side by side", f"both|{v.book}|{v.cite}")
            lt.write("\n")
            for text, starts, style in ((v.greek, at[n][0], "g"), (v.latin, at[n][1], "la")):
                done = 0
                for start in sorted(starts):
                    m = A_WORD.match(text, start)
                    end = m.end() if m else start
                    lt.runs([[text[done:start], style]])
                    lt.runs([[text[start:end], style]], ("hit",))
                    done = end
                lt.runs([[text[done:] + "\n", style]])
            lt.write("\n")
        total = getattr(link, self.side)
        if len(at) > most:
            lt.link(f"Show the next {min(MOST, len(at) - most)}", f"more|{most + MOST}")
        elif total > len(places):
            lt.write(f"The first {len(places)} of {total:,} times.", "s_note")
        lt.done()
        if most == MOST:
            lt.t.yview_moveto(0)

    # ------------------------------------------------------------ going elsewhere
    def look_up(self):
        """Open the chosen word's entry on the Dictionaries page. (A word clicked in a verse opens a dictionary into English.)"""
        link = self.chosen()
        if link is not None:
            self._word(link.word.head, None, SIDES[link.word.lang].dictionary)

    def _word(self, word: str, e, dictionary: str | None = None):
        self.app.open_manager()
        self.app.manager.show_page("dicts")
        self.app.manager.pages["dicts"].look_up(word, dictionary)

    def _ref(self, target: str):
        what, _, rest = target.partition("|")
        if what == "more":
            self.show_verses(int(rest))
            return
        code, _, cite = rest.partition("|")
        if what == "both":
            from scriptorium.ui.both_bibles import BothBibles
            BothBibles.show(self.app, code, cite, self.top)
            return
        self.open_text(what, code, cite)

    def open_text(self, lang: str, code: str, cite: str):
        """Open a verse in the reader, in Greek or Latin; or, if the book isn't in the library, the window that imports it."""
        open_verse(self.app, self.top, lang, code, cite)

    def close(self):
        """Close it."""
        self._open.pop(self.word.id, None)
        self.top.destroy()
