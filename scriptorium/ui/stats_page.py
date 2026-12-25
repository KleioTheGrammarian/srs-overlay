"""The Statistics page: a tab for your cards, here, one for what you read (stats_reading.py) and a look back at your week
(stats_week.py)."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING

from scriptorium.core.catch_up import PACES
from scriptorium.core.scheduler import DAY, RATING_LABELS, band_name
from scriptorium.core.store import StudyDay, pretty_deck, short_deck
from scriptorium.ui.catch_up_dialog import CatchUpDialog
from scriptorium.ui.stats_parts import Panel, Tiles
from scriptorium.ui.stats_reading import ReadingStats
from scriptorium.ui.stats_week import WeekStats
from scriptorium.ui.theme import (ACCENT, BG, F_LABEL, F_SMALL, F_TITLE, F_UI, MUTED, RATING_COLORS, SURFACE, TEXT, Chip,
                                  FitLabel, FlatButton)

WEEKS = 53                      # how far back "A year" goes

if TYPE_CHECKING:
    from scriptorium.ui.manager import Manager


class StatsPage:
    """The page, with the tab chosen showing (`tab`): "cards", "reading" or "week". It's remembered."""

    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, sticky="ew", pady=(0, int(14 * s)))
        tk.Label(head, text="Statistics", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left", padx=(0, int(14 * s)))
        self.tabs = {"cards": CardStats(self), "reading": ReadingStats(self), "week": WeekStats(self)}
        self.chips = {}
        for key, name in (("cards", "Cards"), ("reading", "Reading"), ("week", "Your week")):
            c = self.chips[key] = Chip(head, name, lambda k=key: self.show_tab(k), BG, font=F_LABEL, padx=int(12 * s),
                                       pady=int(5 * s))
            c.pack(side="left", padx=(0, 4), pady=(4, 0))
        self.scope = FitLabel(head, bg=BG, fg=MUTED, font=F_UI)
        self.scope.pack(side="right", pady=(6, 0))
        self.tab = ""
        self.choose(self.app.store.setting("stats_tab"))

    def choose(self, key: str):
        """Make this the tab that shows when the page does. (One there isn't, as from another version: the cards.)"""
        self.tab = key if key in self.tabs else "cards"
        for k, chip in self.chips.items():
            chip.set(k == self.tab)

    def show_tab(self, key: str):
        """Show a tab."""
        self.choose(key)
        self.app.store.set_setting("stats_tab", self.tab)
        self.refresh()

    def refresh(self):
        """Count everything on the tab that shows again."""
        for key, tab in self.tabs.items():
            if key != self.tab:
                tab.frame.grid_remove()
        self.tabs[self.tab].frame.grid(row=1, column=0, sticky="nsew")
        deck = self.mgr.deck
        self.scope.say(*(() if self.tab != "cards" else (pretty_deck(deck) if deck else "All cards",)), "")
        self.tabs[self.tab].refresh()

    def reading_changed(self):
        """Something was read, or marked as finished: count it, on the tabs that tell it."""
        if self.tab != "cards":
            self.tabs[self.tab].refresh()


class CardStats:
    """The tab for your cards, for the deck chosen at the left, or all of them."""

    def __init__(self, page: StatsPage):
        self.page, self.mgr, self.app = page, page.mgr, page.app
        s = page.s
        f = self.frame = tk.Frame(page.frame, bg=BG)
        f.columnconfigure((0, 1), weight=1, uniform="half")
        f.rowconfigure(2, weight=1)
        self.tiles = Tiles(f, s, ("due", "today", "streak", "recall", "cards"))
        self.tiles.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(14 * s)))
        due = Panel(f, s, 1, 0, "Due in the next 14 days")
        self.forecast = due.chart()
        self.spread_btn = FlatButton(due.head, "Spread them out…",
                                     lambda: CatchUpDialog(self.app, f.winfo_toplevel()), kind="ghost", font=F_SMALL,
                                     padx=int(6 * s), pady=0)
        self.ratings = Panel(f, s, 1, 1, "How you rated cards, last 30 days").chart()
        per_day = self.reviews = Panel(f, s, 2, 0, "", span=2)
        self.per_day = per_day.chart()
        self.spans = {}
        for key, name in (("year", "A year"), ("month", "30 days")):
            c = self.spans[key] = Chip(per_day.head, name, lambda k=key: self.show_span(k), SURFACE, font=F_SMALL,
                                       padx=int(8 * s), pady=int(2 * s))
            c.pack(side="right", padx=(4, 0))
        due.sends(self.app, "due", lambda: self.mgr.deck)
        per_day.sends(self.app, "reviews", lambda: self.mgr.deck)
        FlatButton(per_day.head, "Save as CSV…", self.save_answers, kind="ghost", font=F_SMALL, padx=int(6 * s), pady=0
                   ).pack(side="right")

    def show_span(self, key: str):
        """Have the chart of your reviews go back 30 days, or a year. It's remembered."""
        self.app.store.set_setting("stats_span", key)
        self.refresh()

    def save_answers(self):
        """Every answer you've given, as a table for a spreadsheet: this deck's, or all of them."""
        deck, top = self.mgr.deck, self.frame.winfo_toplevel()
        path = filedialog.asksaveasfilename(parent=top, title="Save your answers", defaultextension=".csv",
                                            initialfile=f"{short_deck(deck) if deck else 'Scriptorium'} answers.csv",
                                            filetypes=[("Table (CSV)", "*.csv")])
        if not path:
            return
        try:
            n = self.app.store.export_answers(path, deck)
        except OSError as e:
            messagebox.showwarning("Save as CSV", f"It couldn't be saved there: {e.strerror or e}", parent=top)
            return
        messagebox.showinfo("Save as CSV", f"Saved {n:,} answer{'s' if n != 1 else ''} to\n{path}", parent=top)

    def refresh(self):
        """Count everything again and draw it."""
        deck, now = self.mgr.deck, time.time()
        st = self.app.store.stats(now, deck)
        recall = "—" if st["recall"] is None else f"{st['recall'] * 100:.0f}%"
        say = self.tiles.say
        say("due", st["due"], f"for today · {st['review_due']} due + {st['due'] - st['review_due']} new"
            + (f" · {st['held_back']} can wait" if st["held_back"] else ""))
        say("today", st["reviewed_today"], "reviewed today")
        say("streak", st["streak"], "day streak")
        say("recall", recall, f"remembered in 30 days · aim: {st['retention'] * 100:.0f}%")
        say("cards", st["total"], f"cards · {st['new']} new · {st['learning']} learning · {st['review']} review")

        start = st["today_start"]
        fc = []
        for i, n in enumerate(st["forecast"]):
            d = datetime.fromtimestamp(start + i * DAY + 3600 * 12)
            label = "Today" if i == 0 else d.strftime("%a")
            fc.append((label if i % 2 == 0 else "", n, ACCENT,
                       f"{'Today (incl. overdue)' if i == 0 else d.strftime('%a %d %b')}: "
                       f"{n} card{'s' if n != 1 else ''}"))
        self.forecast.set_data(fc)
        if self.app.store.waiting(now) > min(PACES):
            self.spread_btn.pack(side="right")
        else:
            self.spread_btn.pack_forget()

        total = sum(st["ratings"].values()) or 1
        self.ratings.set_data([
            (str(r), n, RATING_COLORS[r],
             f"{r} · {RATING_LABELS[r]} ({band_name(r)}): {n} ({n / total * 100:.0f}%)")
            for r, n in sorted(st["ratings"].items())])

        span = "year" if self.app.store.setting("stats_span") == "year" else "month"
        for key, chip in self.spans.items():
            chip.set(key == span)
        if span == "year":
            days = self.app.store.days(now, 7 * WEEKS, deck)
            on = sum(d.answers > 0 for d in days)
            self.reviews.title.config(text=f"Reviews per week, last year: {sum(d.answers for d in days):,}, "
                                           f"on {on} day{'s' if on != 1 else ''}")
            self.per_day.set_data(weeks(days))
            return
        self.reviews.title.config(text="Reviews per day, last 30 days")
        pd = []
        for i, n in enumerate(st["per_day"]):
            d = datetime.fromtimestamp(st["month_start"] + i * DAY + 3600 * 12)
            pd.append((d.strftime("%d %b") if i % 5 == 4 or i == 29 else "", n, ACCENT,
                       f"{d:%a %d %b}: {n} review{'s' if n != 1 else ''}"))
        self.per_day.set_data(pd)


def weeks(days: list[StudyDay]) -> list[tuple[str, int, str, str]]:
    """The bars for a year: a week to a bar, with the month's name where it begins."""
    bars, month = [], None
    for i in range(0, len(days), 7):
        its = days[i:i + 7]
        first, last, n = its[0].day, its[-1].day, sum(d.answers for d in its)
        asked, knew, on = (sum(x) for x in zip(*((d.asked, d.remembered, d.answers > 0) for d in its)))
        says = f"{first:%d %b} – {last:%d %b}: {n:,} review{'s' if n != 1 else ''}"
        if n:
            says += f" on {on} day{'s' if on != 1 else ''}"
        if asked:
            says += f", {100 * knew / asked:.0f}% remembered"
        bars.append((f"{last:%b}" if last.month != month else "", n, ACCENT, says))
        month = last.month
    return bars
