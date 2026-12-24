"""The Bible in Greek and Latin side by side, a chapter at a time: point at a word and the one that stands for it is lit
in the other language; click one to see how the two are known to go together. Both come with the program
(texts/across.py)."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from scriptorium.importing import vulgate

from scriptorium.texts.across import SIDES, Across, Verse, evidence, meaning
from scriptorium.ui import keys
from scriptorium.ui.bookview import HIT_BG
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_SMALL, F_UI, MUTED, SELECT_BG, SURFACE, TEXT, TEXT_DIM, FlatButton,
                                  greek_family)

WORD = re.compile(r"[῾᾿ʼ]?[^\W\d_]+(?:[’'᾽ʼ](?!\w))?")
FIRST = ("JOH", "1.1")                                  # where it opens


class BothBibles:
    """The window; there's one. `code` and `chapter` are what's shown, and `chosen` the word that was clicked: (which
    verse, its column, where it starts)."""
    _open: BothBibles | None = None

    @classmethod
    def show(cls, app, code: str = "", cite: str = "", parent=None) -> BothBibles:
        """Open it at a verse, or bring it forward."""
        w = cls._open
        if w is None or not w.top.winfo_exists():
            w = cls._open = cls(app, parent)
        w.top.deiconify()
        bring_forward(w.top, w.top)
        if code or not w.verses:
            w.go(code or FIRST[0], cite or FIRST[1])
        return w

    def __init__(self, app, parent=None):
        self.app = app
        self.across: Across = next(iter(app.lexicon.across.values())).across
        self.books = [b for b in vulgate.books().values() if b.code in self.across.codes()]
        self.code, self.chapter, self.verses, self.chosen = "", "", [], None
        self.boxes: list[tuple[tk.Text, tk.Text]] = []
        self.lit: tuple | None = None
        s, self.family = app.scale, greek_family(app.root)
        self.s = s
        top = self.top = tk.Toplevel(app.root, bg=BG, padx=int(18 * s), pady=int(14 * s))
        top.title("The Bible in Greek and Latin")
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        top.minsize(int(700 * s), int(460 * s))
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=0, column=0, sticky="ew")
        self.book = ttk.Combobox(bar, state="readonly", values=[b.title for b in self.books], width=20, font=F_UI)
        self.book.pack(side="left")
        self.book.bind("<<ComboboxSelected>>", lambda e: self.go(self.books[self.book.current()].code))
        self.which = ttk.Combobox(bar, state="readonly", width=6, font=F_UI)
        self.which.pack(side="left", padx=(int(6 * s), 0))
        self.which.bind("<<ComboboxSelected>>", lambda e: self.go(self.code, f"{self.which.get()}.1"))
        FlatButton(bar, "◂", lambda: self.turn(-1), padx=int(8 * s), pady=2).pack(side="left", padx=(int(10 * s), 2))
        FlatButton(bar, "▸", lambda: self.turn(1), padx=int(8 * s), pady=2).pack(side="left")
        for lang in reversed(SIDES):
            FlatButton(bar, f"{SIDES[SIDES[lang].other].name} in the reader", lambda x=lang: self.in_reader(x), kind="ghost",
                       font=F_SMALL, pady=4).pack(side="right")
        self.about = wrapped(top, "", fg=MUTED, font=F_SMALL)
        self.about.grid(row=1, column=0, sticky="ew", pady=(int(6 * s), int(8 * s)))
        self.scroller = Scroller(top, bg=SURFACE)
        self.scroller.grid(row=2, column=0, sticky="nsew")
        body = self.scroller.body
        body.columnconfigure((1, 2), weight=1, uniform="both")
        foot = self.foot = tk.Frame(top, bg=BG)
        foot.grid(row=3, column=0, sticky="ew", pady=(int(8 * s), 0))
        foot.columnconfigure(0, weight=1)
        self.said = wrapped(foot, "", fg=TEXT_DIM, font=F_UI)
        self.said.grid(row=0, column=0, sticky="ew")
        self.entry_btn = FlatButton(foot, "Dictionary entry", self.look_up, kind="ghost", font=F_SMALL, pady=4)
        self.entry_btn.grid(row=0, column=1, sticky="ne")
        self.pair = None
        top.bind("<Escape>", lambda e: self.close())
        keys.bind(top, "every.close", lambda e: self.close())
        top.bind("<Prior>", lambda e: self.scroller.scroll("scroll", -1, "pages"))      # (like any long page: these stay)
        top.bind("<Next>", lambda e: self.scroller.scroll("scroll", 1, "pages"))
        place_center(top, int(1080 * s), int(720 * s), parent)
        style_window(top)

    def go(self, code: str, cite: str = "1.1"):
        """Show the chapter of a verse, with the verse at the top if it isn't the first."""
        chapters = self.across.chapters(code)
        chapter = cite.partition(".")[0]
        chapter = chapter if chapter in chapters else chapters[0]
        if (code, chapter) != (self.code, self.chapter):
            self.code, self.chapter = code, chapter
            self.verses = self.across.chapter(code, chapter)
            self.which.config(values=chapters)
            self._fill()
        book = next(b for b in self.books if b.code == code)
        self.book.set(book.title)
        self.which.set(chapter)
        self.about.config(text="The Latin was put from the Greek." if book.by else
                          "The Greek and the Latin were each put from the Hebrew, so they often go their own ways.")
        at = next((k for k, v in enumerate(self.verses) if v.cite == cite), 0)
        self.top.update_idletasks()
        self.scroller.move_to(self.boxes[at][0].winfo_y() if at else 0)

    def _fill(self):
        for w in self.scroller.body.winfo_children():
            w.destroy()
        self.boxes, self.chosen, self.lit = [], None, None
        self._say(None)
        s, body = self.s, self.scroller.body
        for n, v in enumerate(self.verses):
            tk.Label(body, text=v.cite.partition(".")[2] or v.cite, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="ne").grid(
                row=n, column=0, sticky="ne", padx=(int(12 * s), int(6 * s)), pady=(int(9 * s), 0))
            pair = []
            for col, text in enumerate((v.greek, v.latin)):
                t = tk.Text(body, wrap="word", bg=SURFACE, fg=TEXT, relief="flat", bd=0, highlightthickness=0, height=1,
                            width=10,
                            font=(self.family, 14), cursor="arrow", padx=int(6 * s), pady=int(5 * s), spacing2=int(2 * s),
                            insertwidth=0, takefocus=0)
                t.insert("1.0", text)
                t.tag_configure("on", background=SELECT_BG)
                t.tag_configure("lit", background=HIT_BG)
                t.config(state="disabled")
                t.grid(row=n, column=col + 1, sticky="new", padx=(0, int(10 * s)))
                t.bind("<Motion>", lambda e, n=n, c=col: self._point(e, n, c))
                t.bind("<Leave>", lambda e: self._light(None))
                t.bind("<ButtonRelease-1>", lambda e, n=n, c=col: self._click(e, n, c))
                t.bind("<Configure>", lambda e, t=t: self._height(t))
                pair.append(t)
            self.boxes.append(tuple(pair))

    @staticmethod
    def _height(t: tk.Text):
        """As high as what's in it."""
        lines = t.count("1.0", "end-1c", "displaylines")
        lines = (lines[0] if isinstance(lines, tuple) else lines or 0) + 1
        if int(t.cget("height")) != lines:
            t.config(height=lines)

    # ------------------------------------------------------------ pointing
    def _word_at(self, e, n: int, col: int) -> int | None:
        """Where the word under the mouse starts in its verse."""
        t = self.boxes[n][col]
        at = t.index(f"@{e.x},{e.y}")
        box = t.bbox(at)
        if not box or not (box[0] - 2 <= e.x <= box[0] + box[2] + 2 and box[1] <= e.y <= box[1] + box[3]):
            return None
        k = int(at.split(".")[1])
        return next((m.start() for m in WORD.finditer(self._text(n, col)) if m.start() <= k < m.end()), None)

    def _text(self, n: int, col: int) -> str:
        return (self.verses[n].greek, self.verses[n].latin)[col]

    def partner(self, n: int, col: int, start: int) -> int | None:
        """Where the word starts that goes with this one, or None."""
        for pair in self.verses[n].pairs:
            its = self._start(n, col, pair[col])
            if its == start:
                return pair[1 - col]
        return None

    def _start(self, n: int, col: int, at: int) -> int:
        """Where the word begins that a place is in: -que is matched by itself."""
        return next((m.start() for m in WORD.finditer(self._text(n, col)) if m.start() <= at < m.end()), at)

    def _point(self, e, n: int, col: int):
        start = self._word_at(e, n, col)
        self._light(None if start is None else (n, col, start))
        self.boxes[n][col].config(cursor="arrow" if start is None else "hand2")

    def _light(self, what: tuple | None):
        """Light up a word and the one that goes with it."""
        if what == self.lit:
            return
        self._mark("lit", self.lit, False)
        self.lit = what
        self._mark("lit", what, True)

    def _mark(self, tag: str, what: tuple | None, on: bool):
        if what is None:
            return
        n, col, start = what
        if n >= len(self.boxes):
            return
        for c, at in ((col, start), (1 - col, self.partner(n, col, start))):
            if at is None:
                continue
            t = self.boxes[n][c]
            m = WORD.match(self._text(n, c), at)
            if m and t.winfo_exists():
                getattr(t, "tag_add" if on else "tag_remove")(tag, f"1.{at}", f"1.{m.end()}")

    def _click(self, e, n: int, col: int):
        start = self._word_at(e, n, col)
        if start is not None:
            self.choose(n, col, start)

    def choose(self, n: int, col: int, start: int):
        """Choose a word: it stays lit, with its partner, and what's known of the two is said."""
        self._mark("on", self.chosen, False)
        self.chosen = (n, col, start)
        self._mark("on", self.chosen, True)
        self._say(self.verses[n], col, start, self.partner(n, col, start))

    def _heads(self, form: str) -> list:
        """The words of the dictionaries that a form can be, the likeliest first."""
        form = form.strip("῾᾿ʼ’'᾽")
        its, lex = [self.across.word(form)], self.app.lexicon.of(form)
        if lex.morph.available:
            its += [self.across.word(lemma) for lemma, _ in lex.morph.headwords(form)]
        return [w for w in its if w is not None]

    def _say(self, v: Verse | None, col: int = 0, start: int = 0, other: int | None = None):
        self.pair = None
        self.entry_btn.grid_remove()
        if v is None:
            self.said.config(text="Point at a word to light up its partner, or click it to see what's known of the two.")
            return
        form = WORD.match((v.greek, v.latin)[col], start).group()
        if other is None:
            self.said.config(text=f"{form}: nothing in the other verse was matched to it.")
            found = self._heads(form)
            self.pair = found[0] if found else None
        else:
            its = WORD.match((v.latin, v.greek)[col], other)
            partner = its.group() if its else ""
            best = None
            for mine in self._heads(form):
                keys = {w.key for w in self._heads(partner)}
                best = next(((mine, x) for x in self.across.links(mine, unsure=True) if x.word.key in keys), None)
                if best:
                    break
            if best:
                mine, link = best
                why = evidence(mine, link) or "matched in these verses"
                a, b = named(mine.head, mine.gloss), named(link.spelled, meaning(link) or link.word.gloss)
                self.said.config(text=f"{a} and {b}: {why}.")
                self.pair = mine
            else:
                self.said.config(text=f"{form} and {partner} were matched, as they keep turning up in the same verses.")
        if self.pair is not None:
            self.entry_btn.grid()

    def look_up(self):
        """Open the entry of the word that was clicked, in the dictionary to the other language."""
        if self.pair is not None:
            self.app.open_manager()
            self.app.manager.show_page("dicts")
            self.app.manager.pages["dicts"].look_up(self.pair.head, SIDES[self.pair.lang].dictionary)

    # ------------------------------------------------------------ turning
    def turn(self, d: int):
        """To the next chapter, or the one before, over the end of a book too."""
        chapters = self.across.chapters(self.code)
        k = chapters.index(self.chapter) + d
        if 0 <= k < len(chapters):
            self.go(self.code, f"{chapters[k]}.1")
            return
        codes = [b.code for b in self.books]
        n = codes.index(self.code) + d
        if 0 <= n < len(codes):
            its = self.across.chapters(codes[n])
            self.go(codes[n], f"{its[0 if d > 0 else -1]}.1")

    def in_reader(self, lang: str):
        """Open the text in the reader, at the first verse that can be seen."""
        from scriptorium.ui.translators_window import open_verse
        at = next((v for v, (t, _) in zip(self.verses, self.boxes) if t.winfo_y() >= self.scroller.at), self.verses[0])
        open_verse(self.app, self.top, lang, self.code, at.cite)

    def close(self):
        """Close it."""
        type(self)._open = None
        self.top.destroy()


def named(word: str, gloss: str) -> str:
    """A word with the first of its meanings: "λόγος (word)"."""
    first = re.split(r"[;,]", gloss)[0].strip()
    return f"{word} ({first})" if first else word
