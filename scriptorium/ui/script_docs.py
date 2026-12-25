"""The documentation of the scripts, in a window of its own (scripting/reference.py): its pages at the left, with a search over
them, and the one that's open at the right."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from scriptorium.notebook.index import plain
from scriptorium.notebook.markdown import Link
from scriptorium.scripting import lexer, reference
from scriptorium.ui import keys
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.note_view import NoteView, Surroundings
from scriptorium.ui.script_editor import COLORS
from scriptorium.ui.theme import BG, F_SMALL, MUTED, SURFACE, FlatButton, entry, placeholder, typed

SEARCH_AFTER = 160


class ScriptDocs:
    """The window. There's one: show()."""
    now: ScriptDocs | None = None

    @classmethod
    def show(cls, desk, near: tk.Misc, name: str = "") -> ScriptDocs:
        """Open it, or bring it forward, at a page or at a function."""
        w = cls.now
        if w is None or w.app is not desk.app or not w.top.winfo_exists():
            w = cls.now = cls(desk, near)
        if name:
            w.go_to(name)
        elif not w.page:
            w.open(reference.pages()[0].name)
        bring_forward(w.top)
        return w

    def __init__(self, desk, near: tk.Misc):
        self.desk, self.app = desk, desk.app
        s, self.page = self.app.scale, ""
        self._job = None
        top = self.top = tk.Toplevel(self.app.root, bg=BG)
        top.title("Scripting docs")
        top.columnconfigure(1, weight=1)
        top.rowconfigure(0, weight=1)
        side = tk.Frame(top, bg=SURFACE, padx=int(10 * s), pady=int(10 * s))
        side.grid(row=0, column=0, sticky="ns")
        side.rowconfigure(1, weight=1)
        self.search = entry(side)
        placeholder(self.search, "Search the docs")
        self.search.grid(row=0, column=0, sticky="ew", ipady=int(4 * s), ipadx=int(4 * s), pady=(0, int(8 * s)))
        self.search.bind("<KeyRelease>", self._typed)
        self.search.bind("<Escape>", lambda e: (self.search.delete(0, "end"), self.look()))
        self.search.bind("<Down>", lambda e: (self.tree.focus_set(), "break")[1])
        t = self.tree = ttk.Treeview(side, show="tree", selectmode="browse")
        t.column("#0", width=int(250 * s))
        t.grid(row=1, column=0, sticky="ns")
        t.tag_configure("muted", foreground=MUTED)
        t.bind("<<TreeviewSelect>>", lambda e: self._chosen())
        FlatButton(side, "Copy all of it as text", self.copy, font=F_SMALL, padx=int(8 * s), pady=int(5 * s)).grid(
            row=2, column=0, sticky="ew", pady=(int(8 * s), 0))
        self.said = tk.Label(side, bg=SURFACE, fg=MUTED, font=F_SMALL, justify="left", anchor="w", wraplength=int(240 * s),
                             text="For yourself, or for an assistant that's to write a script for you.")
        self.said.grid(row=3, column=0, sticky="ew", pady=(int(5 * s), 0))
        main = tk.Frame(top, bg=BG, padx=int(26 * s), pady=int(14 * s))
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        self.view = NoteView(main, s, desk.family, BG, Surroundings(lambda text: [], lambda link: True, lambda text, alone: False,
                                                                    lambda target: None), self._follow, lambda word, e: None,
                             lambda at: None)
        self.view.frame.grid(row=1, column=0, sticky="nsew")
        for kind, color in COLORS.items():
            self.view.t.tag_configure(f"lua {kind}", foreground=color)
        self.view.t.tag_configure("code", background="")        # (there's so much of it that boxes would be too many)
        keys.bind(top, "every.find", lambda e: (self.search.focus_set(), "break")[1])
        top.bind("<Escape>", lambda e: top.destroy() if e.widget is not self.search else None)
        top.protocol("WM_DELETE_WINDOW", top.destroy)
        self.look()
        place_center(top, int(1040 * s), int(760 * s), near)
        style_window(top)

    # ------------------------------------------------------------ the pages
    def _typed(self, e):
        if self._job is not None:
            self.top.after_cancel(self._job)
        self._job = self.top.after(SEARCH_AFTER, self.look)

    def look(self):
        """List the pages, or what goes with what's typed: the functions of that name, and the pages that have it."""
        self._job = None
        t, want = self.tree, plain(typed(self.search)).split()
        t.delete(*t.get_children())
        for p in reference.pages():
            if not want or all(w in plain(f"{p.name} {p.text}") for w in want):
                t.insert("", "end", f"page {p.name}", text=p.name)
        if want:
            its = [f for f in reference.functions().values() if all(w in plain(f"{f.name} {f.about}") for w in want)]
            its.sort(key=lambda f: not plain(f.name).startswith(want[0]))
            for n, f in enumerate(its[:20]):
                t.insert("", n, f"function {f.name}", text=f.said if len(f.said) < 34 else f"{f.name}(…)")
        if not t.get_children():
            t.insert("", "end", "none", text="Nothing has that.", tags=("muted",))
        if self.page and t.exists(f"page {self.page}"):
            t.selection_set(f"page {self.page}")

    def _chosen(self):
        kind, _, name = (self.tree.selection() or ("",))[0].partition(" ")
        if kind == "page" and name != self.page:
            self.open(name)
        elif kind == "function":
            self.go_to(name)

    def open(self, name: str):
        """Open a page."""
        p = next((p for p in reference.pages() if p.name == name), None)
        if p is None:
            return
        self.page = name
        self.view.show(f"# {p.name}\n\n{p.text}")
        self._colour()
        if typed(self.search):
            self.view.highlight([w for w in plain(typed(self.search)).split() if len(w) > 2])
        if self.tree.exists(f"page {name}") and self.tree.selection() != (f"page {name}",) and not (
                self.tree.selection() or ("",))[0].startswith("function"):
            self.tree.selection_set(f"page {name}")

    def go_to(self, name: str):
        """Open a page by its name, or the one that a function is on, there."""
        f = reference.functions().get(name)
        self.open(f.page if f is not None else name)
        if f is not None:
            at = self.view.t.search(f.said, "1.0", exact=True)
            if at:
                self.view.t.see("end")
                self.view.t.see(f"{at} -1l")

    def _colour(self):
        """The code in it, in the editor's colours."""
        t = self.view.t
        ends = t.tag_ranges("program")
        for a, b in zip(ends[::2], ends[1::2]):
            code = t.get(a, b)
            if "\n" not in code and not re.search(r"[(=]", code):
                continue
            for x, y, kind in lexer.tokens(code):
                if kind == "name":
                    kind = "ours" if code[x:y] in reference.functions() else ""
                if kind:
                    t.tag_add(f"lua {kind}", f"{a}+{x}c", f"{a}+{y}c")

    def _follow(self, link: Link):
        if link.kind == "web":
            self.desk.follow(link, "")

    def copy(self):
        """Put all of it on the clipboard."""
        self.desk.copy(reference.as_text())
        self.said.config(text="Copied. Paste it where you like, and say after it what your node should do.")
