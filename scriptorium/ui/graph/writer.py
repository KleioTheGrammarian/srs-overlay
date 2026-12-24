"""Writing on the graph: a note, or a quick text, is an editor while it's written in, laid over the node; a heading, a frame's
title and what a line says are a box for one line. An answer to an exercise is written under the exercise.

A note is saved to its file as you write, as in the Notes tab. The rest is part of the graph, and all that's written in one go
is one step to undo."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from typing import TYPE_CHECKING

from scriptorium.notebook.arrange import on_curve
from scriptorium.notebook.files import NameProblem, title
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT, WEB, Node
from scriptorium.notebook.layout import BIG, SIZES, UNIT
from scriptorium.ui.graph.colors import BOARD, CARD
from scriptorium.ui.graph.painter import HEAD, TITLE
from scriptorium.ui.note_editor import NoteEditor
from scriptorium.ui.note_pane import SAVE_AFTER, TRY_AGAIN
from scriptorium.ui.theme import ACCENT, ACCENT_HI, ON_ACCENT, TEXT as TEXT_COLOR, ui_font, ui_semibold

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

LEAST_ROOM = (240, 110)                                 # pixels: an editor is at least this large, however small the node
# the zooms between which it's written in: outside them it's gone nearer to
NEAR, LARGE = .75, 2.2
MOST_LETTERS = 2000                                     # in an answer


class Writer:
    """What's being written in: `id` is the node or line, "" if none is."""

    def __init__(self, pane: GraphPane, bar_in: tk.Frame):
        self.pane, self.board, self.desk = pane, pane.board, pane.desk
        self.id = ""
        self.new = False                                # has it been put on the graph just for this?
        self.naming = False                             # is it a note's name that's being written?
        self.field = ""                                 # which part of what a node of the app's is of is being written
        self.dirty = False
        self._job = None
        self._window: int | None = None                 # the canvas item that the editor or the box is
        self._before = ""                               # what a box said
        c, notes = self.board.c, pane.notes
        self.editor = NoteEditor(c, pane.s, self.desk.family, CARD, self._typed, lambda begun: self.desk.names(begun,
                                                                                                               self.place()),
                                 self._put_picture, notes.greek, notes.set_greek, self._done, bar_in)
        self.box = tk.Entry(c, bg=BOARD, fg=TEXT_COLOR, insertbackground=TEXT_COLOR, relief="flat", bd=0, highlightthickness=1,
                            highlightbackground=ACCENT_HI, highlightcolor=ACCENT_HI, selectbackground=ACCENT,
                            selectforeground=ON_ACCENT)
        self.box.bind("<Return>", lambda e: (self._done(), "break")[1])
        self.box.bind("<Escape>", lambda e: (self.box.delete(0, "end"), self.box.insert(0, self._before), self._done(),
                                             "break")[3])
        self.box.bind("<FocusOut>", lambda e: self.finish() if self._window is not None and self._boxed() else None)

    def _boxed(self) -> bool:
        """Whether what's open is a box for one line, and not the editor."""
        n = self.board.graph.nodes.get(self.id)
        return n is None or self.naming or n.kind in (HEADING, FRAME)

    def place(self) -> str:
        """The path that links in what's being written go from."""
        n = self.board.graph.nodes.get(self.id)
        return self.board.contents.place(n) if n is not None else self.pane.path

    # ------------------------------------------------------------ beginning
    def open(self, i: str, at: tuple[float, float] | None = None, new: bool = False) -> bool:
        """Write in a node or a line, with the cursor where this place of the canvas is, or at the end. Whether it can be."""
        if not self.finish():
            return False
        b = self.board
        n, edge = b.graph.nodes.get(i), b.graph.edges.get(i)
        if n is None and edge is None:
            return False
        self.field = self.pane.sources.writes(n) if n is not None else ""
        if n is not None and n.kind == APP and not self.field:
            return self.pane.sources.open_node(n)
        if n is not None and n.kind not in (NOTE, TEXT, HEADING, FRAME, APP):
            self.pane.notes.say("This was made by another program. It can be moved here, but not changed.")
            return False
        source, text = None, ""
        if self.field:
            text = n.of.get(self.field) or ""
            source = len(text)
        elif n is not None and n.kind in (NOTE, TEXT):
            text = n.text
            if n.kind == NOTE:
                note = b.contents.note(n.text)
                if note is None:
                    self.pane.notes.say(f"“{title(n.text)}” isn't there any more.", ("Make it again",
                                                                                     lambda: self.pane.make_note(n)))
                    return False
                if not note.sound:
                    self.pane.notes.say("This file isn't plain text (UTF-8), so it can only be read here.")
                    return False
                text = note.text
            source = b.source_at(n, *at) if at is not None and b.contents.ready(n) is not None else len(text)
        if n is not None and n.kind != FRAME:
            box, v = b.camera.box(n.box), b.camera.view
            room = min(box[2], v[2]) - max(box[0], v[0]), min(box[3], v[3]) - max(box[1], v[1])
            enough = all(r >= min(least * self.pane.s, 0.9 * size) for r, least, size in
                         zip(room, LEAST_ROOM, (box[2] - box[0], box[3] - box[1])))
            if not enough or not NEAR <= b.camera.zoom * n.scale <= LARGE:
                b.show_node(n)
        self.id, self.new, self.naming, self.dirty = i, new, False, False
        if source is not None:
            self.editor.show_greek(self.pane.notes.greek)
            self.editor.resize(self._unit(n))
            self.editor.load(text, source)
            self._window = b.c.create_window(0, 0, window=self.editor.frame, anchor="nw", tags="writing")
            self.pane.show_writing_bar(True)
            self.follow()
            b.c.update_idletasks()                      # (how high it must be shows once it's as wide as it will be)
            self.follow()
            self.editor.t.focus_set()
            self.editor.t.see("insert")
        else:
            self._open_box(n.text if n is not None else edge.label)
        return True

    def open_name(self, i: str, new: bool = False):
        """Write a note's name. If it's new, the note itself comes next."""
        n = self.board.graph.nodes.get(i)
        if n is None or not self.finish():
            return
        if not NEAR <= self.board.camera.zoom * n.scale <= LARGE:
            self.board.show_node(n)
        self.id, self.new, self.naming, self.dirty = i, new, True, False
        self._open_box(title(n.text) if n.kind == NOTE else self.board.contents.name(n))

    def _open_box(self, text: str):
        """Lay the box for one line over what's being written, with this in it."""
        self._before = text
        self.box.delete(0, "end")
        self.box.insert(0, text)
        self.box.select_range(0, "end")
        self._window = self.board.c.create_window(0, 0, window=self.box, anchor="nw", tags="writing")
        self.follow()
        self.box.focus_set()

    def _unit(self, n: Node) -> float:
        """How many pixels a unit of what's in a node takes, while it's written in."""
        return max(NEAR * self.pane.s * .9, min(LARGE * 1.5 * self.pane.s, self.board.camera.k * n.scale))

    def follow(self):
        """The view or the node has changed: keep over it."""
        if self._window is None:
            return
        b, c, s = self.board, self.board.c, self.pane.s
        n, edge = b.graph.nodes.get(self.id), b.graph.edges.get(self.id)
        x0, y0, x1, y1 = b.camera.view
        if n is not None and (n.kind in (NOTE, TEXT) or self.field) and not self.naming:
            u = self._unit(n)
            if self.editor.type.zoom != u:
                self.editor.resize(u)
            left, top, right, bottom = b.camera.box(n.box)
            if n.kind == NOTE:
                top += min(HEAD * b.camera.k * n.scale, bottom - top - 1)
            if self.field:                              # under what it's an answer to, or as near that as there's room for
                top, bottom = min(bottom, y1 - LEAST_ROOM[1] * s - 4), bottom
                bottom = top + LEAST_ROOM[1] * s
            wide = max(right - left, LEAST_ROOM[0] * s)
            high = max(bottom - top, LEAST_ROOM[1] * s if n.kind == NOTE else 0, self._needs(u) if n.kind == TEXT else 0)
            left, top = min(max(left, x0 + 4), x1 - 80), min(max(top, y0 + 4), y1 - 60)
            wide, high = min(wide, x1 - left - 4), min(high, y1 - top - 4)
        else:
            if edge is not None:
                x, y = b.camera.out(on_curve(b.path(edge), .5))
                a_font, wide = ui_font(10), 180 * s
                left, top = x - wide / 2, y - 14 * s
            elif self.naming:
                left, top, right, _ = b.camera.box(n.box)
                px = min(40 * s, max(12 * s, SIZES[0] * UNIT * b.camera.k * n.scale))
                a_font, wide = (ui_semibold(TITLE)[0], -round(px), *ui_semibold(TITLE)[2:]), max(right - left - 8 * s, 220 * s)
                left, top = left + 4 * s, top + 3 * s
            elif n.kind == FRAME:
                left, top, right, _ = b.camera.box(n.box)
                px = min(40 * s, max(12 * s, TITLE * UNIT * b.camera.k * n.scale))
                a_font = (ui_semibold(TITLE)[0], -round(px), *ui_semibold(TITLE)[2:])
                wide = max(200 * s, min(right - left, 600 * s))
                top -= px * 1.9
            else:
                left, top, right, bottom = b.camera.box(n.box)
                px = min(70 * s, max(14 * s, SIZES[BIG] * UNIT * b.camera.k * n.scale))
                a_font, wide = (ui_semibold(BIG)[0], -round(px), *ui_semibold(BIG)[2:]), max(right - left, 260 * s)
                top = (top + bottom) / 2 - px * .8
            self.box.config(font=a_font)
            high = self.box.winfo_reqheight()
            left, top = min(max(left, x0 + 4), x1 - 80), min(max(top, y0 + 4), y1 - high - 4)
            wide = min(wide, x1 - left - 4)
        c.coords(self._window, left, top)
        c.itemconfigure(self._window, width=round(wide), height=round(high))
        c.tag_raise("writing")

    def _needs(self, u: float) -> float:
        """How high the editor must be for all that's written in it."""
        got = self.editor.t.count("1.0", "end", "update", "ypixels")
        return ((got[0] if isinstance(got, tuple) else got) or 0) + 22 * u

    # ------------------------------------------------------------ writing
    def _typed(self):
        """Something was typed: it's saved once there's been a pause."""
        self.dirty = True
        if self._job is not None:
            self.board.c.after_cancel(self._job)
        self._job = self.board.c.after(SAVE_AFTER, self.save)
        n = self.board.graph.nodes.get(self.id)
        if n is not None and n.kind == TEXT:
            self.follow()

    def save(self) -> bool:
        """Put down what's been written so far. Whether it's safe: a note may not be able to be saved just now."""
        if self._job is not None:
            self.board.c.after_cancel(self._job)
            self._job = None
        if not self.id:
            return True
        n = self.board.graph.nodes.get(self.id)
        if self._boxed():
            return True                                 # (it's taken when it's done)
        if self.editor.unsaid():
            self.dirty = True
        if not self.dirty:
            return True
        text = self.editor.text
        if self.field:
            self.dirty = False
            self.pane.change([replace(n, of={**n.of, self.field: text.strip()[:MOST_LETTERS]})], name=f"answer {n.id}",
                             joined=True)
            return True
        if n.kind == TEXT:
            self.dirty = False
            self.pane.change([replace(n, text=text)], name=f"write {n.id}", joined=True)
            return True
        try:
            saved = self.desk.book.save(n.text, text, self.board.contents.note(n.text))
        except (OSError, NameProblem) as e:
            self.pane.notes.say(f"Not saved yet: {getattr(e, 'strerror', None) or e}. Trying again…",
                                ("Copy the note", lambda: self.desk.copy(text)), wrong=True, stay=True)
            self._job = self.board.c.after(TRY_AGAIN, self.save)
            return False
        self.dirty = False
        self.board.contents.put(n.text, saved.page)
        self.pane.notes.saved(n.text, saved)
        return True

    def _done(self):
        """Esc, or Enter in a box: the keyboard goes back to the graph. After a new note's name comes the note."""
        i, on = self.id, self.naming and self.new
        if self.finish():
            self.board.c.focus_set()
            if on:
                self.open(i)

    def finish(self) -> bool:
        """Stop writing, and show what was written. Whether it could: what can't be saved stays open."""
        if not self.id or self._window is None:
            return True
        if not self.save():
            return False
        i, window, self._window = self.id, self._window, None
        b = self.board
        n, edge, words = b.graph.nodes.get(i), b.graph.edges.get(i), self.box.get().strip()
        boxed, naming, field, self.id, self.naming, self.field = self._boxed(), self.naming, self.field, "", False, ""
        b.c.delete(window)
        self.pane.show_writing_bar(False)
        if n is None and edge is None:
            return True
        if field:
            self.pane.sources.written(n)
            return True
        if naming and n.kind == WEB:
            named = "" if words == self.board.contents.name(replace(n, title="")) else words
            self.pane.change([replace(n, title=named)], name=f"write {i}", joined=True)
            return True
        if naming:
            if words and words != title(n.text):
                self.pane.notes.rename(n.text, words)
            return True
        if boxed:
            if edge is not None:
                self.pane.change([replace(edge, label=words)], name=f"write {i}", joined=self.new)
            elif words or n.kind == FRAME:
                self.pane.change([replace(n, text=words)], name=f"write {i}", joined=self.new)
            elif self.new:
                self.pane.take_back()
            return True
        if n.kind == TEXT:
            if not n.text.strip():
                self.pane.take_back() if self.new else self.pane.change(gone=[i], name="delete")
                return True
            high = b.full_height(n)
            if high > n.h:                              # so that all that was written can be seen
                self.pane.change([replace(n, h=high)], name=f"write {i}", joined=True)
                return True
        b.redraw({m.id for m in b.graph.nodes.values() if m.kind == n.kind and m.text == n.text} | self.pane.sources.follow())
        return True

    def _put_picture(self, choose: bool) -> bool:
        """Put a picture in what's being written. Whether there was one."""
        name = self.desk.new_picture(choose)
        if name:
            self.editor.t.insert("insert", f"![[{name}]]")
        return bool(name)
