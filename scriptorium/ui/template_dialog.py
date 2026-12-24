"""Beginning a note or a graph from a template (notebook/templates.py): the window that shows which there are, asks what
the one chosen wants to know, and makes it."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.notebook import templates
from scriptorium.notebook.files import NameProblem, clean_name
from scriptorium.notebook.nodes import WRONG
from scriptorium.notebook.nodes.base import Failed, NotYet
from scriptorium.notebook.templates import FOLDER, TEMPLATES, Got, Template
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.planned import lay
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_LABEL, F_SMALL, F_UI, GOOD, MUTED, SURFACE, SURFACE_HI, TEXT, TEXT_DIM, WARN,
                                  FlatButton, entry,
                                  ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.notes_page import NotesPage

LOOK_AFTER = 250                                        # thousandths of a second after the last key


class TemplateDialog:
    """The window. `chosen` is the template that's chosen, and `got` what was understood of what was typed for it."""

    def __init__(self, notes: NotesPage, folder: str):
        self.notes, self.folder = notes, folder
        self.things = notes.graph.sources.things
        s = self.s = notes.s
        self.got: dict[str, Got] = {}
        self._job = None
        top = self.top = tk.Toplevel(notes.mgr.top, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title("From a template")
        top.transient(notes.mgr.top)
        top.columnconfigure(1, weight=1)
        top.rowconfigure(0, weight=1)
        top.minsize(int(620 * s), int(400 * s))
        self.list = Scroller(top)
        self.list.grid(row=0, column=0, sticky="nsw", padx=(0, int(18 * s)))
        self.list.view.config(width=int(210 * s))
        self.rows: dict[str, tk.Label] = {}
        its = [*TEMPLATES, *templates.yours(notes.book)]
        self.its = {t.key: t for t in its}
        for head, some in (("GRAPHS", [t for t in its if t.graph]), ("NOTES", [t for t in its if not t.graph])):
            tk.Label(self.list.body, text=head, bg=BG, fg=MUTED, font=F_LABEL, anchor="w").pack(fill="x",
                                                                                                pady=(int(8 * s), int(2 * s)))
            for t in some:
                row = self.rows[t.key] = tk.Label(self.list.body, text=t.name, bg=BG, fg=TEXT, font=F_UI, anchor="w",
                                                  cursor="hand2",
                                                  padx=int(10 * s), pady=int(5 * s))
                row.pack(fill="x")
                row.bind("<ButtonRelease-1>", lambda e, k=t.key: self.choose(k))
        self.part = tk.Frame(top, bg=SURFACE, padx=int(18 * s), pady=int(16 * s))
        self.part.grid(row=0, column=1, sticky="nsew")
        bar = tk.Frame(top, bg=BG)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(14 * s), 0))
        self.btn = FlatButton(bar, "Make it", self.make, kind="primary")
        self.btn.pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        self.wrong = wrapped(bar, "", fg=WARN, font=F_SMALL)
        self.wrong.pack(side="left", fill="x", expand=True)
        top.bind("<Escape>", lambda e: top.destroy())
        self.boxes: dict[str, tuple[tk.Entry, tk.Label]] = {}
        graph = notes.tab == "graph"
        self.choose(next(t.key for t in its if t.graph == graph))
        style_window(top)
        place_center(top, int(720 * s), int(470 * s), notes.mgr.top)
        bring_forward(top, next(iter(self.boxes.values()))[0] if self.boxes else None)

    def choose(self, key: str):
        """Choose a template: what it is, and what it asks."""
        s, p = self.s, self.part
        self.chosen: Template = self.its[key]
        for k, row in self.rows.items():
            row.config(bg=SURFACE_HI if k == key else BG)
        for w in p.winfo_children():
            w.destroy()
        t = self.chosen
        tk.Label(p, text=t.name, bg=SURFACE, fg=TEXT, font=ui_semibold(13), anchor="w").pack(fill="x")
        about = t.about if not t.path else (
            f"One of your own, from the folder {FOLDER}. Where it says {{{{date}}}} or {{{{name}}}}, the new one has "
            "today's date or its name.")
        wrapped(p, about, fg=TEXT_DIM, font=F_UI).pack(fill="x", pady=(int(4 * s), int(10 * s)))
        self.boxes, self.got = {}, {}
        for ask in t.asks:
            tk.Label(p, text=ask.says, bg=SURFACE, fg=TEXT, font=F_UI, anchor="w").pack(fill="x", pady=(int(6 * s),
                                                                                                        int(3 * s)))
            box = entry(p)
            box.config(bg=BG)
            box.pack(fill="x", ipady=int(4 * s), ipadx=int(4 * s))
            said = wrapped(p, "", fg=MUTED, font=F_SMALL)
            said.pack(fill="x", pady=(int(2 * s), 0))
            box.bind("<KeyRelease>", lambda e: self._typed(e))
            box.bind("<Return>", lambda e: (self.make(), "break")[1])
            self.boxes[ask.key] = box, said
        if not t.asks:
            tk.Label(p, text="What to call it", bg=SURFACE, fg=TEXT, font=F_UI, anchor="w").pack(fill="x",
                                                                                                 pady=(int(6 * s), int(3 * s)))
            box = entry(p)
            box.config(bg=BG)
            box.insert(0, t.name if t.path else templates.name_for(t, {}))
            box.pack(fill="x", ipady=int(4 * s), ipadx=int(4 * s))
            box.bind("<Return>", lambda e: (self.make(), "break")[1])
            self.boxes["name"] = box, tk.Label(p)
            box.select_range(0, "end")
        next(iter(self.boxes.values()))[0].focus_set()
        self.wrong.config(text="")

    def _typed(self, e):
        if e.keysym in ("Return", "Escape", "Tab"):
            return
        if self._job is not None:
            self.top.after_cancel(self._job)
        self._job = self.top.after(LOOK_AFTER, self.look)

    def look(self) -> bool:
        """See what was typed: whether it's all understood."""
        if self._job is not None:
            self.top.after_cancel(self._job)
            self._job = None
        self.got = {}
        for ask in self.chosen.asks:
            box, said = self.boxes[ask.key]
            typed = box.get().strip()
            try:
                its = templates.understood(self.things, ask, typed)
            except (NotYet, Failed, *WRONG):
                its = None
            if its is not None:
                self.got[ask.key] = its
            missing = "None of your texts has that." if ask.kind == "passage" else "No dictionary has that word."
            said.config(text="" if not typed or ask.kind == "subject" else f"✓  {its.name}" if its is not None else missing,
                        fg=GOOD if its is not None else WARN)
        return all(ask.key in self.got or not ask.needed for ask in self.chosen.asks)

    def make(self):
        """Make it, and open it."""
        t, notes = self.chosen, self.notes
        if not self.look():
            self.wrong.config(text="It needs to know that first.")
            return
        name = self.boxes["name"][0].get().strip() if not t.asks else templates.name_for(t, self.got)
        try:
            name = clean_name(name)
        except NameProblem as e:
            self.wrong.config(text=str(e))
            return
        try:
            if t.path:
                page = notes.book.read(t.path)
                its, ink = templates.filled(page.text, name, t.graph), notes.book.read_ink(t.path) if t.graph else None
            else:
                its, ink = t.make(self.things, self.got), None
        except OSError as e:
            self.wrong.config(text=f"The template couldn't be read: {e.strerror or e}")
            return
        except (NotYet, Failed, *WRONG) as e:
            notes.app.log_text(f"The template {t.key} couldn't be made: {e!r}")
            self.wrong.config(text="It couldn't be made of that.")
            return
        self.top.destroy()
        if not t.graph:
            if notes.show_tab("notes"):
                notes.new_note(self.folder, name, its)
        elif notes.show_tab("graph"):
            if t.path:
                notes.new_graph(self.folder, name, its, ink.text if ink is not None else "")
            elif notes.new_graph(self.folder, name, blank=False):
                lay(notes.graph, its)
