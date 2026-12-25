"""What the reader and the Library's Highlights tab share for highlights and notes (texts/notes.py): the four colours, the dots
to choose one with, and the box a note is written in, which saves as you type."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from scriptorium.core.look import pick
from scriptorium.texts.notes import COLORS
from scriptorium.ui.theme import F_UI, MUTED, Clickable, text_box

# behind highlighted words, and the same colours stronger: the line under a word with a note, and the dots
PAINT = {"yellow": pick("#443808", "#FFF0A0"), "green": pick("#113F2C", "#C9F2CF"),
         "blue": pick("#1D3866", "#CFE4FF"), "pink": pick("#552145", "#FFD6E8")}
STRONG = {"yellow": pick("#E9C43A", "#A87B00"), "green": pick("#7BC96F", "#2E7A32"),
          "blue": pick("#5BA7F7", "#1565C0"), "pink": pick("#E58FD0", "#AC2F8C")}
HINT = "Write a note…"
WAIT = 700              # thousandths of a second after a key before what's typed is saved


def swatches(root: tk.Misc, s: float) -> dict[str, tk.PhotoImage]:
    """A small square of each colour, with some room at its right, for a row or a menu. They're kept with the main
    window (a picture nothing refers to is gone)."""
    if not hasattr(root, "_swatches"):
        size, gap = int(11 * s), int(6 * s)
        root._swatches = {}
        for color, its in STRONG.items():
            img = root._swatches[color] = tk.PhotoImage(master=root, width=size + gap, height=size)
            img.put(its, to=(0, 0, size, size))
    return root._swatches


class ColorDots(tk.Frame):
    """The four colours to choose from, the one that's chosen filled in."""

    def __init__(self, parent, chosen: Callable[[str], None], font=F_UI):
        super().__init__(parent, bg=parent.cget("bg"))
        self.dots = {}
        for color in COLORS:
            dot = self.dots[color] = Clickable(self, text="○", bg=self.cget("bg"), fg=STRONG[color], font=font,
                                              cursor="hand2", padx=2)
            dot.pack(side="left")
            dot.bind("<ButtonRelease-1>", lambda e, c=color: chosen(c))

    def set(self, color: str):
        """Fill in this one."""
        for name, dot in self.dots.items():
            dot.config(text="●" if name == color else "○")


class WritingBox:
    """A box to write a note in (`text`). `save` is given what's in it a moment after each change, and when the cursor
    leaves it."""

    def __init__(self, parent, height: int, save: Callable[[str], None]):
        t = self.text = text_box(parent, height)
        self._save, self._job, self._had = save, None, ""
        self._hint = tk.Label(t, text=HINT, bg=t.cget("bg"), fg=MUTED, font=t.cget("font"), cursor="xterm")
        self._hint.bind("<Button-1>", lambda e: t.focus_set())
        t.bind("<KeyRelease>", self._typed)
        t.bind("<<Paste>>", lambda e: t.after_idle(self._typed), add="+")
        t.bind("<FocusOut>", lambda e: self.save())
        t.bind("<Destroy>", lambda e: self._stop())
        self.put("")

    def put(self, text: str):
        """Show a note's text. What was there is taken to be saved (see save)."""
        self._stop()
        self._had = text
        if self.written != text:
            self.text.delete("1.0", "end")
            self.text.insert("1.0", text)
            self.text.mark_set("insert", "end")
        self.text.edit_reset()                          # (Ctrl+Z stays in this note)
        self._show_hint()

    @property
    def written(self) -> str:
        """What's in the box."""
        return self.text.get("1.0", "end-1c").strip()

    def _show_hint(self):
        if self.text.get("1.0", "end-1c"):
            self._hint.place_forget()
        else:
            self._hint.place(x=0, y=0)

    def _typed(self, _=None):
        self._show_hint()
        self._stop()
        if self.written != self._had:
            self._job = self.text.after(WAIT, self.save)

    def _stop(self):
        if self._job:
            self.text.after_cancel(self._job)
            self._job = None

    def save(self):
        """Have what's typed saved now, if it's changed."""
        self._stop()
        if self.written != self._had:
            self._had = self.written
            self._save(self._had)
