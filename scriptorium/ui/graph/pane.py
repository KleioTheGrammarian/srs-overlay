"""The right side of the Notes graph tab: the graph that's open, on its canvas (board.py), with the buttons over it.
What's done to the graph all comes through change() here, so it can be undone, is drawn, and is saved a moment later."""
from __future__ import annotations

import json
import os
import re
import tkinter as tk
from collections.abc import Iterable
from dataclasses import replace
from typing import TYPE_CHECKING

from scriptorium.notebook import arrange
from scriptorium.notebook.files import GRAPH, INK, NameProblem, Page, clean_name, ink_of, inside, parent, title
from scriptorium.notebook.graph import (APP, FILE, FRAME, HEADING, NOTE, PAD, TEXT, WEB, Edge, Graph, Node, NotAGraph, copied,
                                        new_id, pasted, read)
from scriptorium.notebook.ink import NotInk, Stroke
from scriptorium.notebook.layout import BIG, SIZES, UNIT
from scriptorium.notebook.markdown import Link, parse, tick
from scriptorium.paths import RESOURCES
from scriptorium.ui import keys
from scriptorium.ui.dialogs import ask_text
from scriptorium.ui.graph.board import Board
from scriptorium.ui.graph.colors import COLORS
from scriptorium.ui.graph.contents import Contents
from scriptorium.ui.graph.finder import Finder
from scriptorium.ui.graph.menus import Menus
from scriptorium.ui.graph.mouse import Mouse, new_edge
from scriptorium.ui.graph.overview import Overview
from scriptorium.ui.graph.pen import ERASER, NIB_NAMES, PEN, SIZE_NAMES, Pen
from scriptorium.ui.graph.picture_dialog import PictureDialog
from scriptorium.ui.graph.pictures import GraphPictures
from scriptorium.ui.graph.present import Present
from scriptorium.ui.graph.sources import Sources
from scriptorium.ui.graph.words import GraphWords
from scriptorium.ui.graph.writer import Writer
from scriptorium.ui.name_box import NameBox
from scriptorium.ui.note_pane import SAVE_AFTER, TRY_AGAIN, keep_unsaved
from scriptorium.ui.notes_desk import PICTURES
from scriptorium.ui.platform import system
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, F_UI, LINE, MUTED, SURFACE, TEXT as TEXT_COLOR, TEXT_DIM, Chip,
                                  FlatButton, Flow, ui_font, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.notes_page import NotesPage

NOTE_SIZE, TEXT_SIZE, FRAME_SIZE = (400, 320), (260, 60), (520, 360)           # units, of what's new
GRAPH_SIZE = (420, 300)
QUESTION = "Question\n\n---\n\nAnswer"                 # what a question and its answer are at first
PAD_SIZE, PICTURE_SIZE, WEB_SIZE = (440, 320), (420, 420), (280, 76)
MARGIN = 24                                             # units a frame leaves round what it's put around
MOST_VIEWS = 60                                         # graphs whose view is remembered
EXAMPLE = os.path.join(RESOURCES, "example_graph.json")
HINT = ("Double-click anywhere to write.\nDrag a note here from the list at the left.\n"
        "Pull a line from the dot at the side of one thing to another.\n"
        "Press B for the pen and E for the eraser.\n"
        "The wheel zooms, and dragging with the right button moves about.\nRight-click for the rest.")


class GraphPane:
    """The open graph. `path` is where it is ("" if none is), `page` its file as it was last read or saved."""

    def __init__(self, notes: NotesPage, parent_frame):
        self.notes, self.desk, self.app, self.mgr = notes, notes.desk, notes.app, notes.mgr
        s = self.s = notes.s
        self.path = ""
        self.page: Page | None = None
        self.ink_page: Page | None = None               # its handwriting's file, if it has any
        self.dirty = False
        self._ink_text, self._ink_saved = "", 0         # what's in it, and how much had been changed then (Graph.ink_changes)
        self._ink_unread = False                        # whether that couldn't be read
        # what the cards and the library were when the nodes were last looked at
        self._things_seen: tuple = ()
        self.full = False                               # is the rest of the window out of the way?
        self._save_job = None
        self._cut_off = 0                               # how often what was copied has been pasted
        self.came_from: list[str] = []                  # the graphs this one was gone into from, the last one last
        r = self.frame = tk.Frame(parent_frame, bg=BG)
        r.columnconfigure(0, weight=1)
        r.rowconfigure(3, weight=1)
        head = self.head = tk.Frame(r, bg=BG)
        self.name = NameBox(head, r, 13, notes.rename, lambda: self.board.c.focus_set())
        self.where = self.name.where
        self.where.grid(row=0, column=0, sticky="ew")
        head.grid(row=1, column=0, sticky="ew", pady=(0, int(4 * s)))
        head.columnconfigure(0, weight=1)
        self.name.box.grid(row=0, column=0, sticky="ew", padx=(0, int(8 * s)))
        self.chips: dict[str, Chip] = {}
        self.presenting: Present | None = None
        for n, (key, text, do) in enumerate((("list", "Folders", self._toggle_list), ("map", "Map", self._toggle_map),
                                             ("full", "Full window", lambda: self.set_full(not self.full)),
                                             ("present", "Present", self.present))):
            c = self.chips[key] = Chip(head, text, do, BG, font=F_SMALL_BOLD, padx=int(9 * s), pady=int(4 * s))
            c.grid(row=0, column=n + 1)
        self.back_btn = FlatButton(head, "", self.go_back, kind="ghost", font=F_SMALL_BOLD, padx=int(4 * s), pady=int(2 * s))
        self.back_btn.grid(row=1, column=0, columnspan=5, sticky="w")
        self.back_btn.grid_remove()
        bars = self.bars = tk.Frame(r, bg=BG)
        bars.grid(row=2, column=0, sticky="ew", pady=(0, int(6 * s)))
        bars.columnconfigure(0, weight=1)
        body = self.body = tk.Frame(r, bg=BG)
        body.grid(row=3, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.sources = Sources(self)
        self.contents = Contents(self.desk, GraphPictures(body), self.sources.things)
        self.board = Board(body, s, self.desk.family, self.contents, self._seen)
        self.graph = self.board.graph
        self.board.c.grid(row=0, column=0, sticky="nsew")
        self.board.c.config(highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE)
        self.words = GraphWords(self, self.board, body, 1)
        self.menus = Menus(self)
        self.finder = Finder(self)
        self.overview = Overview(self.board)
        self.writer = Writer(self, bars)
        self.pen = Pen(self)
        self.board.held = lambda: self.pen.busy
        self.mouse = Mouse(self)
        self._tools(bars)
        self._corner()
        empty = self.empty = tk.Frame(r, bg=SURFACE, padx=int(26 * s), pady=int(22 * s))
        tk.Label(empty, text="No graph is open", bg=SURFACE, fg=TEXT_COLOR, font=ui_semibold(13)).pack(anchor="w")
        text = tk.Label(empty, bg=SURFACE, fg=TEXT_DIM, font=F_UI, justify="left", anchor="w", text=(
            "A graph is a surface without edges, to lay your notes out on and connect them: two passages and what they "
            "share, a word through four authors, the plan of an essay. Put whole notes on it, or just a few words, and pull "
            "lines between them that say how they go together.\n\nEach graph is a file among your notes. Choose one in the "
            "list, or start another."))
        text.pack(anchor="w", pady=(int(6 * s), int(14 * s)))
        r.bind("<Configure>", lambda e: text.config(wraplength=max(140, min(int(480 * s), e.width - int(70 * s)))), add="+")
        btns = tk.Frame(empty, bg=SURFACE)
        btns.pack(anchor="w")
        FlatButton(btns, "New graph", lambda: notes.new_graph(), kind="primary").pack(side="left")
        FlatButton(btns, "From a template…", notes.from_template).pack(side="left", padx=int(8 * s))
        FlatButton(btns, "Show me an example", self.make_example, kind="ghost").pack(side="left")
        self.hint = tk.Label(self.board.c, text=HINT, bg=self.board.c.cget("bg"), fg=MUTED, font=ui_font(10), justify="center")

    def _tools(self, bars):
        """The buttons for putting things on the graph. While something's being written, its own are there instead."""
        s = self.s
        bar = self.tools = Flow(bars, gap=int(2 * s))
        bar.grid(row=0, column=0, sticky="ew")
        small = {"font": F_SMALL, "padx": int(8 * s), "pady": int(3 * s)}
        its = [FlatButton(bar, text, do, kind="ghost", **small) for text, do in (
            ("+ Note", lambda: self.new_note()), ("+ Text", lambda: self.new_text()),
            ("+ Heading", lambda: self.new_heading()), ("+ Frame", self.frame_chosen), ("+ Pad", lambda: self.new_pad()),
            ("+ Picture…", lambda: self.new_picture()), ("+ Web link…", lambda: self.new_web()),
            ("+ From Scriptorium…", lambda: self.sources.choose()))]
        its += [Chip(bar, "Pen", lambda: self.pen.turn(PEN), BG, **small),
                Chip(bar, "Eraser", lambda: self.pen.turn(ERASER), BG, **small)]
        self.pen_chips = {PEN: its[-2], ERASER: its[-1]}
        self.sides_chip = Chip(bar, "Choose sides", self.toggle_sides, BG, **small)
        self.sides_chip.set(self.sides_on)
        for chip, name, action in ((its[-2], "Pen", "graph.pen"), (its[-1], "Eraser", "graph.eraser"),
                                   (self.sides_chip, "Choose sides", "graph.sides")):
            keys.follow(chip, lambda chip=chip, name=name, action=action: chip.config(text=name + keys.said(action, "  ")))
        self.hand_chip = Chip(bar, "Move about", self._toggle_hand, BG, **small)
        self.undo_btn = FlatButton(bar, "Undo", self.undo, kind="ghost", **small)
        self.redo_btn = FlatButton(bar, "Redo", self.redo, kind="ghost", **small)
        find = FlatButton(bar, "Find", self.open_find, kind="ghost", **small)
        bar.show(*its, self.sides_chip, self.hand_chip, self.undo_btn, self.redo_btn, find)
        p = self.palette = tk.Frame(self.board.c, bg=SURFACE, padx=int(8 * s), pady=int(4 * s), highlightthickness=1,
                                    highlightbackground=LINE)
        self.palette_rows = [tk.Frame(p, bg=SURFACE) for _ in range(4)]
        self.color_dots, self.pen_opts, self.nib_opts, self.rub_opts = {}, {}, {}, {}
        for key in ("", *COLORS):
            dot = self.color_dots[key] = tk.Label(p, bg=SURFACE, fg=COLORS.get(key, TEXT_COLOR), font=ui_font(14),
                                                  cursor="hand2", padx=int(3 * s))
            dot.bind("<ButtonRelease-1>", lambda e, k=key: self.pen.set(color=k))
        few = {"font": F_SMALL, "padx": int(7 * s), "pady": int(2 * s)}
        for key, name in SIZE_NAMES.items():
            self.pen_opts[key] = Chip(p, name, lambda k=key: self.pen.set(size=k), SURFACE, **few)
        for key, name in NIB_NAMES.items():
            self.nib_opts[key] = Chip(p, name, lambda k=key: self.pen.set(nib=k), SURFACE, **few)
        for part, name in ((False, "Whole lines"), (True, "Only what it's on")):
            self.rub_opts[part] = Chip(p, name, lambda v=part: self.pen.set(part=v), SURFACE, **few)
        p.bind("<ButtonPress-1>", lambda e: "break")
        self.board.c.bind("<Configure>", self._lay_palette, add="+")

    def tool_changed(self):
        """The pen or the eraser was turned on or off, or is different: show which, and what there is to choose about it."""
        pen, p = self.pen, self.palette
        for key, chip in self.pen_chips.items():
            chip.set(pen.tool == key)
        if pen.tool:
            self.writer.finish()
            self.board.choose(())
            self.mouse.hand = False
            self.hand_chip.set(False)
            for key, dot in self.color_dots.items():
                dot.config(text="◉" if key == pen.color else "●")
            for key, chip in self.pen_opts.items():
                chip.set(key == pen.size)
            for key, chip in self.nib_opts.items():
                chip.set(key == pen.nib)
            for part, chip in self.rub_opts.items():
                chip.set(part == pen.part)
            self._lay_palette()
            p.place(x=int(10 * self.s), y=int(10 * self.s))
            self.board.hovered = ""
            self.board.show_chosen()
        else:
            p.place_forget()
        self.board.c.config(cursor={PEN: "pencil", ERASER: "dotbox"}.get(pen.tool, "arrow"))
        self.board.c.focus_set()

    def _lay_palette(self, e=None):
        """Put what there is to choose about the pen or the eraser in as many rows as it takes."""
        for r in self.palette_rows:
            for w in r.pack_slaves():
                w.pack_forget()
            r.pack_forget()
        if not self.pen.tool:
            return
        its = [*self.color_dots.values(), *self.pen_opts.values(), *self.nib_opts.values()] if self.pen.tool == PEN else \
            list(self.rub_opts.values())
        room, n, used = self.board.c.winfo_width() - int(40 * self.s), 0, 0
        for w in its:                                   # (a dot stands a little lower than the words beside it)
            wide = w.winfo_reqwidth()
            if used and used + wide > room and n < len(self.palette_rows) - 1:
                n, used = n + 1, 0
            r = self.palette_rows[n]
            if not used:
                r.pack(anchor="w")
            w.pack(in_=r, side="left", pady=(0, int(4 * self.s)) if w in self.color_dots.values() else 0)
            used += wide

    def _corner(self):
        """How far it's zoomed, at the bottom left of the canvas."""
        s = self.s
        f = self.corner = tk.Frame(self.board.c, bg=SURFACE, highlightthickness=1, highlightbackground=LINE)
        small = {"kind": "ghost", "font": F_SMALL, "padx": int(7 * s), "pady": int(2 * s)}

        def by(k):
            x0, y0, x1, y1 = self.board.camera.view
            self.board.zoom_at((x0 + x1) / 2, (y0 + y1) / 2, k)
        FlatButton(f, "−", lambda: by(.8), **small).pack(side="left")
        self.zoom_said = FlatButton(f, "100%", lambda: self.zoom_to(1.0), width=7, **small)
        self.zoom_said.pack(side="left")
        FlatButton(f, "+", lambda: by(1.25), **small).pack(side="left")
        FlatButton(f, "Show all", lambda: self.board.fit(), **small).pack(side="left")

    # ------------------------------------------------------------ opening
    def refresh(self):
        """Called when the tab is shown: open the graph that was open last, or see what has changed in it."""
        store = self.app.store
        self.chips["list"].set(store.setting("graph_list") == "1")
        self.chips["map"].set(store.setting("graph_map") == "1")
        self.overview.show(store.setting("graph_map") == "1")
        if not self.path:
            last = store.setting("graph_last")
            if last and self.desk.book.exists(last):
                self.open(last)
            else:
                self.show()
        else:
            self.look(True)

    def open(self, path: str):
        """Open a graph. What was open has been saved."""
        if path == self.path and self.page is not None:
            return
        self.notes.say()
        try:
            page = self.desk.book.read(path)
            graph = read(page.text)
            if not page.sound:
                raise NotAGraph("This file isn't a graph that can be read.")
            its = self.desk.book.read_ink(path)
        except (OSError, NotAGraph) as e:
            self.notes.say(f"“{title(path)}” couldn't be opened: {getattr(e, 'strerror', None) or e}", wrong=True)
            self.shut()
            return
        self._keep_view()
        self.came_from = []
        self.path, self.page = path, page
        self.app.store.set_setting("graph_last", path)
        self.contents.forget()
        self.contents.at = path
        self._take_ink(graph, its)
        self._take(graph)
        self.notes.tree.choose(path)
        self.show()
        self.board.c.update_idletasks()
        self.board.camera.size = max(50, self.board.c.winfo_width()), max(50, self.board.c.winfo_height())
        view = self.views().get(path)
        if view is not None:
            self.board.camera.look_at((view[0], view[1]), view[2])
            self.board.draw_soon()
        else:
            self.board.fit()

    def _take_ink(self, graph: Graph, its: Page | None):
        """Read a graph's handwriting. If it can't be, the graph is shown without, and the file stays as it is until something
        else is written on the graph: then it's put aside first."""
        self.ink_page, self._ink_text, self._ink_unread = its, its.text if its is not None else "", False
        if its is not None:
            try:
                graph.read_ink(its.text)
            except NotInk as e:
                self._ink_unread = True
                self.notes.say(str(e), wrong=True, stay=True)
        self._ink_saved = graph.ink_changes

    def _take(self, graph: Graph):
        """Have this be the graph that's shown."""
        self.words.close_word()
        self.board.ink.forget()
        self.contents.pictures.forget()
        self.sources.taken(graph)
        self.graph = self.board.graph = self.contents.graph = graph
        self.board.chosen = set()
        self.board.moving = {}
        self.board.hovered = ""
        self._changed()

    def show(self):
        """Show the graph that's open, or that there's none."""
        there = bool(self.path)
        for w in (self.where, self.head, self.bars, self.body):
            w.grid() if there else w.grid_remove()
        self.show_empty()
        self._show_back()
        if there:
            self.name.show(self.path)
        self._changed()

    def show_empty(self):
        """What it says while no graph is open."""
        if self.path:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=0, column=0, rowspan=4, sticky="new")

    def shut(self):
        """Have no graph open: the one that was is gone."""
        self.path, self.page, self.ink_page, self._ink_text, self.dirty = "", None, None, "", False
        if self.pen.tool:
            self.pen.turn(self.pen.tool)
        self._take(Graph())
        self.show()

    def make_example(self):
        """Make a graph that shows what a graph can have on it, and the example note, which is on it too."""
        try:
            with open(EXAMPLE, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            self.notes.say(f"The example couldn't be read: {e.strerror or e}", wrong=True)
            return
        note = "An example note.md"
        if not self.desk.book.exists(note):
            note = self.notes.make_example()
        if note:
            self.notes.new_graph("", "An example graph", text.replace("An example note.md", note))

    # ------------------------------------------------------------ the view
    def views(self) -> dict[str, list[float]]:
        """{a graph's path: [the place in the middle, how far it was zoomed]}, as you left them."""
        try:
            its = json.loads(self.app.store.setting("graph_views"))
        except ValueError:
            return {}
        return {k: v for k, v in its.items() if isinstance(v, list) and len(v) == 3 and all(isinstance(x,
                                                                                                       (int,
                                                                                                        float)) for x in v)} \
            if isinstance(its, dict) else {}

    def _keep_view(self):
        """Remember which part of the graph is seen."""
        if not self.path:
            return
        cam = self.board.camera
        its = {k: v for k, v in self.views().items() if k != self.path}
        its[self.path] = [*cam.center, cam.zoom]
        self.app.store.set_setting("graph_views", json.dumps(dict(list(its.items())[-MOST_VIEWS:]), ensure_ascii=False))

    def zoom_to(self, zoom: float):
        """Zoom to this, with the middle staying where it is."""
        self.board.camera.look_at(self.board.camera.center, zoom)
        self.board.draw_soon()

    def _seen(self):
        """Something else has come into view."""
        z = self.board.camera.zoom
        said = f"{z * 100:.0f}%" if .1 <= z < 100 else f"{z:,.0f}×" if z >= 100 else f"1/{1 / z:,.0f}"
        if said != self.zoom_said.cget("text"):
            self.zoom_said.config(text=said)
        if self.board.camera.size[1] < 170 * self.s:    # (with a word open in a small window, the graph needs all its room)
            self.corner.place_forget()
        elif not self.corner.winfo_manager():
            self.corner.place(x=int(10 * self.s), rely=1.0, y=-int(10 * self.s), anchor="sw")
        self.overview.place()
        self.overview.view_soon()
        self.writer.follow()

    def _toggle_list(self):
        on = self.app.store.setting("graph_list") != "1"
        self.app.store.set_setting("graph_list", "1" if on else "0")
        self.chips["list"].set(on)
        self.notes.show_list(on)

    def _toggle_map(self):
        on = not self.overview.on
        self.app.store.set_setting("graph_map", "1" if on else "0")
        self.chips["map"].set(on)
        self.overview.show(on)

    def _toggle_hand(self):
        if self.pen.tool:
            self.pen.turn(self.pen.tool)
        self.mouse.hand = not self.mouse.hand
        self.hand_chip.set(self.mouse.hand)
        self.board.c.focus_set()

    @property
    def sides_on(self) -> bool:
        """Whether lines keep the sides they're put on, and don't go between the nearest ones."""
        return self.app.store.setting("graph_sides") == "1"

    def toggle_sides(self):
        """Have lines keep the sides they're put on, or go between the nearest again."""
        on = not self.sides_on
        self.app.store.set_setting("graph_sides", "1" if on else "0")
        self.sides_chip.set(on)
        self.notes.say("A new line now stays on the sides you pull it from and to." if on else
                       "A new line now goes between the nearest sides, whichever those are.")
        self.board.c.focus_set()

    def set_full(self, on: bool):
        """Give the graph the whole window, or put the rest back."""
        if on != self.full:
            self.full = on
            self.chips["full"].set(on)
            self.mgr.show_sidebar(not on)
            self.notes.show_list(not on and self.app.store.setting("graph_list") == "1")

    def present(self):
        """Show the graph a frame at a time, on the whole screen."""
        if self.path and self.leave():
            self.presenting = Present(self)

    def save_picture(self):
        """Save the graph as a picture, or what's chosen of it."""
        if self.ready():
            if self.graph.nodes or self.graph.strokes:
                PictureDialog(self)
            else:
                self.notes.say("There's nothing on it yet.")

    def open_find(self):
        """Show the box that finds things on the graph."""
        if self.path and self.writer.finish():
            self.finder.open()

    def find(self, text: str):
        """Go to the first thing on the graph with these words."""
        if self.path and text:
            self.finder.open(text)

    def show_writing_bar(self, on: bool):
        """Show the editor's buttons in place of the graph's own, or put those back."""
        if on:                                          # (the graph must not jump when one takes the other's place)
            self.tools.master.rowconfigure(0, minsize=self.tools.winfo_height())
        if on:
            self.tools.grid_remove()
            self.writer.editor.bar.grid(row=0, column=0, sticky="ew")
        else:
            self.writer.editor.bar.grid_remove()
            self.tools.grid()
            self.tools.master.rowconfigure(0, minsize=0)

    # ------------------------------------------------------------ changing it
    def change(self, put: Iterable[Node | Edge | Stroke] = (), gone: Iterable[str] = (), order: Iterable[str] | None = None,
               name: str = "",
               joined: bool = False) -> bool:
        """Change the graph, as Graph.change() has it: show it, and save it shortly. Whether anything did change."""
        its = self.graph.change(put, gone, order, name, joined)
        if its:
            self._show_changed(its)
        return bool(its)

    def _show_changed(self, its: set[str]):
        g = self.graph
        its = its | self.sources.follow()               # (the nodes that use what's connected to them)
        self.board.chosen &= g.nodes.keys() | g.edges.keys() | g.strokes.keys()
        self.board.redraw(its)
        self._changed()
        self.dirty = True
        if self._save_job is not None:
            self.frame.after_cancel(self._save_job)
        self._save_job = self.frame.after(SAVE_AFTER, self._save_now)

    def settle(self, *its: Node):
        """What these nodes show has been worked out since they were put down: have it be so, which is no step to undo."""
        for n in its:
            self.graph.settle(n)
        self._show_changed({n.id for n in its})

    def _changed(self):
        """Show what depends on what's on the graph."""
        g = self.graph
        for btn, on in ((self.undo_btn, g.can_undo), (self.redo_btn, g.can_redo)):
            btn.config(fg=TEXT_DIM if on else LINE)
        if g.nodes or g.strokes or not self.path:
            self.hint.place_forget()
        else:
            self.hint.place(relx=.5, rely=.45, anchor="center")
        self.overview.draw_soon()
        self.count()

    def count(self):
        """Say how much there is on the graph."""
        n, lines, chosen = len(self.graph.nodes), len(self.graph.edges), len(self.board.chosen)
        said = f"{n:,} thing{'s' if n != 1 else ''}, {lines:,} line{'s' if lines != 1 else ''}"
        if self.graph.strokes:
            said += f", {len(self.graph.strokes):,} stroke{'s' if len(self.graph.strokes) != 1 else ''}"
        self.notes.say_count("" if not self.path else f"{chosen:,} chosen of {said}" if chosen > 1 else said)

    def chosen_changed(self):
        """Something else is chosen."""
        if len(self.board.chosen) != 1:
            self.board.show_chosen()
        self.count()

    def undo(self):
        """Take back the last thing that was done."""
        if self.writer.finish():
            its = self.graph.undo()
            if its:
                self._show_changed(its)
        self.board.c.focus_set()

    def redo(self):
        """Do again what was taken back."""
        if self.writer.finish():
            its = self.graph.redo()
            if its:
                self._show_changed(its)
        self.board.c.focus_set()

    def take_back(self):
        """What was just put on the graph wasn't wanted: undo it, for good."""
        its = self.graph.take_back()
        if its:
            self._show_changed(its)

    # ------------------------------------------------------------ saving
    def _save_now(self):
        """There was nothing new for a while: save it, unless a line's just being written."""
        if self.pen.busy:
            self._save_job = self.frame.after(SAVE_AFTER, self._save_now)
        else:
            self.save()

    def save(self) -> bool:
        """Save the graph, if it has changed, and what's being written on it. Whether it's safe: if not, it says why and tries
        again."""
        if self._save_job is not None:
            self.frame.after_cancel(self._save_job)
            self._save_job = None
        if not self.writer.save():
            return False
        if not self.dirty or not self.path:
            return True
        if self._save_job is not None:                  # (what was being written has just been put down)
            self.frame.after_cancel(self._save_job)
            self._save_job = None
        self.sources.keep_copies()
        text = self.graph.dump(self.board.sides)
        if self.graph.ink_changes != self._ink_saved:
            self._ink_text, self._ink_saved = self.graph.dump_ink(), self.graph.ink_changes
            if self._ink_unread:                        # (save_graph then takes it for another program's, and keeps it)
                self.ink_page, self._ink_unread = None, False
        try:
            saved, self.ink_page = self.desk.book.save_graph(self.path, text, self.page, self._ink_text, self.ink_page)
        except (OSError, NameProblem) as e:
            self.notes.say(f"Not saved yet: {getattr(e, 'strerror', None) or e}. Trying again…", wrong=True, stay=True)
            self._save_job = self.frame.after(TRY_AGAIN, self.save)
            return False
        self.dirty, self.page = False, saved.page
        self.notes.saved(self.path, saved)
        return True

    def leave(self) -> bool:
        """You're going elsewhere: finish what's being written, and save. Whether it's safe to go."""
        if not self.path:
            return True
        if self.pen.busy:
            self.pen.release()
        self.name.typed()
        self._keep_view()
        return self.writer.finish() and self.save()

    def close(self):
        """The app is ending. What can't be saved where it belongs is kept in the app's own folder."""
        self.sources.close()
        if not self.leave():
            if self.writer.dirty:
                keep_unsaved(self.app, "note", ".md", self.writer.editor.text)
            if self.dirty:
                keep_unsaved(self.app, "graph", GRAPH, self.graph.dump(self.board.sides))
                if self.graph.strokes:
                    keep_unsaved(self.app, "graph", INK, self.graph.dump_ink())

    def look(self, changed: bool):
        """The folder has been looked through: show what other programs changed, in the notes on the graph or in its own
        file."""
        if not self.path:
            return
        if not self.dirty and not self.writer.dirty and not self.pen.busy and self.page is not None:
            stamp = self.desk.book.stamp(self.path)
            if stamp is None:
                self.notes.say(f"“{title(self.path)}” isn't in the folder any more.")
                self.shut()
                return
            ink_stamp = self.desk.book.stamp(ink_of(self.path))
            if stamp != self.page.stamp or ink_stamp != (self.ink_page.stamp if self.ink_page is not None else None):
                try:
                    page, its = self.desk.book.read(self.path), self.desk.book.read_ink(self.path)
                    graph = read(page.text)
                except (OSError, NotAGraph):
                    return
                new = page.text != self.page.text or (its.text if its is not None else "") != self._ink_text
                self.page = page
                if new and self.writer.finish():
                    self._take_ink(graph, its)
                    self._take(graph)
                    self.board.draw()
                else:
                    self.ink_page = its
        if self.writer.id or self.pen.busy:             # (what's being written isn't taken away)
            return
        if self.contents.look() or changed:
            self.sources.follow()
            self.contents.pictures.forget()
            self.contents.links_changed()
            self.board.draw_soon()

    def moved(self, old: str, new: str, changed: dict[str, Page]):
        """A note or a folder has another path, and these files have other links: the graph and the notes on it may be among
        them."""
        if not self.path:
            return
        self.graph.renamed(old, new)
        was = self.path
        if inside(self.path, old):
            self._keep_view()
            self.path = new + self.path[len(old):]
            self.contents.at = self.path
            self.app.store.set_setting("graph_last", self.path)
            self._keep_view()
        if self.path in changed:                        # only its links are different: what's on it stays, and can be undone
            self.page = changed[self.path]
            its = read(self.page.text).nodes
            self.graph.nodes = {i: replace(n, text=its[i].text) if i in its else n for i, n in self.graph.nodes.items()}
        if self.path != was:
            self.name.show(self.path)
        self.contents.look()
        self.graph.version += 1
        self.sources.follow()
        self.contents.links_changed()
        self.board.draw_soon()

    def cards_changed(self):
        """Your cards changed, perhaps: the word that's open shows them as they are now, and so do the nodes."""
        self.words.cards_changed()
        now = self.app.store.version, self.app.library.stamp
        if now != self._things_seen:
            self._things_seen = now
            self.things_changed()

    def things_changed(self):
        """Something of the app's is different: show the nodes that are of it as it is now."""
        self.sources.follow(every=True)
        self.contents.things_changed()
        if self.path and any(n.kind == APP for n in self.graph.nodes.values()):
            self.board.draw_soon()

    # ------------------------------------------------------------ putting things on it
    def _middle(self) -> tuple[float, float]:
        return self.board.camera.center

    def scale(self) -> float:
        """How large what's new is: as it usually is, unless it's zoomed far in or out."""
        zoom = self.board.camera.zoom
        return 1.0 if .4 <= zoom <= 2.5 else arrange.fine(1 / zoom,
                                                          max(1.0, zoom * 100)) if zoom > 1 else float(round(1 / zoom))

    def _where(self, kind: str, w: float, h: float, k: float, at: tuple[float, float] | None, connect: tuple[str, str] | None
               ) -> tuple[float, float]:
        """The left and top for something new of this size: at this place, or in the middle where there's room. With `connect`
        (a node, and the side a line was pulled from), its nearest side goes where the line was let go of."""
        if connect is not None:
            x, y = {"right": (0, -h / 2), "left": (-w, -h / 2), "top": (-w / 2, -h), "bottom": (-w / 2, 0)}[connect[1]]
            return at[0] + x, at[1] + y
        if at is not None:
            words = kind in (TEXT, HEADING)
            return at[0] - (14 * k if words else w / 2), at[1] - (h / 2 if words else 20 * k)
        mx, my = self._middle()
        x, y = mx - w / 2, my - h / 2
        if kind == FRAME:
            return x, y
        return arrange.free_place((x, y, x + w, y + h), [n.box for n in self.graph.nodes.values() if n.kind != FRAME], 24 * k)

    def _put(self, kind: str, size: tuple[float, float], text: str, at: tuple[float, float] | None, connect: tuple[str,
                                                                                                                   str] | None,
             color: str = "") -> str:
        """Put something new on the graph: at this place, or in the middle where there's room. With `connect` (a node, and the
        side a line was pulled from), at the end of a line from there. Its id."""
        k, zoom = self.scale(), self.board.camera.zoom
        w, h = size[0] * k, size[1] * k
        x, y = self._where(kind, w, h, k, at, connect)
        return self.put_node(Node(new_id(), kind, arrange.fine(x, zoom), arrange.fine(y, zoom), w, h, text, color, k),
                             connect=connect, placed=True)

    def put_node(self, n: Node, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None,
                 placed: bool = False) -> str:
        """Put a node that has been made on the graph, where _put() would; or with `placed`, where it says. Its id."""
        if not placed:
            zoom = self.board.camera.zoom
            x, y = self._where(n.kind, n.w, n.h, n.scale, at, connect)
            n = replace(n, x=arrange.fine(x, zoom), y=arrange.fine(y, zoom))
        its: list[Node | Edge] = [n]
        if connect is not None:
            i, side, word, keeps = (*connect, (), False)[:4]
            its.append(replace(new_edge(i, n.id), a_word=word, a_side=side if keeps else "",
                               b_side=arrange.OPPOSITE[side] if keeps else ""))
        self.change(its, name=f"write {n.id}")
        self.board.choose({n.id})
        if not arrange.within(self.board.camera.box(n.box), self.board.camera.view):
            self.board.show_node(n)
        self.chosen_changed()
        return n.id

    def ready(self) -> bool:
        """Whether something can be put on the graph now: there is one, and what was being written is put down."""
        return bool(self.path) and self.writer.finish()

    def new_text(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Put a quick text on the graph, and write in it."""
        if self.ready():
            self.writer.open(self._put(TEXT, TEXT_SIZE, "", at, connect), new=True)

    def new_question(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Put a question on the graph whose answer is hidden until it's clicked, and write in it."""
        if self.ready():
            i = self._put(TEXT, TEXT_SIZE, QUESTION, at, connect)
            self.change([replace(self.graph.nodes[i], cover=True)], name=f"write {i}", joined=True)
            if self.writer.open(i):
                t = self.writer.editor.t
                t.mark_set("insert", "1.end")
                t.tag_add("sel", "1.0", "1.end")

    def set_cover(self, i: str, on: bool):
        """Have a quick text's answer hidden until it's clicked, or not. If it has no answer yet, it's written next."""
        n = self.graph.nodes[i]
        there = any(b.kind == "rule" and k for k, b in enumerate(parse(n.text)))
        text = n.text if there or not on else n.text.rstrip() + QUESTION[QUESTION.index("\n"):]
        self.change([replace(n, cover=on, text=text)], name=f"write {i}")
        if on and not there and self.writer.open(i):
            t = self.writer.editor.t
            t.tag_add("sel", "end-1c linestart", "end-1c")

    def new_heading(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Put a heading on the graph, and write it."""
        if self.ready():
            self.writer.open(self._put(HEADING, (420, SIZES[BIG] * UNIT * 1.5), "", at, connect), new=True)

    def new_note(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Make a note, put it on the graph, and ask for its name."""
        if self.ready():
            path = self.notes.new_file(parent(self.path), "Untitled")
            if path:
                self.writer.open_name(self._put(NOTE, NOTE_SIZE, path, at, connect), new=True)

    def add_note(self, path: str, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Put a note that you have on the graph."""
        if self.ready():
            self._put(NOTE, NOTE_SIZE, path, at, connect)
            self.board.c.focus_set()

    def add_graph(self, path: str, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Put another graph on this one, as a small picture of it."""
        if path == self.path:
            self.notes.say("A graph can't be put on itself.")
        elif self.ready():
            self._put(FILE, GRAPH_SIZE, path, at, connect)
            self.board.c.focus_set()
            self.notes.say("Double-click it to go into it.")

    def enter(self, n: Node):
        """Go into a graph that's on this one. There's a way back over it."""
        if not self.contents.there(n):
            self.notes.say(f"“{title(n.text)}” isn't there any more.")
            return
        back = [*self.came_from, self.path]
        self.notes.open(n.text)
        if self.path == n.text:
            self.came_from = back
            self._show_back()

    def go_back(self):
        """Go back to the graph that this one was opened from."""
        if self.came_from:
            *rest, last = self.came_from
            if not self.desk.book.exists(last):
                self.came_from = rest
                self._show_back()
                return
            self.notes.open(last)
            if self.path == last:
                self.came_from = rest
                self._show_back()

    def _show_back(self):
        if self.came_from and self.path:
            self.back_btn.config(text=f"‹  Back to {title(self.came_from[-1])}")
            self.back_btn.grid()
        else:
            self.back_btn.grid_remove()

    def new_frame(self, at: tuple[float, float] | None = None):
        """Put a frame on the graph, and ask for its title."""
        if self.ready():
            self.writer.open(self._put(FRAME, FRAME_SIZE, "", at, None), new=True)

    def new_pad(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None, paper: str | None = None):
        """Put a handwriting pad on the graph, and turn the pen on."""
        if self.ready():
            if paper is None:                           # as the last one was
                paper = next((n.text for n in reversed(self.graph.nodes.values()) if n.kind == PAD), "")
            self._put(PAD, PAD_SIZE, paper, at, connect)
            if self.pen.tool != PEN:
                self.pen.turn(PEN)

    def new_picture(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None,
                    choose: bool = True) -> bool:
        """Put a picture on the graph: one chosen from a file, or the one that's copied. Whether there was one."""
        if not self.ready():
            return False
        name = self.desk.new_picture(choose)
        if not name:
            return False
        path = f"{PICTURES}/{name}"
        size = self.contents.pictures.size(self.desk.book.full(path)) or PICTURE_SIZE
        k = min(1.0, PICTURE_SIZE[0] / size[0], PICTURE_SIZE[1] / size[1])
        self._put(FILE, (max(24.0, round(size[0] * k)), max(16.0, round(size[1] * k))), path, at, connect)
        self.board.c.focus_set()
        return True

    def new_web(self, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None):
        """Ask for a web address, and put it on the graph."""
        if self.ready():
            text = ask_text(self.app, self.mgr.top, "Web link", "Its address")
            if text:
                self._new_web(text, at, connect)

    def _new_web(self, address: str, at: tuple[float, float] | None, connect: tuple[str, str] | None = None):
        """Put a web address on the graph, and ask what to call it."""
        address = address if re.match(r"[a-z][a-z0-9+.-]*:", address, re.IGNORECASE) else f"https://{address}"
        if self._is_address(address):
            self.writer.open_name(self._put(WEB, WEB_SIZE, address, at, connect))

    def change_address(self, i: str):
        """Give a web link another address."""
        n = self.graph.nodes[i]
        text = ask_text(self.app, self.mgr.top, "Web link", "Its address", n.text)
        if text and self._is_address(text):
            self.change([replace(n, text=text)], name="web")

    def _is_address(self, text: str) -> bool:
        """Whether this is a web address, or one to write to. If not, it's said."""
        if re.fullmatch(r"(https?://|mailto:)[^\s<>\"]+", text, re.IGNORECASE):
            return True
        self.notes.say("That isn't an address on the web.", wrong=True)
        return False

    def open_picture(self, n: Node):
        """Open a picture in the system's own window for them."""
        path = self.contents.picture_file(n)
        if path and n.picture and os.path.isfile(path):
            system.open_path(path)
        else:
            self.notes.say(f"“{n.text.rpartition('/')[2]}” isn't there any more.")

    def frame_chosen(self):
        """Put a frame around what's chosen, or if nothing is, a new one in the middle."""
        its = [self.graph.nodes[i] for i in self.board.carried(self.board.chosen)]
        strokes = [self.board.ink.box(self.graph.strokes[i]) for i in self.board.carried_ink(self.board.chosen)]
        if not its and not strokes:
            self.new_frame()
            return
        if not self.ready():
            return
        k = max((n.scale for n in its), default=self.scale())
        left, top, right, bottom = arrange.around([n.box for n in its] + strokes)
        n = Node(new_id(), FRAME, left - MARGIN * k, top - MARGIN * k, right - left + 2 * MARGIN * k,
                 bottom - top + 2 * MARGIN * k,
                 scale=k)
        self.change([n], order=[n.id, *self.graph.nodes], name=f"write {n.id}")
        self.board.choose({n.id})
        self.chosen_changed()
        self.writer.open(n.id, new=True)

    def dropped(self, path: str, x_root: int, y_root: int) -> bool:
        """Something was dragged out of the list and let go of here. Whether it's taken."""
        c = self.board.c
        x, y = x_root - c.winfo_rootx(), y_root - c.winfo_rooty()
        if not self.path or not (0 <= x < c.winfo_width() and 0 <= y < c.winfo_height()):
            return False
        ox, oy = self.board.camera.origin
        at = self.board.camera.into(x + ox, y + oy)
        if self.desk.book.is_folder(path):              # every note in it, side by side
            its = [e.path for e in self.desk.book.walk() if not e.folder and not e.graph and parent(e.path) == path]
            k = self.scale()
            across = max(1, round(len(its) ** .5))
            nodes = [Node(new_id(), NOTE, at[0] + (n % across) * (NOTE_SIZE[0] + 40) * k,
                          at[1] + (n // across) * (NOTE_SIZE[1] + 40) * k,
                          NOTE_SIZE[0] * k, NOTE_SIZE[1] * k, p, scale=k) for n, p in enumerate(its)]
            if nodes and self.ready():
                self.change(nodes, name="add")
                self.board.choose(n.id for n in nodes)
                self.chosen_changed()
        elif path.lower().endswith(".md"):
            self.add_note(path, at)
        else:
            self.add_graph(path, at)
        return True

    def offered(self, path: str):
        """A note was clicked in the list: go to it if it's on the graph, or offer to put it there."""
        its = [n for n in self.graph.nodes.values() if n.kind == NOTE and n.text == path]
        if its and self.path:
            self.board.show_node(its[0])
            self.board.choose({its[0].id})
            self.chosen_changed()
            return
        more = (("Put it there", lambda: self.add_note(path)),) if self.path else ()
        self.notes.say(f"“{title(path)}” isn't on this graph." if self.path else f"“{title(path)}” is a note.", *more,
                       ("Open it in Notes", lambda: self.notes.open(path, "read")))

    def connect(self, a: str, b: str, side: str = "", a_word: tuple = (), b_word: tuple = (), b_side: str = ""):
        """Draw a line from one node to another, and choose it: from these sides, or the nearest."""
        if a == b:
            return
        sides = ("" if a_word else side), ("" if b_word else b_side)
        e = replace(new_edge(a, b), a_word=a_word, b_word=b_word, a_side=sides[0], b_side=sides[1])
        for old in self.graph.edges.values():
            if (old.a, old.b, old.a_word, old.b_word) != (a, b, a_word, b_word):
                continue
            its = old.a_side, old.b_side
            if its == sides or not any(sides):
                self.notes.say("They're connected already.")
                return
            if not any(its):                            # (the line that's there goes to the sides that were chosen)
                e = replace(old, a_side=sides[0], b_side=sides[1])
        self.change([e], name="connect")
        self.board.choose({e.id})
        self.chosen_changed()
        self.notes.say("Right-click the line to say what it means, or double-click it to write on it.")

    def connect_chosen(self):
        """Draw a line from each node that's chosen to the next, from the top left to the bottom right."""
        its = sorted((self.graph.nodes[i] for i in self.board.chosen if i in self.graph.nodes),
                     key=lambda n: (round(n.y / 100), n.x))
        there = {(e.a, e.b) for e in self.graph.edges.values()}
        self.change([new_edge(a.id, b.id) for a, b in zip(its, its[1:]) if (a.id, b.id) not in there], name="connect")

    # ------------------------------------------------------------ doing things with what's there
    def write(self, i: str, at: tuple[float, float] | None = None):
        """Write in a node, or on a line, where this place of the canvas is; or if that's a note's name, change it."""
        n = self.graph.nodes.get(i)
        if n is not None and n.kind == PAD:             # (a pad is written on with the pen)
            if self.pen.tool != PEN:
                self.pen.turn(PEN)
        elif n is not None and n.picture:
            self.open_picture(n)
        elif n is not None and n.nested:
            self.enter(n)
        elif n is not None and (n.kind == WEB or n.kind == NOTE and at is not None and self.board.item_at(*at, "name")):
            self.writer.open_name(i)
        else:
            self.writer.open(i, at)

    def choose_all(self):
        """Choose every node, and all that's written on the surface."""
        self.board.choose([*self.graph.nodes, *self.graph.strokes])
        self.chosen_changed()

    def delete(self):
        """Take what's chosen off the graph. The notes themselves stay in their folders."""
        if self.board.chosen:
            some = any(self.graph.nodes[i].kind == NOTE for i in self.board.chosen if i in self.graph.nodes)
            self.change(gone=self.board.chosen, name="delete")
            self.chosen_changed()
            if some:
                self.notes.say("It's off the graph. The note is still in its folder.")

    def copy(self) -> bool:
        """Copy what's chosen, for this graph or another. Whether there was anything."""
        its = self._carried()
        if its:
            self.desk.copy(copied(self.graph, its))
            self._cut_off = 0
        return bool(its)

    def cut(self):
        """Copy what's chosen, and take it away."""
        if self.copy():
            self.change(gone=self._carried(), name="cut")

    def _carried(self) -> set[str]:
        """What's chosen, and what's in the frames among that."""
        return self.board.carried(self.board.chosen) | self.board.carried_ink(self.board.chosen)

    def paste(self, at: tuple[float, float] | None = None):
        """Put what's copied on the graph: nodes and their lines, a picture, a web address, or any text as a quick text."""
        if not self.ready():
            return
        try:
            text = self.mgr.top.clipboard_get()
        # not text: a picture, or a picture's file copied in the system's own window
        except tk.TclError:
            if not self.new_picture(at, choose=False):
                self.notes.say("There's nothing copied that can be put here.")
            return
        if re.fullmatch(r"\s*https?://[^\s<>\"]+\s*", text):
            self._new_web(text.strip(), at)
            return
        k, middle = self.scale(), at or self._middle()
        if at is None:                                  # each a little farther on, so that they can be seen
            middle = middle[0] + 24 * k * self._cut_off, middle[1] + 24 * k * self._cut_off
            self._cut_off += 1
        its = pasted(text, middle)
        if its is None:
            if not text.strip():
                return
            n = Node(new_id(), TEXT, middle[0], middle[1], 360 * k, TEXT_SIZE[1] * k, text.strip()[:200_000], scale=k)
            its = [replace(n, h=min(max(n.h, self.board.full_height(n)), 900 * k))]
        self._add(its, "paste")

    def duplicate(self):
        """Put a copy of what's chosen beside it."""
        its, g = self._carried(), self.graph
        if its and self.ready():
            boxes = [g.nodes[i].box if i in g.nodes else self.board.ink.box(g.strokes[i]) for i in its]
            left, top, right, bottom = arrange.around(boxes)
            k = max((g.nodes[i].scale for i in its if i in g.nodes), default=self.scale())
            self._add(pasted(copied(self.graph, its), ((left + right) / 2 + 30 * k, (top + bottom) / 2 + 30 * k)), "duplicate")

    def _add(self, its: list[Node | Edge | Stroke], name: str):
        self.change(its, name=name)
        self.board.choose(x.id for x in its if isinstance(x, Node) or isinstance(x, Stroke) and not x.pad)
        self.chosen_changed()
        self.board.c.focus_set()

    def grow(self, ids: list[str], smaller: bool = False):
        """Make nodes as high as they must be for all that's in them, or with `smaller` just so high."""
        its = []
        for i in ids:
            n = self.graph.nodes[i]
            if n.kind not in (HEADING, FRAME, PAD) and not n.picture and not n.nested:
                high = arrange.fine(self.board.full_height(n), self.board.camera.zoom)
                if smaller or high > n.h:
                    its.append(replace(n, h=max(high, 36 * n.scale)))
        self.change(its, name="size")

    def align(self, how: str):
        """Line up what's chosen."""
        its = {i: self.graph.nodes[i] for i in self.board.chosen if i in self.graph.nodes}
        self._go({i: n.box for i, n in its.items()}, arrange.aligned({i: n.box for i, n in its.items()}, how))

    def spread(self, down: bool):
        """Space out what's chosen evenly."""
        its = {i: self.graph.nodes[i].box for i in self.board.chosen if i in self.graph.nodes}
        self._go(its, arrange.spread(its, down))

    def _go(self, boxes: dict, places: dict[str, tuple[float, float]]):
        """Move nodes to these places, frames with what's in them."""
        out: dict[str, Node] = {}
        for i, (x, y) in places.items():
            dx, dy = x - boxes[i][0], y - boxes[i][1]
            for k in self.board.carried([i]) - set(places) | {i}:
                n = self.graph.nodes[k]
                out.setdefault(k, replace(n, x=n.x + dx, y=n.y + dy))
        self.change(out.values(), name="align")

    def reorder(self, front: bool):
        """Put what's chosen over everything else, or under it."""
        its = [i for i in self.graph.nodes if i in self.board.chosen]
        rest = [i for i in self.graph.nodes if i not in self.board.chosen]
        self.change(order=rest + its if front else its + rest, name="order")

    def text_to_note(self, i: str):
        """Make a quick text a note, in the graph's folder, called what it begins with."""
        n = self.graph.nodes[i]
        words = " ".join(self.board.contents.page(n, self.board.painter.measure).texts[:1]).split()
        name = ""
        for w in words:
            if len(name) + len(w) > 40:
                break
            name = f"{name} {w}".strip()
        name = "".join(c for c in name if c not in '\\/:*?"<>|[]#^').strip(" .") or "Untitled"
        try:
            name = clean_name(name)
        except NameProblem:
            name = "Untitled"
        path = self.notes.new_file(parent(self.path), name, n.text)
        if path:
            high = max(n.h, 120 * n.scale)
            self.change([replace(n, kind=NOTE, text=path, h=high)], name="note")
            self.notes.say(f"“{title(path)}” is a note now.")

    def make_note(self, n: Node):
        """Make the note that a node shows again, as it isn't there any more."""
        path = self.notes.new_file(parent(n.text), title(n.text))
        if path:
            self.contents.look()
            if path != n.text:
                self.change([replace(n, text=path)], name="note")
            self.contents.links_changed()
            self.board.draw()

    # ------------------------------------------------------------ links and words in what's there
    def follow(self, n: Node, link: Link):
        """A link in a node was clicked."""
        at = self.contents.place(n)
        if link.kind == "tick":
            self._tick(n, int(link.target))
        elif link.kind == "note":
            path = self.desk.index.resolve(link.target, at) if link.target else at
            if path is None:
                self.notes.say(f"There's no note called “{link.target}” yet.",
                               ("Make it", lambda: self.notes.make_missing(link.target, at)))
            elif path != at:
                self.offered(path) if path.lower().endswith(".md") else self.notes.open(path)
        elif link.kind == "get":
            self.sources.get_for(n)
        elif link.kind == "do":
            self.sources.do(n, link.target)
        elif link.kind == "tag":
            self.notes.search_for(f"#{link.target}")
        elif link.kind != "foot":
            self.desk.follow(link, at)

    def _tick(self, n: Node, line: int):
        """A tick box was clicked."""
        if n.kind == TEXT:
            self.change([replace(n, text=tick(n.text, line))], name="tick")
            return
        note = self.contents.note(n.text)
        text = tick(note.text, line)
        if text != note.text and note.sound:
            try:
                saved = self.desk.book.save(n.text, text, note)
            except (OSError, NameProblem) as e:
                self.notes.say(f"It couldn't be saved: {getattr(e, 'strerror', None) or e}", wrong=True)
                return
            self.contents.put(n.text, saved.page)
            self.notes.saved(n.text, saved)
            self.board.redraw(m.id for m in self.graph.nodes.values() if m.kind == NOTE and m.text == n.text)

    def open_word(self, n: Node, piece, letter: int):
        """A Greek or Latin word in a node was clicked."""
        self.words.open_piece(n.id, piece, letter, self.contents.place(n))
