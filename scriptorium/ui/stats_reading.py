"""The Reading tab of the Statistics page: how much you read, day by day, and each page of it, which you can put right
(core/reading.py)."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from scriptorium.core.reading import Read, duration
from scriptorium.core.scheduler import day_start_after
from scriptorium.ui import keys
from scriptorium.ui.stats_parts import Panel, Tiles
from scriptorium.ui.theme import ACCENT, BG, F_SMALL, GOOD, MUTED, SURFACE, TEXT_DIM, WARN, FlatButton, entry

if TYPE_CHECKING:
    from scriptorium.ui.stats_page import StatsPage

DAYS = 30                       # as far back as the charts and the list go


def when(at: float, now: float) -> str:
    """When something was read, by the calendar: "Today 14:05", "Mon 7 Dec, 09:12"."""
    d = datetime.fromtimestamp(at)
    ago = (datetime.fromtimestamp(now).date() - d.date()).days
    return f"{d:%a} {d.day} {d:%b}, {d:%H:%M}" if ago > 1 else f"{('Today', 'Yesterday')[max(0, ago)]} {d:%H:%M}"


class ReadingStats:
    """The tab. A line of the list is chosen to put its time and its words right under the list, or to take it out."""

    def __init__(self, page: StatsPage):
        self.page, self.app = page, page.app
        self.log = self.app.reading
        self.lines: dict[str, Read] = {}
        self._filled: tuple | None = None                   # the line the boxes were filled from, and what's in it
        self._ids: list[int] | None = None                  # the lines that were chosen when something was last said
        s = page.s
        f = self.frame = tk.Frame(page.frame, bg=BG)
        f.columnconfigure((0, 1), weight=1, uniform="half")
        f.rowconfigure(2, weight=1)
        self.tiles = Tiles(f, s, ("today", "time", "streak", "month", "all"))
        self.tiles.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(14 * s)))
        words = Panel(f, s, 1, 0, f"Words read per day, last {DAYS} days")
        words.sends(self.app, "reading")
        self.words = words.chart(110)
        self.minutes = Panel(f, s, 1, 1, f"Minutes read per day, last {DAYS} days").chart(110)
        p = self.panel = Panel(f, s, 2, 0, f"What you read, last {DAYS} days", span=2)
        self.on = tk.IntVar(master=f, value=int(self.log.on))
        ttk.Checkbutton(p.head, text="Keep this log", variable=self.on, command=self._turned,
                        style="Surface.TCheckbutton").pack(side="right")
        fix = tk.Frame(p, bg=SURFACE)
        fix.pack(side="bottom", fill="x", pady=(int(8 * s), 0))
        t = self.tree = p.rows((("when", "When", 130, False, False), ("text", "Text", 170, True, False),
                                ("place", "Page", 90, False, False), ("time", "Time", 90, False, True),
                                ("words", "Words", 90, False, True)), selectmode="extended")
        t.bind("<<TreeviewSelect>>", lambda e: self._chosen())
        keys.bind(t, "list.delete", lambda e: self.remove())
        # what puts a line right
        lbl = lambda text: tk.Label(fix, text=text, bg=SURFACE, fg=TEXT_DIM, font=F_SMALL)      # noqa: E731
        self.min_box, self.word_box = entry(fix, width=6, justify="right"), entry(fix, width=7, justify="right")
        self.save_btn = FlatButton(fix, "Save", self.save, font=F_SMALL, padx=int(10 * s), pady=int(3 * s))
        self.fix_parts = (lbl("Read for"), self.min_box, lbl("minutes, and"), self.word_box, lbl("words of it"),
                          self.save_btn)
        for box in (self.min_box, self.word_box):
            box.bind("<Return>", lambda e: self.save())
        self.remove_btn = FlatButton(fix, "Take it out", self.remove, kind="ghost", font=F_SMALL, padx=int(10 * s),
                                     pady=int(3 * s))
        self.said = tk.Label(fix, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        self.said.bind("<Configure>", lambda e: self.said.config(wraplength=max(80, e.width - 4)))
        self._chosen()

    def refresh(self):
        """Count everything again."""
        now, log = time.time(), self.log
        days = log.days(now, DAYS)
        today, month, whole, streak = days[-1], log.total(day_start_after(now, 1 - DAYS)), log.total(), log.streak(now)
        say = self.tiles.say
        say("today", today.words, "words read today")
        say("time", duration(today.seconds), "in your texts today")
        say("streak", streak, "days in a row" if streak != 1 else "day in a row")
        say("month", month.words, f"words in {DAYS} days, in {duration(month.seconds)}")
        say("all", whole.words, f"words in all, on {whole.pages:,} page{'s' * (whole.pages != 1)}")
        start = day_start_after(now, 1 - DAYS)
        for chart, of, what in ((self.words, lambda d: d.words, lambda d: f"{d.words:,} word{'s' * (d.words != 1)}"),
                                (self.minutes, lambda d: d.seconds / 60, lambda d: duration(d.seconds))):
            bars = []
            for i, day in enumerate(days):
                d = datetime.fromtimestamp(day_start_after(start, i) + 3600 * 8)
                bars.append(("Today" if i == DAYS - 1 else f"{d:%d %b}" if (DAYS - 1 - i) % 7 == 0 else "", of(day), ACCENT,
                             f"{d:%a %d %b}: {what(day)}"))
            chart.set_data(bars)
        t = self.tree
        chosen = t.selection()
        t.delete(*t.get_children())
        self.lines = {str(r.id): r for r in log.lines(start)}
        for key, r in self.lines.items():
            t.insert("", "end", iid=key, values=(when(r.at, now), r.title, r.place, duration(r.seconds),
                                                 f"{r.words:,}" if r.words else "not counted"))
        self.panel.say_empty("" if self.lines else "The log is off." if not log.on else
                             "Nothing yet. A page you've been reading comes up here when you turn to another or close the "
                             "text. Marking something as finished doesn't add it by itself.")
        t.selection_set([i for i in chosen if i in self.lines])
        self.on.set(int(log.on))
        self._chosen()

    def _turned(self):
        self.app.store.set_setting("reading_log", str(self.on.get()))
        self.refresh()

    def _chosen(self):
        """Offer what can be done with the lines chosen."""
        its = [self.lines[i] for i in self.tree.selection() if i in self.lines]
        for w in (*self.fix_parts, self.remove_btn, self.said):
            w.pack_forget()
        if len(its) == 1:
            r = its[0]
            for w in self.fix_parts:
                w.pack(side="left", padx=(0, int(6 * self.page.s)))
            if self._filled != (r.id, r.seconds, r.words):      # (else you may be typing in them)
                self._filled = (r.id, r.seconds, r.words)
                for box, n in ((self.min_box, f"{r.seconds / 60:.1f}".removesuffix(".0")), (self.word_box, str(r.words))):
                    box.delete(0, "end")
                    box.insert(0, n)
        else:
            self._filled = None
        if its:
            self.remove_btn.config(text="Take it out" if len(its) == 1 else f"Take these {len(its)} out")
            self.remove_btn.pack(side="right")
        if (chosen := [r.id for r in its]) != self._ids:            # (else it may be saying that it's saved)
            self._ids = chosen
            self._say("" if its else "It's kept on this computer only. Choose a line to correct it or take it out.")
        self.said.pack(side="left", fill="x", expand=True)

    def _say(self, text: str, color: str = MUTED):
        self.said.config(text=text, fg=color)

    def save(self):
        """Put the line chosen right."""
        its = self.tree.selection()
        if len(its) != 1:
            return
        try:
            minutes, words = float(self.min_box.get().replace(",", ".")), int(self.word_box.get().replace(",", "") or 0)
            if not (0 <= minutes <= 24 * 60 and 0 <= words <= 1_000_000):
                raise ValueError
        except ValueError:
            self._say("Those need to be numbers.", WARN)
            return
        self.log.change(self.lines[its[0]].id, minutes, words)
        self.refresh()
        self._say("Saved.", GOOD)

    def remove(self):
        """Take the lines chosen out of the log, once you've said so."""
        its = [self.lines[i] for i in self.tree.selection() if i in self.lines]
        if not its:
            return
        what = f"“{its[0].title} {its[0].place}”" if len(its) == 1 else f"these {len(its)} lines"
        if messagebox.askyesno("Reading log", f"Take {what} out of your reading log?\n\nWhat you've marked as "
                               "finished stays marked.", parent=self.frame.winfo_toplevel()):
            self.log.remove([r.id for r in its])
            self.refresh()
