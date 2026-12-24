"""Help for a card that won't stick: a real sentence with its word, the words you may be mixing it up with, a hint of
your own, or setting it aside. It opens from the pop-up, once the answer shows, and from the Cards page."""
from __future__ import annotations

import sqlite3
import tkinter as tk
from tkinter import ttk

from scriptorium.core.mixups import mixups
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.gaps import Gap, gap_for
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM,
                                  FlatButton, Flow, text_box, ui_font, ui_semibold)


class StuckCard:
    """The window, one for the whole app: for another card, it goes to that one."""
    WIDTH, HEIGHT = 560, 640
    _open: "StuckCard | None" = None

    @classmethod
    def show(cls, app, card_id: int, on_done=None, parent=None) -> "StuckCard":
        """Open it for this card. `on_done` is called once anything about the card has changed; `parent` is the window
        it's put over, if any."""
        win = cls._open
        if win is None or win.app is not app or not win.top.winfo_exists():
            win = cls._open = cls(app, parent)
        else:
            win.keep_hint()
        win.on_done = on_done
        win.load(card_id)
        bring_forward(win.top)
        return win

    def __init__(self, app, parent=None):
        self.app, s = app, app.scale
        self.s = s
        self.on_done = None
        self.card = None
        self.gap: Gap | None = None
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title("A card that won't stick")
        top.minsize(int(400 * s), int(360 * s))
        pad = int(20 * s)
        foot = tk.Frame(top, bg=BG, padx=pad, pady=int(12 * s))
        foot.pack(side="bottom", fill="x")
        FlatButton(foot, "Done", self.close, kind="primary").pack(side="right")
        self.aside_btn = FlatButton(foot, "Set it aside", self.set_aside)
        self.aside_btn.pack(side="left")
        self.aside_lbl = tk.Label(foot, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.aside_lbl.pack(side="left", fill="x", expand=True, padx=(10, 10))
        self.aside_lbl.bind("<Configure>", lambda e: self.aside_lbl.config(wraplength=max(80, e.width - 4)))

        # what's above it scrolls, if the window is too low for it
        outer = tk.Frame(top, bg=BG)
        outer.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.canvas.config(yscrollcommand=self._scrolled)
        self.canvas.pack(side="left", fill="both", expand=True)
        body = self.body = tk.Frame(self.canvas, bg=BG, padx=pad, pady=int(14 * s))
        inside = self.canvas.create_window(0, 0, anchor="nw", window=body)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(inside, width=e.width))
        body.bind("<Configure>", lambda e: self.canvas.config(scrollregion=self.canvas.bbox("all")))

        self.front = self._label(body, ui_semibold(16), TEXT)
        self.back = self._label(body, F_UI, TEXT_DIM)
        self.why = self._label(body, F_SMALL, MUTED, pady=(int(6 * s), 0))

        self._head(body, "In a sentence")
        self.sentence = self._label(body, ui_font(13), TEXT)
        self.place = self._label(body, F_SMALL, MUTED, pady=(2, 0))
        row = Flow(body, gap=int(6 * s))
        row.pack(fill="x", pady=(int(8 * s), 0))
        self.another_btn = FlatButton(row, "Another", self.another, pady=4)
        self.open_btn = FlatButton(row, "Open in text", self.open_in_text, pady=4)
        self.gap_btn = FlatButton(row, "", self.toggle_gap, pady=4)
        self.row = row

        self._head(body, "You may be mixing it up with")
        self.mix = tk.Frame(body, bg=BG)
        self.mix.pack(fill="x")

        self._head(body, "Your own hint")
        self._label(body, F_SMALL, MUTED, "Something that makes you think of it: a word it sounds like, a picture, a "
                                          "phrase. The pop-up shows it when you ask, and with the answer.")
        self.hint = text_box(body, 3)
        self.hint.pack(fill="x", pady=(int(6 * s), 0))
        for w in (top, self.hint):
            keys.bind(w, "every.save", lambda e: (self.keep_hint(), "break")[1])
        self.saved = self._label(body, F_SMALL, MUTED, pady=(4, 0))
        self.hint.bind("<KeyRelease>", lambda e: self._say_saved())
        self.hint.bind("<FocusOut>", lambda e: self.keep_hint())

        top.bind("<Escape>", lambda e: self.close())
        top.bind("<MouseWheel>", self._wheel)
        top.protocol("WM_DELETE_WINDOW", self.close)
        place_center(top, int(self.WIDTH * s), int(self.HEIGHT * s), parent)
        style_window(top)

    # ------------------------------------------------------------ how it's laid out
    def _head(self, parent, text: str):
        tk.Label(parent, text=text.upper(), bg=BG, fg=MUTED, font=F_SMALL_BOLD).pack(
            anchor="w", pady=(int(18 * self.s), int(4 * self.s)))

    def _label(self, parent, font, fg, text: str = "", pady=0) -> tk.Label:
        lbl = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=fg, font=font, anchor="w", justify="left")
        lbl.pack(fill="x", pady=pady)
        lbl.bind("<Configure>", lambda e: lbl.config(wraplength=max(120, e.width - 4)))
        return lbl

    def _scrolled(self, first, last):
        self.bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(side="right", fill="y", before=self.canvas)

    def _wheel(self, e):
        if self.bar.winfo_manager() and e.widget is not self.hint:
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    # ------------------------------------------------------------ the card
    def load(self, card_id: int):
        """Show this card."""
        card = self.card = self.app.store.get(card_id)
        if card is None:
            self.close()
            return
        self.front.config(text=card.front)
        self.back.config(text=card.back)
        n = card.sched.lapses
        self.why.config(text=f"You've forgotten it {'once' if n == 1 else f'{n} times'}." if n else
                        "You've found it hard.")
        self.hint.delete("1.0", "end")
        self.hint.insert("1.0", card.hint)
        self.hint.edit_reset()
        self.saved.config(text="")
        self.gap = None
        self.another()
        self._show_mixups()
        self._show_aside()

    def another(self):
        """A sentence with the card's word, another than the one there is."""
        app, unit = self.app, self.app.vocab.unit_of(self.card.id)
        gap = None
        if unit and app.library.available:
            app.sentences.bring_up_to_date(app.library.stamp)
            try:
                gap = gap_for(app.sentences.path, app.vocab, app.library, unit, self.gap.quote.text if self.gap else "")
            except sqlite3.Error:               # (a damaged list, which is made again)
                pass
        only = gap is not None and self.gap is not None and gap.quote.text == self.gap.quote.text
        self.gap = gap
        if gap is not None:
            self.sentence.config(text=gap.quote.text)
            self.place.config(text=gap.place + ("  ·  the only one there is" if only else ""))
        else:
            self.sentence.config(text="")
            self.place.config(text=(
                "This card isn't one word, so there's no sentence for it." if not unit else
                "Import a text on the Library page to see it in a sentence." if not app.library.available else
                "Your texts are being gone through for sentences. Try Another in a moment." if app.sentences.busy else
                "None of your texts has a whole sentence with this word."))
        self._show_row()

    def _show_row(self):
        can = self.gap is not None
        self.gap_btn.config(text="Ask for it as it's written" if self.card.gap else "Ask for it in a sentence")
        self.another_btn.config(text="Another")
        busy = self.app.sentences.busy
        self.row.show(*([self.another_btn] if can or busy else []), *([self.open_btn] if can else []),
                      *([self.gap_btn] if can or self.card.gap else []))

    def open_in_text(self):
        """Open the sentence in the reader."""
        quote = self.gap.quote
        self.app.open_reader(quote.urn).go_to(*quote.start)

    def toggle_gap(self):
        """Ask for the card in a sentence with its word missing, or as it's written again."""
        self.app.store.set_gap([self.card.id], not self.card.gap)
        self._changed()
        self._show_row()

    def _show_mixups(self):
        for w in self.mix.winfo_children():
            w.destroy()
        found = mixups(self.app.vocab, self.card.id)
        if not found:
            self._label(self.mix, F_SMALL, MUTED, "None of your other cards looks like it or means the same.")
        for m in found:
            box = tk.Frame(self.mix, bg=SURFACE, padx=int(10 * self.s), pady=int(6 * self.s))
            box.pack(fill="x", pady=(0, int(4 * self.s)))
            tk.Label(box, text="looks like it" if m.looks else "means nearly the same", bg=SURFACE, fg=ACCENT_HI,
                     font=F_SMALL).pack(side="right", anchor="n", padx=(int(8 * self.s), 0))
            other = self.app.store.get(m.card_id)
            send_button(box, self.app, lambda other=other: NODES["mixup"].of(self.card, other), font=F_SMALL,
                        padx=int(4 * self.s), pady=0).pack(side="right", anchor="s")
            self._label(box, F_UI, TEXT, " ".join(m.front.split()))
            self._label(box, F_SMALL, TEXT_DIM, " ".join(m.back.split()))

    # ------------------------------------------------------------ what you can do about it
    def _say_saved(self):
        now = self.hint.get("1.0", "end-1c").strip()
        self.saved.config(text="" if now == self.card.hint else keys.said("every.save", after=" keeps it, and so does Done")
                          or "Done keeps it")

    def keep_hint(self):
        """Save your hint, if you've changed it."""
        now = self.hint.get("1.0", "end-1c").strip()
        if self.card is not None and now != self.card.hint:
            self.app.store.set_hint(self.card.id, now)
            self._changed()
            self.saved.config(text="Kept" if now else "Removed")

    def _show_aside(self):
        off = self.card.off
        self.aside_btn.config(text="Bring it back" if off else "Set it aside")
        self.aside_lbl.config(text="It's turned off: it keeps its progress, and never comes up." if off else
                              "It stops coming up till you turn it on again on the Cards page.")

    def set_aside(self):
        """Turn the card off, or on again."""
        self.app.store.set_off([self.card.id], not self.card.off)
        self._changed()
        self._show_aside()

    def _changed(self):
        """Something about the card is different: read it again, and tell the others."""
        self.card = self.app.store.get(self.card.id)
        self.app.changed()
        if self.on_done:
            self.on_done()

    def close(self):
        """Close it, with your hint kept."""
        if self.card is not None:
            self.keep_hint()
        StuckCard._open = None
        self.top.destroy()
