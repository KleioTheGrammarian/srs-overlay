"""What's in a graph's nodes: the text of the notes they show, read from their files when it's first wanted, and set in the
width of each node."""
from __future__ import annotations

from collections.abc import Callable

from scriptorium.notebook.files import NameProblem, Page as Read, title
from scriptorium.notebook.graph import FILE, FRAME, HEADING, NOTE, TEXT, WEB, Node
from scriptorium.notebook.layout import Measure, Page, lay_out
from scriptorium.notebook.markdown import Link, parse
from scriptorium.ui.notes_desk import Desk

PADDING = 12                                            # units, at each side of what's in a node


class Contents:
    """The texts of nodes. `at` is the path of the graph, which the links in a quick text go from."""

    def __init__(self, desk: Desk):
        self.desk = desk
        self.at = ""
        self._notes: dict[str, Read | None] = {}        # {a note's path: the note, or None if it isn't there}
        self._pages: dict[str, tuple[tuple, Page]] = {}
        self._there: dict[str, bool] = {}               # {a note's path: is it there?}, without reading it

    def forget(self):
        """Another graph is open."""
        self._notes.clear()
        self._there.clear()
        self._pages.clear()

    def note(self, path: str) -> Read | None:
        """A note as it was last read, or None if there isn't one there."""
        if path not in self._notes:
            try:
                self._notes[path] = self.desk.book.read(path)
            except (OSError, NameProblem):
                self._notes[path] = None
        return self._notes[path]

    def put(self, path: str, note: Read):
        """A note was saved here."""
        self._notes[path], self._there[path] = note, True

    def look(self) -> set[str]:
        """Forget the notes whose files have changed since they were read, or have come or gone: their paths."""
        out, there = set(), self._there
        self._there = {}
        out |= {path for path, was in there.items() if self._is_there(path) != was}
        for path, note in list(self._notes.items()):
            try:
                stamp = self.desk.book.stamp(path)
            except NameProblem:
                stamp = None
            if stamp != (note.stamp if note is not None else None):
                del self._notes[path]
                out.add(path)
        return out

    def there(self, n: Node) -> bool:
        """Whether the note that a node shows is there."""
        return n.kind != NOTE or self._is_there(n.text)

    def _is_there(self, path: str) -> bool:
        if path not in self._there:
            try:
                self._there[path] = self.desk.book.stamp(path) is not None
            except NameProblem:
                self._there[path] = False
        return self._there[path]

    def text(self, n: Node) -> str:
        """The Markdown that a node shows."""
        if n.kind == NOTE:
            note = self.note(n.text)
            return note.text if note is not None else "This note isn't there any more."
        return {TEXT: n.text, WEB: n.text, FILE: n.text}.get(n.kind, "" if n.kind in (HEADING, FRAME) else
                                                            "Another program put this here. It's kept as it is.")

    @staticmethod
    def name(n: Node) -> str:
        """What's at the top of a node: a note's name."""
        return title(n.text) if n.kind == NOTE else ""

    def place(self, n: Node) -> str:
        """Where the links in a node go from: the note, or for a quick text the graph."""
        return n.text if n.kind == NOTE else self.at

    def leads(self, n: Node) -> Callable[[Link], bool]:
        """What says whether a link in a node leads somewhere."""
        return lambda link: self.desk.leads(link, self.place(n))

    def _key(self, n: Node) -> tuple:
        return round(n.w / n.scale, 3), self.text(n)

    def ready(self, n: Node) -> Page | None:
        """What's in a node, set in its width, if that has been done."""
        got = self._pages.get(n.id)
        return got[1] if got is not None and got[0] == self._key(n) else None

    def page(self, n: Node, measure: Measure) -> Page:
        """What's in a node, set in its width."""
        got = self.ready(n)
        if got is None:
            key = self._key(n)
            find = self.desk.find if n.kind in (NOTE, TEXT) else None
            got = lay_out(parse(key[1], find), key[0] - 2 * PADDING, measure, self.leads(n), self.desk.is_latin)
            self._pages[n.id] = key, got
        return got

    def links_changed(self):
        """Notes came or went, or the library did: links may lead somewhere else."""
        self._pages.clear()
