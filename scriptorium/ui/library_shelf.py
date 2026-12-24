"""What the Library page's two lists have in common, the texts (library_list.py) and the saved quotes
(library_quotes.py): things in the categories and the order you put them, which can be sorted by a column,
folded, and dragged to another place."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from scriptorium.ui import keys
from scriptorium.ui.library_categories import CategoryMenu
from scriptorium.ui.library_drag import RowDrag
from scriptorium.ui.platform import bind_right_click
from scriptorium.ui.theme import ON_ACCENT, SURFACE_HI, TEXT, ui_semibold

DROP_BG = "#4A3F86"               # a category something is being dragged onto


def panel_width(page: int, s: float) -> int:
    """How wide the panel beside a list is, on a page this wide: narrower in a narrow window, to leave the list room."""
    return min(int(440 * s), max(int(330 * s), int(page * 0.4)))


def nudges() -> str:
    """How the one that's picked is moved with the keyboard, for a sentence: " (Alt+↑ and Alt+↓ move the one picked)"."""
    its = [k for k in (keys.said("list.up"), keys.said("list.down")) if k]
    return f" ({' and '.join(its)} move{'s' * (len(its) == 1)} the one picked)" if its else ""


class ShelfList:
    """A list of what's on a Shelf (texts/shelf.py): its rows, sorting, folding, and putting things in their
    place. A row is an item, by its id, or a category, as "cat:<id>" ("cat:0" is "Not in a category").

    What's made from this names its columns below, and gives each item its row and its place when sorted.
    Its `page` has the row chosen (`selected`), the panel that shows it (`details`), and the button back
    from a sorted column to your order (`order_btn`)."""
    # (a name for it, its heading, how wide, whether it takes the room left over, whether it's numbers)
    COLUMNS: tuple[tuple[str, str, int, bool, bool], ...] = ()
    SPARE = ()                  # the columns left out when there isn't room for all, the first of them first,
    LAST = ()                   # and those left out only when there's next to no room, even with the others narrow
    LEAST: dict[str, int] = {}  # how narrow the others can get then; the one that takes the room left over needs its
    #                             own, or the rest leave it nothing. Without it the widths stay as they are.
    NAME = SUMMARY = ""         # the columns a category's name and what's in it go in
    FROM_A = ()                 # the columns sorted from A first; the rest start with the highest
    ONE, MANY = "", ""          # what an item is called, and several
    EXAMPLES = ""               # names a category might have
    KEPT = ""                   # what happens to items whose category is deleted
    EMPTY = ""                  # what an empty category says

    def __init__(self, page, wrap: tk.Frame, shelf):
        self.page, self.app, self.shelf = page, page.app, shelf
        s = self.s = page.s
        self.sort, self.sort_desc = "custom", False     # "custom": your order; else a column
        # categories nest: a category's fold arrow is indented this far for each category it's in
        self.indent = int(16 * s)
        ttk.Style().configure("Library.Treeview", indent=self.indent)
        t = self.tree = ttk.Treeview(wrap, columns=[c[0] for c in self.COLUMNS], show="headings",
                                     selectmode="browse", style="Library.Treeview")
        t.column("#0", width=int(30 * s), minwidth=int(30 * s), stretch=False)   # fold arrows of categories
        for key, title, width, stretch, numbers in self.COLUMNS:
            side = "e" if numbers else "w"
            t.heading(key, text=title, anchor=side, command=lambda k=key: self.sort_by(k))
            t.column(key, width=int(width * s), stretch=stretch, anchor=side)
        t.tag_configure("cat", background=SURFACE_HI, foreground=TEXT, font=ui_semibold(10))
        t.tag_configure("drop", background=DROP_BG, foreground=ON_ACCENT, font=ui_semibold(10))
        self.tree_col = False              # is the fold-arrow column showing (only with categories)
        self._arrows_w = 0                  # and how wide it is (wider for categories in categories)
        self._fitted = None                 # what the columns were last made to fit: the list's width, and so on
        self.drag, self.categories = RowDrag(self), CategoryMenu(self)
        t.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=t.yview)
        sb.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=sb.set)
        t.bind("<<TreeviewSelect>>", lambda e: self._selected())
        t.bind("<Double-1>", self._double)
        t.bind("<Return>", lambda e: self.open())
        t.bind("<ButtonPress-1>", self.drag.press)
        t.bind("<B1-Motion>", self.drag.motion)
        t.bind("<ButtonRelease-1>", self.drag.release)
        bind_right_click(t, self.categories.menu)
        keys.bind(t, "list.up", lambda e: self.nudge(-1))
        keys.bind(t, "list.down", lambda e: self.nudge(1))
        t.bind("<Configure>", lambda e: self.fit(), add=True)
        t.bind("<<TreeviewOpen>>", lambda e: self._folded(False))
        t.bind("<<TreeviewClose>>", lambda e: self._folded(True))

    # ---- what each list says for itself
    @property
    def items(self) -> dict:
        """What's shown just now, by id: all there is, or what the page's filters leave."""
        raise NotImplementedError

    @property
    def narrowed(self) -> bool:
        """Whether something is being looked for: then categories with nothing of it in them are left out, and
        the rest are shown open."""
        return False

    def row(self, item: str, indent: int | None = None) -> tuple:
        """An item's row: what goes in each column. `indent` is how many places in it starts (see spaces())."""
        raise NotImplementedError

    def sort_value(self, item: str):
        """What an item is sorted by, for the column in `sort`."""
        raise NotImplementedError

    def default_key(self):
        """What the shelf sorts items by that you haven't placed (the key of Shelf.layout)."""
        return None

    def cat_summary(self, members, subs: int = 0) -> str:
        """What's shown beside a category's name: what's in it, or how many categories (`subs`) if that's all."""
        n = len(members)
        if n:
            return f"{n} {self.ONE if n == 1 else self.MANY}"
        return f"{subs} categor{'y' if subs == 1 else 'ies'}, no {self.MANY} yet" if subs else self.EMPTY

    def open(self):
        """What a double click or Enter does with the row chosen."""
        raise NotImplementedError

    def add_to_menu(self, m, item: str):
        """Put what can be done with an item at the top of its right-click menu."""

    def add_to_menu_end(self, m, item: str):
        """Put what can be done with an item at the bottom of its right-click menu."""

    # ---- rows and sorting
    def spaces(self, item: str, indent: int | None = None) -> str:
        """What an item's row starts with, so that it's as far in as the name of the category it's in (and one
        that comes after a category inside the same one doesn't look as if it's in that category). Without
        `indent`, it's found from where the row is."""
        if indent is None:
            indent = max(0, self.depth(item) - 1) if self.tree.exists(item) else 0
        return getattr(self, "_padstr", " ") * indent

    def sort_by(self, key):
        """Sort by this column, or the other way round if it's sorted by it already. Names start from A,
        numbers from the highest."""
        if self.sort == key:
            self.sort_desc = not self.sort_desc
        else:
            self.sort, self.sort_desc = key, key not in self.FROM_A
        self._headings()
        self.fill()

    def your_order(self):
        """Go back from a column's order to the one you've put things in."""
        self.sort, self.sort_desc = "custom", False
        self._headings()
        self.fill()

    def _headings(self):
        """An arrow on the column it's sorted by, and the way back to your order."""
        for key, title, *_ in self.COLUMNS:
            arrow = (" ▼" if self.sort_desc else " ▲") if key == self.sort else ""
            self.tree.heading(key, text=title + arrow)
        self.fit()
        if self.sort == "custom":
            self.page.order_btn.pack_forget()
        elif not self.page.order_btn.winfo_ismapped():
            self.page.order_btn.pack(side="right", padx=(0, 8))
        self.page.sub.fit()

    def _arranged(self, lay, key) -> list[str]:
        """What's listed in one place of layout() and shown here: in your order, or sorted
        by a column (its categories first, in your order)."""
        items = [i for i in lay.get(key, []) if i.startswith("cat:") or i in self.items]
        if self.sort == "custom":
            return items
        things = sorted((i for i in items if not i.startswith("cat:")), key=self.sort_value, reverse=self.sort_desc)
        return [i for i in items if i.startswith("cat:")] + things

    def fill(self):
        """Fill the list again from the shelf, with the same row chosen."""
        t = self.tree
        t.delete(*t.get_children())
        lib, narrowed = self.shelf, self.narrowed
        lay = lib.layout(self.default_key())
        cats = lib.categories()
        depth = 0
        if cats:
            # categories in categories, and items, each where you put it; a category
            # holding only what's filtered out (texts in the other language) is left out
            tally: dict[str, tuple[int, int]] = {}

            def count(key):
                """(items shown, items filtered out) in a category, all the way down."""
                shown = other = 0
                for i in lay.get(key, []):
                    if i.startswith("cat:"):
                        a, b = count(i)
                        shown, other = shown + a, other + b
                    elif i in self.items:
                        shown += 1
                    else:
                        other += 1
                tally[key] = (shown, other)
                return shown, other

            for i in lay.get("", []):
                if i != "cat:0":
                    count(i)
            named = {f"cat:{c['id']}": c for c in cats}
            pad = self._padstr = self._pad()

            def add(parent_iid, key, d):
                nonlocal depth
                for i in self._arranged(lay, key):
                    if i == "cat:0":
                        loose = self._arranged(lay, "cat:0")
                        if loose:
                            t.insert("", "end", iid="cat:0", open=narrowed or not lib.collapsed_none(), tags=("cat",),
                                     values=self._cat_row("Not in a category", self.cat_summary(loose)))
                            for item in loose:
                                t.insert("cat:0", "end", iid=item, values=self.row(item, 0))
                    elif i.startswith("cat:"):
                        shown, other = tally.get(i, (0, 0))
                        if (other or narrowed) and not shown:
                            continue
                        depth = max(depth, d)
                        c = named[i]
                        t.insert(parent_iid, "end", iid=i, open=narrowed or not c["collapsed"], tags=("cat",),
                                 values=self._cat_row(pad * d + c["name"]))
                        add(i, i, d + 1)
                        t.set(i, self.SUMMARY, self.summary_of(i))
                    else:
                        t.insert(parent_iid, "end", iid=i, values=self.row(i, max(0, d - 1)))

            add("", "", 0)
        else:
            for item in self._arranged(lay, "cat:0"):
                t.insert("", "end", iid=item, values=self.row(item, 0))
        self._arrow_column(bool(cats), depth)
        sel = self.page.selected
        if sel and t.exists(sel):
            t.selection_set(sel)
            t.focus(sel)
            if self._unfolded(sel):                   # see() would unfold a folded category
                t.see(sel)
        else:
            shown = [i for i in self.visible() if i in self.items] or list(t.get_children())
            if shown:
                t.selection_set(shown[0])
            else:
                self.page.details.show(None)

    def _cat_row(self, name: str, summary: str = "") -> tuple:
        """A category's row: its name and what's in it, and nothing in the other columns."""
        return tuple({self.NAME: name, self.SUMMARY: summary}.get(c[0], "") for c in self.COLUMNS)

    def _pad(self) -> str:
        """Spaces that indent a category's name as far as its fold arrow is indented."""
        space = max(1, tkfont.Font(font=ui_semibold(10)).measure(" "))
        return " " * max(1, round(self.indent / space))

    def _arrow_column(self, on: bool, depth: int):
        """The fold-arrow column comes and goes with categories, and widens for categories
        inside categories; the column with the room left over makes room."""
        t = self.tree
        if on != self.tree_col:
            t.configure(show="tree headings" if on else "headings")
            self.tree_col = on
        want = int(30 * self.s) + self.indent * depth if on else 0
        if want != self._arrows_w:
            if on:
                t.column("#0", width=want, minwidth=want)
            room = next(c[0] for c in self.COLUMNS if c[3])
            width = int(t.column(room, "width")) - (want - self._arrows_w)
            t.column(room, width=max(int(120 * self.s), width))
            self._arrows_w = want
        self.fit()

    def fit(self):
        """Share the list's width out among its columns. When there isn't room for all of them, those in SPARE go one
        after another (but not the one it's sorted by), then the others narrow, as far as LEAST lets them, and then those
        in LAST go too. Done only when the width has changed, so a column you've dragged stays as you put it till
        then."""
        t, s = self.tree, self.s
        state = (t.winfo_width(), self._arrows_w, self.sort)
        if not self.LEAST or state[0] < 50 or state == self._fitted:     # (it isn't showing yet)
            return
        self._fitted = state
        room = next(c[0] for c in self.COLUMNS if c[3])
        wide = {c[0]: int(c[2] * s) for c in self.COLUMNS}
        least = {key: int(w * s) for key, w in self.LEAST.items()}
        space = state[0] - self._arrows_w
        shown = [c[0] for c in self.COLUMNS]

        def left() -> int:
            """What the columns shown leave for the one that takes the rest."""
            return space - sum(wide[k] for k in shown if k != room)

        for key in self.SPARE:
            if left() < least[room] and key != self.sort:
                shown.remove(key)
        for key in shown:
            if key != room and key in least and left() < least[room]:
                wide[key] = max(least[key], wide[key] - (least[room] - left()))
        for key in self.LAST:
            if left() < least[room] * 2 // 3 and key != self.sort:
                shown.remove(key)
        wide[room] = max(left(), int(40 * s))
        t.configure(displaycolumns=shown)
        for key in shown:
            t.column(key, width=wide[key])

    def visible(self, parent=""):
        """Rows not hidden in a folded category, top to bottom."""
        t = self.tree
        for i in t.get_children(parent):
            yield i
            if t.item(i, "open"):
                yield from self.visible(i)

    def below(self, iid):
        """Every row inside a category, folded or not."""
        for i in self.tree.get_children(iid):
            yield i
            yield from self.below(i)

    def _unfolded(self, iid) -> bool:
        """Is the row showing: every category it's in unfolded?"""
        t = self.tree
        p = t.parent(iid)
        while p:
            if not t.item(p, "open"):
                return False
            p = t.parent(p)
        return True

    def summary_of(self, gid) -> str:
        """What's in a category, all the way down, as its row says it."""
        rows = list(self.below(gid))
        subs = sum(1 for i in self.tree.get_children(gid) if i.startswith("cat:"))
        return self.cat_summary([i for i in rows if i in self.items], subs)

    @staticmethod
    def cat_id(iid) -> int | None:
        """The category a row stands for ("cat:3" is 3), or None for an item. "Not in a category" is 0."""
        return int(iid[4:]) if isinstance(iid, str) and iid.startswith("cat:") else None

    def fold(self, gid, close: bool):
        """Fold a category up, or with close=False unfold it, and remember that."""
        self.tree.item(gid, open=not close)
        self.shelf.set_collapsed(self.cat_id(gid), close)

    def _folded(self, close: bool):
        """A category folded with its arrow or the keyboard: remember it."""
        gid = self.tree.focus()
        if self.cat_id(gid) is not None:
            self.shelf.set_collapsed(self.cat_id(gid), close)

    def _double(self, e):
        row = self.tree.identify_row(e.y)
        if row and row.startswith("cat:"):
            self.fold(row, self.tree.item(row, "open"))    # each click folds or unfolds, fast or slow
            return "break"
        self.open()
        return "break"

    def container_of(self, iid) -> str:
        """Where a row is listed in Shelf.layout()."""
        p = self.tree.parent(iid)
        return p if p else ("" if self.tree_col else "cat:0")

    def fits(self, item, key) -> bool:
        """Can an item or category be listed there? Items go in categories (or in none),
        not among them at the top; Not in a category stays at the top."""
        if item == "cat:0":
            return key == ""
        if item.startswith("cat:"):
            return key == "" or (key != "cat:0" and self.shelf.can_move_category(
                self.cat_id(item), self.cat_id(key)))
        return key != "" or not self.tree_col

    def depth(self, iid) -> int:
        """How many categories a row is inside."""
        n, p = 0, self.tree.parent(iid)
        while p:
            n, p = n + 1, self.tree.parent(p)
        return n

    def _tree_iid(self, key) -> str | None:
        """The row that holds what's listed in `key` (see Shelf.layout)."""
        if key == "cat:0" and not self.tree_col:
            return ""
        return key if key == "" or self.tree.exists(key) else None

    def place(self, item, key, anchor=None, after=False):
        """Put an item or a category in `key` (see Shelf.layout), before or after `anchor`
        (None: last), and unfold where it went. Sorted by a column, placing it next to
        another keeps the order you see there, and the list goes back to your order."""
        lib, t = self.shelf, self.tree
        if not self.fits(item, key):
            return
        lay = lib.layout(self.default_key())
        if item.startswith("cat:") and item != "cat:0":
            cid, parent = self.cat_id(item), self.cat_id(key) if key else lib.NONE
            if parent != lib.category_parent(cid):
                name = self.cat_name(cid)
                same = lib.find_category(name, parent)
                if same is not None and same != cid:
                    where = f"in {self.cat_name(parent)}" if parent else "at the top level"
                    messagebox.showinfo("Move category", f"There's already a category called {name} {where}.",
                                        parent=self.page.mgr.top)
                    return
                lib.move_category(cid, parent)
        elif not item.startswith("cat:") and item not in lay.get(key, []):
            lib.set_category([item], self.cat_id(key))
        items = list(lay.get(key, []))
        if anchor is not None and self.sort != "custom":
            holder = self._tree_iid(key)
            shown = list(t.get_children(holder)) if holder is not None else []
            slots = [k for k, i in enumerate(items) if i in shown]
            for k, i in zip(slots, shown):
                items[k] = i
            self.sort = "custom"
            self._headings()
        if item in items:
            items.remove(item)
        if anchor is not None and anchor in items:
            items.insert(items.index(anchor) + (1 if after else 0), item)
        else:
            items.append(item)
        lib.arrange(items)
        if key == "cat:0":
            lib.set_collapsed(lib.NONE, False)
        elif key:
            self.unfold_to(self.cat_id(key))   # open it, so you can see it went there
        self.page.selected = item
        self.fill()

    def nudge(self, step: int, row=None):
        """Move a row (else the one picked) one place up (-1) or down (1), among what's with it."""
        t, sel = self.tree, row or self.page.selected
        if sel and t.exists(sel):
            sibs = list(t.get_children(t.parent(sel)))
            k = sibs.index(sel) + step
            if 0 <= k < len(sibs):
                self.place(sel, self.container_of(sel), sibs[k], after=step > 0)
        return "break"

    def unfold_to(self, cid: int):
        """Unfold a category and every category it's in, so what goes in it can be seen."""
        lib = self.shelf
        parents = {c["id"]: c["parent"] for c in lib.categories()}
        seen = set()
        while cid and cid in parents and cid not in seen:
            seen.add(cid)
            lib.set_collapsed(cid, False)
            cid = parents[cid]

    def cat_name(self, cid: int) -> str:
        """A category's name, or nothing if there's no such category."""
        return next((c["name"] for c in self.shelf.categories() if c["id"] == cid), "")

    def move_to(self, items, cid: int):
        """Put items last in a category (NONE: in none)."""
        for item in items:
            self.place(item, f"cat:{cid}")

    def move_category(self, cid: int, parent: int):
        """Put a category last inside another (NONE: at the top level)."""
        if self.shelf.can_move_category(cid, parent):
            self.place(f"cat:{cid}", self.shelf.container(parent))

    def show_item(self, item: str):
        """Choose an item, and have it in view, with the categories it's in unfolded."""
        t = self.tree
        if t.exists(item):
            t.selection_set(item)
            t.focus(item)
            t.see(item)

    def _selected(self):
        sel = self.tree.selection()
        self.page.details.show(sel[0] if sel else None)
