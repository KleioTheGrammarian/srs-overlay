"""What the mouse and the keyboard do on the graph's canvas: moving about, choosing, dragging, pulling things larger and
pulling lines from one to another."""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from scriptorium.core.keys import taken_apart
from scriptorium.notebook.arrange import (OUT, Box, around, curve, fine, nearest_sides, on_side, resized, routed,
                                          side_at, snapped, touches, within)
from scriptorium.notebook.graph import APP, FRAME, HEADING, TEXT, Edge, new_id
from scriptorium.ui import keys
from scriptorium.ui.clicks import WITHIN, TwoClicks
from scriptorium.ui.graph.board import DOT, DOT_OUT, word_side
from scriptorium.ui.graph.colors import BOARD
from scriptorium.ui.graph.pen import ERASER, PEN
from scriptorium.ui.graph.writer import LARGE, NEAR
from scriptorium.ui.platform import MAC, WINDOWS, alt_held, bind_right_click, notches, shortcut_held
from scriptorium.ui.theme import ACCENT_HI

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

STILL = 4                                               # pixels a press can move and still be a click
SNAP = 7                                                # and how near something must be to line up with it
WHEEL = 1.2                                             # how far one notch of the wheel zooms
LEAST_SIZE = {FRAME: (60, 40), HEADING: (60, 24)}       # units; anything else:
LEAST = (70, 36)
CURSORS = {"n": "sb_v_double_arrow", "s": "sb_v_double_arrow", "e": "sb_h_double_arrow", "w": "sb_h_double_arrow",
           "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw"}
if MAC:
    CURSORS |= {"nw": "resizetopleft", "se": "resizebottomright", "ne": "resizetopright", "sw": "resizebottomleft"}
elif not WINDOWS:
    CURSORS |= {"nw": "top_left_corner", "se": "bottom_right_corner", "ne": "top_right_corner", "sw": "bottom_left_corner"}
BESIDE, PULL = 26, 14                                   # pixels: near a side of the canvas a drag moves the view, by so much
SHIFT, BUTTON = 0x1, 0x100                              # Tk's state bits: the Shift key, the left button


class Mouse:
    """The canvas's mouse and keys. `hand` is whether dragging moves the view, whatever's under the pointer."""

    def __init__(self, pane: GraphPane):
        self.pane, self.board = pane, pane.board
        self.hand = self.space = False
        self._doing: dict | None = None
        self._pull_job = None
        self._clicks = TwoClicks(self.board.s)
        self._first: tuple[str, str, tuple[float, float]] | None = None    # what the last click was on, and where on the plane
        self._written = 0                               # when a double click last began something
        self._right: dict | None = None
        self._pulling: dict | None = None               # a line that follows the pointer, from a word chosen in the menu
        c = self.c = self.board.c
        for seq, do in (("<ButtonPress-1>", self.press), ("<B1-Motion>", self.motion), ("<ButtonRelease-1>", self.release),
                        ("<Motion>", self.point), ("<Leave>", lambda e: self._hover("")),
                        ("<MouseWheel>", self.wheel), ("<Shift-MouseWheel>", lambda e: self.wheel(e, across=True)),
                        ("<Control-MouseWheel>", self.wheel), ("<KeyPress>", self.key), ("<KeyRelease>", self._let_up)):
            c.bind(seq, do)
        if MAC:                                         # (there a Control-click is one too, so it opens at once)
            bind_right_click(c, pane.menus.open)
        else:
            c.bind("<ButtonPress-3>", self._right_press)
            c.bind("<B3-Motion>", self._right_motion)
            c.bind("<ButtonRelease-3>", self._right_release)
            c.bind("<ButtonPress-2>", self._middle_press)
            c.bind("<B2-Motion>", self.motion)
            c.bind("<ButtonRelease-2>", self.release)
        # a word that's clicked opens under the graph, and that can be where the second click goes
        pane.mgr.top.bind("<ButtonPress-1>", self._beside, add="+")
        # (what the letters and the other keys do is in key(), as it goes by what's chosen, and one of them is held)
        self._does = {"every.all": pane.choose_all, "graph.copy": pane.copy, "graph.cut": pane.cut, "graph.paste": pane.paste,
                      "graph.double": pane.duplicate, "every.undo": pane.undo, "every.redo": pane.redo,
                      "graph.frame": pane.frame_chosen, "graph.usual": lambda: pane.zoom_to(1.0), "every.save": pane.save,
                      "graph.add": pane.adder.at_pointer, "graph.menu": lambda: pane.adder.at_pointer("menu"),
                      "graph.pen": lambda: pane.pen.turn(PEN), "graph.eraser": lambda: pane.pen.turn(ERASER),
                      "graph.sides": pane.toggle_sides, "graph.delete": pane.delete, "graph.fit": self.board.fit,
                      "graph.full": lambda: pane.set_full(not pane.full), "graph.closer": lambda: self._zoom(1.25),
                      "graph.further": lambda: self._zoom(.8)}

    @property
    def dragging(self) -> bool:
        """Whether something is being dragged, or a line pulled, just now."""
        return self._doing is not None and self._doing.get("on", True) or self._right is not None and self._right["on"] \
            or self._pulling is not None

    def _place(self, e) -> tuple[int, int]:
        """Where the pointer is on the canvas."""
        ox, oy = self.board.camera.origin
        return e.x + ox, e.y + oy

    # ------------------------------------------------------------ the left button
    def press(self, e):
        """The button went down: on what, and so what a drag from here would do."""
        self.pane.adder.close()
        first, self._first = self._first, None
        if self._clicks.second(e) and first is not None:
            self.double(*first, e.time)
            return "break"
        if 0 <= e.time - self._written < WITHIN and self.pane.writer.id:
            return "break"                              # (a third click: it shouldn't end what the second began)
        self.c.focus_set()
        if not self.pane.writer.finish():
            return "break"
        b, (x, y) = self.board, self._place(e)
        if self._pulling is not None:                   # this is where it's to go
            d, self._pulling = self._pulling, None
            self._doing = None
            self._connect(d, e)
            self._end_connect(d, e)
            return "break"
        if self.pane.pen.tool and not (self.hand or self.space):
            self._doing = {"kind": "pen"}
            self.pane.pen.press(e, x, y)
            return "break"
        more = bool(e.state & SHIFT) or shortcut_held(e)
        d = self._doing = {"x": e.x, "y": e.y, "at": (e.x, e.y), "on": False, "kind": "box", "id": "", "more": more,
                           "was": False}
        if self.hand or self.space:
            d["kind"] = "pan"
            return "break"
        dots = b.dots()
        what, i = b.at(x, y)
        if what == "dot":
            d.update(kind="connect", id=dots[0][0], side=i)
        elif what == "end":
            d.update(kind="reconnect", id=next(iter(b.chosen)), end=i)
        elif what == "edge":
            d.update(kind="edge", id=i)
            b.choose({i} if not more else b.chosen ^ {i})
        elif what == "ink":
            d.update(kind="ink", id=i)
            if more:
                b.choose(b.chosen ^ {i})
            elif i not in b.chosen:
                b.choose({i})
        elif what == "node" and shortcut_held(e) and (word := b.word_at(x, y)) is not None and not self._handle(i, x, y):
            d.update(kind="connect", id=word[0], side="", word=word[1])     # from the word; or a click chooses it too
        elif what == "node":
            d["was"] = b.chosen == {i}
            handle = self._handle(i, x, y)
            d.update(kind="size" if handle else "move", id=i, handle=handle)
            if more and not handle:
                b.choose(b.chosen ^ {i})
                d["kind"] = "move" if i in b.chosen else ""
            elif i not in b.chosen:
                b.choose({i})
        self.pane.chosen_changed()
        return "break"

    def _handle(self, i: str, x: int, y: int) -> str:
        """The corner or side of a node that's there to be pulled."""
        handle, n = self.board.handle_at(i, x, y), self.board.node(i)
        if n.kind == HEADING and handle in ("n", "s") or n.picture and len(handle) == 1:
            return ""                                   # (a picture keeps its proportions)
        return handle

    def motion(self, e):
        """The pointer moved with the button down."""
        d = self._doing
        if d is None or not d["kind"]:
            return "break"
        if d["kind"] == "pen":
            self.pane.pen.motion(e, *self._place(e))
            return "break"
        if not d["on"]:
            if abs(e.x - d["x"]) < STILL and abs(e.y - d["y"]) < STILL:
                return "break"
            d["on"] = True
            self.pane.chosen_bar.hide()
            self._begin(d)
        getattr(self, f"_{d['kind']}")(d, e)
        d["at"] = e.x, e.y
        if d["kind"] != "pan":
            d["last"] = e
            self._pull()
        return "break"

    def _pull(self):
        """While something is dragged at a side of the canvas, move the view that way, again and again."""
        if self._pull_job is not None:
            self.c.after_cancel(self._pull_job)
            self._pull_job = None
        d, b = self._doing, self.board
        if d is None or "last" not in d:
            return
        e, (w, h), near = d["last"], b.camera.size, BESIDE * b.s
        far = [PULL if at < near else -PULL if at > size - near else 0 for at, size in ((e.x, w), (e.y, h))]
        if any(far):
            dx, dy = (round(v * b.s) for v in far)
            b.pan(dx, dy)
            d["x"] += dx                                # (where it began has gone with the view)
            d["y"] += dy
            getattr(self, f"_{d['kind']}")(d, e)
            self._pull_job = self.c.after(25, self._pull)

    def _begin(self, d: dict):
        """A drag begins."""
        b = self.board
        b.hovered = ""
        if d["kind"] in ("move", "edge", "ink"):
            d["kind"] = "move"
            ids = b.carried(b.chosen)
            d["strokes"] = [b.graph.strokes[i] for i in b.carried_ink(b.chosen)]
            if d["strokes"]:
                b.ink.lift(s.id for s in d["strokes"])
                b.ink.show_lifted(d["strokes"])
            d["nodes"] = [b.graph.nodes[i] for i in b.graph.nodes if i in ids]
            others = [b.graph.nodes[i] for i in b._shown if i not in ids and i in b.graph.nodes]
            d["others"] = [n.box for n in others if n.kind != FRAME]
            d["shift"] = (0.0, 0.0)
        elif d["kind"] == "size":
            d["node"] = b.graph.nodes[d["id"]]

    def _far(self, d: dict, e) -> tuple[float, float]:
        """How far it's been dragged, in units."""
        k = self.board.camera.k
        return (e.x - d["x"]) / k, (e.y - d["y"]) / k

    def _pan(self, d: dict, e):
        self.board.pan(e.x - d["at"][0], e.y - d["at"][1])

    def _box(self, d: dict, e):
        ox, oy = self.board.camera.origin
        self.c.delete("box")
        self.c.create_rectangle(d["x"] + ox, d["y"] + oy, e.x + ox, e.y + oy, outline=ACCENT_HI, dash=(4, 3), tags="box")

    def _move(self, d: dict, e):
        its = d["nodes"] or d["strokes"]
        if not its:
            return
        b, k, (dx, dy) = self.board, self.board.camera.k, self._far(d, e)
        zoom, first = b.camera.zoom, its[0]
        dx, dy = fine(first.x + dx, zoom) - first.x, fine(first.y + dy, zoom) - first.y
        b.guides = []
        if not alt_held(e) and d["nodes"]:
            whole = around(n.box for n in d["nodes"])
            ax, ay, b.guides = snapped((whole[0] + dx, whole[1] + dy, whole[2] + dx, whole[3] + dy), d["others"],
                                       SNAP * b.s / k)
            dx, dy = dx + ax, dy + ay
        was, d["shift"] = d["shift"], (dx, dy)
        by = (dx - was[0]) * k, (dy - was[1]) * k
        self.c.move("lifted", *by)
        b.show_moving([replace(n, x=n.x + dx, y=n.y + dy) for n in d["nodes"]], by)

    def _size(self, d: dict, e):
        b, n, (dx, dy) = self.board, d["node"], self._far(d, e)
        least = tuple(v * n.scale for v in LEAST_SIZE.get(n.kind, LEAST))
        corner = len(d["handle"]) == 2
        whole = corner and (n.kind == HEADING or bool(n.picture) or bool(e.state & SHIFT) and n.kind != FRAME)
        box = resized(n.box, d["handle"], dx, dy, least if not whole else (12 / b.camera.k, 8 / b.camera.k), whole)
        if not whole:
            zoom = b.camera.zoom
            box = tuple(old if old == new else fine(new, zoom) for old, new in zip(n.box, box))
        d["now"] = b.scaled(n, box, (box[2] - box[0]) / n.w if whole and not n.picture else None)
        b.show_moving([d["now"]])

    def _keeps(self, e) -> bool:
        """Whether a line that's let go of now keeps the sides it's put on: with that turned on, or Shift held."""
        return self.pane.sides_on or bool(e.state & SHIFT)

    def _line(self, d: dict, e, stays: Box, side: str, but: str):
        """Show the line that's being pulled, from a side of the box of what it's from, or the nearest; and what it would
        go to: `d["to"]`, a node, `d["to_word"]`, a word of it, if it's from a word or Ctrl is held, and `d["to_side"]`,
        which of its sides, if it's to keep that."""
        b, (x, y), keeps = self.board, self._place(e), self._keeps(e)
        self.c.delete("pulled")
        word = b.word_at(x, y) if d.get("word") or shortcut_held(e) else None
        to = word[0] if word is not None else self._node_at(x, y, (DOT_OUT + 2 * DOT) * b.s if keeps else 0)
        d["to"], d["to_word"] = (to, word[1] if word is not None else ()) if to != but else ("", ())
        px, py = b.camera.into(x, y)
        n = b.node(d["to"]) if d["to"] else None
        d["to_side"] = side_at(n.box, (px, py)) if n is not None and keeps and not d["to_word"] else ""
        if d.get("word"):
            side = word_side(stays, b.node(d["id"]).box, (px, py, px, py))
        side = side or nearest_sides(stays, (px, py, px, py))[0]
        start = on_side(stays, side)
        if d["to_side"]:                                # just as it will be
            its = routed(start, side, on_side(n.box, d["to_side"]), d["to_side"], stays, n.box)
            its = tuple(v for k in range(0, 8, 2) for v in b.camera.out(its[k:k + 2]))
        else:
            its = curve(b.camera.out(start), side, (x, y))
        self.c.create_line(*its, smooth="raw", fill=ACCENT_HI, width=2 * b.s, arrow="last", tags="pulled")
        if n is not None:
            box = b.camera.box((b.word_box(n, d["to_word"]) if d["to_word"] else None) or n.box)
            self.c.create_rectangle(*box, outline=ACCENT_HI, width=2 * b.s, tags="pulled")
            r = DOT * b.s
            for its_side, (cx, cy) in b.dots_of(n) if d["to_side"] else ():
                self.c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=ACCENT_HI, width=max(1, 1.5 * b.s), tags="pulled",
                                   fill=ACCENT_HI if its_side == d["to_side"] else BOARD)

    def _node_at(self, x: float, y: float, near: float = 0) -> str:
        """The node at a place that a line can go to, or one that's so many pixels away. The inside of a frame counts, if
        there's nothing on it."""
        b, p = self.board, self.board.camera.into(x, y)
        for r in (0, near / b.camera.k) if near else (0,):
            its = [n for n in b.graph.nodes.values() if n.x - r <= p[0] <= n.x + n.w + r and n.y - r <= p[1] <= n.y + n.h + r]
            its.sort(key=lambda n: (n.kind != FRAME, -n.w * n.h if n.kind == FRAME else b.order()[n.id]))
            if its and (its[-1].kind != FRAME or r or not near):
                return its[-1].id
            frame = its[-1].id if its else ""
        return frame

    def _connect(self, d: dict, e):
        n = self.board.node(d["id"])
        its = self.board.word_box(n, d["word"]) if d.get("word") else None
        self._line(d, e, its or n.box, d["side"], n.id)

    def _reconnect(self, d: dict, e):
        edge, b = self.board.graph.edges[d["id"]], self.board
        i, word = (edge.b, edge.b_word) if d["end"] == "a" else (edge.a, edge.a_word)
        n, side = b.node(i), edge.b_side if d["end"] == "a" else edge.a_side
        self._line(d, e, (b.word_box(n, word) if word else None) or n.box, "" if word else side, i)

    def pull_from(self, i: str, word: tuple):
        """Pull a line from a node, or from a `word` of it: it follows the pointer until the next click, which says where
        to."""
        self.pane.chosen_bar.hide()
        self._pulling = {"kind": "connect", "id": i, "side": "", "word": word}
        self.pane.notes.say("Click where the line should go: a word, a box, or an empty place. Escape lets it go.")
        self.c.focus_set()

    def release(self, e):
        """The button came up: what was dragged stays there, or it was a click."""
        d, self._doing = self._doing, None
        self._pull()
        if d is None or not d["kind"]:
            return "break"
        if d["kind"] == "pen":
            self.pane.pen.release()
            return "break"
        if d["on"]:
            getattr(self, f"_end_{d['kind']}", lambda d, e: None)(d, e)
        elif d["kind"] == "box":
            if not d["more"]:
                self.board.choose(())
                self.pane.words.close_word()
                self._first = "", "", self.board.camera.into(*self._place(e))
        elif d["kind"] == "connect" and d.get("word"):  # (Ctrl and a click, as anywhere on it)
            self.board.choose(self.board.chosen ^ {d["id"]})
        elif d["kind"] == "ink":
            if not d["more"]:
                self.board.choose({d["id"]})
        elif d["kind"] == "edge" and not d["more"]:
            self._first = "edge", d["id"], self.board.camera.into(*self._place(e))
        elif d["kind"] in ("move", "size") and not d["more"]:
            self._first = "node", d["id"], self.board.camera.into(*self._place(e))
            self.click(d["id"], e, d["was"])
        self.pane.chosen_changed()
        self.point(e)
        return "break"

    def _end_box(self, d: dict, e):
        b, (ox, oy) = self.board, self.board.camera.origin
        self.c.delete("box")
        p, q = b.camera.into(d["x"] + ox, d["y"] + oy), b.camera.into(e.x + ox, e.y + oy)
        box = min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])
        # (a frame must be wholly inside: it's easily touched)
        ids = {n.id for n in b.graph.nodes.values() if (within(n.box, box) if n.kind == FRAME else touches(n.box, box))}
        ids |= {s.id for s in b.graph.strokes.values() if not s.pad and within(b.ink.box(s), box)}
        b.choose(ids | (b.chosen if d["more"] else set()))

    def _end_move(self, d: dict, e):
        b, its, (dx, dy) = self.board, list(self.board.moving.values()), d["shift"]
        its += [replace(s, x=s.x + dx, y=s.y + dy) for s in d["strokes"]]
        b.moving, b.guides, b.ink.lifted = {}, [], set()
        self.c.delete("lifted")
        if not self.pane.change(its, name="move"):
            b.redraw(x.id for x in its)

    def _end_size(self, d: dict, e):
        self.board.moving = {}
        if not self.pane.change([d["now"]] if "now" in d else [], name="size"):
            self.board.redraw([d["id"]])
        elif d["handle"] in ("n", "s") and d["now"].h > d["node"].h:
            self.pane.sources.fill_up(d["now"])

    def _end_connect(self, d: dict, e):
        self.c.delete("pulled")
        if d.get("to"):
            keeps = self._keeps(e)
            self.pane.connect(d["id"], d["to"], d["side"] if keeps else "", d.get("word") or (), d.get("to_word") or (),
                              d["to_side"])
        else:
            n, (x, y) = self.board.node(d["id"]), self.board.camera.into(*self._place(e))
            its = (self.board.word_box(n, d["word"]) if d.get("word") else None) or n.box
            side = d["side"] or nearest_sides(its, (x, y, x, y))[0]
            self.pane.adder.open("", self.board.camera.into(*self._place(e)), spot=self.pane.adder.spot(e.x, e.y),
                                 connect=(d["id"], side, d.get("word") or (), self._keeps(e) and not d.get("word")))

    def _end_reconnect(self, d: dict, e):
        self.c.delete("pulled")
        edge = self.board.graph.edges[d["id"]]
        if d.get("to"):
            word = d.get("to_word") or ()
            self.pane.change([replace(edge, a=d["to"], a_side=d["to_side"], a_word=word) if d["end"] == "a" else
                              replace(edge, b=d["to"], b_side=d["to_side"], b_word=word)], name="connect")

    # ------------------------------------------------------------ clicks
    def click(self, i: str, e, was_chosen: bool):
        """A node was clicked: a link in it is followed and a word looked up; and one that was chosen already is written in."""
        b, (x, y), n = self.board, self._place(e), self.board.graph.nodes.get(i)
        if n is None:
            return
        if n.kind not in (FRAME, HEADING):
            if b.item_at(x, y, "more"):
                self._first = None
                self.pane.grow([i])
                return
            if n.kind == APP and n.of.get("kind") == "card":
                self._first = None                      # (clicking it again turns it back)
                self.pane.sources.turn(n)
                return
            covered = b.contents.covered(n)
            got = b.piece_at(x, y) if not covered else None
            if got is not None and got[0] == i:
                _, piece, letter = got
                if piece.link is not None:
                    self._first = None                  # (clicking it again follows it again)
                    self.pane.follow(n, piece.link)
                    return
                if self.pane.words.is_word(i, piece, letter):
                    self.pane.open_word(n, piece, letter)
                    return
            if n.kind == TEXT and n.cover:
                self.pane.sources.turn(n)
                return
        # (from afar only a double click goes there)
        if was_chosen and (n.kind != APP or self.pane.sources.writes(n)) and NEAR <= b.camera.zoom * n.scale <= LARGE:
            self.pane.write(i, (x, y))

    def double(self, what: str, i: str, at: tuple[float, float], when: int = 0):
        """A double click on this, at this place of the plane, writes in it, or begins something new where there's nothing. (It
        goes by where the first click was: the view may have shifted since, to show a word.)"""
        self._doing, self._written = None, when
        self.pane.words.close_word()
        if not self.pane.writer.finish():
            return
        if what:
            self.board.choose({i})
            self.pane.chosen_changed()
            self.pane.write(i, self.board.camera.out(at))
        else:
            self.pane.new_text(at)

    def _beside(self, e):
        """A press somewhere else in the window: it's the second click on a word, if that has just opened there."""
        if self._first is None or e.widget is self.c or not str(e.widget).startswith(str(self.pane.words.area)):
            return
        first, self._first = self._first, None
        if self._clicks.second(e):
            self.double(*first, e.time)

    # ------------------------------------------------------------ the other buttons
    def _middle_press(self, e):
        self._doing = {"x": e.x, "y": e.y, "at": (e.x, e.y), "on": True, "kind": "pan", "more": False}
        self.c.config(cursor="fleur")

    def _right_press(self, e):
        self._right = {"x": e.x, "y": e.y, "at": (e.x, e.y), "on": False}

    def _right_motion(self, e):
        """Dragging with the right button moves the view."""
        d = self._right
        if d is None:
            return
        if d["on"] or abs(e.x - d["x"]) > STILL or abs(e.y - d["y"]) > STILL:
            if not d["on"]:
                self.c.config(cursor="fleur")
                self.pane.chosen_bar.hide()
            d["on"] = True
            self.board.pan(e.x - d["at"][0], e.y - d["at"][1])
            d["at"] = e.x, e.y

    def _right_release(self, e):
        d, self._right = self._right, None
        if d is not None and d["on"]:
            self.point(e)
            self.pane.chosen_bar.show_soon()
        elif d is not None and self.pane.writer.finish():
            self.c.focus_set()
            self.pane.menus.open(e)

    def wheel(self, e, across: bool = False):
        """The wheel zooms, where the pointer is; with Shift it goes left and right, and with Alt up and down."""
        if self.pane.pen.busy:
            return "break"
        turned = notches(e)
        if across or alt_held(e):
            far = round(turned * 90 * self.board.s)
            self.board.pan(far if across else 0, 0 if across else far)
        else:
            x, y = self._place(e)
            self.board.zoom_at(x, y, WHEEL ** turned)
        return "break"

    # ------------------------------------------------------------ pointing
    def point(self, e):
        """The pointer moved: show what a press would do."""
        if e.state & BUTTON:
            return
        b, (x, y) = self.board, self._place(e)
        if self._pulling is not None:
            self.c.config(cursor="crosshair")
            if self._pulling["id"] in b.graph.nodes:
                self._connect(self._pulling, e)
            else:
                self._let_go()
            return
        if self.hand or self.space:
            self.c.config(cursor="fleur")
            return
        if self.pane.pen.tool:
            self.c.config(cursor="pencil" if self.pane.pen.tool == PEN else "dotbox")
            self.pane.pen.show_rubber(x, y)
            return
        what, i = b.at(x, y)
        cursor = "arrow"
        if what in ("dot", "end"):
            self.c.config(cursor="crosshair")
            return
        if what in ("edge", "ink"):
            cursor = "hand2"
        elif what == "node":
            handle = self._handle(i, x, y)
            got = b.piece_at(x, y) if not handle else None
            if handle:
                cursor = CURSORS[handle]
            elif got is not None and (got[1].link is not None or self.pane.words.is_word(*got)) or b.item_at(x, y, "more"):
                cursor = "hand2"
        self.c.config(cursor=cursor)
        if not i:                                       # (the way to a dot leads past the node's side)
            near = b.node(b.hovered)
            if near is not None:
                box, out = b.camera.box(near.box), 24 * b.s
                if box[0] - out < x < box[2] + out and box[1] - out < y < box[3] + out:
                    return
        self._hover(i if what == "node" else "")

    def _let_go(self):
        """The line that follows the pointer isn't wanted."""
        self._pulling = None
        self.c.delete("pulled")
        self.pane.notes.say()
        self.pane.chosen_bar.show_soon()

    def _hover(self, i: str):
        self.c.delete("rubber")
        if self.board.hovered != i:
            self.board.hovered = i
            self.board.show_chosen()

    # ------------------------------------------------------------ keys
    def _let_up(self, e):
        """A key was let go: the one that moves the view about, perhaps. (Whatever else was held with it may be up already.)"""
        if self.space and taken_apart(keys.of(e))[1] in {taken_apart(k)[1] for k in keys.mine.of("graph.hand")}:
            self.space = False
            self.c.config(cursor="arrow")

    def pen_key(self, e):
        """A key was pressed in the list of folders: those of the pen and the eraser work there too, while a graph is open
        beside it."""
        action = next((a for a in ("graph.pen", "graph.eraser") if keys.is_for(e, a)), "")
        if action and self.pane.path and self.c.winfo_viewable():
            self._does[action]()
            return "break"
        return None

    def _zoom(self, by: float):
        """Closer or further, from the middle."""
        x0, y0, x1, y1 = self.board.camera.view
        self.board.zoom_at((x0 + x1) / 2, (y0 + y1) / 2, by)

    def key(self, e):
        """A key: a shortcut, or one that goes with what's chosen. Not while a line's being written."""
        p, b, key = self.pane, self.board, e.keysym
        action = next((a for a in self._does if keys.is_for(e, a)), "")
        if p.pen.busy:
            return "break"
        if keys.is_for(e, "graph.hand"):
            self.space = True
            self.c.config(cursor="fleur")
        elif action:
            self._does[action]()
        elif key == "Escape":
            if self._pulling is not None:
                self._let_go()
            elif p.pen.tool:
                p.pen.turn(p.pen.tool)
            elif p.words.word is not None:
                p.words.close_word()
            elif p.finder.is_open:
                p.finder.close()
            else:
                b.choose(())
                p.chosen_changed()
        elif (key == "Return" or keys.is_for(e, "graph.write")) and len(b.chosen) == 1:
            p.write(next(iter(b.chosen)))
        elif key in ("Up", "Down", "Left", "Right"):
            self._arrow({"Up": "top", "Down": "bottom", "Left": "left", "Right": "right"}[key], bool(e.state & SHIFT))
        else:
            return None
        return "break"

    def _arrow(self, way: str, far: bool):
        """An arrow key moves what's chosen a little, or if nothing is, the view."""
        b, (dx, dy) = self.board, OUT[way]
        its = [b.graph.nodes[i] for i in b.carried(b.chosen)] + [b.graph.strokes[i] for i in b.carried_ink(b.chosen)]
        if not its:
            b.pan(-dx * 80 * b.s, -dy * 80 * b.s)
            return
        step = fine((50 if far else 10) / b.camera.zoom, b.camera.zoom)
        self.pane.change([replace(n, x=n.x + dx * step, y=n.y + dy * step) for n in its], name="nudge", joined=True)


def new_edge(a: str, b: str, kind: dict | None = None) -> Edge:
    """A line from one node to another, of the kind that's in use (graph/kinds.py)."""
    kind = kind or {}
    return Edge(new_id(), a, b, "", "", b_arrow=kind.get("arrow", True), label=kind.get("name", ""),
                color=kind.get("color", ""),
                line=kind.get("line", ""))

