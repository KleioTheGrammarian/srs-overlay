"""Finding things on the graph: a box at the top right, and Enter goes from one node that has the words to the next."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.notebook.graph import APP, NOTE
from scriptorium.notebook.index import plain, words_of
from scriptorium.ui.theme import F_SMALL, LINE, MUTED, SURFACE, FlatButton, entry

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane


class Finder:
    """The bar, over the canvas while it's open. `found` has the ids of what has the words, from the top left to the bottom
    right."""

    def __init__(self, pane: GraphPane):
        self.pane, self.board = pane, pane.board
        s = pane.s
        self.is_open, self.found, self.at, self._job = False, [], -1, None
        f = self.frame = tk.Frame(self.board.c, bg=SURFACE, padx=int(8 * s), pady=int(6 * s), highlightthickness=1,
                                  highlightbackground=LINE)
        self.box = entry(f, width=20)
        self.box.pack(side="left", ipady=int(3 * s))
        self.said = tk.Label(f, bg=SURFACE, fg=MUTED, font=F_SMALL, width=11)
        self.said.pack(side="left")
        for text, do in (("‹", lambda: self.step(-1)), ("›", lambda: self.step(1)), ("✕", self.close)):
            FlatButton(f, text, do, kind="ghost", font=F_SMALL, padx=int(7 * s), pady=int(2 * s)).pack(side="left")
        self.box.bind("<KeyRelease>", self._typed)
        for keys, by in (("<Return>", 1), ("<Down>", 1), ("<Shift-Return>", -1), ("<Up>", -1)):
            self.box.bind(keys, lambda e, by=by: (self._now(), self.step(by), "break")[2])
        self.box.bind("<Escape>", lambda e: (self.close(), "break")[1])

    def open(self, text: str = ""):
        """Show the bar, and look for this if it's given."""
        self.is_open = True
        self.frame.place(relx=1.0, x=-int(10 * self.pane.s), y=int(10 * self.pane.s), anchor="ne")
        if text:
            self.box.delete(0, "end")
            self.box.insert(0, text)
            self.look()
            self.step(1)
        else:
            self.box.focus_set()
            self.box.select_range(0, "end")

    def close(self):
        """Put it away."""
        self.is_open = False
        self.frame.place_forget()
        self.board.c.focus_set()

    def _typed(self, e):
        if e.keysym in ("Return", "Up", "Down", "Escape", "Shift_L", "Shift_R"):
            return
        if self._job is not None:
            self.board.c.after_cancel(self._job)
        self._job = self.board.c.after(200, self.look)

    def _now(self):
        """Look at once for what's just been typed."""
        if self._job is not None:
            self.board.c.after_cancel(self._job)
            self.look()

    def look(self):
        """Look for what's typed."""
        self._job = None
        wanted, graph = plain(self.box.get()).split(), self.board.graph
        index = self.pane.desk.index
        self.at = -1
        its = []
        for n in graph.nodes.values() if wanted else ():
            said = index.text(n.text) if n.kind == NOTE else " ".join(map(words_of,
                                                                          n.text.split("\n"))) if n.kind == APP else n.text
            text = plain(f"{self.board.contents.name(n)} {said}")
            text += " " + " ".join(plain(e.label) for e in graph.edges.values() if e.label and n.id == e.a)
            if all(w in text for w in wanted):
                its.append(n)
        self.found = [n.id for n in sorted(its, key=lambda n: (round(n.y / 200), n.x))]
        self.said.config(text="" if not wanted else f"{len(self.found)} found")

    def step(self, by: int):
        """Go to the next that has the words, or the one before."""
        its = [i for i in self.found if i in self.board.graph.nodes]
        if not its:
            return
        self.at = (self.at + by) % len(its) if self.at >= 0 or by > 0 else len(its) - 1
        n = self.board.graph.nodes[its[self.at]]
        self.board.show_node(n)
        self.board.choose({n.id})
        self.pane.chosen_changed()
        self.said.config(text=f"{self.at + 1} of {len(its)}")
