"""The notes you've deleted: a window to put them back from, or to empty for good."""
from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from scriptorium.notebook.files import Binned, Notebook, parent, title
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.theme import BG, F_SMALL, MUTED, TEXT, FlatButton, ui_semibold


class NotesTrash:
    """The window. `on_back(path)` is called when something was put back, with where it is."""

    def __init__(self, app, parent_window, book: Notebook, on_back: Callable[[str], None]):
        self.app, self.book, self.on_back = app, book, on_back
        s = app.scale
        top = self.top = tk.Toplevel(parent_window, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Notes: trash")
        top.transient(parent_window)
        tk.Label(top, text="Deleted notes", bg=BG, fg=TEXT, font=ui_semibold(13)).pack(anchor="w")
        self.said = tk.Label(top, bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(460 * s))
        self.said.pack(anchor="w", pady=(int(2 * s), int(10 * s)))
        bar = tk.Frame(top, bg=BG)
        bar.pack(side="bottom", fill="x", pady=(int(12 * s), 0))
        self.empty_btn = FlatButton(bar, "Empty the trash…", self.empty, kind="ghost")
        self.empty_btn.pack(side="left")
        FlatButton(bar, "Close", top.destroy).pack(side="right")
        self.back_btn = FlatButton(bar, "Put back", self.put_back, kind="primary")
        self.back_btn.pack(side="right", padx=(0, int(8 * s)))
        wrap = tk.Frame(top, bg=BG)
        wrap.pack(fill="both", expand=True)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        t = self.tree = ttk.Treeview(wrap, columns=("name", "folder", "when"), show="headings", selectmode="browse", height=8)
        for col, text, width, stretch in (("name", "Name", 200, True), ("folder", "Was in", 150, True),
                                          ("when", "Deleted", 120, False)):
            t.heading(col, text=text, anchor="w")
            t.column(col, width=int(width * s), stretch=stretch, anchor="w")
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<Double-Button-1>", lambda e: t.identify_row(e.y) and self.put_back())
        t.bind("<Return>", lambda e: self.put_back())
        top.bind("<Escape>", lambda e: top.destroy())
        self.its: dict[str, Binned] = {}
        self.fill()
        style_window(top)
        place_center(top, int(560 * s), int(420 * s), parent_window)
        bring_forward(top, t)

    def fill(self):
        """Show what's in the trash now."""
        t = self.tree
        t.delete(*t.get_children())
        self.its = {b.id: b for b in self.book.trashed()}
        for b in self.its.values():
            when = time.strftime("%d %b %Y, %H:%M", time.localtime(b.when)).lstrip("0") if b.when else ""
            t.insert("", "end", iid=b.id, values=(title(b.path) if not b.folder else f"{b.path.rpartition('/')[2]}  (folder)",
                                                  parent(b.path).replace("/", " › ") or "the top", when))
        if self.its:
            t.selection_set(next(iter(self.its)))
        self.said.config(text="They stay here until you empty the trash." if self.its else "There's nothing in the trash.")

    def put_back(self):
        """Put the one chosen back where it was."""
        chosen = self.tree.selection()
        if not chosen:
            return
        try:
            path = self.book.restore(chosen[0])
        except (OSError, StopIteration) as e:
            messagebox.showerror("Notes", f"It couldn't be put back:\n{e}", parent=self.top)
            self.fill()
            return
        self.fill()
        self.on_back(path)

    def empty(self):
        """Delete everything in the trash for good, after asking."""
        n = len(self.its)
        what = "this" if n == 1 else f"these {n} things"
        if not n or not messagebox.askyesno("Empty the trash", f"Delete {what} for good?\nThis can't be undone.",
                                            icon="warning", parent=self.top):
            return
        try:
            self.book.empty_trash()
        except OSError as e:
            messagebox.showerror("Notes", f"Not everything could be deleted:\n{e}", parent=self.top)
        self.fill()
