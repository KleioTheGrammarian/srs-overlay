"""The small bar over what's chosen on the graph, with what's done with it most: its colour, a line from it, what's
related to it, which node to use it in, copying it and taking it off. The rest is in the menu of the right button, which
its last button opens. It's away while something is dragged or written, and Settings can turn it off."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.notebook.arrange import around
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT, WEB
from scriptorium.notebook.nodes.working import works
from scriptorium.ui.graph.board import DOT, DOT_OUT
from scriptorium.ui.graph.colors import EDGE, PANEL, color_of
from scriptorium.ui.icons import IconButton
from scriptorium.ui.theme import MUTED

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane


# (its icon, what it does, what's written on it)
BUTTONS = {"color": ("color", "Colour", ""), "connect": ("connect", "Pull a line from it", "Connect"),
           "related": ("related", "Bring in what's related to it", "Related"),
           "line_up": ("line_up", "Line them up", "Line up"),
           "use": ("actions", "Connect it to a node that does something with it", "Use in"),
           "write": ("write", "Write on the line", "Label"), "kind": ("connect", "What the line means", "Kind"),
           "open": ("open", "Open it", "Open"), "copy": ("copy", "Another like it", ""),
           "delete": ("delete", "Take it off the graph", ""), "more": ("more", "The rest", "")}


class ChosenBar:
    """The bar of a GraphPane. show_soon() puts it where it belongs now, or away."""

    def __init__(self, pane: GraphPane):
        self.pane, self.board, self.s = pane, pane.board, pane.s
        self.f: tk.Frame | None = None
        self.buttons: dict[str, IconButton] = {}
        self._job = None
        self._for: tuple = ()                           # what its buttons are for

    @property
    def wanted(self) -> bool:
        """Whether it belongs there now."""
        p = self.pane
        return bool(p.path and self.board.chosen and not p.pen.tool and not p.writer.id and not p.mouse.dragging
                    and p.app.store.setting("graph_bar") == "1")

    def show_soon(self):
        """Something changed: see to it when there's a moment."""
        if self._job is None:
            self._job = self.board.c.after_idle(self.show)

    def hide(self):
        """Put it away."""
        if self.f is not None:
            self.f.place_forget()

    def show(self):
        """Have it over what's chosen, with the buttons that go with that."""
        self._job = None
        if not self.wanted:
            self.hide()
            return
        its = self._what()
        if its != self._for or self.f is None:
            self._build(its)
        self._place()

    def _what(self) -> tuple:
        """(which buttons there are, the colour they all have or None, what it's one of)"""
        g, chosen = self.board.graph, self.board.chosen
        nodes, edges = [g.nodes[i] for i in chosen if i in g.nodes], [g.edges[i] for i in chosen if i in g.edges]
        strokes = [g.strokes[i] for i in chosen if i in g.strokes]
        colors = {x.color for x in (*nodes, *edges, *strokes)}
        names, one = ["color"], nodes[0] if len(nodes) == 1 and not strokes and not edges else None
        if edges and not nodes and not strokes:
            names += ["write", "kind"] if len(edges) == 1 else []
        else:
            if one is not None:
                names += ["connect"]
                if one.kind in (APP, NOTE, TEXT):
                    names += ["related"]
            elif len(nodes) > 1:
                names += ["line_up"]
            if nodes and not (one is not None and (works(one) or one.kind in (FRAME, HEADING))):
                names += ["use"]
            if one is not None and (one.kind in (NOTE, WEB) or one.kind == APP and self.pane.menus.opens(one)):
                names += ["open"]
            names += ["copy"]
        return tuple(names + ["delete", "more"]), colors.pop() if len(colors) == 1 else None

    def _build(self, its: tuple):
        if self.f is not None:
            self.f.destroy()
        self._for, (names, color) = its, its
        s, p, m, room = self.s, self.pane, self.pane.menus, round(2 * self.s)
        f = self.f = tk.Frame(self.board.c, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, padx=room, pady=room)
        f.bind("<ButtonPress-1>", lambda e: "break")
        # those that open a menu under them, and those that do something at once
        opens = {"color": m.colors, "related": m.related, "line_up": m.line_up, "use": m.use_in, "kind": m.line_kinds,
                 "more": m.rest}
        does = {"connect": self._connect, "write": lambda: p.write(next(iter(self.board.chosen))), "open": m.open_chosen,
                "copy": p.duplicate, "delete": p.delete}
        actions = {"copy": "graph.double", "delete": "graph.delete"}
        self.buttons = {}
        for name in names:
            icon, said, text = BUTTONS[name]
            do = does.get(name) or (lambda name=name: self._drop(name, opens[name]))
            b = self.buttons[name] = IconButton(f, icon, said, do, s, text=text, size=16, pad=(7, 5),
                                                key=actions.get(name, ""),
                                                opens=name in opens and name != "more",
                                                color=color_of(color or "", MUTED) if name == "color" else "")
            b.pack(side="left")

    def _drop(self, name: str, menu):
        """Open a menu under one of its buttons."""
        b = self.buttons[name]
        menu(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + round(2 * self.s))

    def _connect(self):
        self.pane.mouse.pull_from(next(iter(self.board.chosen)), ())

    def _box(self) -> tuple[float, float, float, float] | None:
        """Where what's chosen is, on what's seen of the canvas."""
        b, g = self.board, self.board.graph
        boxes = [b.camera.box(g.nodes[i].box) for i in b.chosen if i in g.nodes]
        boxes += [b.camera.box(b.ink.box(g.strokes[i])) for i in b.chosen if i in g.strokes]
        for i in b.chosen:
            if i in g.edges:
                got = b.c.bbox(b.tag(i))
                boxes += [got] if got else []
        if not boxes:
            return None
        box, (ox, oy) = around(boxes), b.camera.origin
        return box[0] - ox, box[1] - oy, box[2] - ox, box[3] - oy

    def _place(self):
        box, (wide, high), f = self._box(), self.board.camera.size, self.f
        if box is None or box[2] < 0 or box[3] < 0 or box[0] > wide or box[1] > high:       # (it's out of sight)
            self.hide()
            return
        left, room = self.pane.toolbar.left_taken, round(8 * self.s)
        for short in (False, True):                     # (where there's little room, only the icons)
            for b in self.buttons.values():
                b.shorten(short)
            f.update_idletasks()
            w, h = f.winfo_reqwidth(), f.winfo_reqheight()
            if w + max(left, room) + room <= wide:
                break
        out = round((DOT_OUT + DOT + 5) * self.s)       # (the dots that lines are pulled from are in between)
        y = box[1] - out - h
        if y < room:
            y = box[3] + out if box[3] + out + h + room <= high else room
        left = max(room, left) if w + left + room <= wide else room
        f.place(x=round(max(left, min((max(0, box[0]) + min(wide, box[2])) / 2 - w / 2, wide - w - room))), y=round(y))
        f.lift()
