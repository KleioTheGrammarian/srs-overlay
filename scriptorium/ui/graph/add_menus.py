"""The menus to choose what to put on the graph from. They float over the window, where the pointer is or by the button that
opened them, and go away as soon as anything else is clicked:

    SearchMenu      a box to type in: the name of a thing, or straight away a word, a line, or a note's name
    CategoryMenu    the categories, each with a list of its own beside it
    CategoryList    that list by itself, under a button for the category (toolbar.py)
    AllMenu         everything there is, side by side
    WheelMenu       the categories in a circle round the pointer"""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from scriptorium.notebook.nodes import KINDS
from scriptorium.ui.graph.colors import CATEGORY_COLORS, EDGE, PANEL
from scriptorium.ui.graph.listed import LISTED, THINGS, Thing, ranked
from scriptorium.ui.icons import icon, shortened
from scriptorium.ui.platform import notches
from scriptorium.ui.theme import (F_LABEL, F_SMALL, F_UI, HOVER, LINE, MUTED, SURFACE_HI, TEXT, TEXT_DIM, Clickable,
                                  mix, ui_font, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.graph.adding import Adder

WAIT = 200                                              # thousandths of a second after a key before it's looked up
MOST = 80                                               # offered at a time
SHOWN_RECENT, SHOWN_NAMES = 3, 7
# what's typed may be one of these itself
AT_ONCE = ("passage", "meaning", "entry", "forms", "across", "card", "section", "quote")
FOR_CHOSEN = ("tocards", "quiz", "compare")             # offered first while something's chosen
ACTIONS_HINT = "Select things first, or connect them after"
LIT = mix(PANEL, HOVER, .8)


@dataclass
class Row:
    """A line of a list: something that can be chosen, or with `head` only the name of what's under it."""
    name: str
    about: str = ""
    right: str = ""
    color: str = ""
    icon: str = ""
    do: Callable[[], object] | None = None
    head: bool = False
    more: bool = False                                  # is there another list beside it?
    column: int = 0                                     # where `about` begins, if they're all to begin at one place
    key: str = ""


class RowList(tk.Canvas):
    """A list to choose from with the mouse or the arrow keys. `on_over(row, its top)` is told which one is lit."""

    def __init__(self, parent, s: float, wide: int, most: int = 11, high: int = 30,
                 on_over: Callable[[Row, int], None] | None = None):
        self.s, self.wide, self.high, self.most, self.on_over = s, round(wide * s), round(high * s), most, on_over
        self.rows: list[Row] = []
        self.at, self.top = -1, 0
        super().__init__(parent, bg=PANEL, highlightthickness=0, bd=0, width=self.wide, height=self.high, takefocus=1)
        self.f_name, self.f_about = tkfont.Font(self, font=F_UI), tkfont.Font(self, font=F_SMALL)
        self.bind("<Motion>", lambda e: self.over(e.y))
        self.bind("<ButtonRelease-1>", lambda e: (self.over(e.y), self.go(), "break")[2])
        self.bind("<MouseWheel>", self._wheel)

    def show(self, rows: list[Row], at: int | None = None):
        """Show these, with the first that can be chosen lit."""
        self.rows, self.top = rows, 0
        self.at = next((n for n, r in enumerate(rows) if not r.head), -1) if at is None else at
        self.config(height=max(1, sum(self._height(r) for r in rows[:self.most])))
        self.draw()

    def _height(self, r: Row) -> int:
        return round(self.high * .86) if r.head else self.high

    def draw(self):
        """Draw those there's room for."""
        self.delete("all")
        y = 0
        for n in range(self.top, min(len(self.rows), self.top + self.most)):
            high = self._height(self.rows[n])
            self._draw(self.rows[n], y, high, n == self.at)
            y += high
        if len(self.rows) > self.most:                  # how far down it is
            whole = int(self.cget("height"))
            part = max(round(16 * self.s), whole * self.most / len(self.rows))
            y = (whole - part) * self.top / (len(self.rows) - self.most)
            self.create_rectangle(self.wide - round(4 * self.s), y, self.wide - 1, y + part, fill=EDGE, outline="")

    def _draw(self, r: Row, y: int, high: int, lit: bool):
        s, middle, x, right = self.s, y + high / 2, round(12 * self.s), self.wide - round(12 * self.s)
        if r.head:
            self.create_text(x, middle + round(3 * s), text=r.name, anchor="w", font=ui_semibold(8), fill=r.color or MUTED)
            return
        if lit:
            self.create_rectangle(0, y, self.wide, y + high, fill=LIT, outline="")
        pic = icon(self, r.icon, round(17 * s), r.color) if r.icon else None
        if pic is not None:
            self.create_image(x + round(8 * s), middle, image=pic)
            x += round(27 * s)
        elif r.color:
            self.create_rectangle(x - round(4 * s), y + round(7 * s), x - round(s), y + high - round(7 * s), fill=r.color,
                                  outline="")
            x += round(7 * s)
        if r.more:
            arrow = icon(self, "right", round(13 * s), MUTED, 2.2)
            if arrow is not None:
                self.create_image(right - round(4 * s), middle, image=arrow)
            else:
                self.create_text(right, middle, text="›", anchor="e", font=F_UI, fill=MUTED)
            right -= round(20 * s)
        if r.right:
            self.create_text(right, middle, text=r.right, anchor="e", font=F_SMALL, fill=MUTED)
            right -= self.f_about.measure(r.right) + round(12 * s)
        name = shortened(self.f_name, r.name, right - x)
        self.create_text(x, middle, text=name, anchor="w", font=F_UI, fill=TEXT)
        x = max(x + self.f_name.measure(name) + round(12 * s), round(r.column * s))
        if r.about and right - x > 40 * s:
            self.create_text(x, middle, text=shortened(self.f_about, r.about, right - x), anchor="w", font=F_SMALL, fill=MUTED)

    # ------------------------------------------------------------ choosing
    def over(self, y: int):
        """The pointer is over this place: light what's there."""
        at = 0
        for n in range(self.top, min(len(self.rows), self.top + self.most)):
            high = self._height(self.rows[n])
            if at <= y < at + high:
                if not self.rows[n].head and n != self.at:
                    self.light(n)
                return
            at += high

    def light(self, n: int):
        """Light one, by its number, and have it in view."""
        self.at = n
        self.top = min(max(self.top, n - self.most + 1), n)
        if self.top == 1 and self.rows[0].head:
            self.top = 0
        self.draw()
        if self.on_over is not None:
            self.on_over(self.rows[n], sum(self._height(r) for r in self.rows[self.top:n]))

    def step(self, by: int) -> str:
        """Go to the next one, or the one before."""
        n = self.at + by
        while 0 <= n < len(self.rows) and self.rows[n].head:
            n += by
        if 0 <= n < len(self.rows):
            self.light(n)
        return "break"

    def go(self):
        """Do what the one that's lit does."""
        if 0 <= self.at < len(self.rows) and self.rows[self.at].do is not None:
            self.rows[self.at].do()

    def _wheel(self, e) -> str:
        if len(self.rows) > self.most:
            self.top = max(0, min(len(self.rows) - self.most, self.top - 2 * int(notches(e))))
            self.draw()
        return "break"


class Menu:
    """What the menus have in common. `panels` are the frames it's made of, on the window; `at` and `connect` say where what's
    chosen goes, as Adder.open() has them."""

    def __init__(self, adder: Adder, at, connect, spot: tuple[int, int] | None):
        self.adder, self.pane, self.at, self.connect, self.spot = adder, adder.pane, at, connect, spot
        self.top, self.s = adder.pane.mgr.top, adder.pane.s
        self.panels: list[tk.Frame] = []

    def panel(self, **more) -> tk.Frame:
        """Another frame of it."""
        f = tk.Frame(self.top, bg=PANEL, highlightthickness=1, highlightbackground=EDGE, **more)
        self.panels.append(f)
        return f

    def place(self, f: tk.Frame, x: float, y: float):
        """Put a panel there, or as near as it's wholly in the window."""
        f.update_idletasks()
        room = round(8 * self.s)
        f.place(x=round(max(room, min(x, self.top.winfo_width() - f.winfo_reqwidth() - room))),
                y=round(max(room, min(y, self.top.winfo_height() - f.winfo_reqheight() - room))))
        f.lift()

    def listen(self, w: tk.Misc, rows: RowList):
        """Have the arrow keys go through a list while the keyboard is in this widget."""
        for key, do in (("<Down>", lambda e: rows.step(1)), ("<Up>", lambda e: rows.step(-1)),
                        ("<Return>", lambda e: (rows.go(), "break")[1]), ("<Escape>", lambda e: (self.leave(), "break")[1])):
            w.bind(key, do)
        w.bind("<FocusOut>", lambda e: w.after_idle(self._gone_from))

    def has(self, w: object) -> bool:
        """Whether a widget is one of the menu's."""
        return any(str(w) == str(f) or str(w).startswith(f"{f}.") for f in self.panels)

    def _gone_from(self):
        """The keyboard is somewhere else: if that's in this window, the menu isn't wanted any more."""
        if self.adder.menu is self:
            try:
                now = self.top.focus_displayof()
            except KeyError:                            # (a drop-down list of Tk's own)
                return
            if now is not None and not self.has(now):
                self.adder.close()

    def leave(self):
        """Close it, and go back to the graph."""
        self.adder.close()
        self.pane.board.c.focus_set()

    def away(self):
        """Take it off the window."""
        for f in self.panels:
            f.destroy()
        self.panels = []

    def row(self, t: Thing, icons: bool = True, where: bool = False, column: int = 0) -> Row:
        """A thing as a row of a list."""
        return Row(t.name, t.about, LISTED[t.category][0] if where else "", CATEGORY_COLORS[t.category],
                   t.icon if icons else "",
                   lambda: self.adder.put(t.kind, self.at, self.connect, self.spot), column=column)

    def its(self, category: str) -> list[Thing]:
        """What there is of a category that can go where it's to go."""
        return [t for t in LISTED[category][2] if t.kind != "frame" or self.connect is None]


class SearchMenu(Menu):
    """A box to type in, and what goes with that under it. `asked` is the kind of which one has to be chosen: then what's typed
    says which. `waiting` is whether what there is of it is still being worked out."""
    WIDE = 520

    def __init__(self, adder: Adder, at=None, connect=None, spot=None):
        super().__init__(adder, at, connect, spot)
        s = self.s
        self.asked: Thing | None = None
        self.waiting = False
        self._job = None
        f = self.f = self.panel()
        head = self.head = tk.Frame(f, bg=PANEL)
        head.pack(fill="x", padx=round(10 * s), pady=(round(9 * s), round(7 * s)))
        self.pic = tk.Label(head, bg=PANEL)
        self._picture("find", MUTED)
        self.what = tk.Label(head, fg=TEXT, font=F_LABEL, padx=round(8 * s), pady=round(2 * s))
        self.box = tk.Entry(head, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0, font=ui_font(13),
                            highlightthickness=0)
        self.box.pack(side="left", fill="x", expand=True)
        self.hint = tk.Label(self.box, bg=PANEL, fg=MUTED, font=ui_font(11), text="Add anything: a node, a word, a line…",
                             cursor="xterm")
        self.hint.bind("<ButtonPress-1>", lambda e: self.box.focus_set())
        tk.Frame(f, bg=LINE, height=1).pack(fill="x")
        self.list = RowList(f, s, min(self.WIDE, round(self.top.winfo_width() / s) - 24))
        self.list.pack(pady=round(4 * s))
        self.said = tk.Label(f, bg=PANEL, fg=MUTED, font=F_SMALL, anchor="w", padx=round(14 * s), pady=round(6 * s))
        tk.Frame(f, bg=LINE, height=1).pack(fill="x")
        self.foot = tk.Label(f, bg=PANEL, fg=MUTED, font=ui_font(8), anchor="w", padx=round(12 * s), pady=round(5 * s),
                             text="↑ ↓  choose      Enter  put it on the graph      Esc  close")
        self.foot.pack(fill="x")
        self.listen(self.box, self.list)
        self.box.bind("<KeyRelease>", self._typed)
        self.box.bind("<Shift-Return>", lambda e: (self._stay(), "break")[1])
        self.look()
        self.spot = spot or adder.spot((self.pane.board.c.winfo_width() - round(self.WIDE * s)) // 2, round(60 * s))
        self.place(f, *self.spot)
        self.box.focus_set()

    def _picture(self, name: str, color: str):
        pic = icon(self.top, name, round(18 * self.s), color)
        if pic is not None:
            self.pic.config(image=pic)
            self.pic.pack(side="left", padx=(round(2 * self.s), round(8 * self.s)))

    def ask(self, t: Thing):
        """What was chosen is a kind of thing: ask which."""
        self.asked, color = t, CATEGORY_COLORS[t.category]
        self._picture(t.icon, color)
        self.what.config(text=t.name, bg=mix(PANEL, color, .22))
        self.box.pack_forget()
        self.what.pack(side="left", padx=(0, round(9 * self.s)))
        self.box.pack(side="left", fill="x", expand=True)
        self.box.delete(0, "end")
        self.hint.config(text={"note": "The name of one of your notes",
                               "graph": "The name of one of your graphs"}.get(t.kind) or
                         KINDS[t.kind].what)
        self.foot.config(text="Enter  put it on the graph      Shift+Enter  and stay for another      Esc  close")
        self.look()
        self.box.focus_set()

    def _typed(self, e):
        if e.keysym in ("Up", "Down", "Return", "Escape", "Shift_L", "Shift_R"):
            return
        if self._job is not None:
            self.box.after_cancel(self._job)
        self._job = self.box.after(WAIT, self.look)
        if self.asked is None:                          # (the names can be shown at once)
            self._show(self._named(self.box.get()))
        self._hint()

    def _hint(self):
        if self.box.get():
            self.hint.place_forget()
        else:
            self.hint.place(x=round(3 * self.s), rely=.5, anchor="w")

    def look(self):
        """Show what goes with what's typed."""
        if self._job is not None:
            self.box.after_cancel(self._job)
            self._job = None
        text = self.box.get()
        self._hint()
        if self.asked is not None:
            its, said = self._which(self.asked, text)
            self.waiting = said == "Looking…"
        else:
            its = self._named(text) if text.strip() else self._all()
            its += self._at_once(text.strip()) if len(text.strip()) > 1 else []
            said = "" if its else "Nothing goes by that name."
        self._show(its, said)

    def _show(self, its: list[Row], said: str = ""):
        self.list.show(its)
        self.said.config(text=said)
        if its:
            self.said.pack_forget()
            self.list.pack(pady=round(4 * self.s), after=self.f.winfo_children()[1])
        elif said:
            self.list.pack_forget()
            self.said.pack(fill="x", after=self.f.winfo_children()[1])
        if self.spot is not None and self.f.winfo_manager():    # (it's higher now, perhaps)
            self.place(self.f, *self.spot)

    # ------------------------------------------------------------ what's listed
    def _all(self) -> list[Row]:
        """Nothing is typed yet: what was used last, and then everything."""
        out = []
        if self.pane.board.chosen and self.connect is None:
            out += [Row("FOR WHAT'S SELECTED", head=True, color=CATEGORY_COLORS["actions"])]
            out += [self.row(THINGS[k], where=True) for k in FOR_CHOSEN]
        recent = [t for t in self.adder.recent if t.kind != "frame" or self.connect is None][:SHOWN_RECENT]
        if recent:
            out += [Row("RECENT", head=True), *(self.row(t, where=True) for t in recent)]
        for key, (name, _, _) in LISTED.items():
            out += [Row(name.upper(), head=True, color=CATEGORY_COLORS[key]), *(self.row(t) for t in self.its(key))]
        return out

    def _named(self, text: str) -> list[Row]:
        its = [t for t in ranked(text) if t.kind != "frame" or self.connect is None]
        return [self.row(t, where=True) for t in its[:SHOWN_NAMES]]

    def _at_once(self, text: str) -> list[Row]:
        """What's typed may be the thing itself: some lines, a word, one of your notes."""
        its = [self._note(*x, "note", True) for x in self.adder.notes(text, most=3)]
        for kind in AT_ONCE:
            t = THINGS[kind]
            for o in self.adder.offers(kind, text, 2 if kind in ("card", "quote") else 1)[0]:
                its.append(self._offer(t, o, True))
        return [Row(f"“{text}”", head=True), *its] if its else []

    def _offer(self, t: Thing, o, where: bool = False) -> Row:
        return Row(" ".join(o.name.split()), " ".join(o.about.split()), t.name if where else "", CATEGORY_COLORS[t.category],
                   t.icon if where else "", lambda: self.adder.put_it(t.kind, o.of, self.at, self.connect))

    def _note(self, path: str, name: str, folder: str, kind: str, where: bool = False) -> Row:
        return Row(name, folder, THINGS[kind].name if where else "", CATEGORY_COLORS["basics"], kind if where else "",
                   lambda: self.adder.put_it(kind, path, self.at, self.connect))

    def _which(self, t: Thing, text: str) -> tuple[list[Row], str]:
        """The ones of a kind there are."""
        if t.kind in ("note", "graph"):
            its = [self._note(*x, t.kind) for x in self.adder.notes(text.strip(), t.kind == "graph")]
            if t.kind == "note" and not text.strip():
                its.insert(0, Row("A new note", "in this graph's folder", "", CATEGORY_COLORS["basics"], "add",
                                  lambda: self.adder.put_it("note", "", self.at, self.connect)))
            return its, "" if its else "None has that in its name." if text.strip() else "You have no other graph yet."
        offers, said = self.adder.offers(t.kind, text, MOST)
        return [self._offer(t, o) for o in offers], said

    def _stay(self):
        """Put it on the graph, and have the menu stay for another."""
        r = self.list.rows[self.list.at] if 0 <= self.list.at < len(self.list.rows) else None
        if self.asked is None or r is None or r.icon == "add":
            self.list.go()
            return
        kind, n = self.asked.kind, self.list.at
        if kind in ("note", "graph"):
            of: object = self.adder.notes(self.box.get().strip(),
                                          kind == "graph")[n - (kind == "note" and not self.box.get().strip())][0]
        else:
            of = self.adder.offers(kind, self.box.get(), MOST)[0][n].of
        self.adder.put_it(kind, of, self.at, self.connect, stay=True)
        self.at = self.connect = None                   # (the next finds a place of its own)
        self.foot.config(text=f"{r.name[:44]}: it's on the graph.")
        self.box.focus_set()
        self.box.select_range(0, "end")

    def away(self):
        if self._job is not None:
            self.box.after_cancel(self._job)
            self._job = None
        super().away()


class CategoryList(Menu):
    """One category's things, under the button that has its name. `on_side(-1 or 1)` goes to the category beside it."""

    def __init__(self, adder: Adder, category: str, spot: tuple[int, int], on_side: Callable[[int], None] | None = None,
                 on_away: Callable[[], None] | None = None):
        super().__init__(adder, None, None, spot)
        self.category, self.on_away = category, on_away
        f = self.panel()
        self.list = RowList(f, self.s, 430, 14, 29)
        self.list.pack(pady=round(5 * self.s))
        self.list.show(listed(self, category))
        self.listen(self.list, self.list)
        for key, by in (("<Left>", -1), ("<Right>", 1)):
            self.list.bind(key, lambda e, by=by: on_side(by) if on_side is not None else None)
        self.place(f, *spot)
        self.list.focus_set()

    def away(self):
        super().away()
        if self.on_away is not None:
            self.on_away()


def listed(menu: Menu, category: str) -> list[Row]:
    """What there is of a category, as rows with what each is beside its name."""
    head = [Row(ACTIONS_HINT.upper(), head=True)] if category == "actions" and not menu.pane.board.chosen else []
    return head + [menu.row(t, icons=False, column=150) for t in menu.its(category)]


class CategoryMenu(Menu):
    """The categories, and beside the one that's lit what there is of it. Typing goes over to the search."""

    def __init__(self, adder: Adder, at=None, connect=None, spot=None):
        super().__init__(adder, at, connect, spot)
        s = self.s
        f = self.f = self.panel()
        look_for = tk.Label(f, text="Type to search", bg=SURFACE_HI, fg=MUTED, font=F_SMALL, anchor="w", padx=round(8 * s),
                            pady=round(4 * s), cursor="xterm")
        look_for.pack(fill="x", padx=round(8 * s), pady=round(8 * s))
        look_for.bind("<ButtonRelease-1>", lambda e: self._search(""))
        self.list = RowList(f, s, 180, on_over=lambda r, y: self._beside(r, y))
        self.list.pack(pady=(0, round(5 * s)))
        self.list.show([Row(name, color=CATEGORY_COLORS[key], icon=key, more=True, key=key, do=self._into)
                        for key, (name, _, _) in LISTED.items()])
        self.side: tk.Frame | None = None
        self.sub: RowList | None = None
        self.listen(self.list, self.list)
        self.list.bind("<Right>", lambda e: (self._into(), "break")[1])
        self.list.bind("<Key>", self._key)
        x, y = spot or adder.spot(self.pane.board.c.winfo_width() // 2 - round(300 * s), round(60 * s))
        # (there has to be room for the list beside it)
        self.place(f, min(x, self.top.winfo_width() - round(630 * s)), y)
        self._beside(self.list.rows[0], 0)
        self.list.focus_set()

    def _beside(self, r: Row, y: int):
        """Show what there is of the category that's lit."""
        if self.side is not None:
            self.panels.remove(self.side)
            self.side.destroy()
        f = self.side = self.panel()
        self.sub = RowList(f, self.s, 430, 14, 29)
        self.sub.pack(pady=round(5 * self.s))
        self.sub.show(listed(self, r.key), -1)
        self.listen(self.sub, self.sub)
        self.sub.bind("<Left>", lambda e: (self.list.focus_set(), "break")[1])
        self.sub.bind("<Key>", self._key)
        self.f.update_idletasks()
        self.place(f, self.f.winfo_x() + self.f.winfo_reqwidth() - 1,
                   self.f.winfo_y() + self.list.winfo_y() + y - round(5 * self.s))

    def _into(self):
        """The keyboard goes to the list beside it."""
        if self.sub is not None:
            self.sub.focus_set()
            if self.sub.at < 0:
                self.sub.step(1)

    def _key(self, e):
        if e.char and e.char.isprintable() and e.char != " ":
            self._search(e.char)
            return "break"
        return None

    def _search(self, text: str):
        """It's being typed: search for that instead."""
        adder, at, connect, spot = self.adder, self.at, self.connect, (self.f.winfo_x(), self.f.winfo_y())
        adder.open("search", at, connect, spot)
        if isinstance(adder.menu, SearchMenu):
            adder.menu.box.insert(0, text)
            adder.menu.look()


class AllMenu(Menu):
    """Everything there is, side by side, and under it what the one with the pointer over it is."""
    COLUMNS = (("basics",), ("texts",), ("words",), ("grammar", "pages"), ("study", "mine"), ("actions",))
    MINE = 6                                            # of your own nodes: there may be any number (the search has them all)

    def __init__(self, adder: Adder, at=None, connect=None, spot=None):
        super().__init__(adder, at, connect, spot)
        s = self.s
        f = self.f = self.panel(padx=round(14 * s), pady=round(10 * s))
        self.buttons: dict[str, tk.Label] = {}
        self.order: list[list[str]] = []
        for n, keys in enumerate(self.COLUMNS):
            column = tk.Frame(f, bg=PANEL)
            column.grid(row=0, column=n, sticky="n", padx=(round(12 * s) if n else 0, 0))
            self.order.append([])
            for k, key in enumerate(keys):
                self._category(column, key, k > 0)
        tk.Frame(f, bg=LINE, height=1).grid(row=1, column=0, columnspan=len(self.COLUMNS), sticky="ew",
                                            pady=(round(9 * s), round(7 * s)))
        self.about = tk.Label(f, bg=PANEL, fg=MUTED, font=F_SMALL, anchor="w", text="Point at one to see what it is.")
        self.about.grid(row=2, column=0, columnspan=len(self.COLUMNS), sticky="ew")
        self.lit = ""
        for key, way in (("Up", (0, -1)), ("Down", (0, 1)), ("Left", (-1, 0)), ("Right", (1, 0))):
            f.bind(f"<{key}>", lambda e, way=way: self._step(*way))
        f.bind("<Return>", lambda e: self._go(self.lit) if self.lit else None)
        f.bind("<Escape>", lambda e: (self.leave(), "break")[1])
        f.bind("<FocusOut>", lambda e: f.after_idle(self._gone_from))
        f.update_idletasks()
        c = self.pane.board.c
        x, y = spot or adder.spot((c.winfo_width() - f.winfo_reqwidth()) // 2, (c.winfo_height() - f.winfo_reqheight()) // 2)
        self.place(f, x, y)
        f.focus_set()

    def _category(self, column: tk.Frame, key: str, under: bool):
        s, color = self.s, CATEGORY_COLORS[key]
        head = tk.Frame(column, bg=PANEL)
        head.pack(anchor="w", pady=(round(12 * s) if under else 0, round(4 * s)))
        pic = icon(self.top, key, round(16 * s), color)
        if pic is not None:
            tk.Label(head, bg=PANEL, image=pic).pack(side="left")
        tk.Label(head, text=LISTED[key][0], bg=PANEL, fg=color, font=F_LABEL).pack(side="left", padx=round(5 * s))
        its = self.its(key)
        for t in its if key != "mine" or len(its) <= self.MINE + 1 else [*its[:self.MINE], its[-1]]:
            name = t.name if len(t.name) < 26 else t.name[:24].rstrip() + "…"
            b = self.buttons[t.kind] = Clickable(column, text=name, bg=PANEL, fg=TEXT, font=F_UI, anchor="w",
                                                padx=round(5 * s),
                                                pady=round(3 * s), cursor="hand2")
            b.pack(fill="x")
            b.bind("<Enter>", lambda e, kind=t.kind: self.light(kind))
            b.bind("<ButtonRelease-1>", lambda e, kind=t.kind: self._go(kind))
            self.order[-1].append(t.kind)

    def light(self, kind: str):
        """Light one, and say what it is."""
        for k in (self.lit, kind):
            if k:
                self.buttons[k].config(bg=LIT if k == kind else PANEL)
        self.lit, t = kind, THINGS[kind]
        self.about.config(text=f"{t.name}:  {t.about[:1].lower() + t.about[1:]}.", fg=TEXT_DIM)

    def _step(self, across: int, down: int) -> str:
        if not self.lit:
            self.light(self.order[0][0])
            return "break"
        n = next(i for i, its in enumerate(self.order) if self.lit in its)
        k = self.order[n].index(self.lit) + down
        n = max(0, min(len(self.order) - 1, n + across))
        self.light(self.order[n][max(0, min(len(self.order[n]) - 1, k))])
        return "break"

    def _go(self, kind: str):
        self.adder.put(kind, self.at, self.connect, self.spot)


class WheelMenu(Menu):
    """The categories in a circle round the pointer; the one it's moved to has its list beside it."""
    FAR = 118

    def __init__(self, adder: Adder, at=None, connect=None, spot=None):
        super().__init__(adder, at, connect, spot)
        s, c = self.s, self.pane.board.c
        self.spokes: dict[str, tk.Frame] = {}
        self.side: tk.Frame | None = None
        self.sub: RowList | None = None
        self.lit = ""
        x, y = spot or adder.spot(c.winfo_width() // 2, c.winfo_height() // 2)
        left, up = adder.spot(0, 0)
        far = self.FAR * s
        # (all of it on the graph, even if the pointer's at its side)
        x = max(left + 1.9 * far, min(x, left + c.winfo_width() - 1.9 * far)) if c.winfo_width() > 3.8 * far else x
        y = max(up + 1.3 * far, min(y, up + c.winfo_height() - 1.3 * far)) if c.winfo_height() > 2.6 * far else y
        self.middle = x, y
        ox, oy = self.pane.board.camera.origin
        self._on = x - left + ox, y - up + oy           # the same place on the canvas
        r = 20 * s
        c.create_oval(self._on[0] - r, self._on[1] - r, self._on[0] + r, self._on[1] + r, fill=PANEL, outline=EDGE,
                      width=max(1, 2 * s),
                      tags=("over", "wheel"))
        pic = icon(c, "add", round(17 * s), TEXT)
        if pic is not None:
            c.create_image(*self._on, image=pic, tags=("over", "wheel"))
        for n, key in enumerate(LISTED):
            turn = 2 * math.pi * n / len(LISTED) - math.pi / 2
            self._spoke(key, x + 1.18 * far * math.cos(turn), y + far * math.sin(turn), math.cos(turn))
        keys = list(LISTED)
        first = self.spokes[keys[0]]
        for key, by in (("<Right>", 1), ("<Down>", 1), ("<Left>", -1), ("<Up>", -1)):
            first.bind(key, lambda e,
                       by=by: (self.light(keys[(keys.index(self.lit or keys[-1 if by > 0 else 0]) + by) % len(keys)]),
                                              "break")[1])
        first.bind("<Return>", lambda e: (self.sub.focus_set(), self.sub.step(1),
                                          "break")[2] if self.sub is not None else None)
        first.bind("<Escape>", lambda e: (self.leave(), "break")[1])
        first.bind("<FocusOut>", lambda e: first.after_idle(self._gone_from))
        first.focus_set()

    def _spoke(self, key: str, x: float, y: float, side: float):
        s, color = self.s, CATEGORY_COLORS[key]
        f = self.spokes[key] = self.panel(padx=round(9 * s), pady=round(6 * s), cursor="hand2")
        pic = icon(self.top, key, round(18 * s), color)
        its = [f]
        if pic is not None:
            its.append(tk.Label(f, bg=PANEL, image=pic))
            its[-1].pack(side="left", padx=(0, round(6 * s)))
        its.append(tk.Label(f, text=LISTED[key][0], bg=PANEL, fg=TEXT, font=F_LABEL))
        its[-1].pack(side="left")
        for w in its:
            w.bind("<Enter>", lambda e: self.light(key))
            w.bind("<ButtonRelease-1>", lambda e: self.light(key))
        f.update_idletasks()
        wide, high = f.winfo_reqwidth(), f.winfo_reqheight()
        self.place(f, x - wide / 2 if abs(side) < .3 else x - 20 * s if side > 0 else x - wide + 20 * s, y - high / 2)

    def light(self, key: str):
        """Show what there is of one of them."""
        if key == self.lit:
            return
        s, c, color = self.s, self.pane.board.c, CATEGORY_COLORS[key]
        for k, f in self.spokes.items():
            bg = mix(PANEL, color, .28) if k == key else PANEL
            f.config(bg=bg, highlightbackground=color if k == key else EDGE)
            for w in f.winfo_children():
                w.config(bg=bg)
        self.lit, f = key, self.spokes[key]
        x, y = f.winfo_x() + f.winfo_reqwidth() / 2, f.winfo_y() + f.winfo_reqheight() / 2
        c.delete("spoke")
        c.create_line(*self._on, self._on[0] + x - self.middle[0], self._on[1] + y - self.middle[1], fill=color,
                      width=max(1, 3 * s),
                      tags=("over", "wheel", "spoke"))
        c.tag_lower("spoke", "wheel")
        if self.side is not None:
            self.panels.remove(self.side)
            self.side.destroy()
        side = self.side = self.panel()
        self.sub = RowList(side, s, 180, 14, 28)
        self.sub.pack(pady=round(4 * s))
        self.sub.show([self.row(t, icons=False) for t in self.its(key)], -1)
        for r in self.sub.rows:                         # (what each is would make it too wide)
            r.about = ""
        self.sub.draw()
        self.listen(self.sub, self.sub)
        side.update_idletasks()
        on_right = x >= self.middle[0] - 2
        self.place(side, f.winfo_x() + f.winfo_reqwidth() + 6 * s if on_right else f.winfo_x() - side.winfo_reqwidth() - 6 * s,
                   y - side.winfo_reqheight() / 2)

    def away(self):
        self.pane.board.c.delete("wheel")
        super().away()
