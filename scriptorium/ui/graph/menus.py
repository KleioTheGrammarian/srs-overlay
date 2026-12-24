"""The graph's right-click menus: on a node, on a line, and where there's nothing. And the menu of what to put at the end of a
line that was let go of in an empty place."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from tkinter import colorchooser
from typing import TYPE_CHECKING

from scriptorium.notebook.files import parent, title
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, PAD, TEXT, WEB, Edge, Node
from scriptorium.notebook.markdown import Link
from scriptorium.notebook.nodes import WORKING, options
from scriptorium.notebook.nodes.working import works
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.graph.colors import COLOR_NAMES, COLORS, color_of
from scriptorium.ui.graph.kinds import LINES, KindsWindow, kinds
from scriptorium.ui.graph.sources import WAYS
from scriptorium.ui.theme import (ACCENT, BG, F_UI, LINE, MUTED, ON_ACCENT, SURFACE, TEXT as TEXT_COLOR, FlatButton,
                                  entry, menu,
                                  ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

ALIGN = (("left", "Left sides"), ("center", "Middles, one under another"), ("right", "Right sides"), ("top", "Tops"),
         ("middle", "Middles, side by side"), ("bottom", "Bottoms"))
SIDES = {"": "Whichever is nearest", "top": "The top", "right": "The right side", "bottom": "The bottom",
         "left": "The left side"}
PAPER_NAMES = {"": "Plain", "ruled": "Ruled", "letters": "For practising letters"}


class Menus:
    """The menus of a graph."""

    def __init__(self, pane: GraphPane):
        self.pane, self.board = pane, pane.board

    def _menu(self) -> tk.Menu:
        return menu(self.board.c)

    def open(self, e):
        """Open the menu of what's under the pointer."""
        pane, b = self.pane, self.board
        if not pane.path:
            return
        ox, oy = b.camera.origin
        x, y = e.x + ox, e.y + oy
        what, i = b.at(x, y)
        if what == "end":                               # (of the line that's chosen)
            what, i = "edge", next(iter(b.chosen))
        m = self._menu()
        if what in ("node", "edge", "ink"):
            if i not in b.chosen:
                b.choose({i})
                pane.chosen_changed()
            if what == "edge" and len(b.chosen) == 1:
                self._edge(m, i)
            else:
                self._nodes(m, i, x, y)
        else:
            self._new(m, b.camera.into(x, y))
            m.add_separator()
            m.add_command(label="Paste", command=lambda: pane.paste(b.camera.into(x, y)))
            if b.graph.nodes:
                m.add_command(label="Choose everything", command=pane.choose_all)
                m.add_command(label="Show everything", command=b.fit)
                m.add_command(label="Save as a picture…", command=pane.save_picture)
        m.tk_popup(e.x_root, e.y_root)

    def open_new(self, e, connect: tuple[str, str]):
        """A line was let go of in an empty place: choose what to put there, at its end."""
        ox, oy = self.board.camera.origin
        m = self._menu()
        self._new(m, self.board.camera.into(e.x + ox, e.y + oy), connect)
        m.tk_popup(e.x_root, e.y_root)

    def _new(self, m, at: tuple[float, float], connect: tuple[str, str] | None = None):
        """What can be put on the graph here."""
        pane = self.pane
        m.add_command(label="New note", command=lambda: pane.new_note(at, connect))
        m.add_command(label="New text", command=lambda: pane.new_text(at, connect))
        m.add_command(label="New question and answer", command=lambda: pane.new_question(at, connect))
        m.add_command(label="New heading", command=lambda: pane.new_heading(at, connect))
        if connect is None:
            m.add_command(label="New frame", command=lambda: pane.new_frame(at))
        m.add_command(label="New pad to write on by hand", command=lambda: pane.new_pad(at, connect))
        m.add_command(label="A picture…", command=lambda: pane.new_picture(at, connect))
        m.add_command(label="A web link…", command=lambda: pane.new_web(at, connect))
        m.add_command(label="Something from Scriptorium…", command=lambda: pane.sources.choose(at, connect))
        m.add_command(label="A note you have…", command=lambda: NoteChooser(pane, lambda path: pane.add_note(path, at, connect)))
        if len(pane.notes.graphs()) > 1:
            m.add_command(label="A graph you have…",
                          command=lambda: NoteChooser(pane, lambda path: pane.add_graph(path, at, connect), graphs=True))

    def _nodes(self, m, i: str, x: float, y: float):
        """What can be done with the nodes that are chosen, one of which is under the pointer."""
        pane, b = self.pane, self.board
        n, its = b.graph.nodes.get(i), [b.graph.nodes[k] for k in b.graph.nodes if k in b.chosen]
        strokes = [b.graph.strokes[k] for k in b.graph.strokes if k in b.chosen]
        one = n if len(its) == 1 and n is not None and not strokes else None
        got = b.piece_at(x, y) if one is not None and n.kind in (NOTE, TEXT, APP) else None
        if one is not None and n.kind == APP:
            self._thing(m, n, got[1] if got is not None and got[0] == i else None)
            m.add_separator()
        word = b.word_at(x, y) if one is not None else None
        if word is not None:
            m.add_command(label=f"Pull a line from “{word[1][0]}”", command=lambda: pane.mouse.pull_from(*word))
            m.add_separator()
        if got is not None and got[0] == i and got[1].link is None and pane.words.is_word(*got, any_letters=True):
            if pane.words.add_piece(m, i, got[1], got[2], b.contents.place(n)):
                m.add_separator()
        if one is not None:
            if n.kind == NOTE:
                m.add_command(label="Open it in Notes", command=lambda: pane.notes.open(n.text, "read"))
            if n.kind in (NOTE, TEXT):
                m.add_command(label="Write in it", command=lambda: pane.write(i, (x, y)))
            if n.kind == NOTE:
                m.add_command(label="Rename", command=lambda: pane.writer.open_name(i))
            if n.kind in (HEADING, FRAME):
                m.add_command(label="Change its words" if n.kind == HEADING else "Change its title",
                              command=lambda: pane.write(i))
            if n.kind == WEB:
                m.add_command(label="Open it in your browser", command=lambda: pane.desk.follow(Link("web", n.text), ""))
                m.add_command(label="Change its name", command=lambda: pane.writer.open_name(i))
                m.add_command(label="Change its address…", command=lambda: pane.change_address(i))
            if n.picture:
                m.add_command(label="Open the picture", command=lambda: pane.open_picture(n))
            if n.nested:
                m.add_command(label="Go into it", command=lambda: pane.enter(n))
            if n.kind == PAD:
                sub = self._menu()
                for paper, name in PAPER_NAMES.items():
                    sub.add_command(label=_ticked(name, n.text == paper),
                                    command=lambda paper=paper: pane.change([replace(n, text=paper)], name="paper"))
                m.add_cascade(label="Paper", menu=sub)
                m.add_command(label="Rub it all out", command=lambda: pane.change(gone=[s.id for s in b.graph.on_pad(i)],
                                                                                  name="rub"))
            if n.kind == TEXT:
                m.add_command(label="Show the answer at once" if n.cover else "Hide its answer until it’s clicked",
                              command=lambda: pane.set_cover(i, not n.cover))
                m.add_command(label="Make it a note of its own", command=lambda: pane.text_to_note(i))
        if any(k.kind not in (FRAME, HEADING, PAD) and not k.picture and not k.nested for k in its):
            m.add_command(label="Fit to what's in it" if len(its) == 1 else "Fit to what's in them",
                          command=lambda: pane.grow([k.id for k in its], smaller=True))
        all_ = [*its, *strokes]
        self._colors(m, [k.color for k in all_], lambda color: pane.change([replace(k, color=color) for k in all_],
                                                                           name="color"))
        if len(its) > 1:
            sub = self._menu()
            for how, name in ALIGN:
                sub.add_command(label=name, command=lambda how=how: pane.align(how))
            if len(its) > 2:
                sub.add_separator()
                sub.add_command(label="Space out across", command=lambda: pane.spread(False))
                sub.add_command(label="Space out down", command=lambda: pane.spread(True))
            m.add_cascade(label="Line up", menu=sub)
            m.add_command(label="Connect in order", command=pane.connect_chosen)
        if one is not None and n.kind in (APP, NOTE, TEXT):
            sub = self._menu()
            for growth in pane.sources.growths(n):
                sub.add_command(label=growth.name + (f"  ({len(growth.its)})" if len(growth.its) > 1 else ""),
                                command=lambda growth=growth: pane.sources.grow(n, growth))
            m.add_cascade(label="Grow", menu=sub)
        if its and not (one is not None and works(one)):
            sub = self._menu()
            for source in WORKING:
                sub.add_command(label=source.name, command=lambda kind=source.kind: pane.sources.use(kind))
            m.add_cascade(label="Use it in" if len(its) == 1 else "Use them in", menu=sub)
        if one is None or n.kind != FRAME:
            m.add_command(label="Put a frame around it" if len(all_) == 1 else "Put a frame around them",
                          command=pane.frame_chosen)
        if its:
            m.add_command(label="Bring to the front", command=lambda: pane.reorder(True))
            m.add_command(label="Send to the back", command=lambda: pane.reorder(False))
        m.add_command(label="Save it as a picture…" if len(all_) == 1 else "Save them as a picture…",
                      command=pane.save_picture)
        m.add_separator()
        m.add_command(label="Copy", command=pane.copy)
        m.add_command(label="Duplicate", command=pane.duplicate)
        m.add_command(label="Take off the graph" if any(k.kind == NOTE for k in its) else "Delete", command=pane.delete)

    def _thing(self, m, n: Node, piece):
        """What can be done with something of the app's: going to it, and what can be changed about it."""
        pane = self.pane
        its = pane.contents.shown(n)
        if its is not None and its.opens and its.opens[0] in WAYS:
            m.add_command(label=WAYS[its.opens[0]], command=lambda: pane.sources.open_node(n))
        subs: dict[str, tk.Menu] = {}
        live = its is not None and not its.waiting
        for o in options(pane.sources.things, n.of, its.blocks, piece.block if piece is not None else None) if live else ():
            if o.under and o.under not in subs:
                subs[o.under] = self._menu()
                m.add_cascade(label=o.under, menu=subs[o.under])
            where = subs[o.under] if o.under else m
            where.add_command(label=_ticked(o.name, o.on) if o.under or o.on else o.name,
                              command=lambda of=o.of: pane.sources.set_of(n, of))
        m.add_command(label="Make it a text of its own", command=lambda: pane.sources.to_text(n))

    def _edge(self, m, i: str):
        """What can be done with a line."""
        pane, e = self.pane, self.board.graph.edges[i]

        def put(**new):
            pane.change([replace(pane.board.graph.edges[i], **new)], name="line")
        m.add_command(label="Write on it" if not e.label else "Change what it says", command=lambda: pane.write(i))
        sub = self._menu()
        for k in kinds(pane.app.store):
            sub.add_command(label=k["name"], command=lambda k=k: put(**as_edge(k)))
        sub.add_separator()
        sub.add_command(label="Kinds of line…", command=lambda: KindsWindow(pane.app, pane.mgr.top,
                                                                            lambda k: put(**as_edge(k))))
        m.add_cascade(label="Kind", menu=sub)
        self._colors(m, [e.color], lambda color: put(color=color))
        sub = self._menu()
        for name, a, b in (("At the end", False, True), ("At the start", True, False), ("At both", True, True),
                           ("None", False, False)):
            sub.add_command(label=_ticked(name, (a, b) == (e.a_arrow, e.b_arrow)), command=lambda a=a, b=b: put(a_arrow=a,
                                                                                                                b_arrow=b))
        m.add_cascade(label="Arrow", menu=sub)
        sub = self._menu()
        for line, name in LINES.items():
            sub.add_command(label=_ticked(name, line == e.line), command=lambda line=line: put(line=line))
        m.add_cascade(label="Line", menu=sub)
        self._sides(m, e, put)
        m.add_command(label="Turn it round", command=lambda: put(a=e.b, b=e.a, a_side=e.b_side, b_side=e.a_side,
                                                                 a_word=e.b_word,
                                                                 b_word=e.a_word))
        if e.a_word or e.b_word:
            m.add_command(label="Connect the boxes, not the words", command=lambda: put(a_word=(), b_word=()))
        m.add_separator()
        m.add_command(label="Delete", command=pane.delete)

    def _sides(self, m, e: Edge, put: Callable):
        """Which sides a line goes from and to: these, or the nearest."""
        now = dict(zip(("a_side", "b_side"), self.board.sides(e)))
        its = [("a_side", "Goes from", e.a_side)] * (not e.a_word) + [("b_side", "Goes to", e.b_side)] * (not e.b_word)
        for which, name, side in its:
            sub = self._menu()
            for key, said in SIDES.items():
                sub.add_command(label=_ticked(said, key == side), command=lambda which=which, key=key: put(**{which: key}))
            m.add_cascade(label=name, menu=sub)
        if any(side for *_, side in its):
            m.add_command(label="Go between the nearest sides", command=lambda: put(a_side="", b_side=""))
        elif its:
            m.add_command(label="Keep the sides it's on now", command=lambda: put(**{which: now[which] for which, *_ in its}))

    def _colors(self, m, now: list[str], put: Callable[[str], None]):
        """A submenu of colours."""
        sub = self._menu()
        same = now[0] if len(set(now)) == 1 else None
        for key, name in {"": "None", **COLOR_NAMES}.items():
            sub.add_command(label=_ticked(name, key == same), command=lambda key=key: put(key),
                            foreground=COLORS.get(key, TEXT_COLOR))
        sub.add_separator()

        def other():
            _, got = colorchooser.askcolor(color_of(now[0], MUTED), title="Colour", parent=self.pane.mgr.top)
            if got:
                put(got.upper())
        sub.add_command(label="Another…", command=other)
        m.add_cascade(label="Colour", menu=sub)


def as_edge(kind: dict) -> dict:
    """A kind of line as what an Edge has."""
    line = kind.get("line", "")
    color = kind.get("color", "")
    return {"label": kind["name"], "color": color if isinstance(color, str) else "", "line": line if line in LINES else "",
            "a_arrow": False, "b_arrow": bool(kind.get("arrow", True))}


def _ticked(name: str, on: bool) -> str:
    return f"✓ {name}" if on else f"    {name}"


class NoteChooser:
    """A window to choose one of your notes in, or of your `graphs`, by typing some of its name. `on_chosen(path)` is called with
    it."""

    def __init__(self, pane: GraphPane, on_chosen: Callable[[str], None], graphs: bool = False):
        self.pane, self.on_chosen, self.graphs = pane, on_chosen, graphs
        s = pane.s
        top = self.top = tk.Toplevel(pane.mgr.top, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title("Put a graph on the graph" if graphs else "Put a note on the graph")
        top.transient(pane.mgr.top)
        tk.Label(top, text="Which graph?" if graphs else "Which note?", bg=BG, fg=TEXT_COLOR, font=ui_semibold(12)
                 ).pack(anchor="w")
        self.box = entry(top)
        self.box.pack(fill="x", ipady=int(4 * s), pady=(int(8 * s), int(6 * s)))
        bar = tk.Frame(top, bg=BG)
        bar.pack(side="bottom", fill="x", pady=(int(10 * s), 0))
        FlatButton(bar, "Put it there", self.choose, kind="primary").pack(side="right")
        FlatButton(bar, "Cancel", top.destroy, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        self.list = tk.Listbox(top, bg=SURFACE, fg=TEXT_COLOR, selectbackground=ACCENT, selectforeground=ON_ACCENT,
                               font=F_UI, bd=0,
                               relief="flat", highlightthickness=1, highlightbackground=LINE, activestyle="none", height=12,
                               exportselection=False)
        self.list.pack(fill="both", expand=True)
        self.its: list[str] = []
        self.box.bind("<KeyRelease>", lambda e: self.fill() if e.keysym not in ("Up", "Down", "Return", "Escape") else None)
        self.box.bind("<Down>", lambda e: self.step(1))
        self.box.bind("<Up>", lambda e: self.step(-1))
        self.list.bind("<Double-Button-1>", lambda e: self.choose())
        top.bind("<Return>", lambda e: self.choose())
        top.bind("<Escape>", lambda e: top.destroy())
        self.fill()
        style_window(top)
        place_center(top, int(420 * s), int(420 * s), pane.mgr.top)
        bring_forward(top, self.box)

    def fill(self):
        """Show the notes that go with what's typed."""
        self.its = self.pane.desk.notes_called(self.box.get().strip(), 200, self.pane.path, self.graphs)
        self.list.delete(0, "end")
        for path in self.its:
            where = parent(path).replace("/", " › ")
            self.list.insert("end", f"  {title(path)}" + (f"     {where}" if where else ""))
        if self.its:
            self.list.selection_set(0)

    def step(self, by: int):
        """Go down the list, or up."""
        if self.its:
            now = (self.list.curselection() or (0,))[0]
            self.list.selection_clear(0, "end")
            new = max(0, min(len(self.its) - 1, now + by))
            self.list.selection_set(new)
            self.list.see(new)
        return "break"

    def choose(self):
        """Take the one that's lit up."""
        chosen = self.list.curselection()
        if chosen and chosen[0] < len(self.its):
            path = self.its[chosen[0]]
            self.top.destroy()
            self.on_chosen(path)
