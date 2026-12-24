"""A small picture of another graph, for the node that shows it: a box for everything on it, with what it's called if there's
room for that, and the lines and handwriting. It's drawn on the canvas, as large as the node is on the screen."""
from __future__ import annotations

from typing import TYPE_CHECKING

from scriptorium.notebook.arrange import Box, nearest_sides, on_side
from scriptorium.notebook.files import title
from scriptorium.notebook.graph import FRAME, HEADING, NOTE, PAD, TEXT, WEB, Graph, Node, bounds
from scriptorium.ui.graph.colors import BOARD, color_of
from scriptorium.ui.theme import LINE, MUTED, TEXT as TEXT_COLOR, TEXT_DIM, mix, ui_font, ui_semibold

if TYPE_CHECKING:
    from scriptorium.ui.graph.painter import Painter

LEAST = 6.5                                             # pixels: letters smaller than this aren't drawn
MOST = 600                                              # things drawn, at most


def called(n: Node) -> str:
    """What to write in a node's box: a note's name, a heading's words, how a text begins."""
    if n.kind == NOTE or n.kind not in (TEXT, HEADING, FRAME, WEB, PAD) and not n.title and "." in n.text[-8:]:
        return title(n.text)
    first = next((line for line in n.text.split("\n") if line.strip(" #>*-")), "") if n.kind != PAD else ""
    return (n.title or first.strip(" #>*-").replace("*", "").replace("\\", ""))[:60]


def draw(painter: Painter, graph: Graph, area: Box, tags: tuple[str, ...]):
    """Draw a graph in this part of the canvas."""
    c = painter.c
    boxes = [n.box for n in graph.nodes.values()] + [s.box for s in graph.strokes.values() if not s.pad]
    w, h = area[2] - area[0], area[3] - area[1]
    if not boxes or min(w, h) < 8:
        return
    left, top, right, bottom = bounds(boxes)
    k = min(w / max(right - left, 1e-9), h / max(bottom - top, 1e-9), painter.board.camera.s * 1.2)
    dx, dy = area[0] + (w - (right - left) * k) / 2 - left * k, area[1] + (h - (bottom - top) * k) / 2 - top * k

    def out(b: Box) -> Box:
        return b[0] * k + dx, b[1] * k + dy, max(b[2] * k + dx, b[0] * k + dx + 1), max(b[3] * k + dy, b[1] * k + dy + 1)
    nodes = sorted(graph.nodes.values(), key=lambda n: n.kind != FRAME)[:MOST]
    for n in [n for n in nodes if n.kind == FRAME]:
        its, b = color_of(n.color, MUTED), out(n.box)
        c.create_rectangle(*b, outline=mix(BOARD, its, .6), fill=mix(BOARD, its, .08), tags=tags)
        _words(painter, n.text, (b[0], b[1], b[2], b[1] + 15 * n.scale * k * 1.5), 15 * n.scale * k, tags, "w",
               color_of(n.color, TEXT_DIM))
    for e in list(graph.edges.values())[:MOST]:
        a, b = graph.nodes[e.a], graph.nodes[e.b]
        sides = nearest_sides(a.box, b.box)
        ends = [on_side(x.box, e_side or side) for x, e_side, side in ((a, e.a_side, sides[0]), (b, e.b_side, sides[1]))]
        c.create_line(*(v * k + d for p in ends for v, d in zip(p, (dx, dy))), fill=color_of(e.color, MUTED), tags=tags)
    for n in [n for n in nodes if n.kind != FRAME]:
        b, its = out(n.box), color_of(n.color, "")
        if n.kind == HEADING:
            _words(painter, n.text, b, 26 * n.scale * k, tags, "w", its or TEXT_COLOR)
            continue
        c.create_rectangle(*b, outline=mix(BOARD, its or MUTED, .7), fill=mix(BOARD, its or LINE, .35 if its else .6),
                           tags=tags)
        _words(painter, called(n), b, min(14 * n.scale * k, (b[3] - b[1]) * .6), tags, "center", TEXT_DIM)
    for s in list(graph.strokes.values())[:MOST]:
        x, y, pad = s.x, s.y, graph.nodes.get(s.pad)
        if s.pad:
            if pad is None:
                continue
            x, y = pad.x + x * pad.scale, pad.y + y * pad.scale
        u = k * (graph.nodes[s.pad].scale if s.pad else 1)
        step = max(1, len(s.points) // 3 // 40) * 3
        row = [v for n in range(0, len(s.points) - 2, step) for v in (x * k + dx + s.points[n] * u,
                                                                      y * k + dy + s.points[n + 1] * u)]
        if len(row) >= 4:
            c.create_line(*row, fill=color_of(s.color, TEXT_DIM), tags=tags)


def _words(painter: Painter, text: str, b: Box, px: float, tags: tuple[str, ...], anchor: str, color: str):
    """Write something in a box, as large as this and on one line, if it can be read then."""
    room = b[2] - b[0] - px * .4
    if px < LEAST or not text or room < 3 * px:
        return
    family, size, *how = ui_semibold(10) if anchor == "w" else ui_font(10)
    its = (family, -max(1, round(px)), *how)
    x = b[0] + px * .2 if anchor == "w" else (b[0] + b[2]) / 2
    painter.c.create_text(x, (b[1] + b[3]) / 2, text=painter.shortened(its, text, room), font=its, fill=color,
                          anchor=anchor, tags=tags)
