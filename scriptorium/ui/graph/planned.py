"""Laying out what a template makes (notebook/templates.py: Plan) on the graph that's open: each thing as high as it has to be,
under the one before it in its column, the frames round them, and the lines."""
from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from scriptorium.notebook.graph import FRAME, HEADING, TEXT, Edge, Node, new_id
from scriptorium.notebook.layout import BIG, SIZES, UNIT
from scriptorium.notebook.nodes import KINDS
from scriptorium.notebook.nodes.working import WORKING
from scriptorium.notebook.templates import Item, Plan
from scriptorium.ui.graph.mouse import new_edge

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

WIDE, LEAST = 340.0, 110.0                              # units: a text to write in
GAP, EDGE, BETWEEN = 24.0, 28.0, 70.0                   # between things, inside a frame, and between frames
TITLED = 34.0                                           # over a frame, for its title


def _node(pane: GraphPane, item: Item) -> tuple[Node, float]:
    """(something to put on the graph, how high the place for it must be: some grow once it's known what they show)"""
    if isinstance(item.its, str):
        n = Node(new_id(), TEXT, 0.0, 0.0, item.wide or WIDE, LEAST, item.its)
        n = replace(n, h=max(LEAST, pane.board.full_height(n)))
        return n, n.h
    n, source = pane.sources.made(item.its), KINDS[item.its["kind"]]
    grows = item.its["kind"] in WORKING or pane.contents.waiting(n)
    return n, max(n.h, source.highest) if grows else n.h


def lay(pane: GraphPane, plan: Plan):
    """Put a plan on the graph that's open, which has nothing on it."""
    made, nodes, frames, top = {}, [], [], 0.0
    if plan.heading:
        high = SIZES[BIG] * UNIT * 1.5
        nodes.append(Node(new_id(), HEADING, 0.0, 0.0, 900.0, high, plan.heading))
        top = high + TITLED + 130                       # (from afar the titles are larger than they are)
    for row in plan.rows:
        left, lowest, its = 0.0, 0.0, []
        for frame in row:
            x = left + EDGE
            for column in frame.columns:
                y, wide = top + EDGE, 0.0
                for item in column:
                    n, room = _node(pane, item)
                    made[item.key] = n = replace(n, x=x, y=y)
                    nodes.append(n)
                    y += room + GAP
                    wide = max(wide, n.w)
                lowest = max(lowest, y - GAP)
                x += wide + GAP
            its.append(Node(new_id(), FRAME, left, top, x - GAP + EDGE - left, 0.0, frame.title, frame.color))
            left = its[-1].x + its[-1].w + BETWEEN
        frames += [replace(n, h=lowest + EDGE - top) for n in its]
        top = lowest + EDGE + BETWEEN + TITLED
    lines: list[Edge] = [replace(new_edge(made[a].id, made[b].id), label=label) for a, b,
                         label in plan.lines if a in made and b in made]
    pane.sources.wait_for(n.id for n in nodes if n.of)
    pane.change([*frames, *nodes, *lines], name="template")
    pane.board.choose(())
    pane.chosen_changed()
    pane.board.fit()
