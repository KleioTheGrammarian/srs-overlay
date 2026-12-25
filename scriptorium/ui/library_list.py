"""The Library page's list of texts, in the categories and the order you put them."""
from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.lang import grade
from scriptorium.lang.languages import lang_of_urn, sort_key
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts.finished import percent
from scriptorium.texts.library import work_names
from scriptorium.ui.graph.send import add_send
from scriptorium.ui.library_shelf import ShelfList

if TYPE_CHECKING:
    import tkinter as tk

    from scriptorium.ui.library_page import LibraryPage


class TextList(ShelfList):
    """The texts, each with its level and how much of it you know."""
    COLUMNS = (("author", "Author", 215, False, False), ("title", "Title", 280, True, False),
               ("level", "Level", 118, False, False), ("words", "Words", 70, False, True),
               ("known", "Known", 64, False, True), ("cards", "In cards", 70, False, True),
               ("running", "Running text", 96, False, True), ("finished", "Finished", 76, False, True))
    SPARE, LAST = ("running", "cards", "words", "finished"), ("known", "level")
    LEAST = {"title": 170, "author": 116, "level": 102, "known": 54}
    NAME, SUMMARY, FROM_A = "author", "title", ("author", "title")
    ONE, MANY, EXAMPLES = "text", "texts", "Plato, Year 2, Poetry"
    KEPT, EMPTY = "stay in your library", "empty: drag texts here"

    def __init__(self, page: LibraryPage, wrap: tk.Frame):
        super().__init__(page, wrap, page.app.library)

    @property
    def items(self) -> dict:
        """The texts shown just now, by urn: those in the languages you study, or the one picked, or what's looked for."""
        return self.page.found

    @property
    def narrowed(self) -> bool:
        """Whether a text is being looked for."""
        return bool(self.page.finding())

    def _level(self, urn) -> str:
        g = self.page.grades.get(urn)
        if g is None:
            return "…" if lang_of_urn(urn) in self.page.cores else ""
        return grade.short(grade.level(g)) or "–"

    def row(self, item: str, indent: int | None = None) -> tuple:
        """A text's row: what goes in each column, with … for what's still being counted."""
        w, c = self.page.works[item], self.page.covs.get(item)
        author, title = work_names(w)
        author = self.spaces(item, indent) + author
        share = self.page.finished.get(item, 0.0)
        title += "  ✓" if share == 1 else ""            # (there isn't always room for the last column)
        done = "✓" if share == 1 else percent(share) if share else ""
        if c is None:
            return (author, title, self._level(item), "…", "", "", "", done)
        return (author, title, self._level(item), f"{c.unique:,}", f"{c.pct(KNOWN_FROM):.0f}%", f"{c.pct(1):.0f}%",
                f"{c.pct(1, tokens=True):.0f}%", done)

    def sort_value(self, item: str):
        """What a text is sorted by, for the column in `sort`: its name, its level or a count."""
        w, c = self.page.works[item], self.page.covs.get(item)
        author, title = (sort_key(x) for x in work_names(w))
        if self.sort == "level":
            return grade.level(self.page.grades.get(item)) or 0, title
        if self.sort == "finished":
            return self.page.finished.get(item, 0.0), title
        if c is None and self.sort not in ("author", "title"):
            return -1 if self.sort != "known" else (-1, -1)
        return {"author": (author, title), "title": title,
                "words": c.unique, "known": (c.pct(KNOWN_FROM), c.pct(1)), "cards": c.pct(1),
                "running": c.pct(1, tokens=True)}[self.sort]

    def default_key(self):
        """Texts you haven't placed yourself are by author, then title, as shown."""
        return lambda w: tuple(sort_key(x) for x in work_names(w))

    def cat_summary(self, members, subs: int = 0) -> str:
        """What's shown beside a category's name: how many texts are in it and their levels."""
        lv = sorted(int(x) for x in (grade.level(self.page.grades.get(u)) for u in members) if x)
        levels = "" if not lv else (f" · level {lv[0]}" if lv[0] == lv[-1] else f" · levels {lv[0]}–{lv[-1]}")
        return super().cat_summary(members, subs) + levels

    def open(self):
        """Open the chosen text in the reader."""
        self.page.read()

    def add_to_menu(self, m, item: str):
        """Read, Pre-read deck… and What you've finished…, at the top of a text's menu."""
        m.add_command(label="Read", command=self.page.read)
        m.add_command(label="Pre-read deck…", command=self.page.preread)
        m.add_command(label="What you've finished…", command=self.page.mark_finished)
        its = [("The text", {"kind": "text", "urn": item}), ("How much of it you know", NODES["stats"].of("known", item)),
               ("Its rare words", NODES["rare"].of(item)),
               ("A goal: to have read it in a month", NODES["goal"].of(item, by=date.today() + timedelta(30)))]
        add_send(m, self.page.app, its, self.tree)

    def add_to_menu_end(self, m, item: str):
        """Remove from library…, at the bottom of a text's menu."""
        m.add_command(label="Remove from library…", command=self.page.remove)
