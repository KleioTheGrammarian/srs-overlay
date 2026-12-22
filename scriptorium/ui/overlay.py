"""The pop-up card that floats over whatever you're doing.

It never takes keyboard focus on its own, so a pop-up can't eat your
typing. Click it, or press the review shortcut, to answer with the keyboard;
when you're done, focus goes back to the app you were in. A side of a card
can have a picture cut out of a manuscript and an image of your own
(card_pictures.SideView).
"""
from __future__ import annotations

import time
import tkinter as tk

from scriptorium.core import scheduler
from scriptorium.core.store import short_deck
from scriptorium.ui.card_pictures import SideView
from scriptorium.ui.platform import CTRL, shortcut_held, system
from scriptorium.ui.theme import (BG, F_BACK, F_CARD, F_CHIP, F_SMALL, F_SMALL_BOLD, LINE, MUTED, ON_COLOR,
                                  RATING_COLORS, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, hex_rgb, ui_font,
                                  ui_semibold)

LEGEND = [("Forgot", 0, 3), ("Hard", 3, 2), ("Good", 5, 4), ("Easy", 9, 1)]   # scheduler.BANDS


def deck_label(deck: str, room: int = 26) -> str:
    """A deck's name for the top of the card: its last part only, or the start of that, if there isn't room for all
    of it beside the buttons."""
    name = deck if len(deck) <= room else short_deck(deck)
    return (name if len(name) <= room else name[:room - 1].rstrip() + "…").upper()


class Overlay:
    """The pop-up, one window for as long as the app runs, hidden when there's nothing to show. `visible` says
    whether it's up, `engaged` whether it has the keyboard, `revealed` whether the answer is showing."""
    WIDTH = 470
    MARGIN = 18
    PICTURE_HEIGHT = 220        # the most a picture on a card may take

    def __init__(self, app):
        self.app = app
        s = self.s = app.scale
        self.width = int(self.WIDTH * s)
        self.visible = self.engaged = self.revealed = False
        self.cards, self.index, self.card = [], 0, None
        self.prev_fg = 0
        self.area = (0, 0, 1920, 1080)
        self.previews: dict[int, str] = {}

        win = self.win = tk.Toplevel(app.root, bg=BG)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry(f"{self.width}x200+-30000+-30000")

        pad = int(20 * s)
        body = self.body = tk.Frame(win, bg=BG, padx=pad, pady=int(14 * s))
        body.pack(fill="both", expand=True)

        # header: deck · progress · keyboard badge ...... undo  edit  close (first, so a long deck name can't push
        # them out)
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        close = FlatButton(head, "✕", self.dismiss, kind="ghost", padx=8, pady=2)
        close.pack(side="right")
        edit = self.edit_btn = FlatButton(head, "Edit", self._edit, kind="ghost", font=F_SMALL, padx=8, pady=2)
        edit.pack(side="right")
        # the last answer taken back; there while it can be
        self.undo_btn = FlatButton(head, "Undo", self.undo, kind="ghost", font=F_SMALL, padx=8, pady=2)
        self.undo_btn.bind("<Enter>", lambda e: self._undo_hint(True), add="+")
        self.undo_btn.bind("<Leave>", lambda e: self._undo_hint(False), add="+")
        self.head_buttons = (self.undo_btn, edit, close)
        self.deck_lbl = tk.Label(head, bg=BG, fg=MUTED, font=F_SMALL_BOLD)
        self.deck_lbl.pack(side="left")
        self.progress_lbl = tk.Label(head, bg=BG, fg=MUTED, font=F_SMALL)
        self.progress_lbl.pack(side="left", padx=(8, 0))
        self.kb_lbl = tk.Label(head, text="KEYBOARD", bg=SURFACE_HI, fg=TEXT_DIM,
                               font=ui_semibold(7), padx=6, pady=1)
        # a card that isn't due, shown for practice: answering it changes nothing
        self.practice_lbl = tk.Label(head, text="PRACTICE", bg=SURFACE_HI, fg=TEXT_DIM,
                                     font=ui_semibold(7), padx=6, pady=1)

        room = (self.width - 2 * pad, int(self.PICTURE_HEIGHT * s))
        self.front_lbl = tk.Label(body, bg=BG, fg=TEXT, font=F_CARD, justify="left",
                                  anchor="w", wraplength=self.width - 2 * pad)
        self.front_side = SideView(app, body, self.front_lbl, BG, *room)
        self.front_side.frame.pack(fill="x", pady=(int(10 * s), int(12 * s)))
        self.divider = tk.Frame(body, bg=LINE, height=1)
        self.back_lbl = tk.Label(body, bg=BG, fg=TEXT_DIM, font=F_BACK, justify="left",
                                 anchor="w", wraplength=self.width - 2 * pad)
        self.back_side = SideView(app, body, self.back_lbl, BG, *room)

        self.actions = tk.Frame(body, bg=BG)
        self.actions.pack(fill="x")
        self.reveal_btn = FlatButton(self.actions, "Show answer", self.reveal,
                                     kind="primary", pady=int(7 * s))
        self.rating = self._build_rating(self.actions)

        self.hint_lbl = tk.Label(body, bg=BG, fg=MUTED, font=F_SMALL, anchor="w",
                                 justify="left")
        self.hint_lbl.pack(fill="x", pady=(int(8 * s), 0))

        for w in (self.front_lbl, self.back_lbl, self.deck_lbl, self.progress_lbl, self.front_side.pic,
                  self.back_side.pic, self.front_side.img, self.back_side.img):
            w.bind("<Button-1>", lambda e: self.engage())
        win.bind("<Key>", self._on_key)

        win.update()
        self.hwnd = system.handle(win)
        system.make_overlay_window(self.hwnd)
        system.rounded_corners(self.hwnd, hex_rgb(LINE))
        system.hide(self.hwnd)

    def _build_rating(self, parent) -> tk.Frame:
        f = tk.Frame(parent, bg=BG)
        gap = int(4 * self.s)
        for i in range(10):
            r = i + 1
            f.columnconfigure(i, weight=1, uniform="chip")
            color = RATING_COLORS[r]
            chip = tk.Label(f, text=str(r), bg=SURFACE, fg=color, font=F_CHIP,
                            pady=int(6 * self.s), cursor="hand2")
            left = int(10 * self.s) if r == 4 else 0      # gap between forgot / remembered
            chip.grid(row=0, column=i, sticky="ew", padx=(left, gap if r != 10 else 0))
            chip.bind("<Enter>", lambda e, c=chip, r=r: self._hover(c, r, True))
            chip.bind("<Leave>", lambda e, c=chip, r=r: self._hover(c, r, False))
            chip.bind("<ButtonRelease-1>", lambda e, r=r: self.rate(r))
        for text, col, span in LEGEND:
            tk.Label(f, text=text, bg=BG, fg=MUTED, font=ui_font(8)).grid(
                row=1, column=col, columnspan=span, pady=(2, 0),
                padx=(int(10 * self.s) if col == 3 else 0, 0))
        return f

    # ------------------------------------------------------------ flow
    def present(self, cards, engage: bool = False, prev_fg: int = 0):
        """Pop up with these cards, one after another. `engage` gives it the keyboard at once. When it closes,
        the keyboard goes back to `prev_fg`, or else to the window that has it now."""
        self.cards, self.index = cards, 0
        self.prev_fg = prev_fg or system.foreground()
        self.area = system.work_area_of_main_monitor()
        self._show_card()
        system.show_no_activate(self.hwnd)
        self.visible = True
        if engage:
            self.engage()

    def _show_card(self):
        c = self.card = self.cards[self.index]
        self.revealed = False
        self.deck_lbl.config(text=deck_label(c.deck))
        self.progress_lbl.config(text=f"{self.index + 1} of {len(self.cards)}"
                                 if len(self.cards) > 1 else "")
        if c.practice:
            self.practice_lbl.pack(side="left", padx=(10, 0), after=self.progress_lbl)
        else:
            self.practice_lbl.pack_forget()
        self._show_undo()
        self._show_sides(c)
        for w in (self.divider, self.back_side.frame, self.rating):
            w.pack_forget()
        self.reveal_btn.pack(fill="x")
        self._default_hint()
        self._layout()

    def reveal(self):
        """Show the answer and the ratings, each with when the card would come up next."""
        if self.revealed or not self.card:
            return
        self.revealed = True
        self.previews = {} if self.card.practice else self.app.store.previews(self.card, time.time())
        self.reveal_btn.pack_forget()
        self.divider.pack(fill="x", before=self.actions, pady=(0, int(12 * self.s)))
        self.back_side.frame.pack(fill="x", before=self.actions, pady=(0, int(14 * self.s)))
        self.rating.pack(fill="x")
        self._default_hint()
        self._layout()

    def rate(self, r: int):
        """Record a rating, 1 to 10, and go on to the next card, or close after the last. Does nothing until
        the answer is showing."""
        if not self.revealed:
            return
        self.app.record(self.card, r)
        self.index += 1
        if self.index < len(self.cards):
            self._show_card()
        else:
            self.close()

    def undo(self):
        """Take back the last answer: its card comes back with the ratings showing (App.undo_answer)."""
        if not self.app.undo_answer():
            self._show_undo()               # its card has changed since the button was put there

    def take_back(self, card):
        """Show a card whose answer was taken back, with its ratings, ready for the right one. The card that was
        showing comes after it. If the pop-up has gone, it comes back with only this card."""
        if not self.visible:
            self.present([card])
        else:
            if self.index and self.cards[self.index - 1].id == card.id:
                self.index -= 1
                self.cards[self.index] = card
            else:                           # answered in an earlier pop-up
                self.cards.insert(self.index, card)
            self._show_card()
        self.reveal()

    def dismiss(self):
        """Close it without answering. The cards left stay due."""
        self.close()

    def close(self):
        """Hide it, and give the keyboard back if it had it."""
        if not self.visible:
            return
        # (on a Mac, clicking it gave it the keyboard: that goes back too)
        clicked = system.CLICK_TAKES_KEYBOARD and not self.engaged and system.foreground() == self.hwnd
        system.hide(self.hwnd)
        self.visible = False
        self.card = None
        if self.engaged:
            self.disengage()
            system.activate(self.prev_fg)
        elif clicked:
            system.activate(self.prev_fg)
        self.app.overlay_closed()

    # ------------------------------------------------------------ keyboard
    def engage(self):
        """Take keyboard focus so the card can be answered with keys."""
        if not self.visible:
            return
        if not self.engaged:
            fg = system.foreground()
            if fg and fg != self.hwnd:
                self.prev_fg = fg
        self.engaged = True
        system.set_no_activate(self.hwnd, False)
        system.activate(self.hwnd)
        self.win.focus_force()
        self.kb_lbl.pack(side="left", padx=(10, 0))
        self._default_hint()

    def disengage(self):
        """Let go of the keyboard, and go back to never taking it."""
        self.engaged = False
        system.set_no_activate(self.hwnd, True)
        self.kb_lbl.pack_forget()
        if self.visible:
            self._default_hint()

    def _on_key(self, e):
        k = e.keysym
        if k.startswith("KP_"):
            k = k[3:]
        if shortcut_held(e) and k.lower() in ("z", "greek_zeta"):       # (Z's place with a Greek layout)
            self.undo()
        elif k in ("space", "Return", "Enter"):
            self.reveal()
        elif k == "Escape":
            self.dismiss()
        elif k in ("e", "E"):
            self._edit()
        elif k.isdigit() and len(k) == 1:
            self.rate(10 if k == "0" else int(k))

    # ------------------------------------------------------------ bits
    def _edit(self):
        if self.card:
            self.app.open_card_dialog(self.card, on_saved=self._reload_card)

    def new_schedule(self):
        """The cards' schedules were worked out again (Settings): the ones still to be answered get their new ones."""
        for card in self.cards[self.index:]:
            fresh = self.app.store.get(card.id)
            if fresh:
                card.sched = fresh.sched
        if self.revealed and self.card and not self.card.practice:
            self.previews = self.app.store.previews(self.card, time.time())

    def _reload_card(self):
        if not self.card:
            return
        fresh = self.app.store.get(self.card.id)
        if fresh:
            fresh.practice = self.card.practice
            self.cards[self.index] = self.card = fresh
            self.deck_lbl.config(text=deck_label(fresh.deck))
            self._show_sides(fresh)
            self._layout()

    def _show_sides(self, card):
        """Put a card's front and back in place, each with its cutout and its image, if it has them."""
        pics, imgs = self.app.store.card_pictures(card.id), self.app.store.card_images(card.id)
        self.front_side.show(card.front, pics.get("front"), imgs.get("front"))
        self.back_side.show(card.back, pics.get("back"), imgs.get("back"))

    def _hover(self, chip, r, on):
        color = RATING_COLORS[r]
        chip.config(bg=color if on else SURFACE, fg=ON_COLOR if on else color)
        if on and self.card and self.card.practice:
            self.hint_lbl.config(fg=TEXT, text=f"{r}  ·  {scheduler.RATING_LABELS[r]}  ·  practice: still "
                                               f"due {self._due_text()}")
        elif on:
            when = self.previews.get(r, "")
            self.hint_lbl.config(fg=TEXT, text=f"{r}  ·  {scheduler.RATING_LABELS[r]}  ·  "
                                               f"{scheduler.band_name(r)}, back in {when}")
        else:
            self._default_hint()

    def _show_undo(self):
        """Show Undo while there's an answer to take back."""
        if self.app.last_answer():
            self.undo_btn.pack(side="right", after=self.edit_btn)
        else:
            self.undo_btn.pack_forget()

    def _undo_hint(self, on: bool):
        """Say which answer Undo would take back, while the mouse is on it."""
        last = self.app.last_answer() if on else None
        card = self.app.store.get(last.card_id) if last else None
        if card is None:
            self._default_hint()
            return
        front = " ".join(card.front.split()) or "the card"
        front = front if len(front) <= 24 else front[:23].rstrip() + "…"
        self.hint_lbl.config(fg=TEXT, text=f"Take back your {last.rating} for {front}  ·  {CTRL}+Z")

    def _default_hint(self):
        if self.engaged:
            undo = f"{CTRL}+Z undoes the last one  ·  " if self.app.last_answer() else ""
            text = (f"1–9, 0 = 10  ·  {undo}Esc closes" if self.revealed
                    else "Space shows the answer  ·  Esc closes")
        elif self.revealed and self.card and self.card.practice:
            text = f"Practice: your answer won't change when it's due ({self._due_text()})"
        elif self.revealed:
            text = "How easy was it? Hover a number to see when it comes back"
        else:
            key = self.app.hotkey(system.HOTKEY_REVIEW)
            text = (f"Click the card or press {key} to use the keyboard" if key
                    else "Click the card to use the keyboard")
        self.hint_lbl.config(fg=MUTED, text=text)

    def _due_text(self) -> str:
        gap = self.card.sched.due - time.time() if self.card else 0
        return f"in {scheduler.format_gap(gap)}" if gap > 0 else "now"

    def _layout(self):
        self.win.update_idletasks()
        h = self.body.winfo_reqheight()
        left, top, right, bottom = self.area
        m = int(self.MARGIN * self.s)
        x, y = right - self.width - m, max(top + m, bottom - h - m)
        self.win.geometry(f"{self.width}x{h}+{x}+{y}")
        self.win.update_idletasks()
