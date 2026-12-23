"""The Statistics page."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from typing import TYPE_CHECKING

from scriptorium.core.catch_up import PACES
from scriptorium.core.scheduler import DAY, RATING_LABELS, band_name
from scriptorium.core.store import pretty_deck
from scriptorium.ui.catch_up_dialog import CatchUpDialog
from scriptorium.ui.charts import BarChart
from scriptorium.ui.theme import (ACCENT, BG, F_LABEL, F_SMALL, F_TITLE, F_UI, MUTED, RATING_COLORS, SURFACE, TEXT,
                                  FlatButton, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.manager import Manager


class StatsPage:
    """The Statistics page, for the deck chosen at the left, or all of them."""

    def __init__(self, mgr: Manager, parent):
        self.mgr, self.app = mgr, mgr.app
        s = self.s = mgr.s
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(22 * s), pady=int(16 * s))
        f.columnconfigure((0, 1), weight=1, uniform="half")
        f.rowconfigure(3, weight=1)

        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(head, text="Statistics", bg=BG, fg=TEXT, font=F_TITLE).pack(side="left")
        self.scope = tk.Label(head, bg=BG, fg=MUTED, font=F_UI)
        self.scope.pack(side="left", padx=(14, 0), pady=(6, 0))

        tiles = tk.Frame(f, bg=BG)
        tiles.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(14 * s), int(14 * s)))
        self.tiles = {}
        for i, key in enumerate(("due", "today", "streak", "recall", "cards")):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            t = tk.Frame(tiles, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else int(10 * s), 0))
            val = tk.Label(t, bg=SURFACE, fg=TEXT, font=ui_semibold(20), anchor="w")
            val.pack(fill="x")
            lbl = tk.Label(t, bg=SURFACE, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
            lbl.pack(fill="x")
            lbl.bind("<Configure>", lambda e: e.widget.config(wraplength=max(60, e.width - 4)))
            self.tiles[key] = (val, lbl)

        self.forecast = self._panel(f, 2, 0, "Due in the next 14 days")
        self.spread_btn = FlatButton(self.forecast.head, "Spread them out…",
                                     lambda: CatchUpDialog(self.app, f.winfo_toplevel()), kind="ghost", font=F_SMALL,
                                     padx=int(6 * s), pady=0)
        self.ratings = self._panel(f, 2, 1, "How you rated cards, last 30 days")
        self.per_day = self._panel(f, 3, 0, "Reviews per day, last 30 days", span=2)

    def _panel(self, parent, row, col, title, span=1) -> BarChart:
        s = self.s
        p = tk.Frame(parent, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
        p.grid(row=row, column=col, columnspan=span, sticky="nsew",
               padx=(0 if col == 0 else int(10 * s), 0), pady=(0, int(12 * s)))
        head = tk.Frame(p, bg=SURFACE)
        head.pack(fill="x")
        tk.Label(head, text=title, bg=SURFACE, fg=TEXT, font=F_LABEL, anchor="w").pack(side="left")
        chart = BarChart(p, s, height=170)
        chart.head = head               # (a button can go beside the title)
        chart.pack(fill="both", expand=True, pady=(int(6 * s), 0))
        return chart

    def refresh(self):
        """Count everything again and draw it."""
        deck, now = self.mgr.deck, time.time()
        st = self.app.store.stats(now, deck)
        self.scope.config(text=pretty_deck(deck) if deck else "All cards")
        recall = "—" if st["recall"] is None else f"{st['recall'] * 100:.0f}%"
        values = {
            "due": (st["due"], f"for today · {st['review_due']} due + {st['due'] - st['review_due']} new"
                               + (f" · {st['held_back']} can wait" if st["held_back"] else "")),
            "today": (st["reviewed_today"], "reviewed today"),
            "streak": (st["streak"], "day streak"),
            "recall": (recall, f"remembered in 30 days · aim: {st['retention'] * 100:.0f}%"),
            "cards": (st["total"], f"cards · {st['new']} new · {st['learning']} learning · "
                                   f"{st['review']} review"),
        }
        for key, (v, label) in values.items():
            val, lbl = self.tiles[key]
            val.config(text=str(v))
            lbl.config(text=label)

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

        pd = []
        for i, n in enumerate(st["per_day"]):
            d = datetime.fromtimestamp(st["month_start"] + i * DAY + 3600 * 12)
            pd.append((d.strftime("%d %b") if i % 5 == 4 or i == 29 else "", n, ACCENT,
                       f"{d:%a %d %b}: {n} review{'s' if n != 1 else ''}"))
        self.per_day.set_data(pd)
