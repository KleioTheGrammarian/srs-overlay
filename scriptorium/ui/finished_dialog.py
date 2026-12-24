"""The window for marking a text, or some of its books, as finished (texts/finished.py). Single pages are marked in the
reader, at the end of each."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from scriptorium.texts.finished import percent
from scriptorium.texts.library import work_names
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.theme import BG, F_SMALL, MUTED, TEXT, FlatButton, ui_semibold

WHOLE = "whole"             # the row of the text itself


class FinishedDialog:
    """One text's parts, each with how much of it is finished. Clicking one marks all of it, or takes its marks back."""

    def __init__(self, app, parent, urn: str):
        self.app, self.urn = app, urn
        s = app.scale
        self.work = {**(app.library.work(urn) or {}), "urn": urn}
        self.passages = app.library.passages(urn)
        self.title = self.work.get("title") or ""
        self.spans = {WHOLE: (0, len(self.passages) - 1), **app.library.part_spans(urn)}
        top = self.top = tk.Toplevel(app.root, bg=BG)
        top.title("What you've finished")
        pad = int(20 * s)
        top.minsize(int(360 * s), int(300 * s))
        foot = tk.Frame(top, bg=BG, padx=pad, pady=int(14 * s))
        foot.pack(side="bottom", fill="x")
        FlatButton(foot, "Done", self.close, kind="primary").pack(side="right")
        head = tk.Frame(top, bg=BG, padx=pad)
        head.pack(fill="x", pady=(int(16 * s), 0))
        for text, color, font in ((work_names(self.work)[1], TEXT, ui_semibold(14)), (self._about(), MUTED, F_SMALL)):
            lbl = tk.Label(head, text=text, bg=BG, fg=color, font=font, anchor="w", justify="left")
            lbl.pack(fill="x", pady=(0, int(4 * s)))
            lbl.bind("<Configure>", lambda e: e.widget.config(wraplength=max(100, e.width - 4)))
        wrap = tk.Frame(top, bg=BG, padx=pad)
        wrap.pack(fill="both", expand=True, pady=(int(8 * s), 0))
        t = self.tree = ttk.Treeview(wrap, columns=("name", "done"), show="", selectmode="browse",
                                     height=min(12, len(self.spans)))
        t.column("name", width=int(230 * s), stretch=True, anchor="w")
        t.column("done", width=int(110 * s), stretch=False, anchor="e")
        t.tag_configure("whole", font=ui_semibold(10))
        if len(self.spans) > 12:
            bar = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
            bar.pack(side="right", fill="y")
            t.configure(yscrollcommand=bar.set)
        t.pack(side="left", fill="both", expand=True)
        for key in self.spans:
            t.insert("", "end", iid=key, tags=("whole",) if key == WHOLE else ())
        t.bind("<ButtonRelease-1>", lambda e: self.toggle(t.identify_row(e.y)))
        keys.bind(t, "list.toggle", lambda e: (self.toggle(t.focus()), "break")[1])
        t.bind("<Return>", lambda e: (self.toggle(t.focus()), "break")[1])
        top.bind("<Escape>", lambda e: self.close())
        top.protocol("WM_DELETE_WINDOW", self.close)
        self.show()
        top.update_idletasks()
        place_center(top, int(430 * s), max(top.winfo_reqheight(), int(300 * s)), parent)
        style_window(top)
        bring_forward(top, t)

    def _about(self) -> str:
        parts = len(self.spans) > 1
        return (f"Click {'the text or a part of it' if parts else 'the text'} to mark it as finished, and again to take "
                "the mark back. Single pages are marked in the reader, at the end of each. This doesn't add anything to "
                "your reading log.")

    def show(self):
        """Say how much of each is finished."""
        shares = self.app.finished.shares(self.app.library, self.urn, list(self.spans.values()))
        for key, share in zip(self.spans, shares):
            name = "All of it" if key == WHOLE else f"{self.title} {key}"
            self.tree.item(key, values=(name, "✓ Finished" if share == 1 else percent(share) if share else "–"))

    def toggle(self, key: str):
        """Mark a part as finished, or if it is already, not."""
        if key not in self.spans:
            return
        done, (first, last) = self.app.finished, self.spans[key]
        if not done.mark(self.work, self.passages, first, last):
            done.unmark(self.work, self.passages, first, last)
        self.show()
        self.app.reading_changed()

    def close(self):
        """Close the window. What was marked is kept already."""
        self.top.destroy()
