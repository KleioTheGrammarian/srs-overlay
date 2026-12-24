"""Showing a graph a part at a time, to a class: which parts, and in what order (ui/graph/present.py shows them)."""
from __future__ import annotations

from scriptorium.notebook.arrange import Box, within
from scriptorium.notebook.graph import FRAME, Graph, Node


def _as_read(nodes: list[Node]) -> list[Node]:
    """Nodes in the order they'd be read: row by row, each from the left. Two are in one row if either's middle is beside the
    other."""
    left, out = sorted(nodes, key=lambda n: (n.y, n.x)), []
    while left:
        first = left[0]
        row = [n for n in left if n is first or n.y < first.y + first.h / 2 or
               n.y <= first.y + first.h / 2 <= n.y + n.h and n.y + n.h / 2 <= first.y + first.h]
        out += sorted(row, key=lambda n: (n.x, n.y))
        left = [n for n in left if n not in row]
    return out


def stops(graph: Graph) -> list[Node]:
    """What's shown, one after another: the frames, or if there are none, everything by itself. Where lines go from one to
    another, they say the order; otherwise it's as it would be read. A frame comes before the frames in it."""
    frames = [n for n in graph.nodes.values() if n.kind == FRAME]
    its = frames or list(graph.nodes.values())
    outer = [n for n in its if not any(within(n.box, m.box) and m is not n and m.w * m.h > n.w * n.h for m in frames)]
    out: list[Node] = []

    def take(some: list[Node]):
        ids = {n.id: n for n in some}
        after: dict[str, list[Node]] = {}
        led = set()
        for e in graph.edges.values():
            if e.a in ids and e.b in ids and e.a != e.b:
                after.setdefault(e.a, []).append(ids[e.b])
                led.add(e.b)
        order = _as_read(some)
        done: set[str] = set()

        def go(n: Node):
            todo = [n]
            while todo:
                n = todo.pop()
                if n.id in done:
                    continue
                done.add(n.id)
                out.append(n)
                inner = [m for m in its if m is not n and m not in some and within(m.box, n.box)]
                direct = [m for m in inner if not any(m is not k and within(m.box,
                                                                            k.box) and k.w * k.h > m.w * m.h for k in inner)]
                if direct:
                    take(direct)
                todo += reversed(_as_read([m for m in after.get(n.id, []) if m.id not in done]))
        for n in [*(n for n in order if n.id not in led), *order]:       # (and then what goes round in a circle)
            go(n)
    take(outer)
    return out


def box_of(n: Node) -> Box:
    """What's to be seen of one: a frame with its title, which is over it."""
    return (n.x, n.y - 26 * n.scale, n.x + n.w, n.y + n.h) if n.kind == FRAME and n.text else n.box
