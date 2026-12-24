"""A graph: notes, texts, headings and frames laid out on a plane, and the lines that connect them. It's kept in a .canvas
file, in the open format of jsoncanvas.org (1.0), so that other programs such as Obsidian can open it too.

What that format has no place for goes in a field of its own, "scriptorium", which other programs leave alone: places finer
than whole numbers, how large something's writing is, what a heading is, how a line is drawn. What another program put in a
file and isn't known here is kept as it is, and written back.

Everything on a graph is a Node or an Edge, and never changes: change() puts another in its place. So a step can be undone by
putting the old ones back."""
from __future__ import annotations

import json
import math
import secrets
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace

from scriptorium.notebook.markdown import mentions

NOTE, TEXT, HEADING, FRAME, WEB, FILE = "note", "text", "heading", "frame", "web", "file"     # the kinds of node
SIDES = ("top", "right", "bottom", "left")
OURS = "scriptorium"                                    # the name of the field that's our own
MOST_STEPS = 500                                        # that can be undone
FARTHEST = 1e12                                         # no place on a graph is farther out than this
STANDARD = {"text": TEXT, "group": FRAME, "link": WEB}


class NotAGraph(ValueError):
    """What's in the file can't be read as a graph; its text says why."""


@dataclass(frozen=True)
class Node:
    """Something on a graph. `text` is a quick text's Markdown, a heading's words, a frame's title, a note's path, or a
    web address. `scale` is how large what's in it is: 1 as usual, 0.01 for something put down while zoomed in a hundred
    times."""
    id: str
    kind: str
    x: float
    y: float
    w: float
    h: float
    text: str = ""
    color: str = ""                                     # "" or "1" to "6", or "#RRGGBB"
    scale: float = 1.0
    more: dict = field(default_factory=dict)            # what else the file says of it

    @property
    def box(self) -> tuple[float, float, float, float]:
        """Its left, top, right and bottom."""
        return self.x, self.y, self.x + self.w, self.y + self.h


@dataclass(frozen=True)
class Edge:
    """A line from node `a` to node `b`. A side is "" where the line goes from whichever side is nearest."""
    id: str
    a: str
    b: str
    a_side: str = ""
    b_side: str = ""
    a_arrow: bool = False
    b_arrow: bool = True
    label: str = ""
    color: str = ""
    line: str = ""                                      # "", "dashed" or "dotted"
    more: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Step:
    """Something that was done to a graph: what was there before and after, by id (None: nothing), and the order of the nodes,
    if that changed."""
    before: dict[str, Node | Edge | None]
    after: dict[str, Node | Edge | None]
    order: tuple[tuple[str, ...], tuple[str, ...]] | None = None
    name: str = ""


def new_id() -> str:
    """An id for something new, as other programs make them."""
    return secrets.token_hex(8)


class Graph:
    """The nodes and edges of a graph, by id, the nodes in the order they lie on each other, and the steps that can be
    undone."""

    def __init__(self):
        self.nodes: dict[str, Node] = {}
        self.edges: dict[str, Edge] = {}
        self.more: dict = {}                            # what else the file has at its top
        self.rest: tuple[list, list] = ([], [])         # nodes and edges that can't be shown, kept as they are
        self._done: list[Step] = []
        self._undone: list[Step] = []

    # ------------------------------------------------------------ changing
    def change(self, put: Iterable[Node | Edge] = (), gone: Iterable[str] = (), order: Iterable[str] | None = None,
               name: str = "", joined: bool = False) -> set[str]:
        """Put these in, in place of what has their ids, and take those out, with the edges of a node that goes; and put
        the nodes in this order, if one's given. It's one step to undo: or with `joined`, part of the last one, if that
        has the same name. The ids of all that changed; of every node, if only the order did."""
        gone = set(gone)
        gone |= {e.id for e in self.edges.values() if e.a in gone or e.b in gone}
        after: dict[str, Node | Edge | None] = {x.id: x for x in put} | dict.fromkeys(gone)
        before = {i: self.nodes.get(i) or self.edges.get(i) for i in after}
        after = {i: x for i, x in after.items() if x != before[i]}
        was = tuple(self.nodes)
        self._put(after)
        if order is not None:
            self._order(tuple(order))
        now = tuple(self.nodes)
        if not after and now == was:
            return set()
        step = Step({i: before[i] for i in after}, after, (was, now) if now != was else None, name)
        last = self._done[-1] if self._done else None
        if joined and last is not None and last.name == name and not self._undone:
            first, then = last.order or step.order, step.order or last.order
            self._done[-1] = Step(step.before | last.before, last.after | step.after, (first[0], then[1]) if first else None,
                                  name)
        else:
            self._done.append(step)
            del self._done[:-MOST_STEPS]
        self._undone.clear()
        return set(after) or set(now)

    def _put(self, its: dict[str, Node | Edge | None]):
        for i, x in its.items():
            if x is None:
                self.nodes.pop(i, None)
                self.edges.pop(i, None)
            elif isinstance(x, Node):
                self.nodes[i] = x
            else:
                self.edges[i] = x

    def _order(self, order: tuple[str, ...]):
        there = [i for i in order if i in self.nodes]
        seen = set(there)
        self.nodes = {i: self.nodes[i] for i in there + [i for i in self.nodes if i not in seen]}

    def undo(self) -> set[str] | None:
        """Take the last step back: the ids of what changed, or None if there's nothing to undo."""
        if not self._done:
            return None
        step = self._done.pop()
        self._undone.append(step)
        self._put(step.before)
        if step.order:
            self._order(step.order[0])
        return set(step.before) or set(self.nodes)

    def redo(self) -> set[str] | None:
        """Do again what was undone last: the ids of what changed, or None if there's nothing to do again."""
        if not self._undone:
            return None
        step = self._undone.pop()
        self._done.append(step)
        self._put(step.after)
        if step.order:
            self._order(step.order[1])
        return set(step.after) or set(self.nodes)

    def take_back(self) -> set[str] | None:
        """Undo the last step for good: it can't be done again."""
        got = self.undo()
        if got is not None:
            self._undone.pop()
        return got

    def renamed(self, old: str, new: str) -> None:
        """A note or a folder has another path: the nodes that show it follow, in the steps that can be undone too."""
        def follow(x):
            if isinstance(x, Node) and x.kind in (NOTE, FILE) and (x.text == old or x.text.startswith(old + "/")):
                return replace(x, text=new + x.text[len(old):])
            return x
        self.nodes = {i: follow(n) for i, n in self.nodes.items()}
        for steps in (self._done, self._undone):
            steps[:] = [replace(s, before={i: follow(x) for i, x in s.before.items()},
                                after={i: follow(x) for i, x in s.after.items()}) for s in steps]

    @property
    def can_undo(self) -> bool:
        """Whether there's a step to undo."""
        return bool(self._done)

    @property
    def can_redo(self) -> bool:
        """Whether there's one to do again."""
        return bool(self._undone)

    def forget_steps(self) -> None:
        """Nothing can be undone from here."""
        self._done.clear()
        self._undone.clear()

    def edges_of(self, ids: Iterable[str]) -> list[Edge]:
        """The lines to or from any of these nodes."""
        ids = set(ids)
        return [e for e in self.edges.values() if e.a in ids or e.b in ids]

    # ------------------------------------------------------------ the file
    def dump(self, sides: Callable[[Edge], tuple[str, str]] | None = None) -> str:
        """The graph as a .canvas file. `sides` says where the ends of a line are that goes from the nearest sides, for
        programs that must be told."""
        nodes = [_node_out(n) for n in self.nodes.values()] + self.rest[0]
        edges = [_edge_out(e, sides(e) if sides else (e.a_side, e.b_side)) for e in self.edges.values()] + self.rest[1]
        out = []
        for name, its in (("nodes", nodes), ("edges", edges)):
            lines = ",\n".join("\t\t" + _json(x) for x in its)
            out.append(f'\t"{name}":[\n{lines}\n\t]' if its else f'\t"{name}":[]')
        out += [f"\t{_json(k)}:{_json(v)}" for k, v in self.more.items()]
        return "{\n" + ",\n".join(out) + "\n}"


def _json(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _number(x: float) -> int | float:
    """A number as a file has it: without a .0."""
    return int(x) if float(x).is_integer() else x


def _node_out(n: Node) -> dict:
    """A node as the file has it."""
    ours: dict = {}
    kind = {TEXT: "text", HEADING: "text", FRAME: "group", WEB: "link", NOTE: "file", FILE: "file"}.get(n.kind, n.kind)
    out = {"id": n.id, "type": kind}
    if n.kind in (TEXT, HEADING):
        out["text"] = f"# {n.text}" if n.kind == HEADING else n.text
    elif n.kind in (NOTE, FILE):
        out["file"] = n.text
    elif n.kind == WEB:
        out["url"] = n.text
    elif n.kind == FRAME and n.text:
        out["label"] = n.text
    if n.kind == HEADING:
        ours["kind"] = HEADING
    whole = (round(n.x), round(n.y), max(1, round(n.w)), max(1, round(n.h)))
    out |= dict(zip(("x", "y", "width", "height"), whole))
    if whole != (n.x, n.y, n.w, n.h):
        ours["at"] = [_number(v) for v in (n.x, n.y, n.w, n.h)]
    if n.scale != 1:
        ours["scale"] = _number(n.scale)
    if n.color:
        out["color"] = n.color
    return _with_ours(out, ours, n.more)


def _edge_out(e: Edge, sides: tuple[str, str]) -> dict:
    """An edge as the file has it."""
    ours: dict = {}
    out = {"id": e.id, "fromNode": e.a}
    if sides[0]:
        out["fromSide"] = sides[0]
    if e.a_arrow:
        out["fromEnd"] = "arrow"
    out["toNode"] = e.b
    if sides[1]:
        out["toSide"] = sides[1]
    if not e.b_arrow:
        out["toEnd"] = "none"
    if e.color:
        out["color"] = e.color
    if e.label:
        out["label"] = e.label
    nearest = [end for end, fixed, said in (("from", e.a_side, sides[0]), ("to", e.b_side, sides[1])) if said and not fixed]
    if nearest:
        ours["nearest"] = nearest
    if e.line:
        ours["line"] = e.line
    return _with_ours(out, ours, e.more)


def _with_ours(out: dict, ours: dict, more: dict) -> dict:
    """With what else the file said of it, ours among that."""
    ours = ours | (more.get(OURS) or {})
    out |= {k: v for k, v in more.items() if k != OURS and k not in out}
    if ours:
        out[OURS] = ours
    return out


def read(text: str) -> Graph:
    """A graph from what's in a .canvas file. An empty one is an empty graph. NotAGraph if it can't be one."""
    graph = Graph()
    if not text.strip():
        return graph
    try:
        its = json.loads(text)
    except (ValueError, RecursionError) as e:
        raise NotAGraph(f"This file isn't a graph that can be read: {e}") from e
    if not isinstance(its, dict) or not all(isinstance(its.get(k, []), list) for k in ("nodes", "edges")):
        raise NotAGraph("This file isn't a graph that can be read.")
    for raw in its.get("nodes", []):
        node = _node_in(raw)
        if node is None or node.id in graph.nodes:
            graph.rest[0].append(raw)
        else:
            graph.nodes[node.id] = node
    for raw in its.get("edges", []):
        edge = _edge_in(raw)
        if edge is None or edge.id in graph.edges or edge.id in graph.nodes or not {edge.a, edge.b} <= set(graph.nodes):
            graph.rest[1].append(raw)
        else:
            graph.edges[edge.id] = edge
    graph.more = {k: v for k, v in its.items() if k not in ("nodes", "edges")}
    return graph


def _said(raw: dict, *names: str) -> tuple[dict, dict]:
    """(our own field, what's left of the others when these are taken out)"""
    ours = raw.get(OURS)
    ours = dict(ours) if isinstance(ours, dict) else {}
    return ours, {k: v for k, v in raw.items() if k not in (*names, OURS)}


def _place(values) -> tuple[float, ...] | None:
    """Four numbers that can be a place and a size, or None."""
    if not (isinstance(values, (list, tuple)) and len(values) == 4):
        return None
    if any(isinstance(v, bool) or not isinstance(v,
                                                 (int, float)) or not math.isfinite(v) or abs(v) > FARTHEST for v in values):
        return None
    return tuple(values) if values[2] > 0 and values[3] > 0 else None


def _text(x) -> str:
    return x if isinstance(x, str) else ""


def _node_in(raw) -> Node | None:
    """A node from the file, or None if it can't be shown."""
    if not isinstance(raw, dict) or not _text(raw.get("id")) or not _text(raw.get("type")):
        return None
    ours, more = _said(raw, "id", "type", "x", "y", "width", "height", "color")
    place = _place([raw.get(k) for k in ("x", "y", "width", "height")])
    if place is None:
        return None
    exact = _place(ours.pop("at", None))
    # (if another program has moved it since, what it says counts)
    if exact is not None and all(abs(a - max(low, round(b))) < 1 for a, b, low in zip(place, exact, (-math.inf, -math.inf,
                                                                                                     1, 1))):
        place = exact
    scale = ours.pop("scale", 1)
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 1e-9 <= scale <= 1e9:
        scale = 1
    kind, text = STANDARD.get(raw["type"], raw["type"]), ""
    if raw["type"] == "text":
        text = _text(more.pop("text", ""))
        if ours.pop("kind", "") == HEADING:
            kind, text = HEADING, text.removeprefix("# ")
    elif raw["type"] == "file":
        text = _text(more.pop("file", ""))
        kind = NOTE if text.lower().endswith(".md") else FILE
    elif raw["type"] == "link":
        text = _text(more.pop("url", ""))
    elif raw["type"] == "group":
        text = _text(more.pop("label", ""))
    if ours:                                            # (a later version's)
        more[OURS] = ours
    return Node(raw["id"], kind, *place, text, _text(raw.get("color")), scale, more)


def _edge_in(raw) -> Edge | None:
    """An edge from the file, or None if it can't be shown."""
    if not isinstance(raw, dict) or not all(_text(raw.get(k)) for k in ("id", "fromNode", "toNode")):
        return None
    ours, more = _said(raw, "id", "fromNode", "toNode", "fromSide", "toSide", "fromEnd", "toEnd", "color", "label")
    nearest = ours.pop("nearest", ())
    nearest = nearest if isinstance(nearest, list) else ()
    a, b = (side if (side := raw.get(k)) in SIDES and end not in nearest else "" for k, end in (("fromSide", "from"),
                                                                                               ("toSide", "to")))
    line = ours.pop("line", "")
    if ours:
        more[OURS] = ours
    return Edge(raw["id"], raw["fromNode"], raw["toNode"], a, b, raw.get("fromEnd") == "arrow",
                raw.get("toEnd", "arrow") != "none", _text(raw.get("label")), _text(raw.get("color")),
                line if line in ("dashed", "dotted") else "", more)


# ---------------------------------------------------------------- copying from one graph to another

def copied(graph: Graph, ids: Iterable[str]) -> str:
    """Some of a graph's nodes, with the lines between them, as text for the clipboard."""
    ids = set(ids)
    part = Graph()
    part.nodes = {i: n for i, n in graph.nodes.items() if i in ids}
    part.edges = {e.id: e for e in graph.edges.values() if e.a in ids and e.b in ids}
    return part.dump()


def pasted(text: str, middle: tuple[float, float], scale: float = 1.0) -> list[Node | Edge] | None:
    """What copied() made, with ids of its own and its middle here; None if the text isn't that. If it's plain text, it can
    be made a quick text of. (`scale` isn't used for what has a size already.)"""
    if not text.lstrip().startswith("{"):
        return None
    try:
        graph = read(text)
    except NotAGraph:
        return None
    if not graph.nodes:
        return None
    left, top, right, bottom = bounds(n.box for n in graph.nodes.values())
    dx, dy = middle[0] - (left + right) / 2, middle[1] - (top + bottom) / 2
    if all(n.scale == 1 for n in graph.nodes.values()):
        dx, dy = round(dx), round(dy)
    ids = {i: new_id() for i in graph.nodes}
    return [replace(n, id=ids[n.id], x=n.x + dx, y=n.y + dy) for n in graph.nodes.values()] + \
        [replace(e, id=new_id(), a=ids[e.a], b=ids[e.b]) for e in graph.edges.values()]


def bounds(boxes: Iterable[tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    """The box round all of these boxes."""
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


# ---------------------------------------------------------------- for the index: what a graph says, and links to

def about(text: str) -> tuple[str, list[tuple[str, int]]]:
    """(everything that's written on a graph and not in its notes: its texts, headings and titles, and what its lines say; and
    what it leads to: [(a file's path, 2) or (what a link in one of its texts says, 1 for a [[link]], 0 for a [link](like
    this))])"""
    try:
        graph = read(text)
    except NotAGraph:
        return "", []
    nodes = graph.nodes.values()
    words = [n.text for n in nodes if n.kind in (TEXT, HEADING, FRAME,
                                                 WEB) and n.text] + [e.label for e in graph.edges.values()
                                                                                          if e.label]
    links = [(n.text, 2) for n in nodes if n.kind in (NOTE, FILE)]
    return "\n".join(words), links + [(m.target, int(m.wiki)) for n in nodes if n.kind == TEXT for m in mentions(n.text)]


def links(text: str) -> list[tuple[str, int]]:
    """What a graph leads to, as about() has it."""
    return about(text)[1]


def relinked(text: str, new: Callable[[str, int], str | None]) -> str:
    """A graph's file with its links changed: new(what it says, its kind as links() has it) is what each should say, or None
    if it's right."""
    graph = read(text)
    for n in list(graph.nodes.values()):
        if n.kind in (NOTE, FILE):
            to = new(n.text, 2)
            if to is not None:
                graph.nodes[n.id] = replace(n, text=to)
        elif n.kind == TEXT:
            end, parts = 0, []
            for m in mentions(n.text):
                to = new(m.target, int(m.wiki))
                if to is not None:
                    parts += [n.text[end:m.start], to]
                    end = m.end
            if parts:
                graph.nodes[n.id] = replace(n, text="".join(parts) + n.text[end:])
    return graph.dump(lambda e: _written_sides(text, e))


def _written_sides(text: str, edge: Edge) -> tuple[str, str]:
    """The sides a file says a line has, whether they're the nearest or chosen."""
    raw = next((r for r in json.loads(text).get("edges", []) if isinstance(r, dict) and r.get("id") == edge.id), {})
    return tuple(side if (side := raw.get(k)) in SIDES else "" for k in ("fromSide", "toSide"))
