"""The right-click menu of the Library page's lists, and making, renaming and deleting categories."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox
from typing import TYPE_CHECKING

from scriptorium.ui import keys
from scriptorium.ui.dialogs import ask_text
from scriptorium.ui.theme import ACCENT_HI, F_SMALL, SURFACE, FlatButton, menu

if TYPE_CHECKING:
    from scriptorium.ui.library_shelf import ShelfList


class CategoryMenu:
    """What can be done to an item of a list (a text, or a saved quote) or to a category, from its menu."""

    def __init__(self, rows: ShelfList):
        self.list, self.tree, self.app = rows, rows.tree, rows.app

    def new_category(self, items=None, parent: int = 0):
        """Ask for a name and make a category, inside `parent` if it's given, with these items put in it. If
        there's one of that name there already, it's used."""
        lib = self.list.shelf
        if lib.db is None:
            messagebox.showinfo("New category", "Import some texts first.", parent=self.list.page.mgr.top)
            return
        prompt = (f"Name for the category (for example: {self.list.EXAMPLES}):" if not parent else
                  f"Name for the new category inside {self.list.cat_name(parent)}:")
        name = ask_text(self.app, self.list.page.mgr.top, "New category", prompt)
        if not name:
            return
        cid = lib.find_category(name, parent)
        if cid is None:
            cid = lib.add_category(name, parent)
        self.list.unfold_to(parent)
        if items:
            self.list.move_to(items, cid)
        else:
            self.list.page.selected = f"cat:{cid}"
            self.list.fill()

    def rename_category(self, cid: int):
        """Ask for a category's new name. One that another category beside it has is refused."""
        lib = self.list.shelf
        old = self.list.cat_name(cid)
        name = ask_text(self.app, self.list.page.mgr.top, "Rename category", "New name:", old)
        if not name or name == old:
            return
        parent = lib.category_parent(cid)
        other = lib.find_category(name, parent)
        if other is not None and other != cid:
            where = f" in {self.list.cat_name(parent)}" if parent else ""
            messagebox.showinfo("Rename category", f"There's already a category called {name}{where}.",
                                parent=self.list.page.mgr.top)
            return
        lib.rename_category(cid, name)
        self.list.fill()

    def delete_category(self, cid: int):
        """Delete a category. What's in it moves up to where the category was, and if there's anything in it,
        it asks first."""
        lib = self.list.shelf
        cats = lib.categories()
        name = self.list.cat_name(cid)
        parent = lib.category_parent(cid)
        n = sum(1 for c in lib.category_of().values() if c == cid)
        k = sum(1 for c in cats if c["parent"] == cid)
        things = f"{n} {self.list.ONE if n == 1 else self.list.MANY}"
        subs = f"{k} categor{'y' if k == 1 else 'ies'}"
        if parent:
            what = " and ".join(x for x in (n and things, k and subs) if x)
            then = f"Its {what} move{'s' if n + k == 1 else ''} up into {self.list.cat_name(parent)}."
        else:
            then = (f"Its {things} {self.list.KEPT}, just not in a category. " if n else "") + \
                   (f"The {subs} in it move{'s' if k == 1 else ''} to the top level." if k else "")
        if (n or k) and not messagebox.askyesno("Delete category", f"Delete the category {name}? {then.strip()}",
                                                parent=self.list.page.mgr.top):
            return
        lib.delete_category(cid)
        if self.list.page.selected == f"cat:{cid}":
            self.list.page.selected = f"cat:{parent}" if parent else None
        self.list.fill()

    def fold_all(self, close: bool):
        """Fold up every category, or unfold them."""
        for gid in list(self.list.below("")):
            if self.list.cat_id(gid) is not None:
                self.list.fold(gid, close)

    def menu(self, e):
        """Show the right-click menu for what's under the pointer: an item, a category, or neither."""
        t, lib = self.tree, self.list.shelf
        row = t.identify_row(e.y)
        m = menu(self.list.page.frame, ACCENT_HI)
        cats = lib.categories()
        tree = lib.category_tree()
        indent = "      "
        if row and not row.startswith("cat:"):
            t.selection_set(row)
            self.list.add_to_menu(m, row)
            m.add_separator()
            cur = lib.category_of().get(row)
            sub = menu(m, ACCENT_HI)
            for c, d in tree:
                sub.add_command(label=("✓  " if c["id"] == cur else "     ") + indent * d + c["name"],
                                command=lambda cid=c["id"]: self.list.move_to([row], cid))
            if tree:
                sub.add_separator()
            sub.add_command(label="New category…", command=lambda: self.new_category([row]))
            m.add_cascade(label="Move to category", menu=sub)
            if cur is not None and any(c["id"] == cur for c in cats):
                m.add_command(label="Take out of its category", command=lambda: self.list.move_to([row], lib.NONE))
            self._nudge_items(m, row)
            m.add_separator()
            self.list.add_to_menu_end(m, row)
        else:
            cid = self.list.cat_id(row) if row else None
            if cid:
                t.selection_set(row)
                m.add_command(label="Rename…", command=lambda: self.rename_category(cid))
                m.add_command(label="New category inside…", command=lambda: self.new_category(parent=cid))
                cur = lib.category_parent(cid)
                inner = lib.inside(cid)
                sub = menu(m, ACCENT_HI)
                sub.add_command(label=("✓  " if cur == lib.NONE else "     ") + "The top level",
                                command=lambda: self.list.move_category(cid, lib.NONE))
                sub.add_separator()
                for c, d in tree:
                    if c["id"] == cid or c["id"] in inner:
                        continue
                    sub.add_command(label=("✓  " if c["id"] == cur else "     ") + indent * d + c["name"],
                                    command=lambda p=c["id"]: self.list.move_category(cid, p))
                m.add_cascade(label="Move into", menu=sub)
                self._nudge_items(m, row)
                m.add_command(label="Delete category…", command=lambda: self.delete_category(cid))
                m.add_separator()
            elif row == "cat:0":
                t.selection_set(row)
                self._nudge_items(m, row)
                m.add_separator()
            m.add_command(label="New category…", command=lambda: self.new_category())
            if cats:
                m.add_command(label="Fold all", command=lambda: self.fold_all(True))
                m.add_command(label="Unfold all", command=lambda: self.fold_all(False))
        m.tk_popup(e.x_root, e.y_root)

    def _nudge_items(self, m, row):
        """Move up and Move down, for a row with something above or below it."""
        t = self.tree
        sibs = list(t.get_children(t.parent(row)))
        k = sibs.index(row)
        if k > 0:
            m.add_command(label="Move up", accelerator=keys.said("list.up"), command=lambda: self.list.nudge(-1, row))
        if k < len(sibs) - 1:
            m.add_command(label="Move down", accelerator=keys.said("list.down"), command=lambda: self.list.nudge(1, row))


class CategoryButtons(tk.Frame):
    """Rename…, New category inside… and Delete category…: shown under the details when a category is chosen."""

    def __init__(self, parent, page):
        super().__init__(parent, bg=SURFACE)

        def chosen() -> int:
            return page.list.cat_id(page.selected)

        rename = FlatButton(self, "Rename…", lambda: page.list.categories.rename_category(chosen()))
        new = FlatButton(self, "New category inside…", lambda: page.list.categories.new_category(parent=chosen()))
        delete = FlatButton(self, "Delete category…", lambda: page.list.categories.delete_category(chosen()),
                            kind="ghost", font=F_SMALL)
        self.columnconfigure(2, weight=1)
        rename.grid(row=0, column=0)
        new.grid(row=0, column=1, padx=(8, 0))
        delete.grid(row=0, column=2, sticky="e")

        def fit(e):
            """Put Delete category… under the others if there's no room beside them."""
            room = e.width >= rename.winfo_reqwidth() + 8 + new.winfo_reqwidth() + delete.winfo_reqwidth()
            delete.grid(row=0 if room else 1, column=2 if room else 0, columnspan=1 if room else 3,
                        sticky="e" if room else "w")

        self.bind("<Configure>", fit)
