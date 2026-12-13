"""Dragging a row of one of the Library page's lists: a text, a saved quote or a category."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from scriptorium.ui.theme import ACCENT_HI

if TYPE_CHECKING:
    from scriptorium.ui.library_shelf import ShelfList


class RowDrag:
    """A row being dragged: where it would go, and showing it."""

    def __init__(self, rows: ShelfList):
        self.list, self.tree, self.s = rows, rows.tree, rows.s
        self._drag: dict | None = None      # the item or category being dragged
        self._lit: str | None = None        # the category lit up under it
        self._line: tk.Frame | None = None  # the line that shows where it'd go

    def press(self, e):
        """The button went down on a row, which may be the start of a drag."""
        t = self.tree
        row = t.identify_row(e.y)
        self._drag = None
        if not row:
            return None
        if row.startswith("cat:") and "indicator" in t.identify_element(e.x, e.y):
            return None                     # the arrow folds it by itself
        # anything can be dragged: above or below another row to go there, or onto a
        # category to go in it; a category clicked without dragging folds or unfolds
        # when the button comes up
        self._drag = {"row": row, "x": e.x, "y": e.y, "on": False}
        return None

    def motion(self, e):
        """The pointer moved with the button down. A few pixels don't count as dragging; after that, show
        where the row would go, and scroll near the edges."""
        d, t = self._drag, self.tree
        if not d:
            return None
        if not d["on"]:
            if abs(e.y - d["y"]) < 6 and abs(e.x - d["x"]) < 6:
                return None
            d["on"] = True
            t.configure(cursor="hand2")
        if e.y < 24:                        # near the edges: scroll
            t.yview_scroll(-1, "units")
        elif e.y > t.winfo_height() - 24:
            t.yview_scroll(1, "units")
        self._show_drop(self._drop_at(d["row"], e.y))
        return "break"

    def release(self, e):
        """The button came up: put the row where it was shown to go, or if it wasn't dragged and is a
        category, fold or unfold it."""
        d, self._drag = self._drag, None
        if not d:
            return None
        t = self.tree
        if not d["on"]:
            if d["row"].startswith("cat:") and t.exists(d["row"]):
                self.list.fold(d["row"], t.item(d["row"], "open"))
            return None
        t.configure(cursor="")
        z = self._drop_at(d["row"], e.y)
        self._show_drop(None)
        if z:
            self.list.place(d["row"], z["key"], z["anchor"], z["after"])
        return "break"

    def _drop_at(self, item, y) -> dict | None:
        """Where a dragged row would go, let go of at y: {"key": where it's listed (see
        Shelf.layout), "anchor": the row it goes before or after (None: last), "after",
        and "line": (y, depth) of the line that shows where, or "into": the category it
        goes in}. On a category's row: its top quarter is above it, its bottom quarter
        below it (or first inside it, if it's open), the middle inside it."""
        t = self.tree
        row = t.identify_row(y)
        if not row:                         # below the last row
            rows = list(self.list.visible())
            bb = t.bbox(rows[-1]) if rows else None
            if not bb:
                return None
            if item.startswith("cat:"):     # a category: last at the top level
                return {"key": "", "anchor": None, "after": True, "line": (bb[1] + bb[3], 0)}
            row, frac = rows[-1], 1.0
        else:
            bb = t.bbox(row)
            if not bb:
                return None
            frac = (y - bb[1]) / max(1, bb[3])
        if row == item:
            return None
        key, depth = self.list.container_of(row), self.list.depth(row)
        before = {"key": key, "anchor": row, "after": False, "line": (bb[1], depth)}
        after = {"key": key, "anchor": row, "after": True, "line": (bb[1] + bb[3], depth)}
        if row.startswith("cat:"):
            into = {"key": row, "anchor": None, "after": True, "into": row}
            kids = t.get_children(row)
            if t.item(row, "open") and kids:
                after = {"key": row, "anchor": kids[0], "after": False, "line": (bb[1] + bb[3], depth + 1)}
            if self.list.container_of(item) == row:
                into = None                 # it's in there already
            zone = ([before, into] if frac < 0.25 else [after, into] if frac > 0.75 else
                    [into, before if frac < 0.5 else after])
        else:
            zone = [before if frac < 0.5 else after]
        for z in zone:
            if z and z["anchor"] != item and self.list.fits(item, z["key"]):
                return z
        return None

    def _show_drop(self, z):
        """Light up the category a dragged row would go in, or draw a line where it'd go."""
        t = self.tree
        lit = self._lit
        if lit and lit != (z or {}).get("into") and t.exists(lit):
            t.item(lit, tags=("cat",))
        self._lit = (z or {}).get("into")
        if self._lit:
            t.item(self._lit, tags=("drop",))
        line = self._line
        if line is None:
            line = self._line = tk.Frame(t, bg=ACCENT_HI, height=max(2, int(2 * self.s)))
        if z and z.get("line"):
            y, depth = z["line"]
            x = int(4 * self.s) + depth * self.list.indent if self.list.tree_col else 0
            h = max(2, int(2 * self.s))
            line.place(x=x, y=max(0, min(y - h // 2, t.winfo_height() - h)), width=max(10, t.winfo_width() - x),
                       height=h)
            line.lift()
        else:
            line.place_forget()
