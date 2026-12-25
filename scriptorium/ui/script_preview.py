"""What a script's node would show, beside the script while it's being written: a node like those on a graph, with something of
your choice connected to it. Under it is what the script prints, and what's wrong with it."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import ttk
from typing import TYPE_CHECKING

from scriptorium.notebook.graph import APP, TEXT, Edge, Graph, Node
from scriptorium.notebook.nodes import KINDS, NotYet, Things, did_of
from scriptorium.notebook.nodes.base import Failed
from scriptorium.notebook.nodes.scripted import SAMPLE
from scriptorium.scripting.host import Result
from scriptorium.ui.graph.board import Board
from scriptorium.ui.graph.contents import Contents
from scriptorium.ui.graph.helpers import Background
from scriptorium.ui.lua import lua_of
from scriptorium.ui.note_parts import PAINT, STRONG
from scriptorium.ui.platform import notches
from scriptorium.ui.theme import (BG, F_SMALL, LINE, MONO_FAMILY, MUTED, SURFACE, TEXT_DIM, WARN, FlatButton,
                                  entry)

if TYPE_CHECKING:
    from scriptorium.ui.scripting_pane import ScriptingPane

NODE, USUAL = "script", "Il. 1.1-7"
SAMPLES = ("Il. 1.1-7", "Aen. 1.1-7")                   # what there is without any texts (resources/scripting/sample.json)
MARGIN = 14                                             # units round the node


class Preview:
    """The right side of the Scripting tab. `on_wrong(line)` is told which line of the script has a mistake in it, 0 if none has.
    `result` is what came of the script the last time."""

    def __init__(self, pane: ScriptingPane, parent):
        self.pane, self.app, self.s = pane, pane.app, pane.s
        s, desk = self.s, pane.desk
        self.name, self.result = "", None
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        head = tk.Frame(f, bg=BG)
        head.grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        head.columnconfigure(1, weight=1)
        tk.Label(head, text="Connected:", bg=BG, fg=MUTED, font=F_SMALL).grid(row=0, column=0, padx=(0, int(6 * s)))
        self.box = entry(head)
        self.box.insert(0, self.app.store.setting("script_try") or USUAL)
        self.box.grid(row=0, column=1, sticky="ew", ipady=int(2 * s), ipadx=int(4 * s))
        self.box.bind("<Return>", lambda e: self._tried())
        self.box.bind("<FocusOut>", lambda e: self._tried())
        FlatButton(head, "?", self._explain, kind="ghost", padx=int(7 * s), pady=int(2 * s)).grid(row=0, column=2, padx=(int(4 * s), 0))
        body = tk.Frame(f, bg=LINE, padx=1, pady=1)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.helpers = Background(self, self._come)
        self.things = Things(self.app, PAINT, STRONG, lambda urn: pane.notes.graph.sources.translation(urn), desk.find, self.helpers,
                             desk.is_latin)
        self.things.scripts, self.things.lua = desk.scripts, lua_of(self.app)
        self.contents = Contents(desk, None, self.things)
        self.board = Board(body, s, desk.family, self.contents, lambda: None)
        c = self.board.c
        c.grid(row=0, column=0, sticky="nsew")
        c.bind("<Configure>", lambda e: self.draw(), add="+")
        c.bind("<MouseWheel>", self._wheel)
        c.bind("<ButtonRelease-1>", self._click)
        c.bind("<Motion>", self._over)
        self.top = 0.0                                  # how far down it's scrolled, in units
        said = tk.Frame(f, bg=LINE, padx=1, pady=1)
        said.grid(row=2, column=0, sticky="ew", pady=(int(8 * s), 0))
        said.columnconfigure(0, weight=1)
        t = self.said = tk.Text(said, height=5, width=10, wrap="word", bg=SURFACE, fg=TEXT_DIM, font=(MONO_FAMILY, 9), relief="flat",
                                bd=0, padx=int(8 * s), pady=int(6 * s), highlightthickness=0, state="disabled", takefocus=0)
        t.grid(row=0, column=0, sticky="ew")
        bar = ttk.Scrollbar(said, orient="vertical", command=t.yview)
        bar.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=bar.set)
        t.tag_configure("wrong", foreground=WARN)
        t.tag_configure("muted", foreground=MUTED)
        t.tag_configure("go", foreground=WARN, underline=True)
        t.tag_bind("go", "<ButtonRelease-1>", lambda e: self.result is not None and pane.editor.go_to(self.result.line))
        t.tag_bind("go", "<Enter>", lambda e: t.config(cursor="hand2"))
        t.tag_bind("go", "<Leave>", lambda e: t.config(cursor=""))

    # ------------------------------------------------------------ what's connected
    def _tried(self):
        text = self.box.get().strip()
        if text != self.app.store.setting("script_try"):
            self.app.store.set_setting("script_try", text)
            self.connect()
            self.draw(True)

    def _explain(self):
        self.pane.notes.say("Lines of a text (Il. 1.1-7), a word (ira), or some words of your own. For a few things, put ; between "
                            "them. Leave it empty for nothing.")

    def connect(self):
        """Connect what's asked for to the node."""
        g = Graph()
        g.nodes[NODE] = self._node()
        for n, part in enumerate(x.strip() for x in self.box.get().split(";")):
            if part:
                its = self._made(f"in{n}", part, float(n))
                g.nodes[its.id] = its
                g.edges[f"e{n}"] = Edge(f"e{n}", its.id, NODE)
        self.contents.forget()
        self.contents.graph = g

    def _made(self, i: str, text: str, y: float) -> Node:
        """A node of what was typed: lines of a text, a word, or a text of its own."""
        box = -500.0, 200.0 * y, 300.0, 100.0           # (they're read from the top down)
        for kind in ("passage", "meaning"):
            if kind == "meaning" and (" " in text or not self.app.lexicon.available):
                continue
            try:
                its = KINDS[kind].offers(self.things, text, 1)
            except (NotYet, Failed):
                its = []
            if its:
                return Node(i, APP, *box, "", title=its[0].name, of=its[0].of)
        if text in SAMPLES:
            return Node(i, SAMPLE, *box, text)
        return Node(i, TEXT, *box, text)

    def _node(self) -> Node:
        return Node(NODE, APP, 0.0, 0.0, 360.0, 60.0, of=KINDS["script"].of(script=self.name))

    # ------------------------------------------------------------ showing it
    def show(self, name: str):
        """Show another script's node."""
        self.name, self.top, self.result = name, 0.0, None
        self.connect()
        self.draw(True)

    def changed(self):
        """The script has been changed: run it again."""
        self.contents.things_changed()
        self.draw(True)

    def _come(self):
        """The script has been run."""
        self.contents.worked_out()
        self.draw()

    def draw(self, new: bool = False):
        """Draw the node, as far as it's known what's in it."""
        b, c = self.board, self.board.c
        if not self.name or not c.winfo_ismapped() and c.winfo_width() < 50:
            return
        node, scale = self._node(), b.camera.s
        old = self.contents.graph.nodes[NODE] if self.contents.graph is not None else node
        node = replace(node, of=old.of)
        its = self.contents.shown(node)
        if its is not None and its.waiting:
            if new and self.result is None:
                self._say(None)
            if NODE in b.graph.nodes:
                return                                  # (what it showed last stays till there's something new)
        self._read(node)
        room = max(120.0, c.winfo_width() / scale - 2 * MARGIN)
        wide = (its.wide if its is not None and its.wide else node.w)
        node = replace(node, w=min(wide, room))
        node = replace(node, h=b.full_height(node))
        b.graph.nodes[NODE] = node
        b.graph.version += 1
        b.camera.size = max(50, c.winfo_width()), max(50, c.winfo_height())
        self.top = max(0.0, min(self.top, node.h - c.winfo_height() / scale + 2 * MARGIN))
        b.camera.k = scale
        b.camera.x, b.camera.y = -MARGIN, self.top - MARGIN
        b.draw()

    def _read(self, node: Node):
        """What the script printed, and what's wrong with it."""
        script = self.things.scripts.get(self.name)
        if script is not None and script.off or self.things.lua.missing:
            self.result = None
            self._say(None)
            return
        try:
            self.result = KINDS["script"].result(self.things, self.contents.of(node))[0]
        except (NotYet, Failed):
            return
        self._say(self.result)
        self.pane.editor.show_wrong(self.result.line)

    def _say(self, got: Result | None):
        t = self.said
        t.configure(state="normal")
        t.delete("1.0", "end")
        if got is not None:
            for line in got.said:
                t.insert("end", line + "\n")
            if got.wrong:
                t.insert("end", *((f"Line {got.line}", "go") if got.line else ("", "")))
                t.insert("end", (": " if got.line else "") + got.wrong, "wrong")
            else:
                t.insert("end", f"It took {got.ms:,.0f} ms." if got.ms >= 1 else "It took less than 1 ms.", "muted")
        t.configure(state="disabled")
        t.see("end")

    # ------------------------------------------------------------ the mouse
    def _wheel(self, e) -> str:
        self.top -= 60 * notches(e)
        self.draw()
        return "break"

    def _piece(self, e):
        ox, oy = self.board.camera.origin
        got = self.board.piece_at(e.x + ox, e.y + oy)
        return got[1] if got is not None else None

    def _over(self, e):
        p = self._piece(e)
        self.board.c.config(cursor="hand2" if p is not None and p.link is not None else "")

    def _click(self, e):
        p = self._piece(e)
        if p is None or p.link is None:
            return
        node = self.contents.graph.nodes[NODE]
        if p.link.kind != "do":
            self.pane.desk.follow(p.link, "")
            return
        did = did_of(self.things, self.contents.of(node), p.link.target)
        if did is None:
            return
        if did.now is not None:
            self.contents.state[NODE] = did.now
        if did.act and did.act[0] == "script" and self.things.lua.missing:
            self.pane.get_lua()
        self.changed()

    def close(self):
        """The app is ending."""
        self.helpers.close()
