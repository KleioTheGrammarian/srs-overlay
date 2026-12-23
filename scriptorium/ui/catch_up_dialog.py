"""Catching up after a break (core/catch_up.py): the button in the sidebar that offers it and says how it's going, and
the window where you choose how many cards a day."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from scriptorium.core.catch_up import USUAL
from scriptorium.core.scheduler import DAY
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.theme import ACCENT, BG, F_SMALL, MUTED, TEXT, TEXT_DIM, FlatButton, ui_font, ui_semibold


def cards(n: int) -> str:
    """"1 card", "1,200 cards"."""
    return f"{n:,} card{'' if n == 1 else 's'}"


def how_long(days: int | None, now: float) -> str:
    """"about 12 days, until 3 January"."""
    if days is None:
        return "more than two months"
    end = datetime.fromtimestamp(now + (days - 1) * DAY)
    return f"about {days} days, until {end.day} {end:%B}"


class CatchUpButton(FlatButton):
    """In the sidebar when far more is waiting than usual, and while you're catching up; otherwise it isn't there. It
    opens the window below."""

    def __init__(self, app, parent, **pack):
        super().__init__(parent, "", lambda: CatchUpDialog(app, self.winfo_toplevel()), kind="ghost", font=F_SMALL,
                         pady=int(4 * app.scale), highlightthickness=1, highlightbackground=ACCENT)
        self.app, self.where = app, pack

    def refresh(self):
        """Say what there is to say, if anything."""
        store, now = self.app.store, time.time()
        if store.catching_up():
            self.config(text=f"Catching up  ·  {store.held_back(now):,} can wait" if store.seen_due_count(now)
                        else "That's today's share  ·  More…")
        elif store.offers_catching_up(now):
            self.config(text=f"{store.waiting(now):,} waiting  ·  Spread them out…")
        else:
            self.pack_forget()
            return
        self.pack(**self.where)


class CatchUpDialog:
    """How many of the cards waiting to bring up each day, and whether new ones come too."""

    def __init__(self, app, parent):
        s, self.app = app.scale, app
        store, now = app.store, time.time()
        self.plan = plan = store.catching_up()
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(24 * s), pady=int(20 * s))
        top.title("Catch up")
        top.transient(parent)
        top.resizable(False, False)
        wide = int(430 * s)
        head = tk.Frame(top, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text=f"{cards(store.waiting(now))} waiting", bg=BG, fg=TEXT, font=ui_semibold(14)).pack(side="left")
        if plan:
            FlatButton(head, f"{store.more_today(now)} more today", self.more, font=F_SMALL).pack(side="right")
        tk.Label(top, text="Choose how many to do a day, and the rest wait their turn: those that have waited longest "
                 "come first. Nothing else about your cards changes, and you can stop at any time.", bg=BG, fg=TEXT_DIM,
                 font=ui_font(10), justify="left", wraplength=wide).pack(anchor="w", pady=(int(6 * s), int(12 * s)))
        self.new_too = tk.BooleanVar(top, plan.new_too if plan else False)
        self.pace = tk.IntVar(top, plan.per_day if plan else 0)
        self.list = tk.Frame(top, bg=BG)
        self.list.pack(fill="x")
        self.show_paces()
        ttk.Checkbutton(top, text="Bring up new cards too", variable=self.new_too, command=self.show_paces
                        ).pack(anchor="w", pady=(int(12 * s), 0))
        tk.Label(top, text="The days are a guess, if you do them every day. They count cards that come due in the "
                 "meantime. Cards you miss come back the same day, on top of these.", bg=BG, fg=MUTED, font=F_SMALL,
                 justify="left", wraplength=wide).pack(anchor="w", pady=(int(10 * s), int(16 * s)))
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x")
        FlatButton(bar, "Save" if plan else "Start", self.start, kind="primary").pack(side="right")
        if plan:
            FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
            FlatButton(bar, "Stop and bring them all up", self.stop, kind="ghost").pack(side="left", padx=(0, int(30 * s)))
        else:
            FlatButton(bar, "Not now", self.stop, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Return>", lambda e: self.start())
        top.bind("<Escape>", lambda e: top.destroy())
        top.update_idletasks()
        place_center(top, top.winfo_reqwidth(), top.winfo_reqheight(), parent)
        style_window(top)
        bring_forward(top)

    def show_paces(self):
        """List the paces, with how long each takes. It's longer when new cards come too."""
        now = time.time()
        ways = self.ways = self.app.store.ways_to_catch_up(now, self.new_too.get(), self.plan.per_day if self.plan else 0)
        if self.pace.get() not in dict(ways) and ways:
            self.pace.set(min(ways, key=lambda w: abs((w[1] or 99) - USUAL))[0])
        for w in self.list.winfo_children():
            w.destroy()
        for per_day, days in ways:
            ttk.Radiobutton(self.list, text=f"{per_day} a day:  {how_long(days, now)}", value=per_day, variable=self.pace,
                            style="TCheckbutton").pack(anchor="w", pady=int(3 * self.app.scale))
        if not ways:
            tk.Label(self.list, text="You can do these in a day or two as they are.", bg=BG, fg=TEXT,
                     font=ui_font(10)).pack(anchor="w")

    def start(self):
        """Go by the pace chosen."""
        if self.pace.get():
            self.app.store.start_catching_up(self.pace.get(), self.new_too.get(), time.time())
        self.top.destroy()
        self.app.changed()

    def more(self):
        """Bring up some more today, at the pace there is."""
        self.app.store.add_more_today(time.time())
        self.top.destroy()
        self.app.changed()

    def stop(self):
        """Bring them all up again, or leave it at that. It isn't offered for a week."""
        self.app.store.stop_catching_up(time.time())
        self.top.destroy()
        self.app.changed()
