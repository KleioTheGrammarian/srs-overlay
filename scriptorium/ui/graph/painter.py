"""Drawing what's on a graph on its canvas, as the camera sees it. How much is drawn of something goes by how large it is on
the screen: from near, every word in its own font; from farther off, a line at a time; from far, only what it's called.

Tk's letters come in whole sizes, so a line can be a little shorter or longer than it was set. Each stretch of text is put
where the one before it ends as it's drawn, so nothing overlaps."""
from __future__ import annotations

import re
import tkinter.font as tkfont
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.lang.greek import is_greek
from scriptorium.notebook.arrange import Box, on_curve, seen_part
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, PAD, Edge, Node
from scriptorium.notebook.layout import BIG, OVER_HIGH, SIZES, SMALL, UNIT, Page, Piece
from scriptorium.notebook.markdown import CODE, MARKED, STRUCK
from scriptorium.notebook.nodes import CATEGORY_OF, Chart
from scriptorium.notebook.nodes.base import REST, ROW_HIGH, Drawing
from scriptorium.ui.bookview import HIT_BG
from scriptorium.ui.graph import miniature
from scriptorium.ui.graph.colors import BOARD, CARD, CATEGORY_COLORS, color_of
from scriptorium.ui.graph.contents import PADDING
from scriptorium.ui.icons import icon
from scriptorium.ui.note_fonts import font
from scriptorium.ui.note_view import CALLOUTS, CODE_FG
from scriptorium.ui.scansion_strips import draw_mark
from scriptorium.ui.theme import (ACCENT_HI, GOLD, LINE, MUTED, SURFACE_HI, TEXT, TEXT_DIM, WARN, mix, ui_font,
                                  ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.graph.board import Board

GRID = mix(BOARD, LINE, .45)
SHADE = pick("#2C2D36", "#EBE8DF")
LOOKS = {"": TEXT, "dim": TEXT_DIM, "muted": MUTED, "link": ACCENT_HI, "nowhere": MUTED, "tag": GOLD, "program": CODE_FG}
EVERY_WORD, EVERY_LINE = 7.0, 4.5                       # how many pixels high letters are, for these to be drawn
# how much of its category's colour a title has; units: a strip of it where
TINT, STRIP, ICON = .26, 4, 15
                                                        # there's no title, and how high the icon is
HEAD = 30                                               # units: over what's in a note, with its name
LARGEST = 3000                                          # pixels: letters higher than this aren't drawn (Tk can't)
# (as patterns of numbers, Windows draws both as dots when they're thick)
ARROWS = {(False, False): "none", (True, False): "first", (False, True): "last", (True, True): "both"}
DASHES = {"dashed": "-", "dotted": "."}
# Markdown's signs, more or less
MARKS = re.compile(r"\\(?=[^\w\s])|[*_`#>=~|]+|\[\[|\]\]|(?<=[-*] )\[.\]|^\s*[-*] ", re.MULTILINE)
FAR = 20_000                                            # pixels past the canvas's sides where a box is cut off
TITLE = 16                                              # units: a frame's title


def _beginning(text: str) -> str:
    """What a text is known by from far away: its heading, or what's asked in it; or all of it if it has neither."""
    text = text.strip()
    return text.partition("\n")[0] if text.startswith("#") else re.split(r"\n\s*---+\s*\n", text)[0]


class Painter:
    """Draws nodes and edges for a Board. `pieces` has what each text item on the canvas is of: {its number: (the node's
    id, the Piece, its font)}."""

    def __init__(self, board: Board, family: str):
        self.board, self.c, self.family = board, board.c, family
        self.pieces: dict[int, tuple[str, Piece, tuple]] = {}
        self._fonts: dict[tuple, tkfont.Font] = {}
        self._ascents: dict[tuple, int] = {}
        self._widths: dict[tuple, int] = {}

    # ------------------------------------------------------------ fonts
    def made(self, its: tuple) -> tkfont.Font:
        """A font to measure with."""
        got = self._fonts.get(its)
        if got is None:
            if len(self._fonts) > 400:                  # (every zoom has sizes of its own)
                self._fonts.clear()
                self._ascents.clear()
            # (given as a tuple, Tk would measure in whole points, and draw in pixels)
            family, size, *how = its
            got = self._fonts[its] = tkfont.Font(
                root=self.c, family=family, size=size, weight="bold" if "bold" in how else "normal",
                slant="italic" if "italic" in how else "roman", underline="underline" in how, overstrike="overstrike" in how)
        return got

    def width(self, its: tuple, text: str) -> int:
        """How many pixels wide a text is in a font."""
        got = self._widths.get((its, text))
        if got is None:
            if len(self._widths) > 60_000:
                self._widths.clear()
            got = self._widths[its, text] = self.made(its).measure(text)
        return got

    def ascent(self, its: tuple) -> int:
        """How far a font's letters rise above the line they're on."""
        got = self._ascents.get(its)
        if got is None:
            got = self._ascents[its] = self.made(its).metrics("ascent")
        return got

    def measure(self, text: str, level: int, style: str, greek: bool) -> float:
        """How many units wide a text is, for layout.py. Measured four times as large, as Tk only has whole pixels."""
        return self.width(font(self.family, level, style, greek, 4.0), text) / 4

    # ------------------------------------------------------------ nodes
    def node(self, n: Node, tag: str):
        """Draw a node."""
        cam = self.board.camera
        box, u = cam.box(n.box), cam.k * n.scale
        chosen = n.id in self.board.chosen
        if n.kind == FRAME:
            self._frame(n, box, u, tag, chosen)
        elif n.kind == HEADING:
            self._heading(n, box, u, tag, chosen)
        elif n.kind == PAD:
            self._pad(n, box, u, tag, chosen)
        elif n.picture:
            self._picture(n, box, tag, chosen)
        elif n.nested:
            self._nested(n, box, u, tag, chosen)
        else:
            self._card(n, box, u, tag, chosen)

    def _cut(self, b: Box) -> Box:
        """A box on the canvas, cut off well outside what's seen: Tk can't draw one that's millions of pixels wide."""
        x0, y0, x1, y1 = self.board.camera.view
        return max(b[0], x0 - FAR), max(b[1], y0 - FAR), min(b[2], x1 + FAR), min(b[3], y1 + FAR)

    def _frame(self, n: Node, box: Box, u: float, tag: str, chosen: bool):
        its = color_of(n.color, MUTED)
        self.c.create_rectangle(*self._cut(box), fill=mix(BOARD, its, .08), outline=ACCENT_HI if chosen else mix(BOARD,
                                                                                                                 its, .55),
                                width=2 if chosen else 1, tags=(tag, "frame", "drawn"))
        wide = box[2] - box[0]
        if not n.text or wide < 40 * self.board.s:
            return
        px = min(LARGEST, max(12 * self.board.s, TITLE * UNIT * u))
        its_font = _pixels(ui_semibold(TITLE), px)
        self.c.create_text(self._cut(box)[0], box[1] - px * .3, text=self.shortened(its_font, n.text, wide),
                           font=its_font, anchor="sw",
                           fill=mix(its, TEXT, .35) if n.color else TEXT_DIM, tags=(tag, "frame", "title", "drawn"))

    def _heading(self, n: Node, box: Box, u: float, tag: str, chosen: bool):
        natural = SIZES[BIG] * UNIT * u
        if chosen:
            self.c.create_rectangle(*self._cut(box), outline=ACCENT_HI, dash=(4, 3), tags=(tag, "node", "drawn"))
        if natural < 2 and box[2] - box[0] < 12 or natural > LARGEST:
            return                                      # too far off to be anything, or far too near
        px = max(natural, 13 * self.board.s)
        self.c.create_text(box[0], (box[1] + box[3]) / 2, text=n.text or "Heading", anchor="w",
                           font=_pixels(ui_semibold(SIZES[BIG]), px),
                           fill=color_of(n.color, TEXT if n.text else MUTED), width=(box[2] - box[0]) if px == natural else 0,
                           tags=(tag, "node", "drawn"))

    def _pad(self, n: Node, box: Box, u: float, tag: str, chosen: bool):
        """A handwriting pad: its paper, with what's written on it."""
        from scriptorium.ui.graph import ink            # (which takes its colours from here)
        its, layer = self._cut(box), self.board.ink
        made = layer.pad(n, box, u)
        if made is not None:
            self.c.create_image(made[1], made[2], image=made[0], anchor="nw", tags=(tag, "node", "drawn"))
        else:
            self.c.create_rectangle(*its, fill=ink.paper_of(n), outline="", tags=(tag, "node", "drawn"))
            view = self.board.camera.view
            for y, strong in ink.ruling(n, u, max(0.0, view[1] - box[1]), view[3] - box[1]):
                self.c.create_line(its[0], box[1] + y, its[2], box[1] + y, fill=ink.line_of(n, strong), tags=(tag, "node",
                                                                                                              "drawn"))
            layer.plain_pad(n, box, u, tag)
        self.c.create_rectangle(*its, fill="", outline=ACCENT_HI if chosen else mix(LINE, color_of(n.color, LINE), .7),
                                width=2 if chosen else 1, tags=(tag, "node", "drawn"))

    def _picture(self, n: Node, box: Box, tag: str, chosen: bool):
        """A picture, or its name if it isn't there or hasn't been read yet."""
        path, pictures = self.board.contents.picture_file(n), self.board.contents.pictures
        made = None
        if path and pictures is not None and self.board.may_read(n, path):
            made = pictures.shown(path, self._as_wide(box, pictures.size(path)), self.board.camera.view)
        if made is not None:
            self.c.create_image(made[1], made[2], image=made[0], anchor="nw", tags=(tag, "node", "drawn"))
            if chosen:
                self.c.create_rectangle(*self._cut(box), fill="", outline=ACCENT_HI, width=2, tags=(tag, "node", "drawn"))
            return
        self.c.create_rectangle(*self._cut(box), fill=CARD, outline=ACCENT_HI if chosen else LINE, width=2 if chosen else 1,
                                dash=(5, 4), tags=(tag, "node", "drawn"))
        self._from_afar(n, n.text.rpartition("/")[2], box, tag)

    @staticmethod
    def _as_wide(box: Box, size: tuple[int, int] | None) -> Box:
        """The largest part of a box that has a picture's proportions: another program can have given it any."""
        if size is None or min(size) < 1:
            return box
        w, h = box[2] - box[0], box[3] - box[1]
        k = min(w / size[0], h / size[1])
        dx, dy = (w - size[0] * k) / 2, (h - size[1] * k) / 2
        return (box[0] + dx, box[1] + dy, box[2] - dx, box[3] - dy) if max(dx, dy) > 1 else box

    def _card(self, n: Node, box: Box, u: float, tag: str, chosen: bool):
        its = color_of(n.color, "")
        if box[2] - box[0] < 22 and not chosen:         # from so far that it's only a mark
            self.c.create_rectangle(*box, fill=mix(CARD, its or LINE, .6), outline="", tags=(tag, "node", "drawn"))
            return
        if n.kind == APP and SIZES[0] * UNIT * u >= EVERY_LINE:
            self.board.page_of(n)                       # (whether it's still there, and what it's called, is known after that)
        missing = n.kind in (NOTE, APP) and not self.board.contents.there(n)
        fill = mix(CARD, its, .10) if its else CARD
        self.c.create_rectangle(*self._cut(box), fill=fill, outline=ACCENT_HI if chosen else mix(CARD, its,
                                                                                                 .7) if its else LINE,
                                width=2 if chosen else 1, tags=(tag, "node", "drawn"), **{"dash": (5, 4)} if missing else {})
        high = SIZES[0] * UNIT * u
        if high > LARGEST:
            return
        name = self.board.contents.name(n)
        if high < EVERY_LINE:
            self._from_afar(n, name, box, tag)
            return
        left, top = box[0] + PADDING * u, box[1] + PADDING * u * .8
        pic = self._tint(n, box, u, tag, bool(name), missing)
        if name:
            top = box[1] + HEAD * u
            its_font = font(self.family, 0, "b", False, u)
            text = self.shortened(its_font, name, box[2] - left - PADDING * u - pic)
            self.c.create_text(left, box[1] + HEAD * u / 2, text=text, font=its_font, fill=MUTED if missing else TEXT,
                               anchor="w",
                               tags=(tag, "node", "name", "drawn"))
            if box[3] > top:
                cut = self._cut(box)
                self.c.create_line(cut[0], top, cut[2], top, fill=SHADE,
                                   tags=(tag, "node", "drawn"))
            top += PADDING * u * .7
        page = self.board.page_of(n)
        if page is None:                                # it's set when there's a moment (Board.catch_up)
            self._greeked(box, left, top, high, tag)
            return
        its = self.board.contents.shown(n) if n.kind == APP else None
        dim = missing and n.kind == NOTE                # (the copy of what's gone can be read as well as ever)
        self.words(n.id, page, left, top, box[3] - PADDING * u * .5, u, high >= EVERY_WORD, (tag, "node", "drawn"), dim)
        if its is not None and its.chart is not None:
            self._chart(its.chart, (left, top + page.height * u + 6 * u, box[2] - PADDING * u, box[3] - PADDING * u), u, tag)
        elif top + page.height * u > box[3] + 1 and (page.lines or page.figures) and box[3] - box[1] > 3 * high:
            strip = max(box[1], box[3] - 1.5 * high)
            self.c.create_rectangle(box[0] + 1, strip, box[2] - 1, box[3] - 1, fill=fill, outline="", tags=(tag, "node",
                                                                                                            "more", "drawn"))
            self.c.create_text((box[0] + box[2]) / 2, box[3] - .75 * high, text="▾ more", fill=MUTED, tags=(tag, "node",
                                                                                                            "more", "drawn"),
                               font=_pixels(ui_font(9), high * .8))

    def _tint(self, n: Node, box: Box, u: float, tag: str, titled: bool, missing: bool) -> float:
        """Give a node's title the colour and the icon of its category, unless Settings has it otherwise, or it's a note with a
        colour of its own. How many pixels of the title the icon takes."""
        if not self.board.contents.tinted or n.kind not in (NOTE, APP) or n.kind == NOTE and (n.color or missing):
            return 0
        its = CATEGORY_OF.get(n.of.get("kind"), "") if n.kind == APP else "basics"
        color, cut = CATEGORY_COLORS.get(its, ""), self._cut(box)
        if not color:                                   # (another version's, or somebody's own)
            return 0
        high = HEAD * u if titled else max(2, STRIP * u)
        if box[1] + high > cut[1]:
            self.c.create_rectangle(cut[0] + 1, max(cut[1], box[1]) + 1, cut[2], min(cut[3], box[1] + high),
                                    fill=mix(CARD, color, TINT) if titled else color, outline="", tags=(tag, "node", "drawn"))
        px = round(ICON * u)
        if not titled or px < 9 or px > 200:
            return 0
        pic = icon(self.c, "note" if n.kind == NOTE else its, px, color, 2.0)
        if pic is None:
            return 0
        self.c.create_image(box[2] - PADDING * u - px / 2, box[1] + HEAD * u / 2, image=pic, tags=(tag, "node", "drawn"))
        return px + PADDING * u / 2

    def _nested(self, n: Node, box: Box, u: float, tag: str, chosen: bool):
        """Another graph: its name, and a small picture of it."""
        its, contents = color_of(n.color, ""), self.board.contents
        if box[2] - box[0] < 22 and not chosen:
            self.c.create_rectangle(*box, fill=mix(CARD, its or LINE, .6), outline="", tags=(tag, "node", "drawn"))
            return
        there = contents.there(n)
        self.c.create_rectangle(*self._cut(box), fill=BOARD, width=2 if chosen else 1, tags=(tag, "node", "drawn"),
                                outline=ACCENT_HI if chosen else mix(CARD, its, .7) if its else LINE,
                                **{} if there else {"dash": (5, 4)})
        px = min(LARGEST, SIZES[0] * UNIT * u)
        head = HEAD * u if px >= EVERY_LINE else 0
        if head:
            its_font = font(self.family, 0, "b", False, u)
            left = box[0] + PADDING * u
            self.c.create_text(left, box[1] + head / 2, font=its_font,
                               text=self.shortened(its_font, contents.name(n), box[2] - left - PADDING * u),
                               fill=TEXT if there else MUTED, anchor="w", tags=(tag, "node", "name", "drawn"))
            self.c.create_line(box[0], box[1] + head, box[2], box[1] + head, fill=SHADE, tags=(tag, "node", "drawn"))
        graph, edge = contents.graph_of(n), min(PADDING * u, (box[2] - box[0]) * .06)
        area = box[0] + edge, box[1] + head + edge, box[2] - edge, box[3] - edge
        if graph is not None and (graph.nodes or graph.strokes):
            miniature.draw(self, graph, area, (tag, "node", "drawn"))
        elif head and area[3] - area[1] > 2 * px:
            said = ("This graph isn't there any more." if not there else "There's nothing on it yet." if graph is not None
                    else "It can't be read.")
            self.c.create_text((area[0] + area[2]) / 2, (area[1] + area[3]) / 2, text=said, fill=MUTED, justify="center",
                               font=font(self.family, 0, "", False, u), width=max(10, area[2] - area[0]),
                               tags=(tag, "node", "drawn"))
        elif not head:
            self._from_afar(n, contents.name(n), box, tag)

    def _chart(self, chart: Chart, box: Box, u: float, tag: str):
        """The bars of a node's chart: beside each other, or as the parts of one that lies on its side."""
        x0, y0, x1, y1 = box
        tags, most = (tag, "node", "drawn"), max((b[1] for b in chart.bars), default=0)
        if y1 - y0 < 10 * u or not chart.bars:
            return
        its_font = font(self.family, SMALL, "", False, u)
        if chart.rows:
            self._rows(chart, box, u, tags)
            return
        if chart.share:
            whole, x, high = sum(b[1] for b in chart.bars) or 1, x0, min(18 * u, y1 - y0)
            for _, n, color, _ in chart.bars:
                wide = (x1 - x0) * n / whole
                self.c.create_rectangle(x, y0, max(x + 1, x + wide - (1.5 * u if wide > 4 * u else 0)), y0 + high,
                                        fill=SHADE if color == REST else color or MUTED, outline="", tags=tags)
                x += wide
            x, y, line = x0, y0 + high + 8 * u, SIZES[SMALL] * UNIT * 1.6 * u
            for label, n, color, _ in chart.bars if chart.bars[0][0] else ():
                said = f"{label} {n:,.0f}"
                wide = self.width(its_font, said) + 26 * u
                if x > x0 and x + wide > x1:
                    x, y = x0, y + line
                if y + line > y1 + 6 * u:
                    break
                self.c.create_oval(x, y + 3 * u, x + 7 * u, y + 10 * u, fill=color or MUTED, outline="", tags=tags)
                self.c.create_text(x + 11 * u, y, text=said, font=its_font, fill=TEXT_DIM, anchor="nw", tags=tags)
                x += wide
            return
        base = y1 - SIZES[SMALL] * UNIT * 1.5 * u
        step = (x1 - x0) / len(chart.bars)
        for n, (label, value, color, _) in enumerate(chart.bars):
            x = x0 + n * step
            high = (base - y0) * value / most if most else 0
            if high:
                self.c.create_rectangle(x + step * .12, base - max(1.0, high), x + step * .88, base, fill=color or ACCENT_HI,
                                        outline="", tags=tags)
            if label and step * 7 > self.width(its_font, label):
                near = "w" if n == 0 else "e" if n == len(chart.bars) - 1 else "center"
                at = {"w": x, "e": x + step, "center": x + step / 2}[near]
                self.c.create_text(at, base + 3 * u, text=label, font=its_font, fill=MUTED, anchor="n" if near == "center" else
                                   "n" + near, tags=tags)
        self.c.create_line(x0, base, x1, base, fill=LINE, tags=tags)
        if most:
            self.c.create_text(x0, y0 - 2 * u, text=f"{most:,.0f}", font=its_font, fill=MUTED, anchor="nw", tags=tags)

    def _drawing(self, drawing: Drawing, box: Box, u: float, tag: str):
        """A drawing that a script made, in the size that there's room for."""
        c, tags, k = self.c, (tag, "node", "drawn"), (box[2] - box[0]) / drawing.wide
        for m in drawing.marks:
            at = [box[n % 2] + p * k for n, p in enumerate(m.points)]
            line, width = self._color(m.color) if m.color else "", max(1.0, m.width * k)
            if m.kind == "line":
                c.create_line(*at, fill=line or TEXT_DIM, width=width, tags=tags, capstyle="round", joinstyle="round",
                              dash="-" if m.dash else "", arrow="last" if m.arrow else "none",
                              arrowshape=(9 * k + width, 11 * k + width, 4 * k + width / 2))
            elif m.kind == "text":
                its = font(self.family, 0, "b" if m.bold else "", is_greek(m.text), m.size / SIZES[0] * k)
                c.create_text(*at[:2], text=m.text, font=its, fill=line or TEXT, tags=tags,
                              anchor={"left": "w", "right": "e"}.get(m.side, "center"))
            else:
                make = {"area": c.create_polygon, "box": c.create_rectangle, "oval": c.create_oval}[m.kind]
                fill = self._color(m.fill) if m.fill else ""
                make(*at, fill=fill, outline=line or ("" if fill else TEXT_DIM), width=width, tags=tags)

    def _rows(self, chart: Chart, box: Box, u: float, tags: tuple):
        """The bars of a chart, one to a line, each after its name and before its number."""
        x0, y0, x1, y1 = box
        its_font, high = font(self.family, SMALL, "", False, u), ROW_HIGH * u
        most, whole = max(b[1] for b in chart.bars) or 1, chart.whole or sum(b[1] for b in chart.bars) or 1
        said = [f"{b[1]:,.6g}" + (f"   {100 * b[1] / whole:.0f}%" if chart.whole is not None else "") for b in chart.bars]
        left = x0 + max(self.width(its_font, b[0]) for b in chart.bars) + 10 * u
        right = x1 - max(self.width(its_font, t) for t in said) - 8 * u
        for n, ((label, value, color, _), text) in enumerate(zip(chart.bars, said)):
            y = y0 + n * high
            if y + high * .8 > y1 + 8 * u:
                break
            self.c.create_text(left - 10 * u, y + high * .4, text=label, font=its_font, fill=TEXT_DIM, anchor="e", tags=tags)
            end = left + max(1.0, (right - left) * value / most) if right > left else left + 1
            self.c.create_rectangle(left, y + high * .08, end, y + high * .72, fill=color or ACCENT_HI, outline="", tags=tags)
            self.c.create_text(end + 6 * u, y + high * .4, text=text, font=its_font, fill=MUTED, anchor="w", tags=tags)

    def _from_afar(self, n: Node, name: str, box: Box, tag: str):
        """Only what it's called, or how it begins, as large as can be read, if there's room."""
        wide, high, px = box[2] - box[0], box[3] - box[1], 11 * self.board.s
        if wide < 4 * px or high < 1.5 * px:
            return
        text = name or " ".join(MARKS.sub(" ", _beginning(n.text[:400])).split())
        room = int(wide / (px * .55)) * max(1, min(3, int((high - px * .4) / (px * 1.4))))
        if len(text) > room:
            text = text[:max(1, room - 1)].rstrip() + "…"
        self.c.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, text=text, width=max(10, wide - px * .7),
                           justify="center",
                           font=_pixels(ui_font(9), px), fill=TEXT_DIM, tags=(tag, "node", "drawn"))

    def _greeked(self, box: Box, left: float, top: float, high: float, tag: str):
        """Lines for text that isn't set yet."""
        right, y = box[2] - (left - box[0]), top + high
        while y < min(box[3] - high, self.board.camera.view[3]) and right > left:
            self.c.create_line(left, y, right, y, fill=SHADE, width=max(1, high * .3), tags=(tag, "node", "drawn"))
            y += high * 2

    # ------------------------------------------------------------ text
    def words(self, node: str, page: Page, left: float, top: float, bottom: float, u: float, near: bool, tags: tuple,
              dim: bool = False):
        """Draw the lines of a page that fit above `bottom` and can be seen."""
        c, (_, above, _, below) = self.c, self.board.camera.view
        for s in page.shades:
            y0, y1 = top + s.y * u, min(top + (s.y + s.h) * u, bottom)
            if y0 < bottom and y1 > above - FAR and y0 < below + FAR:
                c.create_rectangle(left + s.x * u, max(y0, above - FAR), left + (s.x + s.w) * u, max(y1, y0 + 1), outline="",
                                   fill=LINE if s.rule else SHADE, tags=tags)
        for x, y, wide, high, figure in page.figures:
            area = left + x * u, top + y * u, left + (x + wide) * u, top + (y + high) * u
            if area[3] < bottom + 8 * u and area[3] > above - 100 and area[1] < below + 100:
                (self._drawing if isinstance(figure, Drawing) else self._chart)(figure, area, u, tags[0])
        for line in page.lines:
            y, high = top + line.y * u, line.h * u
            if y + high > bottom + high * .3:
                break
            if y + high < above - 100 or y > below + 100 or not line.pieces:
                continue
            if line.pieces[0].look == "picture":
                self._in_text(node, line.pieces[0], left, y, u, tags)
                continue
            base = y + line.over * u + (high - line.over * u) * .7
            if near:
                self._line(node, line.pieces, left, y, base, high, u, tags, dim)
            else:
                end, row = None, []
                for p in [*line.pieces, None]:          # what's next to each other is one item: a cell, or what's after a mark
                    if row and (p is None or abs(p.x - end) > .01 or p.greek != row[0].greek):
                        first = row[0]
                        its = font(self.family, first.level, "", first.greek, u)
                        c.create_text(left + first.x * u, base - self.ascent(its), text="".join(q.text for q in row), font=its,
                                      anchor="nw",
                                      fill=MUTED if dim else TEXT if first.look.startswith("#") else self._color(first.look),
                                      tags=tags)
                        row = []
                    if p is not None:
                        row.append(p)
                        end = p.x + p.w

    def _in_text(self, node: str, p: Piece, left: float, y: float, u: float, tags: tuple):
        """A picture in a note."""
        n, contents = self.board.node(node), self.board.contents
        path = contents.picture_file(n, p.link) if n is not None else None
        size = contents.pictures.size(path) if path else None
        if size is None:
            return
        box = left + p.x * u, y + 4 * u, left + (p.x + p.w) * u, y + (4 + p.w * size[1] / size[0]) * u
        made = contents.pictures.shown(path, box, self.board.camera.view) if self.board.may_read(n, path) else None
        if made is not None:
            item = self.c.create_image(made[1], made[2], image=made[0], anchor="nw", tags=tags)
        else:
            item = self.c.create_rectangle(*self._cut(box), fill=SHADE, outline="", tags=tags)
        self.pieces[item] = node, p, ()

    def _line(self, node: str, pieces: list[Piece], left: float, y: float, base: float, high: float, u: float,
              tags: tuple, dim: bool):
        """One line, a piece at a time."""
        c, end, x = self.c, None, 0.0
        for p in pieces:
            its = font(self.family, p.level, p.style, p.greek, u)
            if STRUCK in p.style:
                its = (*its, "overstrike")
            if p.look == "nowhere":
                its = (*its, "underline")
            # where the last one ended, or for a cell of a table, or the first, where it was set
            x = x if end is not None and abs(p.x - end) < .01 else left + p.x * u
            end = p.x + p.w
            wide = self.width(its, p.text)
            does = p.link is not None and p.link.kind == "do"
            if does and p.text.strip():                 # something to click
                c.create_rectangle(x - 6 * u, y + high * .02, x + self.width(its, p.text.rstrip()) + 6 * u, y + high * .98,
                                   fill=SURFACE_HI, outline="", tags=tags)
            if p.over:
                self._over(p.over, x, wide, y, u, tags)
            if MARKED in p.style or CODE in p.style and p.look != "program":
                c.create_rectangle(x, y + high * .1, x + wide, y + high * .92,
                                   fill=HIT_BG if MARKED in p.style else SURFACE_HI,
                                   outline="", tags=tags)
            elif p.back:
                c.create_rectangle(x, y + high * .06, x + wide, y + high * .96, fill=p.back, outline="", tags=tags)
            up = high * .22 if p.link is not None and p.link.kind == "foot" else 0
            item = c.create_text(x, base - self.ascent(its) - up, text=p.text, font=its, anchor="nw", tags=tags,
                                 fill=MUTED if dim else CODE_FG if CODE in p.style else TEXT if does else self._color(p.look))
            self.pieces[item] = node, p, its
            x += wide

    def _over(self, marks: str, x: float, wide: float, y: float, u: float, tags: tuple):
        """What's over a syllable of a line of verse: how long it is, and where a foot begins or the caesura is."""
        c, high = self.c, OVER_HIGH * u
        mid, thick = y + high * .62, max(1, round(1.4 * u))
        for sign in marks:
            if sign == "|":
                at = x + (wide / 2 if marks == "|" else 0)
                c.create_line(at, y + high * .15, at, y + high * 1.05, fill=MUTED, width=1, tags=tags)
            elif sign == "‖":
                for at in (x + wide / 2 - 1.2 * u, x + wide / 2 + 1.2 * u):
                    c.create_line(at, y + high * .15, at, y + high * 1.05, fill=WARN, width=1, tags=tags)
            else:
                draw_mark(c, sign, x + wide / 2, mid, max(2.0, min(4.4 * u, max(3 * u, wide * .42))), thick, ACCENT_HI, tags)

    @staticmethod
    def _color(look: str) -> str:
        if look.startswith("#"):
            return look
        if look.startswith("call "):
            return CALLOUTS.get(look[5:], ACCENT_HI)
        return LOOKS[look]

    def shortened(self, its: tuple, text: str, room: float) -> str:
        """A text, or as much of it as there's room for, with … after it."""
        if self.width(its, text) <= room:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if self.width(its, text[:mid] + "…") <= room else (lo, mid - 1)
        return text[:lo].rstrip() + "…" if lo else ""

    # ------------------------------------------------------------ lines
    def edge(self, e: Edge, tag: str, its: tuple[float, ...], scale: float, words: list[Box] = ()):
        """Draw a line along its curve on the plane. `words` are the boxes of those it's from and to: they're underlined."""
        cam, chosen = self.board.camera, e.id in self.board.chosen
        (x, y), k = (cam.x, cam.y), cam.k
        ox, oy = cam.origin
        color = ACCENT_HI if chosen else color_of(e.color, MUTED)
        its = tuple((v - y) * k + oy if n & 1 else (v - x) * k + ox for n, v in enumerate(its))
        for b in words:
            box = cam.box(b)
            if box[2] - box[0] > 3:
                self.c.create_line(box[0], box[3], box[2], box[3], fill=color, width=max(1, min(4 * self.board.s,
                                                                                                1.8 * scale * k)),
                                   tags=(tag, "edge", "drawn", "inword"))
        self.line(its, tag, color, e, scale * k, chosen, ("inword",) * bool(e.a_word or e.b_word))

    def line(self, its: tuple[float, ...], tag: str, color: str, e: Edge, u: float, chosen: bool = False,
             tags: tuple[str, ...] = ()):
        """Draw a line along a curve of the screen."""
        c, s = self.c, self.board.s
        width = min(5 * s, max(1.0, 1.6 * u)) + chosen
        head = min(16 * s, max(5.0, 9 * u))
        far = max(max(its[n::2]) - min(its[n::2]) for n in (0, 1))      # (with how far it swings out)
        if u < .1 and far < 12 and not chosen:          # from so far that it would be lost between its two marks
            return
        more = {"dash": DASHES[e.line]} if e.line in DASHES else {}
        arrows = ARROWS[e.a_arrow, e.b_arrow]
        look = {"fill": color, "width": width, "arrowshape": (head, head * 1.2, head * .45), "tags": (tag, "edge",
                                                                                                      "drawn", *tags), **more}
        if u < .22:                                     # from afar arrowheads would only be blots, and take long
            arrows = "none"
        if far < 5 * head:                              # so short that a curve can't be told from a straight line
            c.create_line(its[0], its[1], its[6], its[7], arrow=arrows if far > head else "none", **look)
        elif far < 3000:
            c.create_line(*its, smooth="raw", splinesteps=max(4, min(20, int(far / 9))), arrow=arrows, **look)
        else:
            x0, y0, x1, y1 = self.board.camera.view
            for row in seen_part(its, (x0 - 50, y0 - 50, x1 + 50, y1 + 50)):
                ends = row[:2] == list(its[:2]) and e.a_arrow, row[-2:] == list(its[6:]) and e.b_arrow
                c.create_line(*row, arrow=ARROWS[ends], **look)
        px = 12 * u
        if e.label and px >= 6 and px < LARGEST:
            x, y = on_curve(its, .5)
            its_font = _pixels(ui_font(9), px)
            text = c.create_text(x, y, text=e.label, font=its_font, justify="center",
                                 fill=mix(color, TEXT, .3) if e.color or chosen else TEXT_DIM,
                                 width=max(60, 200 * u), tags=(tag, "edge", "label", "drawn", *tags))
            b = c.bbox(text)
            if b:
                pad = px * .3
                back = c.create_rectangle(b[0] - pad, b[1] - 1, b[2] + pad, b[3] + 1, fill=BOARD, outline="",
                                          tags=(tag, "edge", "drawn", *tags))
                c.tag_lower(back, text)


def _pixels(its: tuple, px: float) -> tuple:
    """A font this many pixels high."""
    return (its[0], -max(1, round(px)), *its[2:])

