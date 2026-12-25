"""The buttons of the Notes graph: the tools (choosing, moving about, the pen, the eraser), adding something, undoing,
what's shown, and how far it's zoomed. Where they are is chosen in Settings, under Notes graph, and can be changed while a
graph is open:

graph_tools     "side": the tools down the left side of the graph; "bottom": a dock at its bottom; "top": a bar over it
graph_nodes     "menus": the categories of what can be added along the top; "panel": all of it beside the graph, in place
of the folders (node_panel.py); "button": only the Add button

In the page's own top row, whichever it is, are the graph's name, Present, Full window and the menu with the rest."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.ui.graph.add_menus import CategoryList
from scriptorium.ui.graph.colors import COLORS, EDGE, PANEL
from scriptorium.ui.graph.listed import LISTED
from scriptorium.ui.graph.pen import ERASER, NIB_NAMES, PEN, SIZE_NAMES
from scriptorium.ui.icons import IconButton
from scriptorium.ui.theme import BG, F_LABEL, F_SMALL, F_UI, LINE, SURFACE_HI, TEXT, TEXT_DIM, Chip, Clickable, by_key

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

TOOLS = (("select", "Select", ""), ("pan", "Pan", "graph.hand"), (PEN, "Pen", "graph.pen"), (ERASER, "Eraser", "graph.eraser"))
QUICK = (("note", "note", "Note"), ("textbox", "text", "Text"), ("frame", "frame", "Frame"), ("picture", "picture", "Image"))
WIDTHS = {"fine": 1.4, "medium": 3.0, "thick": 6.0}     # how thick each size of the pen is shown
EDGE_ROOM = 10                                          # pixels between what floats over the graph and its sides
SIDE, BOTTOM, TOP = "side", "bottom", "top"
MENUS, PANEL_WAY, BUTTON = "menus", "panel", "button"


class Toolbar:
    """All of a GraphPane's buttons. `tools` are those of TOOLS by their names, `view` those for what's shown."""

    def __init__(self, pane: GraphPane, bar_in: tk.Frame):
        self.pane, self.c, self.s, self.bar = pane, pane.board.c, pane.s, bar_in
        self.where = self.nodes = ""
        self.tools: dict[str, IconButton] = {}
        self.view: dict[str, IconButton] = {}
        self.menus: dict[str, IconButton] = {}
        self.add_btn: IconButton | None = None
        self.open_menu = ""                             # the category whose list is open under its button
        self._made: list[tk.Widget] = []                # what goes when it's laid out again
        self.main: tk.Frame | None = None               # the rail or the dock
        self.corner: tk.Frame | None = None             # how far it's zoomed
        self.views: tk.Frame | None = None              # the buttons for what's shown, if they're over the graph
        self._fits, self._dock_for = "", 0              # how wide it was when what there's room for was worked out
        self.lifted = 0                                 # how many pixels the corners are higher, to be over the dock
        self.options = self._float()
        self._build_options()
        bar_in.bind("<Configure>", lambda e: self._fit(), add="+")

    # ------------------------------------------------------------ laying it out
    def lay_out(self):
        """Make the buttons again, where Settings has them now."""
        store = self.pane.app.store
        self.where, self.nodes = store.setting("graph_tools"), store.setting("graph_nodes")
        self.where = self.where if self.where in (SIDE, BOTTOM, TOP) else SIDE
        self.nodes = self.nodes if self.nodes in (MENUS, PANEL_WAY, BUTTON) else MENUS
        self.pane.adder.close()
        for w in self._made:
            w.destroy()
        self._made, self.menus, self.main, self.views, self._fits, self._dock_for = [], {}, None, None, "", 0
        self.pane.board.covered = (0, 0)
        self._zoom()
        if self.nodes == MENUS:
            self._category_buttons()
        if self.where == TOP:
            self._in_bar()
        elif self.where == BOTTOM:
            self._dock()
        else:
            self._rail()
        self._view_buttons()
        self._fit()
        self.changed()
        self.place()

    def _own(self, w):
        self._made.append(w)
        return w

    def _float(self) -> tk.Frame:
        """A small panel over the graph."""
        room = round(3 * self.s)
        f = tk.Frame(self.c, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, padx=room, pady=room)
        f.bind("<ButtonPress-1>", lambda e: "break")
        return f

    def _button(self, parent, icon: str, name: str, do, **more) -> IconButton:
        return IconButton(parent, icon, name, do, self.s, **more)

    def _line(self, parent, upright: bool = True):
        """A thin line between buttons."""
        s, f = self.s, tk.Frame(parent, bg=LINE, width=1, height=1)
        f.pack(side="left" if upright else "top", fill="y" if upright else "x", padx=round(6 * s) if upright else round(3 * s),
               pady=round(5 * s) if upright else round(3 * s))

    def _tool_buttons(self, parent, upright: bool = False, under: bool = False, size: int = 19, pad: tuple[int, int] = (8, 7)):
        for name, said, key in TOOLS:
            b = self.tools[name] = self._button(parent, name, said, lambda n=name: self.pane.use_tool(n), key=key,
                                                size=size, pad=pad,
                                                text=said if under else "", under=under)
            b.tip_beside = upright
            b.pack(side="top" if upright else "left", fill="x" if upright else "none")

    def _undo_buttons(self, parent, upright: bool = False, size: int = 18, pad: tuple[int, int] = (7, 6)):
        for name, said, do in (("undo", "Undo", self.pane.undo), ("redo", "Do it again", self.pane.redo)):
            b = self._button(parent, name, said, do, key=f"every.{name}", size=size, pad=pad)
            setattr(self, f"{name}_btn", b)
            b.tip_beside = upright
            b.pack(side="top" if upright else "left", fill="x" if upright else "none")

    def _rail(self):
        """The tools down the left side of the graph."""
        f = self.main = self._own(self._float())
        big = {"size": 19, "pad": (8, 7)}
        self.add_btn = self._button(f, "add", "Add something", self.add, key="graph.add", strong=True, **big)
        self.add_btn.tip_beside = True
        self.add_btn.pack(fill="x")
        self._line(f, False)
        self._tool_buttons(f, True)
        self._line(f, False)
        self._undo_buttons(f, True, **big)

    def _dock(self):
        """The tools along the bottom, with their names, and what's added most."""
        f, s = self._own(self._float()), self.s
        self.main = f
        f.config(padx=round(6 * s), pady=round(4 * s))
        self._tool_buttons(f, under=True, size=21, pad=(9, 4))
        self._line(f)
        quick = self.quick = tk.Frame(f, bg=PANEL)
        quick.pack(side="left")
        for kind, icon, name in QUICK:
            do = self.pane.new_note if kind == "note" else lambda k=kind: self.pane.adder.put(k)
            self._button(quick, icon, name, do, text=name, under=True, size=21, pad=(9, 4)).pack(side="left")
        self._line(quick)
        self.add_btn = self._button(f, "add", "Add", self.add, key="graph.add", text="Add", under=True, size=21,
                                    pad=(14, 4), strong=True)
        self.add_btn.pack(side="left", padx=(round(2 * s), 0))

    def _fit_dock(self, wide: int):
        """Where the graph is narrow, the dock has no names, and only the tools."""
        for short in (False, True):
            for b in (*self.tools.values(), self.add_btn):
                b.shorten(short)
            if short:
                self.quick.pack_forget()
            elif not self.quick.winfo_manager():
                self.quick.pack(side="left", before=self.add_btn)
            self.main.update_idletasks()
            if self.main.winfo_reqwidth() + 2 * round(EDGE_ROOM * self.s) <= wide:
                break

    def _in_bar(self):
        """The tools in the bar over the graph."""
        f = self.main = self._own(tk.Frame(self.bar, bg=BG))
        self._tool_buttons(f, size=18, pad=(8, 6))
        self._line(f)
        self.add_btn = self._button(f, "add", "Add something", self.add, key="graph.add", text="Add", font=F_LABEL,
                                    strong=True, size=15,
                                    pad=(11, 6), says_key=True)
        self.add_btn.pack(side="left")
        self._line(f)
        self._undo_buttons(f)

    def _category_buttons(self):
        """The categories, each with its list under it."""
        f = self.cats = self._own(tk.Frame(self.bar, bg=BG))
        for key, (name, about, _) in LISTED.items():
            b = self.menus[key] = self._button(f, key, f"{name}:  {about[:1].lower() + about[1:]}",
                                               lambda k=key: self.open_category(k),
                                               text=name, font=F_UI, size=16, pad=(8, 6), opens=True)
            b.pack(side="left")
            b.bind("<Enter>", lambda e, k=key: self._passed(k), add="+")

    def _view_buttons(self):
        """Finding, the folders and the map: at the right of the bar, or over the graph if there's none."""
        there = self.nodes == MENUS or self.where == TOP
        f = self._own(tk.Frame(self.bar, bg=BG) if there else self._float())
        self.views = None if there else f
        self.view_in = f
        self.view = {}
        its = [("find", "find", "Find on the graph", self.pane.open_find, "every.find"),
               ("list", "files", "Nodes and files" if self.nodes == PANEL_WAY else "Files", self.pane.toggle_list, ""),
               ("map", "map", "Map", self.pane.toggle_map, "")]
        for key, icon, name, do, action in its:
            b = self.view[key] = self._button(f, icon, name, do, key=action)
            b.pack(side="left")
        self.show_view()

    def _zoom(self):
        """How far it's zoomed, at the bottom left."""
        f = self.corner = self._own(self._float())
        self._button(f, "less", "Further away", lambda: self.pane.zoom_by(.8), key="graph.further", size=15,
                     pad=(7, 6)).pack(side="left")
        self.zoom_said = Clickable(f, bg=PANEL, fg=TEXT_DIM, font=F_SMALL, width=8, cursor="hand2")
        self.zoom_said.pack(side="left", fill="y")
        self.zoom_said.bind("<ButtonRelease-1>", lambda e: self.pane.zoom_to(1.0))
        self._button(f, "add", "Closer", lambda: self.pane.zoom_by(1.25), key="graph.closer", size=15,
                     pad=(7, 6)).pack(side="left")
        self._button(f, "fit", "Show all of it", lambda: self.pane.board.fit(), key="graph.fit", size=17,
                     pad=(7, 5)).pack(side="left")
        if self.where == BOTTOM:                        # (the dock has no room for these)
            self._undo_buttons(f, pad=(7, 5))
        self.say_zoom()

    # ------------------------------------------------------------ where there's little room
    def _fit(self):
        """What's in the bar over the graph gets shorter where there isn't room for all of it, and then takes two rows."""
        room = self.bar.winfo_width()
        if room < 20 or not self._made:
            return
        its = [w for w in (self.cats if self.menus else None, self.main if self.where == TOP else None,
                           None if self.views is not None else self.view_in) if w is not None]
        gap = round(10 * self.s)

        def wide() -> int:
            self.bar.update_idletasks()
            return sum(w.winfo_reqwidth() for w in its) + gap * (len(its) - 1)
        how = f"{room}"
        if how == self._fits:
            return
        self._fits = how
        for short in (False, True):
            for b in self.menus.values():
                b.shorten(short)
            if self.where == TOP:
                self.add_btn.shorten(short)
            if wide() <= room:
                break
        for w in its:
            w.grid_forget()
        # (and if even that's too much, what's shown goes under the categories, beside the tools if they're there)
        two = len(its) == 3 and wide() > room
        under = self.views is None and self.menus and self.cats.winfo_reqwidth() + self.view_in.winfo_reqwidth() > room
        for col in range(3):
            self.bar.columnconfigure(col, weight=0)
        if self.menus:
            self.cats.grid(row=0, column=0, columnspan=3 if under else 1, sticky="w")
        if self.where == TOP:
            self.main.grid(row=1 if two else 0, column=0 if two or not self.menus else 1, columnspan=2 if two else 1,
                           sticky="w")
        if self.views is None:
            self.view_in.grid(row=1 if under else 0, column=2, sticky="e")
        self.bar.columnconfigure(1, weight=1)
        if self.where == TOP and self.menus and not two:
            self.main.grid_configure(sticky="", padx=gap)

    @property
    def has_bar(self) -> bool:
        """Whether there's a bar over the graph."""
        return self.nodes == MENUS or self.where == TOP

    def place(self):
        """Put what floats over the graph in its places, if there's room for it there."""
        if self.main is None or not self.pane.path:
            return
        s, (wide, high) = self.s, self.pane.board.camera.size
        gap, dock = round(EDGE_ROOM * s), 0
        self.pane.board.covered = (self.main.winfo_reqwidth() if self.where == SIDE else 0,
                                   self.main.winfo_reqheight() if self.where == BOTTOM else 0)
        if self.where == SIDE:
            self._put(self.main, high >= self.main.winfo_reqheight() + 2 * gap, x=gap, y=gap, anchor="nw")
        elif self.where == BOTTOM:
            if wide != self._dock_for:
                self._dock_for = wide
                self._fit_dock(wide)
            there = wide >= self.main.winfo_reqwidth() + 2 * gap and high > 3 * self.main.winfo_reqheight()
            self._put(self.main, there, relx=.5, rely=1.0, y=-gap, anchor="s")
            left = (wide - self.main.winfo_reqwidth()) / 2
            if there and left < max(self.corner.winfo_reqwidth(),
                                    self.pane.overview.size[0] if self.pane.overview.on else 0) + 2 * gap:
                dock = self.main.winfo_reqheight() + gap
        # (with a word open in a small window, the graph needs all its room; and the zoom isn't to be under the rail)
        rail = self.main.winfo_reqheight() + gap if self.where == SIDE and self.main.winfo_manager() else 0
        beside = rail and high < rail + self.corner.winfo_reqheight() + 2 * gap
        self._put(self.corner, high >= 170 * s, x=gap + (self.main.winfo_reqwidth() + gap if beside else 0), rely=1.0,
                  y=-gap - dock,
                  anchor="sw")
        self.pane.overview.up = self.lifted = dock
        self.pane.overview.place()
        if self.views is not None:
            self._put(self.views, True, relx=1.0, x=-gap, y=gap, anchor="ne")
        self._place_options()

    @staticmethod
    def _put(w: tk.Widget, there: bool, **where):
        if not there:
            w.place_forget()
        elif w.place_info().get("y") != str(where.get("y")) or w.place_info().get("x") != str(where.get("x", 0)):
            w.place(**where)

    @property
    def left_taken(self) -> int:
        """How many pixels of the graph's left side the rail takes."""
        return self.main.winfo_reqwidth() + 2 * round(EDGE_ROOM * self.s) if self.where == SIDE and self.main is not None \
            and self.main.winfo_manager() else 0

    # ------------------------------------------------------------ adding
    def add(self):
        """The Add button: the menu that's chosen in Settings, beside the button."""
        b, top, s = self.add_btn, self.pane.mgr.top, self.s
        x, y = b.winfo_rootx() - top.winfo_rootx(), b.winfo_rooty() - top.winfo_rooty()
        spot = {SIDE: (x + b.winfo_width() + round(10 * s), y), TOP: (x, y + b.winfo_height() + round(8 * s))}.get(self.where)
        # (the wheel goes round the middle of the graph)
        self.pane.adder.open(spot=None if self.pane.app.store.setting("graph_add") == "wheel" else spot)

    def open_category(self, key: str):
        """Open a category's list under its button, or close it."""
        adder, b, top = self.pane.adder, self.menus[key], self.pane.mgr.top
        if self.open_menu == key:
            adder.close()
            return
        adder.close()
        if not self.pane.ready():
            return
        self.open_menu = key
        b.set("soft")
        keys = list(self.menus)

        def away():
            self.open_menu = ""
            if b.winfo_exists():
                b.set(False)
        spot = b.winfo_rootx() - top.winfo_rootx(), b.winfo_rooty() - top.winfo_rooty() + b.winfo_height() + round(2 * self.s)
        adder.menu = CategoryList(adder, key, spot,
                                  lambda by: self.open_category(keys[(keys.index(key) + by) % len(keys)]), away)

    def _passed(self, key: str):
        """The pointer went over a category's button while another's list was open: open that."""
        if self.open_menu and self.open_menu != key:
            self.open_category(key)

    # ------------------------------------------------------------ the pen's and the eraser's
    def _build_options(self):
        """The colours and the sizes of the pen, and how the eraser rubs."""
        s, p = self.s, self.options
        self.rows = [tk.Frame(p, bg=PANEL) for _ in range(4)]
        self.color_dots: dict[str, tk.Canvas] = {}
        self.pen_opts: dict[str, tk.Canvas] = {}
        self.nib_opts: dict[str, Chip] = {}
        self.rub_opts: dict[bool, Chip] = {}
        for key in ("", *COLORS):
            c = self.color_dots[key] = tk.Canvas(p, width=round(23 * s), height=round(25 * s), bg=PANEL, highlightthickness=0,
                                                 cursor="hand2")
            c.bind("<ButtonRelease-1>", lambda e, k=key: self.pane.pen.set(color=k))
            by_key(c)
        for key, name in SIZE_NAMES.items():
            c = self.pen_opts[key] = tk.Canvas(p, width=round(29 * s), height=round(25 * s), bg=PANEL, highlightthickness=0,
                                               cursor="hand2")
            c.bind("<ButtonRelease-1>", lambda e, k=key: self.pane.pen.set(size=k))
            by_key(c)
        few = {"font": F_SMALL, "padx": round(7 * s), "pady": round(3 * s)}
        for key, name in NIB_NAMES.items():
            self.nib_opts[key] = Chip(p, name, lambda k=key: self.pane.pen.set(nib=k), PANEL, **few)
        for part, name in ((False, "Whole lines"), (True, "Only what it's on")):
            self.rub_opts[part] = Chip(p, name, lambda v=part: self.pane.pen.set(part=v), PANEL, **few)

    def show_options(self):
        """Show how the pen or the eraser is, beside its button while it's on."""
        pen, s = self.pane.pen, self.s
        if not pen.tool:
            self.options.place_forget()
            return
        for key, c in self.color_dots.items():
            c.delete("all")
            x, y, r = 11.5 * s, 12.5 * s, 6 * s
            if key == pen.color:
                c.create_oval(x - 9.5 * s, y - 9.5 * s, x + 9.5 * s, y + 9.5 * s, outline=TEXT, width=max(1, 1.6 * s))
            c.create_oval(x - r, y - r, x + r, y + r, fill=COLORS.get(key, TEXT), outline="")
        for key, c in self.pen_opts.items():
            c.delete("all")
            c.config(bg=SURFACE_HI if key == pen.size else PANEL)
            c.create_line(8 * s, 17 * s, 21 * s, 8 * s, width=max(1, WIDTHS[key] * s), fill=TEXT, capstyle="round")
        for key, chip in self.nib_opts.items():
            chip.set(key == pen.nib)
        for part, chip in self.rub_opts.items():
            chip.set(part == pen.part)
        self._lay_options()
        self._place_options(True)

    def _lay_options(self):
        """Put them in as many rows as it takes."""
        for r in self.rows:
            for w in r.pack_slaves():
                w.pack_forget()
            r.pack_forget()
        its = [*self.color_dots.values(), *self.pen_opts.values(), *self.nib_opts.values()] if self.pane.pen.tool == PEN else \
            list(self.rub_opts.values())
        room, n, used = self.pane.board.camera.size[0] - self.left_taken - round(40 * self.s), 0, 0
        for w in its:
            wide = w.winfo_reqwidth()
            if used and used + wide > room and n < len(self.rows) - 1:
                n, used = n + 1, 0
            if not used:
                self.rows[n].pack(anchor="w")
            w.pack(in_=self.rows[n], side="left")
            used += wide

    def _place_options(self, new: bool = False):
        if not self.pane.pen.tool or not (new or self.options.winfo_manager()):
            return
        gap, f = round(EDGE_ROOM * self.s), self.options
        f.update_idletasks()
        if self.where == SIDE and self.main.winfo_manager():
            y = self.main.winfo_y() + self.tools[self.pane.pen.tool].winfo_y()
            high = self.pane.board.camera.size[1]
            f.place(x=self.left_taken - gap // 2, y=max(gap, min(y, high - f.winfo_reqheight() - gap)), relx=0, rely=0,
                    anchor="nw")
        elif self.where == BOTTOM and self.main.winfo_manager():
            up = self.main.winfo_reqheight() + round(6 * self.s)
            beside = (self.pane.board.camera.size[0] - f.winfo_reqwidth()) / 2
            if self.lifted and beside < self.corner.winfo_reqwidth() + 2 * gap:
                up += self.corner.winfo_reqheight() + gap       # (that's just over the dock too)
            f.place(relx=.5, rely=1.0, x=0, y=-gap - up, anchor="s")
        else:
            f.place(relx=.5, rely=0, x=0, y=gap, anchor="n")
        f.lift()

    # ------------------------------------------------------------ how it is
    def changed(self):
        """Something else is in use, or can be undone."""
        pane = self.pane
        tool = pane.pen.tool or ("pan" if pane.mouse.hand else "select")
        for name, b in self.tools.items():
            b.set(name == tool)
        self.undo_btn.enable(pane.graph.can_undo) if self._has("undo_btn") else None
        self.redo_btn.enable(pane.graph.can_redo) if self._has("redo_btn") else None

    def _has(self, name: str) -> bool:
        b = getattr(self, name, None)
        return b is not None and bool(b.winfo_exists())

    def show_view(self):
        """Which of the folders and the map are shown."""
        store = self.pane.app.store
        if self.view:
            self.view["list"].set("soft" if store.setting("graph_list") == "1" else False)
            self.view["map"].set("soft" if store.setting("graph_map") == "1" else False)

    def say_zoom(self):
        """How far it's zoomed."""
        z = self.pane.board.camera.zoom
        said = f"{z * 100:.0f}%" if .1 <= z < 100 else f"{z:,.0f}×" if z >= 100 else f"1/{1 / z:,.0f}"
        if said != self.zoom_said.cget("text"):
            self.zoom_said.config(text=said)
