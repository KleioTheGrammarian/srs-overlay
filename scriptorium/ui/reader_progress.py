"""How far you are in a text, in the reader: the time you spend on each page, for the reading log (core/reading.py), what
you've finished (texts/finished.py), and the buttons at the end of each page.

A page counts as read when you go on to the next one after long enough to have read it, and is marked as finished then.
The button at its end marks it whatever the time, or takes the mark back."""
from __future__ import annotations

import time
import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.core.reading import IDLE, WORTH, Clock, duration, enough
from scriptorium.texts.finished import covers
from scriptorium.texts.passages import parts_of
from scriptorium.ui import keys
from scriptorium.ui.platform import notches, system
from scriptorium.ui.theme import BG, F_SMALL, GOOD, Flow, FlatButton

if TYPE_CHECKING:
    from scriptorium.ui.reader import Reader

EVERY = 5000                    # thousandths of a second between two looks at whether you're reading
COMPANIONS = ("manuscript_window", "translation_window")        # looking at these is reading too


class Progress:
    """One reader's. `spans` are the parts of its text that are finished."""

    def __init__(self, reader: Reader):
        self.reader, self.app = reader, reader.app
        self.log, self.finished = reader.app.reading, reader.app.finished
        self.clock = Clock(time.time())
        self.touched = 0.0                  # when the mouse or a key was last used here
        self.unread = False                 # you said you haven't finished this page after all
        self.line: int | None = None        # its line in the log, once it's been counted while you're still on it
        self.end: Flow | None = None        # the buttons at the end of the page
        self._job: str | None = None
        self.new_text()

    def new_text(self):
        """The text was read, or read again."""
        r = self.reader
        self.parts = {name: (its[0], its[-1]) for name, its in parts_of([p[1] for p in r.passages]).items()}
        self.read_marks()

    def read_marks(self):
        """Look again at what's finished."""
        self.spans = self.finished.spans(self.reader.urn, len(self.reader.passages))

    # ------------------------------------------------------------ time
    def start(self):
        """The window is open: count from now on."""
        def touched(_):
            self.touched = time.time()
        for what in ("<Key>", "<Button>", "<Motion>", "<MouseWheel>"):
            self.reader.top.bind(what, touched, add="+")
        self.reader.text.bind("<Configure>", lambda e: self._fit_end(), add="+")
        self.reader.text.bind("<Destroy>", lambda e: self._stop_looking(), add="+")
        self._look()

    def _look(self):
        self.tell(time.time())
        self._job = self.app.root.after(EVERY, self._look)

    def stop(self):
        """The window is closing: put the time on its page in the log."""
        self._stop_looking()
        self.leave()

    def _stop_looking(self):
        if self._job:
            self.app.root.after_cancel(self._job)
            self._job = None

    def tell(self, now: float):
        """Tell the clock whether you're reading: this window is the one in use, or one beside it, and you've used the
        mouse or a key not too long ago."""
        self.clock.tell(now, self.in_use() and min(system.idle_ms() / 1000, now - self.touched) < IDLE)

    def in_use(self) -> bool:
        """Whether the keyboard is with this window, or with the text's manuscript or translation."""
        r = self.reader
        tops = [r.top] + [w.top for name in COMPANIONS if (w := r._beside(name))]
        try:
            focus = r.top.focus_displayof()
        except KeyError:                    # (a drop-down list, which Tkinter doesn't know)
            return True
        return focus is not None and focus.winfo_toplevel() in tops

    # ------------------------------------------------------------ pages
    def words(self) -> int:
        """How many words are on the page."""
        a, b = self.reader.pages[self.reader.page]
        return sum(len(p[4]) for p in self.reader.passages[a:b])

    def leave(self, going_on: bool = False):
        """Leave the page: put the time in the log, and if you're going on to the next page and have been on this one
        long enough to have read it, its words too, and mark it as finished."""
        r = self.reader
        if not r.pages:
            return
        self.tell(time.time())
        words, seconds = self.words(), self.clock.seconds
        read = going_on and not self.unread and self.line is None and enough(words, seconds)
        if self.log.on and self.line is not None:
            if seconds:
                self.log.more(self.line, seconds)
                self.app.reading_changed(r)
        elif self.log.on and (read or seconds >= WORTH):
            says = self._write(words if read else 0)
            if read:
                self.mark(*self._page(), quiet=True)
                r.status.config(text=says)
        self.clock.start_again()
        self.unread, self.line = False, None

    def _write(self, words: int) -> str:
        """Put the time on the page in the log, with its words if you've read it; what to say about that."""
        r, seconds = self.reader, self.clock.seconds
        title = ", ".join(x for x in (r.work.get("author"), r.work.get("title")) if x)
        line = self.log.add(r.urn, title, r.labels[r.page], seconds, words)
        self.line = line if words else None
        self.clock.start_again()
        self.app.reading_changed(r)
        return (f"{r.labels[r.page]} is finished: {words:,} words in {duration(seconds)}   ·   it's in your reading log, on "
                "the Statistics page")

    # ------------------------------------------------------------ what's finished
    def _page(self) -> tuple[int, int]:
        a, b = self.reader.pages[self.reader.page]
        return a, max(a, b - 1)

    def done(self, page: int | None = None) -> bool:
        """Whether a page is finished: the one that's showing, or this one."""
        a, b = self._page() if page is None else (self.reader.pages[page][0], self.reader.pages[page][1] - 1)
        return covers(self.spans, a, b)

    def mark(self, first: int, last: int, quiet: bool = False):
        """Mark everything from one passage to another as finished."""
        r = self.reader
        if self.finished.mark({**r.work, "urn": r.urn}, r.passages, first, last):
            self.changed(quiet)

    def finish(self, span: tuple[int, int] | None = None):
        """The buttons at the end of the page: you've finished it, or all of what ends with it (`span`). If you've been on
        the page long enough, it's in the log as read too."""
        self.unread = False
        self.tell(time.time())
        says = "Marked as finished"
        if self.log.on and self.line is None:
            words = self.words()
            says = (self._write(words) if enough(words, self.clock.seconds) else
                    f"{says}   ·   not counted in your reading log: you weren't on this page long enough to have read it")
        self.mark(*(span or self._page()))
        self.reader.say(says)

    def unfinish_page(self):
        """Take the page's mark back, and if it was counted just now, that too."""
        r, self.unread = self.reader, True
        if self.line is not None:
            self.clock.seconds += self.log.take_back(self.line)
            self.line = None
        self.finished.unmark({**r.work, "urn": r.urn}, r.passages, *self._page())
        self.changed()

    def changed(self, quiet: bool = False):
        """Something was marked, or its mark taken back: show it, here (unless the page is about to change) and on the
        Library page."""
        self.read_marks()
        self.reader.name_pages()
        if not quiet:
            y = self.reader.text.yview()[0]
            self.reader.render()
            self.reader.text.yview_moveto(y)
        self.app.reading_changed(self.reader)

    def changed_elsewhere(self):
        """Something was marked on the Library page, or its mark taken back."""
        if self.finished.spans(self.reader.urn, len(self.reader.passages)) != self.spans:
            self.read_marks()
            self.reader.name_pages()
            self.show_end()

    def names(self) -> list[str]:
        """What each page is called in the list of them, with a tick before those that are finished."""
        return [("✓ " if self.done(n) else "") + label for n, label in enumerate(self.reader.labels)]

    def _larger(self) -> tuple[str, tuple[int, int]] | None:
        """What else ends with this page and could be marked: its book, or the text. (what to call it, its passages)"""
        r, (first, last) = self.reader, self._page()
        end = len(r.passages) - 1
        title = r.work.get("title") or r.title_name
        spans = [(f"{title} {part}", span) for part, span in self.parts.items() if span[1] == last]
        spans += [(title, (0, end))] if last == end else []
        return next(((name, span) for name, span in spans if span[0] < first and not covers(self.spans, *span)), None)

    def show_end(self):
        """Put the buttons at the end of the page: what to mark as finished, a sheet to print, and the next page. When
        only a line or section of it is showing, there are none."""
        r, t = self.reader, self.reader.text
        if self.end is not None:
            self.end.destroy()                  # (which takes it out of the text)
            self.end = None
        if r.alone or not r.pages:
            return
        s = r.s
        f = self.end = Flow(t, gap=int(8 * s))
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(5 * s)}
        if self.done():
            tick = tk.Label(f, text="✓ Finished", bg=BG, fg=GOOD, **small)
            row = [tick, FlatButton(f, "Undo", self.unfinish_page, kind="ghost", **small)]
        else:
            row = [FlatButton(f, "Mark this page finished", self.finish, **small)]
        if larger := self._larger():
            row.append(FlatButton(f, f"Mark all of {larger[0]} finished", lambda: self.finish(larger[1]), **small))
        sheet = FlatButton(f, "Reading sheet…", r.reading_sheet, kind="ghost", **small)
        about = ("Make a sheet of this page to print, with room to write between the lines and the words you don't know "
                 "below" + keys.said("reader.sheet", "   ·   "))
        sheet.bind("<Enter>", lambda e: r.status.config(text=about), add="+")
        sheet.bind("<Leave>", lambda e: r.hint(), add="+")
        row.append(sheet)
        if r.page < len(r.pages) - 1:
            row.append(FlatButton(f, "Next page  ▶", lambda: r.turn(1), **small))
        for w in (f, *row):
            w.bind("<MouseWheel>", lambda e: (t.yview_scroll(int(-notches(e)) * 4, "units"), "break")[1])
        f.show(*row)
        t.configure(state="normal")
        t.window_create("end-1c", window=f, align="top")
        t.tag_add("page_end", "end-2c", "end")
        t.configure(state="disabled")
        self._fit_end()

    def _fit_end(self):
        """Give the buttons the width there is, so that they go on to another line where they must."""
        room = self.reader._line_room()
        if self.end is not None and room < 10 ** 6:
            self.end.config(width=max(60, room - self.margin()))

    def margin(self) -> int:
        """How far in the buttons start: under the text, which verse has further in."""
        return int(60 * self.reader.s) if self.reader.verse else 0
