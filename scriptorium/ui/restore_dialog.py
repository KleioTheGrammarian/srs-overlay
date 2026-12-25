"""Settings → Go back to a copy: the copies of your cards in the backups folder, what's in each, and going back to one
(core/backups.py)."""
from __future__ import annotations

import sqlite3
import time
import tkinter as tk
from tkinter import messagebox, ttk

from scriptorium.core import backups
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.platform import system
from scriptorium.ui.theme import BG, F_SMALL, F_UI, MUTED, TEXT, FlatButton, ui_semibold


def on_day(when: float) -> str:
    """A time, as the window says it: "Thu 24 Dec 2026, 19:12"."""
    return time.strftime("%a %d %b %Y, %H:%M", time.localtime(when)).replace(" 0", " ", 1)


def number(n: int, what: str) -> str:
    """So many of something: "1,204 cards", "1 card"."""
    return f"{n:,} {what}{'s' if n != 1 else ''}"


class RestoreDialog:
    """The window. Going back copies how things are now first, and starts the app again."""

    def __init__(self, app, parent):
        self.app = app
        s = app.scale
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Go back to a copy")
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        tk.Label(top, text="Go back to a copy", bg=BG, fg=TEXT, font=ui_semibold(13), anchor="w").grid(
            row=0, column=0, sticky="ew")
        about = tk.Label(top, text="Each has your cards, their history and what else is kept with them, as they were then: "
                                   "quotes, notes in texts, texts you added yourself and settings. Your library and the Notes "
                                   "page aren't in it.",
                         bg=BG, fg=MUTED, font=F_UI, anchor="w", justify="left", wraplength=int(560 * s))
        about.grid(row=1, column=0, sticky="ew", pady=(2, int(12 * s)))
        about.bind("<Configure>", lambda e: about.config(wraplength=e.width))
        wrap = tk.Frame(top, bg=BG)
        wrap.grid(row=2, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(wrap, columns=("when", "cards", "answers", "why"), show="headings", selectmode="browse",
                                     height=8)
        for key, name, width, right in (("when", "When", 190, False), ("cards", "Cards", 80, True),
                                        ("answers", "Answers", 90, True), ("why", "Made", 190, False)):
            t.heading(key, text=name, anchor="e" if right else "w")
            t.column(key, width=int(width * s), anchor="e" if right else "w", stretch=key == "why")
        bar = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=bar.set)
        t.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        self.copies = backups.all_copies(app.backups_dir)
        for i, c in enumerate(self.copies):
            t.insert("", "end", iid=str(i), values=(on_day(c.when), f"{c.cards:,}", f"{c.answers:,}", c.why))
        self.now = backups.look_into(app.store.path)
        self.said = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left", wraplength=int(560 * s))
        self.said.grid(row=3, column=0, sticky="ew", pady=(int(10 * s), 0))
        self.said.config(text=f"Now: {number(self.now[0], 'card')}, {number(self.now[1], 'answer')}." if self.copies else
                         "There are no copies yet. One is made on each day that your cards have changed.")
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=4, column=0, sticky="ew", pady=(int(12 * s), 0))
        FlatButton(foot, "Open the folder", lambda: system.open_path(app.backups_dir), kind="ghost").pack(side="left")
        self.go_btn = FlatButton(foot, "Go back to it…", self.go, kind="primary")
        if self.copies:
            self.go_btn.pack(side="right")
            t.selection_set("0")
        FlatButton(foot, "Close", top.destroy, kind="ghost").pack(side="right", padx=(0, 8))
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, int(620 * s), int(470 * s), parent)
        style_window(top)
        bring_forward(top, t)

    def go(self):
        """Go back to the copy that's chosen, after asking."""
        chosen = self.tree.selection()
        if not chosen:
            return
        c = self.copies[int(chosen[0])]
        text = (f"Go back to how your cards were on {on_day(c.when)}?\n\nThere were {number(c.cards, 'card')} then, and "
                f"{number(c.answers, 'answer')}; now there are {self.now[0]:,} and {self.now[1]:,}. What you've done since is "
                "undone. A copy of how things are now is made first, so you can come back to that the same way.\n\n"
                "Scriptorium will start again.")
        if self.app.store.setting("sync_on") == "1":
            text += " As it's kept in step with another computer, Settings will then ask which of the two should count."
        if not messagebox.askyesno("Go back to a copy", text, icon="warning", default="no", parent=self.top):
            return
        try:
            self.app.go_back(c.path)
        except (OSError, sqlite3.Error) as e:
            messagebox.showerror("Go back to a copy", f"It couldn't be done, and nothing was changed: {e}", parent=self.top)
