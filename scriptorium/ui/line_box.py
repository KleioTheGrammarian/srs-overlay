"""The box beside the reader's page list that goes straight to a line of a poem or a section of a prose work: type its
number (343a, 2.103), or choose it from the list of them all. The line lights up for a moment when you get there, or,
with "Only this" ticked, it's all that's shown of its page."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.texts.numbering import Numbering
from scriptorium.ui import keys
from scriptorium.ui.theme import BG, F_UI, MUTED, TEXT, mix

if TYPE_CHECKING:
    from scriptorium.ui.reader import Reader

HINT = "Go to line…"
GLOW = pick("#6B4E1C", "#FFD98A")    # amber: the chosen word is violet
HOLD, FADE, STEP = 900, 900, 45     # thousandths of a second that it stays lit, that it fades, and between two shades


class LineBox:
    """The box itself (`box`), the tick beside it (`tick`), and what they do to their reader."""

    def __init__(self, reader: Reader, parent: tk.Misc):
        self.reader = reader
        self.last: int | None = None            # the place gone to, until the page is turned
        self._fading: str | None = None         # the next step of the light going out
        box = self.box = ttk.Combobox(parent, width=10, height=16, font=F_UI, postcommand=self._open)
        box.bind("<Return>", self._typed)
        box.bind("<KP_Enter>", self._typed)
        box.bind("<<ComboboxSelected>>", lambda e: self.go(box.current()))
        box.bind("<FocusIn>", self._enter)
        box.bind("<FocusOut>", lambda e: box.after_idle(self._leave))
        box.bind("<Escape>", self._give_up)
        box.bind("<MouseWheel>", lambda e: "break")         # or rolling over it would go to one line after another
        box.bind("<Enter>", lambda e: reader.status.config(
            text=f"Type a line's number, such as {self._example()}, and press Enter, or choose it from the list"
                 + keys.said("reader.goto", "   ·   ")))
        self.only = tk.BooleanVar(parent, reader.app.store.setting("reader_alone") == "1")
        self.tick = ttk.Checkbutton(parent, text="Only this", variable=self.only, command=self._ticked)
        self.tick.bind("<Enter>", lambda e: reader.status.config(
            text="Show only the line or section you go to, without the rest of its page   ·   ◀ ▶ and the arrow keys "
                 "then go to the one before or after it"))
        self.new_text()

    def new_text(self):
        """The text was read, or read again: list its numbers."""
        self.numbering = Numbering(self.reader.passages, self.reader.sections)
        self.last = None
        for w in (self.box, self.tick):
            w.config(state="normal" if self.numbering.places else "disabled")
        self.box.config(values=self.numbering.cites)
        self.rest()

    def _example(self) -> str:
        """A number from the middle of the page, to show how they're typed."""
        a, b = self.reader.pages[self.reader.page]
        return self.numbering.cites[self.numbering.on_page((a + b) // 2, b)] if self.numbering.places else ""

    # ------------------------------------------------------------ what it shows
    def rest(self):
        """Show the place gone to, or else what the box is for."""
        self._show(HINT if self.last is None else self.numbering.cites[self.last], self.last is None)

    def moved(self, place: int | None):
        """The reader is turning to a place, or to a page: then the place gone to isn't where you are any more."""
        self.last = place
        if self.box.focus_displayof() is not self.box:
            self.rest()

    def _show(self, text: str, hint: bool = False):
        self.hinting = hint
        self.box.set(text)
        self.box.config(foreground=MUTED if hint else TEXT)

    def _enter(self, _=None):
        """It's clicked: ready to be typed in."""
        if self.hinting:
            self._show("")
        self.box.after_idle(self.box.select_range, 0, "end")

    def _leave(self):
        """Something else was clicked; the box's own list doesn't count."""
        if self.box.winfo_exists() and not self._listing():
            self.rest()

    def _listing(self) -> bool:
        """Whether its list is open."""
        try:
            return bool(self.box.tk.call("winfo", "ismapped", f"{self.box}.popdown"))
        except tk.TclError:             # it has never been open
            return False

    def _open(self):
        """The list is about to open: at what's typed, or else at where you are."""
        if self.numbering.places:
            found = None if self.hinting else self.numbering.find(self.box.get(), self.here())
            k = found[0] if found else self.here()
            self._show(self.numbering.cites[k])
            self.box.current(k)

    def _give_up(self, _=None):
        self.reader.text.focus_set()
        return "break"

    # ------------------------------------------------------------ going there
    def here(self) -> int:
        """Where you are, as a number in the text's places: where you last went, or the top of the page."""
        return self.numbering.on_page(*self.reader.pages[self.reader.page]) if self.last is None else self.last

    def cite(self) -> str:
        """The number of where you are."""
        return self.numbering.cites[self.here()]

    def _typed(self, _=None):
        """Enter was pressed."""
        typed = "" if self.hinting else self.box.get().strip()
        if not typed:
            return "break"
        found, cites = self.numbering.find(typed, self.here()), self.numbering.cites
        if found is None:
            self.reader.say(f"“{typed}” isn't in this text: its numbers go from {cites[0]} to {cites[-1]}.")
            self.box.select_range(0, "end")
            return "break"
        k, exact = found
        self.go(k)
        if not exact:
            self.reader.say(f"This text doesn't mark {typed}: this is {cites[k]}, the nearest before it.")
        return "break"

    def go(self, k: int):
        """Turn to a place, by its number in the text's places, and light it up. It's your place in the text now, as
        when you turn pages."""
        reader, i = self.reader, self.numbering.places[k].passage
        reader.hint()                           # (not what was said of the last thing typed)
        reader.show_page(next(n for n, (a, b) in enumerate(reader.pages) if a <= i < b), place=k)
        self.rest()
        reader.text.focus_set()                 # so that the arrow keys turn pages again
        if reader.alone:
            return
        spans = [span for part in self.numbering.extent(k) if (span := reader.where(*part))]
        if spans:
            reader.bring_up(f"1.0+{spans[0][0]}c")
            self._light_up(spans)

    # ------------------------------------------------------------ only that
    def _ticked(self):
        """It's ticked or unticked: show only the place gone to, or its page again. It's remembered, for every text."""
        self.reader.app.store.set_setting("reader_alone", "1" if self.only.get() else "0")
        if self.last is not None:
            self.go(self.last)
        elif self.only.get():
            self.reader.say("Now go to a line or section, in the box or its list, and only that is shown.")

    def alone(self) -> list[tuple[int, int, int]] | None:
        """What to show of the text if that's only the place gone to: [(passage, first letter, the one after its
        last)], with the speaker's name over it. None if it's the whole page."""
        parts = self.numbering.extent(self.last) if self.only.get() and self.last is not None else None
        if not parts:
            return None
        passages, (first, at, _), last = self.reader.passages, parts[0], parts[-1][0]
        if at == 0 and first and passages[first - 1][2] == "sp":
            first -= 1
        its = {j: (j, a, b) for j, a, b in parts}
        return [its.get(j, (j, 0, len(passages[j][3]))) for j in range(first, last + 1)]

    def step(self, d: int):
        """Go to the next place (1) or the one before (-1), past any with nothing in them."""
        k = self.here() + d
        while 0 <= k < len(self.numbering.places) and not self.numbering.extent(k):
            k += d
        if 0 <= k < len(self.numbering.places):
            self.go(k)

    def _light_up(self, spans: list[tuple[int, int]]):
        """Light up parts of the page, as (start, end) in the text box, and let the light fade."""
        t = self.reader.text
        if self._fading:
            t.after_cancel(self._fading)
        t.tag_remove("glow", "1.0", "end")
        for a, b in spans:
            t.tag_add("glow", f"1.0+{a}c", f"1.0+{b}c")

        def fade(left: int):
            self._fading = None
            if left <= 0:
                t.tag_remove("glow", "1.0", "end")
                return
            t.tag_configure("glow", background=mix(BG, GLOW, min(1.0, left / FADE)))
            self._fading = t.after(HOLD if left > FADE else STEP, fade, FADE if left > FADE else left - STEP)

        fade(FADE + 1)
