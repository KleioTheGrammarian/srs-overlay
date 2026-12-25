"""Putting something on a graph. What there is to put there is in listed.py, and the ways to choose from it are in add_menus.py
and node_panel.py; which of them is used is up to Settings, under Notes graph."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING

from scriptorium.notebook.files import title
from scriptorium.notebook.nodes import KINDS, Failed, NotYet, Offer
from scriptorium.ui.graph.add_menus import AllMenu, CategoryMenu, Menu, SearchMenu, WheelMenu
from scriptorium.ui.graph.listed import NEW_SCRIPT, OF_SCRIPT, THINGS, USING, Thing

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

MOST_RECENT = 6
WHEEL_ROOM = 520, 320                                   # pixels of the graph that a wheel needs
WAYS = {"search": SearchMenu, "menu": CategoryMenu, "all": AllMenu, "wheel": WheelMenu}     # the setting graph_add
Place = tuple[float, float]


class Adder:
    """Puts things on the graph that's open. `menu` is what's open to choose one from, if anything is."""

    def __init__(self, pane: GraphPane):
        self.pane = pane
        self.menu: Menu | None = None
        pane.mgr.top.bind("<ButtonPress-1>", self._elsewhere, add="+")

    # ------------------------------------------------------------ choosing
    def open(self, way: str = "", at: Place | None = None, connect: tuple | None = None, spot: tuple[int, int] | None = None):
        """Open a menu to choose what to put on the graph: in the `way` that's chosen in Settings, unless one is given. It goes
        `at` a place of the plane, or in the middle, with `connect` at the end of a line. The menu's at the `spot` of the
        window."""
        self.close()
        if self.pane.ready():
            way = way or self.pane.app.store.setting("graph_add")
            c, s = self.pane.board.c, self.pane.s
            if way == "wheel" and (c.winfo_width() < WHEEL_ROOM[0] * s or c.winfo_height() < WHEEL_ROOM[1] * s):
                way = "menu"
            self.menu = WAYS.get(way, SearchMenu)(self, at, connect, spot)

    def at_pointer(self, way: str = ""):
        """The same where the pointer is, if it's on the graph."""
        c, b = self.pane.board.c, self.pane.board
        x, y = c.winfo_pointerx() - c.winfo_rootx(), c.winfo_pointery() - c.winfo_rooty()
        if not (0 <= x < c.winfo_width() and 0 <= y < c.winfo_height()):
            self.open(way)
            return
        ox, oy = b.camera.origin
        self.open(way, b.camera.into(x + ox, y + oy), None, self.spot(x, y))

    def spot(self, x: int, y: int) -> tuple[int, int]:
        """Where a place of the canvas is in the window."""
        c, top = self.pane.board.c, self.pane.mgr.top
        return c.winfo_rootx() - top.winfo_rootx() + x, c.winfo_rooty() - top.winfo_rooty() + y

    def ask(self, kind: str, at: Place | None = None, connect: tuple | None = None, spot: tuple[int, int] | None = None):
        """Ask which one: which lines, or which word."""
        if not isinstance(self.menu, SearchMenu):
            self.close()
            self.menu = SearchMenu(self, at, connect, spot)
        self.menu.ask(THINGS[kind])

    def close(self):
        """Put the menu away."""
        menu, self.menu = self.menu, None
        if menu is not None:
            menu.away()

    def _elsewhere(self, e):
        if self.menu is not None and not self.menu.has(e.widget):
            self.close()

    def come(self):
        """Something that was being worked out is there: the menu may have waited for it."""
        if isinstance(self.menu, SearchMenu) and self.menu.waiting:
            self.menu.look()

    # ------------------------------------------------------------ what there is
    @property
    def recent(self) -> list[Thing]:
        """What was put on a graph last, the last first."""
        try:
            its = json.loads(self.pane.app.store.setting("graph_recent") or "[]")
        except ValueError:
            its = []
        return [THINGS[k] for k in its if isinstance(k, str) and k in THINGS] if isinstance(its, list) else []

    def _used(self, kind: str):
        its = [kind, *(t.kind for t in self.recent if t.kind != kind)][:MOST_RECENT]
        self.pane.app.store.set_setting("graph_recent", json.dumps(its))

    def offers(self, kind: str, text: str, most: int) -> tuple[list[Offer], str]:
        """(those of a kind that what's typed can be, what to say if there are none)"""
        source = KINDS[kind]
        try:
            its = source.offers(self.pane.sources.things, text, most)
        except NotYet:
            return [], "Looking…"
        except Failed as e:
            return [], f"That couldn’t be looked up just now: {e}"
        return its[:most], "" if its else "Nothing goes with that." if text.strip() else source.nothing

    def notes(self, text: str, graphs: bool = False, most: int = 80) -> list[tuple[str, str, str]]:
        """[(a note's or a graph's path, its name, its folder)] that what's typed is in the name of."""
        its = self.pane.desk.notes_called(text, most, self.pane.path, graphs)
        return [(p, title(p), p.rpartition("/")[0].replace("/", " › ")) for p in its]

    # ------------------------------------------------------------ putting it there
    def put(self, kind: str, at: Place | None = None, connect: tuple | None = None, spot: tuple[int, int] | None = None,
            here: bool = False):
        """Put one of a kind on the graph; or first ask which, where there are many. One that uses what's connected to it is
        connected to what's chosen, unless it was dragged `here`."""
        pane = self.pane
        new: dict[str, Callable] = {"textbox": pane.new_text, "heading": pane.new_heading, "question": pane.new_question,
                                    "pad": pane.new_pad, "picture": pane.new_picture, "web": pane.new_web}
        if kind == NEW_SCRIPT.kind:
            self.close()
            pane.notes.open_script("")
        elif kind.startswith(OF_SCRIPT):
            self.close()
            self._used(kind)
            of = KINDS["script"].of(script=kind[len(OF_SCRIPT):])
            if pane.board.chosen and connect is None and not here:
                pane.sources.use("script", of)
            else:
                pane.sources.put(of, at, connect)
        elif kind not in ("note", "graph") and (kind not in KINDS or kind in USING):
            self.close()
            self._used(kind)
            if kind == "frame":
                pane.frame_chosen() if at is None else pane.new_frame(at)
            elif kind in new:
                new[kind](at, connect)
            elif pane.board.chosen and connect is None and not here:
                pane.sources.use(kind)
            else:
                pane.sources.put(KINDS[kind].of(), at, connect)
        else:
            self.ask(kind, at, connect, spot)

    def put_it(self, kind: str, of: object, at: Place | None, connect: tuple | None, stay: bool = False):
        """Put this one on the graph: what a node of the app's is of, or a note's path, or a graph's; "" for a new note.
        The menu closes, unless it's to `stay` for another."""
        pane = self.pane
        if not stay:
            self.close()
        self._used(kind)
        if kind == "note":
            pane.add_note(of, at, connect) if of else pane.new_note(at, connect)
        elif kind == "graph":
            pane.add_graph(of, at, connect)
        else:
            pane.sources.put(of, at, connect)
            if not stay:
                pane.board.c.focus_set()
