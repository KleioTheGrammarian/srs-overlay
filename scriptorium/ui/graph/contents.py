"""What's in a graph's nodes: the text of the notes they show, read from their files when it's first wanted, and set in the
width of each node."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from scriptorium.notebook.files import NameProblem, Page as Read, title
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, PAD, TEXT, WEB, Graph, Node, NotAGraph, read
from scriptorium.notebook.ink import NotInk
from scriptorium.notebook.layout import Measure, Page, lay_out
from scriptorium.notebook.markdown import Link, parse, written
from scriptorium.notebook.nodes import KINDS, Shown, Things, shown
from scriptorium.notebook.nodes.base import para, run
from scriptorium.notebook.nodes.working import connected, works
from scriptorium.ui.graph.pictures import GraphPictures
from scriptorium.ui.notes_desk import PICTURE_FILES, Desk

PADDING = 12                                            # units, at each side of what's in a node
GONE, NO_TEXT = "not in Scriptorium", "not in your library"       # what's after the name of a node that shows its copy


class Contents:
    """The texts of nodes. `at` is the path of the graph, which the links in a quick text go from."""

    def __init__(self, desk: Desk, pictures: GraphPictures | None = None, things: Things | None = None):
        self.desk, self.pictures, self.things = desk, pictures, things
        # {a node's id: (what it's of, what that is now, a number)}
        self._shown: dict[str, tuple[dict, Shown | None, int]] = {}
        self._looks = 0                                 # how often something was looked at: that number
        self.turned: set[str] = set()                   # cards that show their backs, and questions with their answers
        self.state: dict[str, dict] = {}                # how far on a quiz is, which isn't kept
        self.graph: Graph | None = None                 # what's open, for the nodes that use what's connected to them
        self._with: dict[str, tuple[tuple, list]] = {}  # {one of those: (when it was looked at, what's connected)}
        self._reads = 0                                 # goes up when a note is another
        self.at = ""
        self.tinted = desk.app.store.setting("graph_tints") == "1"          # have titles their category's colour?
        self._notes: dict[str, Read | None] = {}        # {a note's path: the note, or None if it isn't there}
        self._pages: dict[str, tuple[tuple, Page]] = {}
        self._graphs: dict[str, tuple[tuple | None, Graph | None]] = {}     # {a graph's path: (its stamp, what's on it)}
        self._there: dict[str, bool] = {}               # {a note's path: is it there?}, without reading it

    def forget(self):
        """Another graph is open."""
        self._shown.clear()
        self.turned.clear()
        self.state.clear()
        self._with.clear()
        self._notes.clear()
        self._there.clear()
        self._pages.clear()
        self._graphs.clear()

    def graph_of(self, n: Node) -> Graph | None:
        """The graph that a node shows, or None if it isn't there or can't be read."""
        if n.text not in self._graphs:
            book, got, stamp = self.desk.book, None, None
            try:
                stamp = book.stamp(n.text)
                got = read(book.read(n.text).text)
                ink = book.read_ink(n.text)
                if ink is not None:
                    got.read_ink(ink.text)
            except (OSError, NameProblem, NotAGraph, NotInk):
                pass
            self._graphs[n.text] = stamp, got
        return self._graphs[n.text][1]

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
        self._reads += 1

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
        for path, (was, _) in list(self._graphs.items()):
            try:
                stamp = self.desk.book.stamp(path)
            except NameProblem:
                stamp = None
            if stamp != was:
                del self._graphs[path]
                out.add(path)
        self._reads += bool(out)
        return out

    # ------------------------------------------------------------ the app's own things
    def shown(self, n: Node) -> Shown | None:
        """What a node of something of the app's shows, as that is now; None if it isn't there any more."""
        of, got = self._of(n), self._shown.get(n.id)
        if got is None or got[0] != of:
            its = shown(self.things, of) if self.things is not None else None
            self._looks += 1
            got = self._shown[n.id] = of, its, self._looks
        return got[1]

    def of(self, n: Node) -> dict:
        """What a node is of, with what's connected to it, and how far on it is, if it uses that."""
        return self._of(n)

    def _of(self, n: Node) -> dict:
        if works(n):
            now = {"now": self.state[n.id]} if n.id in self.state else {}
            return {**n.of, "with": self.connected(n), "me": n.id, **now}
        return {**n.of, "turned": True} if n.id in self.turned else n.of

    def connected(self, n: Node) -> list[dict]:
        """What's connected to a node that uses that (notebook/nodes/working.py)."""
        if self.graph is None:
            return []
        when, got = (self.graph.version, self._reads, n.of.get("all") is True), self._with.get(n.id)
        if got is None or got[0] != when:
            its = connected(self.graph, n.id, self.said, when[2])
            got = self._with[n.id] = when, got[1] if got is not None and got[1] == its else its
        return got[1]

    def unbegun(self, n: Node) -> Node:
        """A node with a copy of what it would show if nothing had been clicked in it yet."""
        its = shown(self.things, {**n.of, "with": self.connected(n)})
        return replace(n, title=its.title, text=written(its.blocks)) if its is not None and not its.waiting else n

    def stale(self, n: Node) -> bool:
        """Whether something else is connected to a node than when what it shows was found out."""
        got = self._shown.get(n.id)
        return got is not None and got[0] != self._of(n)

    def last(self, n: Node) -> tuple[Page, Shown | None] | None:
        """What a node showed when it was drawn last, if it has been."""
        page, its = self._pages.get(n.id), self._shown.get(n.id)
        return (page[1], its[1]) if page is not None and its is not None else None

    def turn(self, n: Node):
        """Turn a card over."""
        self.turned ^= {n.id}

    def looked_at(self, n: Node) -> bool:
        """Whether what a node of the app's things shows has been found out already."""
        got = self._shown.get(n.id)
        return got is not None and n.id not in self.turned and n.id not in self.state and got[0] == self._of(n)

    def things_changed(self):
        """Something in the app is different: look at it all again when it's wanted."""
        self._shown.clear()

    def worked_out(self):
        """Something has been worked out in the background: look again at the kinds of node that wait for that."""
        for i in [i for i, (of, its, _) in self._shown.items() if its is not None and its.waiting or
                  isinstance(of.get("kind"), str) and of["kind"] in KINDS and (KINDS[of["kind"]].waits or "with" in of)]:
            del self._shown[i]

    def waiting(self, n: Node) -> bool:
        """Whether what a node shows is still being worked out."""
        its = self.shown(n)
        return its is not None and its.waiting

    def copy_of(self, n: Node) -> tuple[str, str]:
        """(what a node of the app's things is called, a copy of what it shows to keep). The one it has, if it's gone."""
        its = self.shown(n)
        if its is None or its.waiting and (n.title or n.text):
            return n.title, n.text
        return its.title, written(its.blocks) if not its.waiting else ""

    def lacks_text(self, n: Node) -> str:
        """The text that something of the app's is from, by its urn, if that isn't in the library; "" otherwise."""
        urn = n.of.get("urn") if n.kind == APP else None
        return urn if isinstance(urn, str) and self.things is not None and self.things.app.library.work(urn) is None else ""

    def lacks_dictionary(self, n: Node) -> bool:
        """Whether something of the app's is of a word in a language whose dictionaries aren't there."""
        word = n.of.get("head") if n.kind == APP else None
        return isinstance(word, str) and self.things is not None and not self.things.app.lexicon.of(word).available

    def there(self, n: Node) -> bool:
        """Whether the note that a node shows is there, or the thing of the app's that it's of."""
        if n.kind == APP:
            got = self._shown.get(n.id)
            return got is None or got[1] is not None
        return n.kind != NOTE and not n.nested or self._is_there(n.text)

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
        if n.kind == WEB:                               # the address, as much of it as there's room for on a line
            room = max(12, int((n.w / n.scale - 2 * PADDING) / 7.6))
            shown = n.text if len(n.text) <= room else n.text[:room - 1] + "…"
            return f"[{re.sub(r'([^A-Za-z0-9 ])', _slashed, shown)}](<{n.text}>)"
        return {TEXT: n.text}.get(n.kind, "" if n.kind in (HEADING, FRAME, PAD) or n.picture or n.nested else n.text or
                                  "Another program put this here. It's kept as it is.")

    def said(self, n: Node) -> str:
        """What there is in a node for others to use: its Markdown, a heading's or a frame's words, a file's name."""
        return self.text(n) if n.kind in (NOTE, TEXT) else "" if n.kind == PAD else n.text

    def name(self, n: Node) -> str:
        """What's at the top of a node: a note's name, or what a web address or something of the app's is called."""
        if n.kind == APP:
            got = self._shown.get(n.id)
            if got is None or got[1] is not None and got[1].waiting and n.title:
                return n.title
            if got[1] is not None:
                return got[1].title
            why = NO_TEXT if self.lacks_text(n) else GONE
            return f"{n.title} · {why}" if n.title else ""   # (without a title of its own, its dashed edge says it)
        return title(n.text) if n.kind == NOTE or n.nested else (n.title or called(n.text)) if n.kind == WEB else ""

    def picture_file(self, n: Node, link: Link | None = None) -> str | None:
        """Where the file of a picture is: a node's own, or one in a note."""
        if link is None:
            try:
                return self.desk.book.full(n.text)
            except NameProblem:
                return None
        path = self.desk.picture_path(link.target, self.place(n)) if "://" not in link.target else None
        return path if path and path.lower().endswith(PICTURE_FILES) else None

    def _picture_size(self, n: Node, link: Link) -> tuple[float, float] | None:
        path = self.picture_file(n, link) if self.pictures is not None else None
        return self.pictures.size(path) if path else None

    def place(self, n: Node) -> str:
        """Where the links in a node go from: the note, or for a quick text the graph."""
        return n.text if n.kind == NOTE else self.at

    def leads(self, n: Node) -> Callable[[Link], bool]:
        """What says whether a link in a node leads somewhere."""
        return lambda link: self.desk.leads(link, self.place(n))

    def _key(self, n: Node) -> tuple | None:
        """What a node's page depends on; None if that must be found out first."""
        if n.kind == APP:
            got = self._shown.get(n.id)
            got = got if got is not None and got[0] == self._of(n) else None
            if got is None:
                return None
            return round(n.w / n.scale, 3), got[2] if self._live(got[1], n) else n.text
        return round(n.w / n.scale, 3), self.text(n), self.covered(n)

    def covered(self, n: Node) -> bool:
        """Whether a quick text's answer is hidden just now."""
        return n.kind == TEXT and n.cover and n.id not in self.turned

    @staticmethod
    def _live(its: Shown | None, n: Node) -> bool:
        """Whether what a node shows is there to be shown, and not the copy: that's shown till it has been worked out again."""
        return its is not None and not (its.waiting and n.text)

    def ready(self, n: Node) -> Page | None:
        """What's in a node, set in its width, if that has been done."""
        got = self._pages.get(n.id)
        return got[1] if got is not None and got[0] == self._key(n) else None

    def page(self, n: Node, measure: Measure) -> Page:
        """What's in a node, set in its width."""
        its = self.shown(n) if n.kind == APP else None
        got = self.ready(n)
        if got is None:
            key = self._key(n)
            if self._live(its, n):
                got = lay_out(its.blocks, key[0] - 2 * PADDING, measure, lambda link: True, self.desk.is_latin,
                              lambda link: self._picture_size(n, link))
                self._pages[n.id] = key, got
                return got
            find = self.desk.find if n.kind in (NOTE, TEXT) else None
            blocks = parse(key[1], find)
            if self.covered(n):
                cut = next((k for k, b in enumerate(blocks) if b.kind == "rule" and k), None)
                if cut is not None:
                    blocks = [*blocks[:cut], para(run("Click to see the answer", look="muted"))]
            got = lay_out(blocks, key[0] - 2 * PADDING, measure, self.leads(n), self.desk.is_latin,
                          lambda link: self._picture_size(n, link))
            self._pages[n.id] = key, got
        return got

    def links_changed(self):
        """Notes came or went, or the library did: links may lead somewhere else."""
        self._pages.clear()


def _slashed(m: re.Match) -> str:
    """A mark that Markdown might take for its own, so that it doesn't."""
    return "\\" + m[1] if m[1].isascii() else m[1]


def called(address: str) -> str:
    """What to call a web address that hasn't been given a name: x.org, or x.org/page."""
    its = re.sub(r"^[a-z]+:(//)?(www\.)?", "", address, flags=re.IGNORECASE).split("?")[0].rstrip("/")
    return its if len(its) <= 40 else its[:39] + "…"
