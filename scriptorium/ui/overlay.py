"""The pop-up card that floats over whatever you're doing.

It never takes keyboard focus on its own, so a pop-up can't eat your
typing. Click it, or press the review shortcut, to answer with the keyboard;
when you're done, focus goes back to the app you were in. A side of a card
can have a picture cut out of a manuscript and an image of your own
(card_pictures.SideView).

A card can be shown as a sentence with its word missing (App.gap_for): what
the word means stays behind a button till you ask, so the sentence is tried
first. In a review you started yourself, there can be a box to type the answer
in (Settings); one that popped up by itself never has it.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

from scriptorium.core import scheduler
from scriptorium.core.keys import alone
from scriptorium.core.store import short_deck, struggling
from scriptorium.ui import keys
from scriptorium.ui.card_pictures import SideView
from scriptorium.ui.platform import notches, system
from scriptorium.ui.theme import (BG, F_BACK, F_CARD, F_CHIP, F_SMALL, F_SMALL_BOLD, LINE, MUTED, ON_COLOR,
                                  RATING_COLORS, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, FlatButton, entry, hex_rgb,
                                  ui_font, ui_semibold)

F_SENTENCE = ui_font(14)            # a sentence with a gap, longer than what's on a card
SCROLL_KEYS = ("Up", "Down", "Prior", "Next")       # on a card that's higher than the screen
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
        self.typing = False                 # there's a box to type the answer in
        self.suggested: int | None = None   # the rating that what you typed comes to
        self.gaps: dict[int, tuple] = {}    # the sentences shown since it came up: {card's id: (Gap or None, clue)}
        self.meaning_shown = False          # you've asked what this card's missing word means
        self._scrolls = False               # there's more on the card than the screen has room for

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

        # what's on the card: it scrolls when the screen isn't high enough for all of it, so that the ratings stay in sight
        view = self.view = tk.Canvas(body, bg=BG, highlightthickness=0, bd=0, width=self.width - 2 * pad, height=1,
                                     yscrollincrement=1)
        view.pack(fill="x")
        body, outer = tk.Frame(view, bg=BG), body
        self.mid = body
        view.create_window(0, 0, window=body, anchor="nw", width=self.width - 2 * pad)
        self.bar = ttk.Scrollbar(outer, orient="vertical", command=view.yview)
        view.configure(yscrollcommand=self.bar.set)
        win.bind("<MouseWheel>", lambda e: self.scroll(-round(notches(e) * 60 * s)))

        room = (self.width - 2 * pad, int(self.PICTURE_HEIGHT * s))
        self.front_lbl = tk.Label(body, bg=BG, fg=TEXT, font=F_CARD, justify="left",
                                  anchor="w", wraplength=self.width - 2 * pad)
        self.front_side = SideView(app, body, self.front_lbl, BG, *room)
        self.front_side.frame.pack(fill="x", pady=(int(10 * s), int(12 * s)))
        # under a sentence with a gap: a button for what the word means, that, and then where the sentence is from
        self.clue_btn = FlatButton(body, "Show the meaning", self.show_meaning, font=F_SMALL, padx=int(10 * s),
                                   pady=int(4 * s))
        self.clue_lbl = tk.Label(body, bg=BG, fg=TEXT_DIM, font=ui_font(11), justify="left", anchor="w",
                                 wraplength=self.width - 2 * pad)
        self.answer_box = entry(body)
        self.answer_box.config(font=ui_font(13))
        self.answer_box.bind("<Button-1>", lambda e: self.engage())
        self.answer_box.bind("<KeyRelease>", lambda e: self._name_reveal())
        self.verdict_lbl = tk.Label(body, bg=BG, fg=TEXT, font=F_SMALL, justify="left", anchor="w",
                                    wraplength=self.width - 2 * pad)
        self.divider = tk.Frame(body, bg=LINE, height=1)
        self.back_lbl = tk.Label(body, bg=BG, fg=TEXT_DIM, font=F_BACK, justify="left",
                                 anchor="w", wraplength=self.width - 2 * pad)
        self.back_side = SideView(app, body, self.back_lbl, BG, *room)
        self.own_hint_lbl = tk.Label(body, bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left", anchor="w",
                                     wraplength=self.width - 2 * pad)

        body = outer
        self.actions = tk.Frame(body, bg=BG)
        self.actions.pack(fill="x")
        self.reveal_btn = FlatButton(self.actions, "Show answer", self.reveal,
                                     kind="primary", pady=int(7 * s))
        self.rating = self._build_rating(self.actions)

        foot = tk.Frame(body, bg=BG)
        foot.pack(fill="x", pady=(int(8 * s), 0))
        # your own hint for the card, if it has one; or, once the answer shows, help if it won't stick (stuck_card.py)
        self.own_hint_btn = FlatButton(foot, "Hint", self.show_hint, kind="ghost", font=F_SMALL, padx=8, pady=0)
        self.stuck_btn = FlatButton(foot, "Not sticking?", self._help, kind="ghost", font=F_SMALL, padx=8, pady=0)
        self.hint_lbl = tk.Label(foot, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.hint_lbl.pack(side="left", fill="x", expand=True)

        for w in (self.front_lbl, self.back_lbl, self.deck_lbl, self.progress_lbl, self.front_side.pic,
                  self.back_side.pic, self.front_side.img, self.back_side.img, self.clue_lbl):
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
        self.chips: dict[int, tk.Label] = {}
        for i in range(10):
            r = i + 1
            f.columnconfigure(i, weight=1, uniform="chip")
            color = RATING_COLORS[r]
            chip = tk.Label(f, text=str(r), bg=SURFACE, fg=color, font=F_CHIP,
                            pady=int(6 * self.s), cursor="hand2")
            left = int(10 * self.s) if r == 4 else 0      # gap between forgot / remembered
            self.chips[r] = chip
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
    def present(self, cards, engage: bool = False, prev_fg: int = 0, typing: bool = False):
        """Pop up with these cards, one after another. `engage` gives it the keyboard at once. When it closes,
        the keyboard goes back to `prev_fg`, or else to the window that has it now. `typing`: with a box to type the
        answers in."""
        self.cards, self.index, self.typing, self.gaps = cards, 0, typing, {}
        self.prev_fg = prev_fg or system.foreground()
        used = self.app.store.setting("popup_screen") == "used"
        self.area = system.work_area_in_use() if used else system.work_area_of_main_monitor()
        self._show_card()
        system.show_no_activate(self.hwnd)
        self.visible = True
        if engage:
            self.engage()

    def _show_card(self):
        c = self.card = self.cards[self.index]
        self.revealed, self.suggested, self.meaning_shown = False, None, False
        self.deck_lbl.config(text=deck_label(c.deck))
        self.progress_lbl.config(text=f"{self.index + 1} of {len(self.cards)}"
                                 if len(self.cards) > 1 else "")
        if c.practice:
            self.practice_lbl.pack(side="left", padx=(10, 0), after=self.progress_lbl)
        else:
            self.practice_lbl.pack_forget()
        self._show_undo()
        self._show_sides(c)
        for w in (self.divider, self.back_side.frame, self.rating, self.answer_box, self.verdict_lbl,
                  self.own_hint_lbl, self.own_hint_btn, self.stuck_btn):
            w.pack_forget()
        self._mark_suggested()
        if c.hint:
            self.own_hint_btn.pack(side="right", before=self.hint_lbl)
        self.answer_box.delete(0, "end")
        if self.asks():
            self.answer_box.pack(fill="x", pady=(0, int(10 * self.s)), ipady=int(4 * self.s))
        self._name_reveal()
        self.reveal_btn.pack(fill="x")
        self._take_keys()
        self._default_hint()
        self._layout()
        self.view.yview_moveto(0)

    def asks(self) -> bool:
        """Whether there's a box now to type the answer in: a card with only a picture to answer with has none."""
        return self.typing and self.card is not None and not self.revealed and bool(self.card.back.strip())

    def _name_reveal(self):
        self.reveal_btn.config(text="Check" if self.asks() and self.answer_box.get().strip() else "Show answer")

    def _take_keys(self):
        """While it has the keyboard, what you type goes into the box, or, with no box, to the pop-up's own keys."""
        if self.engaged:
            (self.answer_box if self.asks() else self.win).focus_set()

    def _gap(self, card) -> tuple:
        """The sentence a card is shown as, and what its missing word means; (None, "") if it's shown as it's written.
        It stays the same until the pop-up comes up again."""
        if not card.gap:
            return None, ""
        if card.id not in self.gaps:
            self.gaps[card.id] = self.app.gap_for(card)
        return self.gaps[card.id]

    def reveal(self, again: bool = False):
        """Show the answer and the ratings, each with when the card would come up next. What you typed is checked, and
        the rating it comes to marked: it's still yours to choose. `again`: the card was answered before."""
        if self.revealed or not self.card:
            return
        typed = self.answer_box.get() if self.asks() and not again else None
        self.revealed = True
        self.answer_box.pack_forget()
        if typed is not None:
            self._say_verdict(typed)
        self.previews = {} if self.card.practice else self.app.store.previews(self.card, time.time())
        self.reveal_btn.pack_forget()
        self.divider.pack(fill="x", pady=(0, int(12 * self.s)))
        self.back_side.frame.pack(fill="x", pady=(0, int(14 * self.s)))
        self.rating.pack(fill="x")
        gap, _ = self._gap(self.card)
        if gap is not None:
            self.front_lbl.config(text=gap.quote.text)
            self._under_sentence(gap.place, F_SMALL, MUTED)
        self.show_hint()
        if struggling(self.card):
            self.stuck_btn.pack(side="right", before=self.hint_lbl)
        self._take_keys()
        self._default_hint()
        self._layout()
        if self._scrolls:                               # a long question: go on to the answer
            at = (self.verdict_lbl if typed is not None else self.divider).winfo_y()
            if at > int(self.view.cget("height")) // 3:
                self.scroll(at - self.view.canvasy(0))

    def _say_verdict(self, typed: str):
        """What was typed, and what it came to."""
        verdict = self.app.check_typed(self.card, typed, self._gap(self.card)[0])
        self.suggested = verdict.rating
        typed = " ".join(typed.split())
        self.verdict_lbl.config(text=f"You typed: {typed}\n{verdict.said}" if typed else verdict.said,
                                fg=TEXT if verdict.rating is None else RATING_COLORS[verdict.rating])
        self.verdict_lbl.pack(fill="x", pady=(0, int(10 * self.s)))
        self._mark_suggested()

    def _mark_suggested(self):
        """Fill in the number that's suggested."""
        for r, chip in self.chips.items():
            on = r == self.suggested
            chip.config(bg=RATING_COLORS[r] if on else SURFACE, fg=ON_COLOR if on else RATING_COLORS[r])

    def show_hint(self):
        """Show your own hint for the card, if it has one."""
        self.own_hint_btn.pack_forget()
        if self.card and self.card.hint:
            self.own_hint_lbl.config(text=f"Your hint: {self.card.hint}")
            self.own_hint_lbl.pack(fill="x", pady=(0, int(10 * self.s)))
            self._layout()

    def show_meaning(self):
        """Show what the word that's missing from the sentence means."""
        gap, clue = self._gap(self.card) if self.card else (None, "")
        if gap is None or self.revealed or self.meaning_shown:
            return
        self.meaning_shown = True
        self._under_sentence(clue, ui_font(11), TEXT_DIM)
        self._default_hint()
        self._layout()

    def _under_sentence(self, text: str, font, color: str):
        """Say something under a sentence with a gap, in place of the button, or under a form."""
        self.clue_btn.pack_forget()
        self.clue_lbl.config(text=text, font=font, fg=color)
        self.clue_lbl.pack(fill="x", after=self.front_side.frame, pady=(0, int(12 * self.s)))

    def _hides_meaning(self) -> bool:
        """Whether there's a meaning to ask for."""
        return (self.card is not None and not self.revealed and not self.meaning_shown
                and self._gap(self.card)[0] is not None)

    def _help(self):
        if self.card:
            self.app.open_stuck_card(self.card.id, on_done=self._reload_card)

    def rate(self, r: int):
        """Record a rating, 1 to 10, and go on to the next card, or close after the last. Does nothing until
        the answer is showing."""
        if not self.revealed:
            return
        self.app.record(self.card, r)
        self._next()

    def _next(self):
        """Go on to the next card, or close after the last."""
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
        self.reveal(again=True)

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
        self._take_keys()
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
        key = keys.of(e)
        typed = self.asks() and self.answer_box.focus_get() is self.answer_box
        if keys.is_for(e, "card.meaning") and not (typed and alone(key)):
            self.show_meaning()
            return
        if typed and key not in ("Enter", "Esc"):
            return                          # it's being typed
        if e.keysym in SCROLL_KEYS and self._scrolls:
            whole = self.view.winfo_height()
            self.scroll({"Up": -60 * self.s, "Down": 60 * self.s, "Prior": -.9 * whole, "Next": .9 * whole}[e.keysym])
        elif self.suggested and key == "Enter":
            self.rate(self.suggested)
        elif keys.is_for(e, "card.undo"):
            self.undo()
        elif key == "Enter" or keys.is_for(e, "card.show"):
            self.reveal()
        elif key == "Esc":
            self.dismiss()
        elif keys.is_for(e, "card.edit"):
            self._edit()
        else:
            n = next((n for n in range(1, 11) if keys.is_for(e, f"card.{n}")), 0)
            if n:
                self.rate(n)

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
            if fresh.off and not self.card.off:             # set aside: on to the next, with nothing recorded
                self.cards[self.index] = fresh
                self._next()
                return
            fresh.practice = self.card.practice
            self.cards[self.index] = self.card = fresh
            self.deck_lbl.config(text=deck_label(fresh.deck))
            revealed, self.revealed = self.revealed, False
            self._show_sides(fresh)
            if revealed:
                self.reveal(again=True)
            self._layout()

    def _show_sides(self, card):
        """Put a card's front and back in place, each with its cutout and its image, if it has them."""
        pics, imgs = self.app.store.card_pictures(card.id), self.app.store.card_images(card.id)
        gap, clue = self._gap(card)
        self.front_lbl.config(font=F_CARD if gap is None else F_SENTENCE)
        self.clue_lbl.pack_forget()
        self.clue_btn.pack_forget()
        if gap is None:
            self.front_side.show(card.front, pics.get("front"), imgs.get("front"))
            self.back_side.show(card.back, pics.get("back"), imgs.get("back"))
            if card.kind == "form":
                asks = "What's the form?" if "\n" in card.front.strip() else "What form is this?"
                self._under_sentence(asks, ui_font(11), TEXT_DIM)
            return
        self.front_side.show(gap.text, None)
        if self.meaning_shown:
            self._under_sentence(clue, ui_font(11), TEXT_DIM)
        else:
            self.clue_btn.pack(anchor="w", after=self.front_side.frame, pady=(0, int(12 * self.s)))
        self.back_side.show(f"{gap.word}\n{card.front}\n{card.back}", pics.get("back"), imgs.get("back"))

    def _hover(self, chip, r, on):
        color = RATING_COLORS[r]
        full = on or r == self.suggested
        chip.config(bg=color if full else SURFACE, fg=ON_COLOR if full else color)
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
        self.hint_lbl.config(fg=TEXT, text=f"Take back your {last.rating} for {front}"
                             + keys.said("card.undo", "  ·  "))

    def _default_hint(self):
        if self.engaged and self.asks():
            held = next((k for k in keys.mine.of("card.meaning") if not alone(k)), "")
            meaning = f"{keys.shown(held)} shows the meaning  ·  " if held and self._hides_meaning() else ""
            text = f"Type the answer, then Enter  ·  {meaning}Esc closes"
        elif self.engaged and self.suggested:
            text = f"Enter gives {self.suggested}, or press another number  ·  Esc closes"
        elif self.engaged:
            undo = keys.said("card.undo", after=" undoes the last one  ·  ") if self.app.last_answer() else ""
            meaning = keys.said("card.meaning", after=" the meaning  ·  ") if self._hides_meaning() else ""
            text = (f"{self._rating_keys()}{undo}Esc closes" if self.revealed
                    else f"{keys.said('card.show') or 'Enter'} shows the answer  ·  {meaning}Esc closes")
        elif self.revealed and self.card and self.card.practice:
            text = f"Practice: your answer won't change when it's due ({self._due_text()})"
        elif self.revealed:
            text = "How easy was it? Hover a number to see when it comes back"
        else:
            key = self.app.hotkey(system.HOTKEY_REVIEW)
            text = (f"Click the card or press {key} to use the keyboard" if key
                    else "Click the card to use the keyboard")
        self.hint_lbl.config(fg=MUTED, text=text)

    @staticmethod
    def _rating_keys() -> str:
        """The keys that rate a card: the numbers, unless you've chosen others."""
        if not any(keys.mine.is_mine(f"card.{n}") for n in range(1, 11)):
            return "1–9, 0 = 10  ·  "
        its = [keys.said(f"card.{n}", f"{n} is ") for n in (1, 4, 7, 10)]
        return ", ".join(x for x in its if x) + "  ·  " if any(its) else ""

    def _due_text(self) -> str:
        gap = self.card.sched.due - time.time() if self.card else 0
        return f"in {scheduler.format_gap(gap)}" if gap > 0 else "now"

    def scroll(self, by: float):
        """Go so many pixels down the card, if there's more of it than can be seen."""
        if self._scrolls:
            self.view.yview_scroll(int(by), "units")

    def _layout(self):
        left, top, right, bottom = self.area
        m = int(self.MARGIN * self.s)
        self.win.update_idletasks()
        high = self.mid.winfo_reqheight()
        self.view.config(height=high, scrollregion=(0, 0, self.mid.winfo_reqwidth(), high))
        self.win.update_idletasks()
        h = self.body.winfo_reqheight()
        over = h - (bottom - top - 2 * m)
        self._scrolls = over > 0
        if self._scrolls:                                   # as much of it as there's room for
            self.view.config(height=max(int(80 * self.s), high - over))
            self.win.update_idletasks()
            h = self.body.winfo_reqheight()
            self.bar.place(in_=self.view, relx=1.0, x=int(4 * self.s), rely=0, relheight=1.0)
        else:
            self.bar.place_forget()
            self.view.yview_moveto(0)
        x, y = right - self.width - m, max(top + m, bottom - h - m)
        self.win.geometry(f"{self.width}x{h}+{x}+{y}")
        self.win.update_idletasks()
