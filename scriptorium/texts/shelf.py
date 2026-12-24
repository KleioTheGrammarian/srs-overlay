"""Things you keep in an order of your own, in categories that can hold categories (Greek > Poetry > Homer).

There are two on the Library page: the texts (library.py, in library.db) and the quotes you've saved from
them (quotes.py, in cards.db). Both are a Shelf, so both are put in order and in categories the same way."""
from __future__ import annotations

import re
import sqlite3

from scriptorium.lang.languages import sort_key


def natural_key(name: str):
    """Sort key that puts 'Year 2' before 'Year 10'."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, sort_key(p)) for p in re.split(r"(\d+)", name.lower()) if p]


class Shelf:
    """The categories and the order of a list of items, whatever they are. Each item has an id (a text's is its
    urn) and is in one category or none.

    What's made from this says where it's all kept, in the tables named below, and which items there are, in
    _listed(). Every write is one transaction (`with self.db:`), undone if it fails."""
    # for "not in a category", which can be folded shut too, and as a parent for the top level
    NONE = 0

    CATEGORIES = ""         # the table of categories (id, name, parent, collapsed); names are unique in a parent
    MEMBERS = ("", "")      # the table of which category each item is in, and its column with the item's id
    ORDER = ""              # the table of the order: (item, pos); arrange() says what an item is here
    LOOSE = ("", "")        # where it's kept whether "Not in a category" is folded: (table, key)
    NEW_FIRST = False       # items you haven't placed come before those you have, not after

    db: sqlite3.Connection | None

    def q(self, sql, args=()):
        """Run one SQL statement. Changes belong in a `with self.db:` block (see above)."""
        return self.db.execute(sql, args)

    def _listed(self, key=None) -> list[str]:
        """The ids of every item, in the order they come in until you've placed them yourself. `key` is what
        layout() was given."""
        raise NotImplementedError

    # categories -----------------------------------------------------------
    def categories(self) -> list[dict]:
        """[{id, name, parent, collapsed}], in name order (numbers in names count as
        numbers); parent is NONE for a category at the top level."""
        if self.db is None:
            return []
        rows = [{"id": i, "name": n, "parent": p, "collapsed": bool(c)}
                for i, n, p, c in self.q(f"SELECT id, name, parent, collapsed FROM {self.CATEGORIES}")]
        ids = {r["id"] for r in rows}
        for r in rows:
            if r["parent"] not in ids:          # its parent went missing: top level
                r["parent"] = self.NONE
        return sorted(rows, key=lambda r: natural_key(r["name"]))

    def category_tree(self) -> list[tuple[dict, int]]:
        """Every category, each followed by those inside it, with how deep it is (0: the top level)."""
        kids: dict[int, list[dict]] = {}
        for c in self.categories():
            kids.setdefault(c["parent"], []).append(c)
        out = []

        def walk(pid, depth):
            for c in kids.get(pid, []):
                out.append((c, depth))
                walk(c["id"], depth + 1)

        walk(self.NONE, 0)
        return out

    def category_of(self) -> dict[str, int]:
        """{item's id: category's id}, for the items that are in one."""
        if self.db is None:
            return {}
        table, item = self.MEMBERS
        return {i: c for i, c in self.q(f"SELECT {item}, category FROM {table}")}

    def add_category(self, name: str, parent: int = NONE) -> int:
        """A new category goes after the other categories where it's made (first, if there
        are none): above the items there, and categories made one after another in that order."""
        with self.db:
            cur = self.q(f"INSERT INTO {self.CATEGORIES} (name, parent) VALUES (?, ?)", (name.strip(), parent))
        new = f"cat:{cur.lastrowid}"
        items = [i for i in self.layout().get(self.container(parent), []) if i != new]
        last = max((k for k, i in enumerate(items) if i.startswith("cat:") and i != "cat:0"), default=-1)
        self.arrange(items[:last + 1] + [new] + items[last + 1:])
        return cur.lastrowid

    def find_category(self, name: str, parent: int = NONE) -> int | None:
        """The category of that name directly in `parent` (NONE: at the top level)."""
        row = self.q(f"SELECT id FROM {self.CATEGORIES} WHERE name=? AND parent=?", (name.strip(), parent)).fetchone()
        return row[0] if row else None

    def rename_category(self, cid: int, name: str):
        """Give a category another name."""
        with self.db:
            self.q(f"UPDATE {self.CATEGORIES} SET name=? WHERE id=?", (name.strip(), cid))

    def category_parent(self, cid: int) -> int:
        """The id of the category this one is in, or NONE if it's at the top."""
        row = self.q(f"SELECT parent FROM {self.CATEGORIES} WHERE id=?", (cid,)).fetchone()
        return row[0] if row else self.NONE

    def inside(self, cid: int) -> set[int]:
        """The categories inside a category, all the way down."""
        kids: dict[int, list[int]] = {}
        for i, p in self.q(f"SELECT id, parent FROM {self.CATEGORIES}"):
            kids.setdefault(p, []).append(i)
        out, todo = set(), list(kids.get(cid, []))
        while todo:
            i = todo.pop()
            if i not in out:
                out.add(i)
                todo.extend(kids.get(i, []))
        return out

    def can_move_category(self, cid: int, parent: int) -> bool:
        """Can a category go inside `parent`? Not inside itself, or inside a category it holds."""
        return parent != cid and parent not in self.inside(cid)

    def move_category(self, cid: int, parent: int):
        """Put a category inside another (NONE: at the top level). Check can_move_category
        and that `parent` has no category of the same name first."""
        with self.db:
            self.q(f"UPDATE {self.CATEGORIES} SET parent=? WHERE id=?", (parent, cid))

    def delete_category(self, cid: int):
        """The category goes; what was in it (items and categories) moves up into its
        parent, where it was. At the top level its items end up in no category (last there),
        and its categories at the top level. A category that meets one of the same name
        there is merged into it."""
        parent = self.category_parent(cid)
        before = self.layout()
        with self.db:
            # (first the category itself: with Homer in Homer, the inner one takes its place, and doesn't go into it)
            self.q(f"DELETE FROM {self.CATEGORIES} WHERE id=?", (cid,))
            self._empty_into(cid, parent)
            self.q(f"DELETE FROM {self.ORDER} WHERE item=?", (f"cat:{cid}",))
        after = self.layout()
        where = self.container(parent)
        spliced = []
        for i in before.get(where, []):
            spliced += before.get(f"cat:{cid}", []) if i == f"cat:{cid}" else [i]
        order = []
        for key, start in ((where, spliced), ("cat:0", before.get("cat:0", []) + spliced)):
            now = after.get(key, [])
            order += [i for i in dict.fromkeys(start) if i in now] + [i for i in now if i not in start]
        self.arrange(order)

    def _empty_into(self, cid: int, dest: int):
        """Move what's in category `cid` into category `dest` (NONE: out of categories)."""
        table = self.MEMBERS[0]
        if dest == self.NONE:
            self.q(f"DELETE FROM {table} WHERE category=?", (cid,))
        else:
            self.q(f"UPDATE {table} SET category=? WHERE category=?", (dest, cid))
        for (child, name) in self.q(f"SELECT id, name FROM {self.CATEGORIES} WHERE parent=?", (cid,)).fetchall():
            same = self.find_category(name, dest)
            if same is None:
                self.q(f"UPDATE {self.CATEGORIES} SET parent=? WHERE id=?", (dest, child))
            else:                                   # Poetry meets Poetry: one category
                self._empty_into(child, same)
                self.q(f"DELETE FROM {self.CATEGORIES} WHERE id=?", (child,))

    def set_category(self, items, cid: int):
        """Put items in a category (NONE: take them out of theirs)."""
        table, item = self.MEMBERS
        items = list(items)
        with self.db:
            self.db.executemany(f"DELETE FROM {table} WHERE {item}=?", [(i,) for i in items])
            if cid != self.NONE:
                self.db.executemany(f"INSERT INTO {table} VALUES (?, ?)", [(i, cid) for i in items])

    # your order -----------------------------------------------------------
    @staticmethod
    def container(cid: int) -> str:
        """Where a category's contents are listed in layout(): "" for the top level (NONE)."""
        return f"cat:{cid}" if cid else ""

    def arrangement(self) -> dict[str, int]:
        """{item: place} for what has been put in order by hand; arrange() says what an item is."""
        return {i: pos for i, pos in self.q(f"SELECT item, pos FROM {self.ORDER}")} if self.db is not None else {}

    def arrange(self, items: list[str]):
        """Put these in this order, first to last, among what's with each of them: items
        (their ids), categories ("cat:<id>") and Not in a category ("cat:0")."""
        with self.db:
            self.db.executemany(f"INSERT OR REPLACE INTO {self.ORDER} VALUES (?, ?)",
                                [(it, i) for i, it in enumerate(items)])

    def layout(self, key=None) -> dict[str, list[str]]:
        """What's listed, and where, in your order: "" (the top level) -> its categories
        ("cat:<id>") and "cat:0" (Not in a category); "cat:<id>" -> the categories and
        items in it; "cat:0" -> the items in no category. Every item, whatever the page is
        showing just now. What you haven't placed comes after what you have (NEW_FIRST: items
        before it, but after the categories): categories by name, then items by `key`, or
        else in the order the list has of its own."""
        if self.db is None:
            return {}
        cats = self.categories()
        kids: dict[int, list[int]] = {}
        for c in cats:
            kids.setdefault(c["parent"], []).append(c["id"])
        reach, todo = set(), list(kids.get(self.NONE, []))
        while todo:                                     # categories in a loop are left out
            i = todo.pop()
            if i not in reach:
                reach.add(i)
                todo += kids.get(i, [])
        out: dict[str, list[str]] = {"": [], "cat:0": []}
        for c in cats:
            if c["id"] in reach:
                out.setdefault(self.container(c["parent"]), []).append(f"cat:{c['id']}")
        out[""].append("cat:0")
        of = self.category_of()
        for i in self._listed(key):
            cid = of.get(i)
            out.setdefault(f"cat:{cid}" if cid in reach else "cat:0", []).append(i)
        pos = self.arrangement()
        last = float("inf")
        for items in out.values():
            items.sort(key=lambda i: pos.get(i, last))   # stable: the rest keep their order
            if self.NEW_FIRST:
                new = [i for i in items if i not in pos and not i.startswith("cat:")]
                old = [i for i in items if i in pos or i.startswith("cat:")]
                at = next((k for k, i in enumerate(old) if not i.startswith("cat:")), len(old))
                items[:] = old[:at] + new + old[at:]
        return out

    def collapsed_none(self) -> bool:
        """Whether "Not in a category" is folded up."""
        table, key = self.LOOSE
        row = self.q(f"SELECT value FROM {table} WHERE key=?", (key,)).fetchone()
        return bool(row and row[0] == "1")

    def set_collapsed(self, cid: int, collapsed: bool):
        """Remember whether a category is folded up. NONE is "Not in a category"."""
        with self.db:
            if cid == self.NONE:
                table, key = self.LOOSE
                self.q(f"INSERT OR REPLACE INTO {table} VALUES (?, ?)", (key, "1" if collapsed else "0"))
            else:
                self.q(f"UPDATE {self.CATEGORIES} SET collapsed=? WHERE id=?", (int(collapsed), cid))
