"""The graph's right-click menus: on a node, on a line, and where there's nothing. The bar over what's chosen
(chosen_bar.py) opens parts of them."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from tkinter import colorchooser
from typing import TYPE_CHECKING

from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, PAD, TEXT, WEB, Edge, Node
from scriptorium.notebook.markdown import Link
from scriptorium.notebook.nodes import CATEGORIES, KINDS, Option, options
from scriptorium.notebook.nodes.working import works
from scriptorium.ui import keys
from scriptorium.ui.dialogs import ask_text
from scriptorium.ui.graph.colors import COLOR_NAMES, COLORS, color_of
from scriptorium.ui.graph.kinds import LINES, KindsWindow, kinds
from scriptorium.ui.graph.listed import LISTED
from scriptorium.ui.graph.sources import WAYS
from scriptorium.ui.theme import MUTED, TEXT as TEXT_COLOR, menu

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
            self._new(m, b.camera.into(x, y), pane.adder.spot(e.x, e.y))
            m.add_separator()
            m.add_command(label="Paste", command=lambda: pane.paste(b.camera.into(x, y)))
            if b.graph.nodes:
                m.add_command(label="Select everything", command=pane.choose_all)
                m.add_command(label="Show everything", command=b.fit)
                m.add_command(label="Save as a picture…", command=pane.save_picture)
        m.tk_popup(e.x_root, e.y_root)

    def _new(self, m, at: tuple[float, float], spot: tuple[int, int]):
        """What can be put on the graph here: all of it, by its categories."""
        m.add_command(label="Search for something to add…", accelerator=keys.said("graph.add"),
                      command=lambda: self.pane.adder.open("search", at, spot=spot))
        for name, _, its in LISTED.values():
            sub = self._menu()
            for t in its:
                sub.add_command(label=t.name, command=lambda t=t: self.pane.adder.put(t.kind, at, spot=spot))
            m.add_cascade(label=name, menu=sub)

    # ------------------------------------------------------------ the bar over what's chosen opens these (chosen_bar.py)
    def _chosen(self) -> tuple[list[Node], list]:
        """(the nodes that are chosen, and the strokes)"""
        g, chosen = self.board.graph, self.board.chosen
        return [n for i, n in g.nodes.items() if i in chosen], [k for i, k in g.strokes.items() if i in chosen]

    def colors(self, x: int, y: int):
        """The colours that what's chosen can have."""
        nodes, strokes = self._chosen()
        its = [*nodes, *strokes, *(e for i, e in self.board.graph.edges.items() if i in self.board.chosen)]
        if its:
            m = self._menu()
            self._fill_colors(m, [k.color for k in its], lambda color: self.pane.change([replace(k, color=color) for k in its],
                                                                                        name="color"))
            m.tk_popup(x, y)

    def related(self, x: int, y: int):
        """What can be brought in beside the node that's chosen."""
        nodes, _ = self._chosen()
        m = self._menu()
        self._fill_related(m, nodes[0])
        m.tk_popup(x, y)

    def use_in(self, x: int, y: int):
        """The nodes that do something with what's connected to them."""
        m = self._menu()
        self._fill_uses(m)
        m.tk_popup(x, y)

    def line_up(self, x: int, y: int):
        """How the nodes that are chosen can be lined up, or connected."""
        m = self._menu()
        self._fill_line_up(m, len(self._chosen()[0]))
        m.add_separator()
        m.add_command(label="Connect in order", command=self.pane.connect_chosen)
        m.add_command(label="Put a frame around them", accelerator=keys.said("graph.frame"), command=self.pane.frame_chosen)
        m.tk_popup(x, y)

    def line_kinds(self, x: int, y: int):
        """What a line can mean."""
        i = next((i for i in self.board.chosen if i in self.board.graph.edges), "")
        if i:
            m = self._menu()
            self._fill_kinds(m, i)
            m.tk_popup(x, y)

    def rest(self, x: int, y: int):
        """All that can be done with what's chosen."""
        i, b = next(iter(self.board.chosen), ""), self.board
        if i:
            m = self._menu()
            if i in b.graph.edges and len(b.chosen) == 1:
                self._edge(m, i)
            else:
                self._nodes(m, i, None, None)
            m.tk_popup(x, y)

    def opens(self, n: Node) -> bool:
        """Whether there's a place in the app that a node opens."""
        its = self.pane.contents.shown(n)
        return its is not None and bool(its.opens) and its.opens[0] in WAYS

    def open_chosen(self):
        """Open the one node that's chosen, where it's from."""
        nodes, _ = self._chosen()
        if len(nodes) == 1:
            n, pane = nodes[0], self.pane
            if n.kind == NOTE:
                pane.notes.open(n.text, "read")
            elif n.kind == WEB:
                pane.desk.follow(Link("web", n.text), "")
            else:
                pane.sources.open_node(n)

    def _nodes(self, m, i: str, x: float | None, y: float | None):
        """What can be done with the nodes that are chosen, one of which is under the pointer, if it's there."""
        pane, b = self.pane, self.board
        n, its = b.graph.nodes.get(i), [b.graph.nodes[k] for k in b.graph.nodes if k in b.chosen]
        strokes = [b.graph.strokes[k] for k in b.graph.strokes if k in b.chosen]
        one = n if len(its) == 1 and n is not None and not strokes else None
        got = b.piece_at(x, y) if one is not None and x is not None and n.kind in (NOTE, TEXT, APP) else None
        if one is not None and n.kind == APP:
            self._thing(m, n, got[1] if got is not None and got[0] == i else None)
            m.add_separator()
        word = b.word_at(x, y) if one is not None and x is not None else None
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
                m.add_command(label="Write in it", command=lambda: pane.write(i, (x, y) if x is not None else None))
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
            self._fill_line_up(sub, len(its))
            m.add_cascade(label="Line up", menu=sub)
            m.add_command(label="Connect in order", command=pane.connect_chosen)
        if one is not None and n.kind in (APP, NOTE, TEXT):
            sub = self._menu()
            self._fill_related(sub, n)
            m.add_cascade(label="Bring in what's related", menu=sub)
        if its and not (one is not None and works(one)):
            sub = self._menu()
            self._fill_uses(sub)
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

    def _fill_line_up(self, m, many: int):
        for how, name in ALIGN:
            m.add_command(label=name, command=lambda how=how: self.pane.align(how))
        if many > 2:
            m.add_separator()
            m.add_command(label="Space out across", command=lambda: self.pane.spread(False))
            m.add_command(label="Space out down", command=lambda: self.pane.spread(True))

    def _fill_related(self, m, n: Node):
        sources = self.pane.sources
        for growth in sources.growths(n):
            m.add_command(label=growth.name + (f"  ({len(growth.its)})" if len(growth.its) > 1 else ""),
                          command=lambda growth=growth: sources.grow(n, growth))

    def _fill_uses(self, m):
        for kind in CATEGORIES["actions"].kinds:
            m.add_command(label=KINDS[kind].name, command=lambda kind=kind: self.pane.sources.use(kind))
        scripts = self.pane.desk.scripts.scripts
        if scripts:
            m.add_separator()
        for s in scripts:
            m.add_command(label=s.name, command=lambda s=s: self.pane.sources.use("script", KINDS["script"].of(script=s.name)))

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
                              command=lambda o=o: self._set(n, o))
        m.add_command(label="Make it a text of its own", command=lambda: pane.sources.to_text(n))

    def _set(self, n: Node, o: Option):
        """Change what an option says about a node, which may have to be typed first."""
        of = o.of
        if o.ask is not None:
            what, now, made = o.ask
            typed = ask_text(self.pane.app, self.pane.mgr.top, n.title or "A setting", what, now)
            if typed is None:
                return
            of = made(typed)
        self.pane.sources.set_of(n, of)

    def _edge(self, m, i: str):
        """What can be done with a line."""
        pane, e = self.pane, self.board.graph.edges[i]

        def put(**new):
            pane.change([replace(pane.board.graph.edges[i], **new)], name="line")
        m.add_command(label="Write on it" if not e.label else "Change what it says", command=lambda: pane.write(i))
        sub = self._menu()
        self._fill_kinds(sub, i)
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

    def _fill_kinds(self, m, i: str):
        pane = self.pane

        def put(k: dict):
            pane.change([replace(pane.board.graph.edges[i], **as_edge(k))], name="line")
        for k in kinds(pane.app.store):
            m.add_command(label=k["name"], command=lambda k=k: put(k))
        m.add_separator()
        m.add_command(label="Kinds of line…", command=lambda: KindsWindow(pane.app, pane.mgr.top, put))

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
        self._fill_colors(sub, now, put)
        m.add_cascade(label="Colour", menu=sub)

    def _fill_colors(self, sub, now: list[str], put: Callable[[str], None]):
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


def as_edge(kind: dict) -> dict:
    """A kind of line as what an Edge has."""
    line = kind.get("line", "")
    color = kind.get("color", "")
    return {"label": kind["name"], "color": color if isinstance(color, str) else "", "line": line if line in LINES else "",
            "a_arrow": False, "b_arrow": bool(kind.get("arrow", True))}


def _ticked(name: str, on: bool) -> str:
    return f"✓ {name}" if on else f"    {name}"
