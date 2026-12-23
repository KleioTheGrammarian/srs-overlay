"""Ctrl+F in the reader: a bar under the text that finds words in it (texts/find_in_text.py). Every place on the page is
marked, and Enter goes from one to the next, through the whole text."""
from __future__ import annotations

import bisect
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.lang.languages import match_key
from scriptorium.texts.find_in_text import Finder, Hit
from scriptorium.ui.bookview import word_choices
from scriptorium.ui.theme import F_SMALL, F_UI, MUTED, SURFACE, TEXT, FitLabel, FlatButton, entry

if TYPE_CHECKING:
    from scriptorium.ui.reader import Reader

FOUND = pick("#4A3F16", "#FFF0B0")
FOUND_NOW = pick("#7D5F0E", "#FFD24A")
HINT = "Accents and capitals don't matter"
WAIT = 250          # thousandths of a second after a key before it searches


class FindBar:
    """The bar. It's hidden (`frame` isn't in the window) until open()."""

    def __init__(self, reader: Reader, parent: tk.Misc, **where):
        self.reader, self.where = reader, where
        s = reader.s
        f = self.frame = tk.Frame(parent, bg=SURFACE, padx=int(16 * s), pady=int(7 * s))
        self.is_open = False
        self.hits: list[Hit] = []
        self.at = -1                        # which of them it's at
        self._job: str | None = None
        self._done: tuple[str, bool] | None = None      # what the hits are of
        tk.Label(f, text="Find", bg=SURFACE, fg=TEXT, font=F_UI).pack(side="left", padx=(0, int(8 * s)))
        self.box = entry(f, width=24)
        self.box.pack(side="left", ipady=int(3 * s), ipadx=int(5 * s))
        self.every = tk.BooleanVar(parent, reader.app.store.setting("find_forms") == "1")
        self.tick = ttk.Checkbutton(f, text="Every form of the word", variable=self.every, command=self._ticked,
                                    style="Surface.TCheckbutton")
        self.tick.pack(side="left", padx=int(12 * s))
        FlatButton(f, "✕", self.close, kind="ghost", font=F_SMALL, padx=8, pady=3).pack(side="right")
        self.next = FlatButton(f, "Next", lambda: self.step(1), font=F_SMALL, pady=3)
        self.next.pack(side="right", padx=int(6 * s))
        FlatButton(f, "Previous", lambda: self.step(-1), font=F_SMALL, pady=3).pack(side="right")
        self.says = FitLabel(f, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w")
        self.says.pack(side="left", fill="x", expand=True)
        self.says.say(HINT)
        self.box.bind("<KeyRelease>", self._typed)
        for key, d in (("<Return>", 1), ("<KP_Enter>", 1), ("<Shift-Return>", -1), ("<Down>", 1), ("<Up>", -1)):
            self.box.bind(key, lambda e, d=d: self._enter(d))
        for w in (self.box, self.tick, f):
            w.bind("<Escape>", lambda e: self.close())
        self.new_text()

    def new_text(self):
        """The text was read, or read again."""
        r = self.reader

        def headword(i, tok):
            lemma, key, pos = r.lemmas.get(tok[2], ("", "", ""))
            form = r.passages[i][3][tok[0]:tok[1]]
            if form not in keys:
                keys[form] = match_key(form)
            return r.vocab.resolve(lemma, key, pos, keys[form], r.urn, r.passages[i][0], tok[0])[:2]
        keys: dict[str, str] = {}
        self.finder = Finder(r.passages, r.lang, headword)
        self._stamp = r.app.store.version
        self._done, self.hits, self.at = None, [], -1

    # ------------------------------------------------------------ opening and closing
    def open(self, word: str = "", every: bool | None = None):
        """Show the bar, and look for this word if there's one."""
        if not self.is_open:
            self.is_open = True
            self.frame.grid(**self.where)
        if every is not None:
            self.every.set(every)
        if word:
            self.box.delete(0, "end")
            self.box.insert(0, word)
        self.box.focus_set()
        self.box.select_range(0, "end")
        self.search()

    def close(self):
        """Hide the bar and its marks. What was looked for stays in the box for next time."""
        self.is_open = False
        self._done, self.hits, self.at = None, [], -1
        self.mark()
        self.frame.grid_remove()
        self.reader.text.focus_set()
        return "break"

    # ------------------------------------------------------------ looking
    def _typed(self, e):
        if self._job:
            self.box.after_cancel(self._job)
        self._job = self.box.after(WAIT, self.search)

    def _ticked(self):
        self.reader.app.store.set_setting("find_forms", "1" if self.every.get() else "0")
        self.search()

    def _enter(self, d: int):
        if not self.search():               # (it had been found already)
            self.step(d)
        return "break"

    def search(self) -> bool:
        """Find what's in the box, unless that's been done, and go to the first place from this page on. Says whether
        there was anything new to look for."""
        if self._job:
            self.box.after_cancel(self._job)
            self._job = None
        if not self.is_open:
            return False
        r = self.reader
        text = self.box.get().strip()
        one = len(text.split()) == 1
        self.tick.config(state="normal" if one or not text else "disabled")
        want = (text, one and self.every.get())
        if self._stamp != r.app.store.version:
            self._stamp = r.app.store.version
            self.finder.forget_headwords()
        if want == self._done:
            return False
        self._done, self.names = want, []
        if want[1]:
            self.hits, self.names = self.finder.forms(
                text, lambda w: [match_key(h) for h, _ in word_choices(r.lex, w)])
        else:
            self.hits = self.finder.phrase(text)
        first = r.pages[r.page][0] if r.pages else 0
        self.at = bisect.bisect_left(self.hits, (first, 0, 0)) % len(self.hits) if self.hits else -1
        if self.hits:
            self._show()
        else:
            self.mark()
            self.says.say(HINT if not text else "No form of it is in this text" if want[1] else "Not in this text")
        return True

    def step(self, d: int):
        """Go to the next place (1) or the one before (-1), and from the last to the first."""
        if self.search() or not self.hits:
            return
        self.at = (self.at + d) % len(self.hits)
        self._show()

    def _show(self):
        """Turn to the place it's at, mark it, and say which it is."""
        r, hit = self.reader, self.hits[self.at]
        n = next(k for k, (a, b) in enumerate(r.pages) if a <= hit.pidx < b)
        if n != r.page or r.alone:
            r.show_page(n, remember=False)              # (it marks them)
        else:
            self.mark()
        r.text.update_idletasks()                       # (the bar has just opened, or the page been drawn)
        where = r.text.tag_ranges("found_now")
        if where and not r.text.bbox(where[0]):
            r.bring_up(str(where[0]))
        of = f"{self.at + 1:,} of {len(self.hits):,}"
        names = ", ".join(self.names[:3]) + ("…" if len(self.names) > 3 else "")
        self.says.say(f"{of}   ·   every form of {names}" if names else of, of)

    def mark(self):
        """Mark what's been found on the page that's showing."""
        t = self.reader.text
        for tag in ("found", "found_now"):
            t.tag_remove(tag, "1.0", "end")
        if not self.hits or not self.reader.runs:
            return
        runs: dict[int, list[tuple[int, int, int]]] = {}
        for pos, i, letter, n in self.reader.runs:
            runs.setdefault(i, []).append((pos, letter, n))
        first = bisect.bisect_left(self.hits, (min(runs), 0, 0))
        for k in range(first, len(self.hits)):
            i, a, b = self.hits[k]
            if i > max(runs):
                break
            for pos, letter, n in runs.get(i, ()):
                lo, hi = max(a, letter), min(b, letter + n)
                if lo < hi:
                    t.tag_add("found_now" if k == self.at else "found",
                              f"1.0+{pos + lo - letter}c", f"1.0+{pos + hi - letter}c")
