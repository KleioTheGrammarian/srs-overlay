"""The Your week tab of the Statistics page: a look back at the last seven days, or at seven days before that
(core/look_back.py)."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from typing import TYPE_CHECKING

from scriptorium.core.look_back import DAYS, finished_between, look_back, week
from scriptorium.core.reading import duration
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.stats_parts import Panel, Tiles
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, GOOD, MUTED, OFF_FG, SURFACE, TEXT, FlatButton

if TYPE_CHECKING:
    from scriptorium.ui.stats_page import StatsPage


def than_before(now: float, before: float, say=lambda n: f"{n:,}") -> str:
    """How a number compares with the week before's."""
    if now == before:
        return "the same as the week before" if now else "none the week before either"
    return f"{say(abs(now - before))} {'more' if now > before else 'fewer'} than the week before"


def one_line(text: str) -> str:
    """A card's side, for a list."""
    return " · ".join(line.strip() for line in text.splitlines() if line.strip())


class WeekStats:
    """The tab, for the seven days `back` weeks ago (0: up to today)."""

    def __init__(self, page: StatsPage):
        self.page, self.app = page, page.app
        self.back = 0
        s = page.s
        f = self.frame = tk.Frame(page.frame, bg=BG)
        f.columnconfigure((0, 1), weight=1, uniform="half")
        f.rowconfigure(2, weight=3)
        f.rowconfigure(3, weight=2)
        bar = tk.Frame(f, bg=BG)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, int(8 * s)))
        small = {"padx": int(9 * s), "pady": int(3 * s)}
        self.earlier = FlatButton(bar, "◀", lambda: self.go(1), **small)
        self.earlier.pack(side="left")
        self.later = FlatButton(bar, "▶", lambda: self.go(-1), **small)
        self.later.pack(side="left", padx=(int(6 * s), int(12 * s)))
        self.name = tk.Label(bar, bg=BG, fg=TEXT, font=F_LABEL)
        self.name.pack(side="left")
        send_button(bar, self.app, lambda: NODES["week"].of(week(time.time(), self.back)[0] if self.back else None),
                    font=F_SMALL).pack(side="right")
        self.tiles = Tiles(f, s, ("learned", "slipped", "words", "time"))
        self.tiles.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, int(12 * s)))
        card = (("front", "Card", 120, True, False), ("back", "Meaning", 130, True, False))
        self.learned = Panel(f, s, 2, 0, "Words you learned")
        self.learned.rows(card, height=3, selectmode="none")
        self.learned.sends(self.app, "learned")
        self.slipped = Panel(f, s, 2, 1, "What slipped")
        self.help_btn = FlatButton(self.slipped.head, "Help with it…", self.open_card, kind="ghost", font=F_SMALL,
                                   padx=int(6 * s), pady=0)
        t = self.slipped.rows((*card, ("now", "Now", 92, False, False)), height=3, selectmode="browse")
        t.bind("<<TreeviewSelect>>", lambda e: self._chosen())
        t.bind("<Double-1>", lambda e: self.open_card())
        t.bind("<Return>", lambda e: self.open_card())
        read = self.read = Panel(f, s, 3, 0, "What you read", span=2)
        self.done = tk.Label(read, bg=SURFACE, fg=GOOD, font=F_SMALL, anchor="w", justify="left")
        self.done.bind("<Configure>", lambda e: self.done.config(wraplength=max(120, e.width - 4)))
        read.rows((("text", "Text", 200, True, False), ("time", "Time", 100, False, True),
                   ("words", "Words", 90, False, True), ("pages", "Pages", 70, False, True)), height=2, selectmode="none")

    def go(self, weeks: int):
        """Go so many weeks further back (or with -1, a week on)."""
        self.back = max(0, self.back + weeks)
        self.refresh()

    def refresh(self):
        """Count it all again."""
        now, app = time.time(), self.app
        since, until = week(now, self.back)
        its = look_back(app.store, since, until, app.vocab.unit_of)
        before = look_back(app.store, *week(now, self.back + 1), app.vocab.unit_of)
        first, last = datetime.fromtimestamp(since + 6 * 3600), datetime.fromtimestamp(until - 12 * 3600)
        dates = f"{first:%d %b} to {last:%d %b %Y}".replace(" 0", " ").removeprefix("0")
        self.name.config(text=f"The last {DAYS} days · {dates}" if self.back == 0 else
                         f"The {DAYS} days before · {dates}" if self.back == 1 else dates)
        self.later.config(fg=TEXT if self.back else OFF_FG)
        say, n = self.tiles.say, len(its.learned)
        say("learned", n, f"word{'s' * (n != 1)} learned · {than_before(n, len(before.learned))}")
        n = len(its.slipped)
        say("slipped", n, f"card{'s' * (n != 1)} slipped, of {its.answered:,} answer{'s' * (its.answered != 1)} · "
            f"{than_before(n, len(before.slipped))}")
        say("words", its.read.words, f"words read, on {its.read.pages:,} page{'s' * (its.read.pages != 1)} · "
            f"{than_before(its.read.words, before.read.words)}")
        minutes, then = round(its.read.seconds / 60), round(before.read.seconds / 60)
        say("time", duration(its.read.seconds), "in your texts · "
            + than_before(minutes, then, lambda n: duration(60 * n)).replace("fewer", "less"))

        t = self.learned.tree
        t.delete(*t.get_children())
        for card, front, back in its.learned:
            t.insert("", "end", iid=str(card), values=(one_line(front), one_line(back)))
        self.learned.say_empty("" if its.learned else
                               "None in these days. A word counts as learned the first time you pass its card.")
        t = self.slipped.tree
        chosen = t.selection()
        t.delete(*t.get_children())
        for x in its.slipped:
            t.insert("", "end", iid=str(x.card), values=(one_line(x.front) + (f"  ×{x.times}" if x.times > 1 else ""),
                                                         one_line(x.back), "learning" if x.learning else "passed again"))
        t.selection_set([i for i in chosen if t.exists(i)])
        self.slipped.say_empty("" if its.slipped else "Nothing. A card slips when you knew it and then don't.")
        self._chosen()
        t = self.read.tree
        t.delete(*t.get_children())
        for title, day in its.texts:
            t.insert("", "end", values=(title, duration(day.seconds), f"{day.words:,}", day.pages))
        done = finished_between(app.library, app.finished, since, until)
        self.read.say_empty("" if its.texts else
                            "Your reading log is off, so there's no time or words here. You can turn it on under Reading."
                            if not app.reading.on else
                            "No reading time on these days. Marking something as finished doesn't add any: only time you "
                            "spend on a page in the reader counts here." if done else
                            "You weren't in a text on these days.")
        marked = [f"✓ Finished: {', '.join(done)}"] if done else []
        marked += [f"{its.notes} note{'s' * (its.notes != 1)} or highlight{'s' * (its.notes != 1)} made"] if its.notes else []
        self.done.config(text="   ·   ".join(marked), fg=GOOD if done else MUTED)
        if marked:
            self.done.pack(fill="x", after=self.read.head, pady=(int(4 * self.page.s), 0))
        else:
            self.done.pack_forget()

    def _chosen(self):
        if self.slipped.tree.selection():
            self.help_btn.pack(side="right")
        else:
            self.help_btn.pack_forget()

    def open_card(self):
        """Open the window for a card that won't stick, for the one chosen."""
        its = self.slipped.tree.selection()
        if its:
            self.app.open_stuck_card(int(its[0]), parent=self.frame.winfo_toplevel())
