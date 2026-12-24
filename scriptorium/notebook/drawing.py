"""A drawing as shapes, and as a file: SVG, which stays sharp at any size, or a PNG as large as is wanted. (A graph is
made into shapes by ui/graph/sheet.py, which reads them off the canvas it's drawn on.)

The PNG is drawn with Pillow, a part at a time and twice as large, so that a large one doesn't fill the memory and its
lines are smooth. Letters are drawn with the font files that the fonts' names lead to (Fonts); one that has no such letter
hands it on to another that does."""
from __future__ import annotations

import base64
import io
import math
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from html import escape

from scriptorium.notebook.arrange import Box
from scriptorium.notebook.ink import BROAD, edge

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:                                     # run from the sources without Pillow
    Image = ImageDraw = ImageFont = None

FINE, TILE = 2, 1024                                    # drawn so many times as large, in parts of so many pixels
FONT_FILES = (".ttf", ".otf", ".ttc")
OTHERS = ("Segoe UI", "Segoe UI Symbol", "Palatino Linotype", "Cambria Math", "Helvetica Neue", "Apple Symbols",
          "Times New Roman",
          # that may have a letter
          "Arial Unicode MS", "DejaVu Sans", "Noto Sans", "Noto Sans Symbols2", "FreeSerif", "Arial")


@dataclass(frozen=True)
class Shape:
    """Something drawn. kind: "box", "oval", "area" (a closed shape), "line" (`points` are x, y in a row; if it's `curved`, a
    first place and then three for each part, as Bézier curves have them), "text", "picture", or "ink" (`points` are x, y,
    width of a stroke of the pen). `fill` is the colour inside, or of a line, a text or ink; `line` that of the edge."""
    kind: str
    points: tuple[float, ...]
    fill: str = ""
    line: str = ""
    width: float = 1.0
    dash: tuple[float, ...] = ()
    curved: bool = False
    text: str = ""
    font: tuple = ()                                    # (its family, how many pixels high, "bold", "italic", …)
    wide: float = 0.0                                   # how wide a text is on the screen
    picture: object = None                              # one of Pillow's
    nib: str = ""
    clip: Box | None = None                             # only what's in this box can be seen

    def box(self) -> Box:
        """The box that it's in, with some room."""
        if self.kind == "text":
            x, y = self.points
            return x - 4, y - 1.2 * self.font[1], x + self.wide + 4, y + .5 * self.font[1]
        n = 3 if self.kind == "ink" else 2
        xs, ys = self.points[0::n], self.points[1::n]
        half = max(self.points[2::3]) if self.kind == "ink" else self.width + 2
        return min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half


def recolored(shapes: Iterable[Shape], new: Callable[[str], str]) -> list[Shape]:
    """The same in other colours."""
    return [replace(s, fill=new(s.fill) if s.fill else "", line=new(s.line) if s.line else "") for s in shapes]


def arrowhead(tip: tuple[float, float], back: tuple[float, float], size: float, width: float) -> tuple[float, ...]:
    """The three corners of an arrowhead, and where the line goes into it: at the end of a line that comes from `back`."""
    dx, dy = tip[0] - back[0], tip[1] - back[1]
    far = math.hypot(dx, dy) or 1.0
    dx, dy = dx / far, dy / far
    out = size * .45 + width / 2
    x, y = tip[0] - dx * size * 1.2, tip[1] - dy * size * 1.2
    return (*tip, x - dy * out, y + dx * out, tip[0] - dx * size, tip[1] - dy * size, x + dy * out, y - dx * out)


def outline(points: tuple[float, ...], nib: str) -> list[tuple[float, ...]]:
    """What a stroke of the pen covers, as closed shapes that all go round the same way."""
    pts = [points[n:n + 3] for n in range(0, len(points), 3)]
    if nib == BROAD:
        out = []
        for (ax, ay, w), (bx, by, _) in zip(pts, pts[1:]):
            dx, dy, _ = edge(w)
            its = (ax - dx, ay - dy, ax + dx, ay + dy, bx + dx, by + dy, bx - dx, by - dy)
            turned = sum(its[n] * its[(n + 3) % 8] - its[(n + 2) % 8] * its[n + 1] for n in range(0, 8, 2)) < 0
            out.append(tuple(v for n in range(6, -1, -2) for v in its[n:n + 2]) if turned else its)
        return out
    left, right = [], []
    for n, (x, y, w) in enumerate(pts):
        a, b = pts[max(0, n - 1)], pts[min(len(pts) - 1, n + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        far = math.hypot(dx, dy) or 1.0
        dx, dy = -dy / far * w / 2, dx / far * w / 2
        left.append((x + dx, y + dy))
        right.append((x - dx, y - dy))
    return [tuple(v for p in [*left, *reversed(right)] for v in p)]


# ---------------------------------------------------------------- SVG

def svg(shapes: Iterable[Shape], w: float, h: float, back: str) -> str:
    """The drawing as an SVG file."""
    out, clips = [], {}

    def n(v: float) -> str:
        return f"{v:.2f}".rstrip("0").rstrip(".")

    def look(s: Shape) -> str:
        its = f' fill="{s.fill}"' if s.fill else ' fill="none"'
        if s.line:
            its += f' stroke="{s.line}" stroke-width="{n(s.width)}"'
        return its + (f' stroke-dasharray="{" ".join(map(n, s.dash))}"' if s.dash and s.line else "")
    for s in shapes:
        p, clip = s.points, ""
        if s.clip is not None:
            name = clips.setdefault(s.clip, f"c{len(clips)}")
            clip = f' clip-path="url(#{name})"'
        if s.kind == "box":
            out.append(f'<rect x="{n(p[0])}" y="{n(p[1])}" width="{n(p[2] - p[0])}" height="{n(p[3] - p[1])}"{look(s)}{clip}/>')
        elif s.kind == "oval":
            out.append(f'<ellipse cx="{n((p[0] + p[2]) / 2)}" cy="{n((p[1] + p[3]) / 2)}" rx="{n((p[2] - p[0]) / 2)}" '
                       f'ry="{n((p[3] - p[1]) / 2)}"{look(s)}{clip}/>')
        elif s.kind in ("area", "line"):
            rest = " ".join(f"{n(x)},{n(y)}" for x, y in zip(p[2::2], p[3::2]))
            way = f"M{n(p[0])},{n(p[1])} {'C' if s.curved else 'L'}{rest}" + (" Z" if s.kind == "area" else "")
            its = look(s) if s.kind == "area" else look(replace(s, fill="", line=s.fill)) + ' stroke-linecap="butt"'
            out.append(f'<path d="{way}"{its}{clip}/>')
        elif s.kind == "ink":
            way = " ".join("M" + " ".join(f"{n(a)},{n(b)}" for a, b in zip(q[0::2], q[1::2])) + "Z" for q in outline(p, s.nib))
            ends = "" if s.nib else "".join(f'<circle cx="{n(p[k])}" cy="{n(p[k + 1])}" r="{n(p[k + 2] / 2)}"/>'
                                            for k in (0, len(p) - 3))
            edge_ = f' stroke="{s.fill}" stroke-width="{n(edge(p[2])[2])}" stroke-linejoin="round"' if s.nib else ""
            out.append(f'<g fill="{s.fill}"{edge_}{clip}><path d="{way}"/>{ends}</g>')
        elif s.kind == "text":
            family, px, *how = s.font
            more = "".join(f' {k}="{v}"' for word, k, v in (("bold", "font-weight", "bold"), ("italic", "font-style",
                                                                                              "italic"))
                           if word in how)
            lines = " ".join(v for word, v in (("underline", "underline"), ("overstrike", "line-through")) if word in how)
            more += f' text-decoration="{lines}"' if lines else ""
            more += f' textLength="{n(s.wide)}" lengthAdjust="spacingAndGlyphs"' if s.wide > 0 and s.text.strip() else ""
            weight = ' font-weight="600"' if family.endswith("Semibold") and "bold" not in how else ""
            its = f"{escape(family, quote=True)}, {escape(family.removesuffix(' Semibold'), quote=True)}"
            out.append(f'<text x="{n(p[0])}" y="{n(p[1])}" font-family="{its}" font-size="{n(px)}"{weight}{more} fill="{s.fill}" '
                       f'xml:space="preserve"{clip}>{escape(s.text, quote=False)}</text>')
        elif s.kind == "picture" and s.picture is not None:
            data, kind = io.BytesIO(), "png" if s.picture.mode == "RGBA" and s.picture.getextrema()[3][0] < 250 else "jpeg"
            (s.picture if kind == "png" else s.picture.convert("RGB")).save(data, kind,
                                                                            **{} if kind == "png" else {"quality": 92})
            out.append(f'<image x="{n(p[0])}" y="{n(p[1])}" width="{n(p[2] - p[0])}" height="{n(p[3] - p[1])}" '
                       f'preserveAspectRatio="none" href="data:image/{kind};base64,{base64.b64encode(data.getvalue()).decode()}"{clip}/>')
    defs = "".join(f'<clipPath id="{name}"><rect x="{n(b[0])}" y="{n(b[1])}" width="{n(b[2] - b[0])}" '
                   f'height="{n(b[3] - b[1])}"/></clipPath>'
                   for b, name in clips.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{n(w)}" height="{n(h)}" viewBox="0 0 {n(w)} {n(h)}">\n'
            f'<defs>{defs}</defs>\n<rect width="100%" height="100%" fill="{back}"/>\n' + "\n".join(out) + "\n</svg>\n")


# ---------------------------------------------------------------- PNG

class Fonts:
    """The files of fonts, by the names Tk has for them. `folders` is where they are; they're looked through once."""

    def __init__(self, folders: Iterable[str]):
        self.folders = list(folders)
        self._files: dict[tuple[str, bool, bool], tuple[str, int]] | None = None
        self._made: dict[tuple, object] = {}
        self._has: dict[tuple, bool] = {}

    def _look(self) -> dict[tuple[str, bool, bool], tuple[str, int]]:
        """{(a family, bold?, italic?): (its file, which of the fonts in it)}"""
        if self._files is None:
            self._files = {}
            for folder in self.folders:
                for where, _, names in os.walk(folder):
                    for name in sorted(names):
                        if name.lower().endswith(FONT_FILES):
                            self._take(os.path.join(where, name))
        return self._files

    def _take(self, path: str):
        for k in range(16 if path.lower().endswith(".ttc") else 1):
            try:
                family, style = ImageFont.truetype(path, 12, index=k).getname()
            except (OSError, ValueError):
                return
            family, style = family or "", style or ""
            bold, italic = "bold" in style.lower().split(), any(x in style.lower() for x in ("italic", "oblique"))
            plain = " ".join(w for w in style.split() if w.lower() not in ("bold", "italic", "oblique", "regular",
                                                                           "roman", "book"))
            for its in {family, f"{family} {plain}".strip()} if not plain else {f"{family} {plain}"}:
                self._files.setdefault((its.casefold(), bold, italic), (path, k))

    def get(self, family: str, px: float, how: Iterable[str] = ()):
        """A font of this many pixels, or None if there's no file for it."""
        bold, italic, size = "bold" in how, "italic" in how, max(1, round(px))
        key = (family, size, bold, italic)
        if key not in self._made:
            files = self._look()
            its = next((files[k] for k in ((family.casefold(), bold, italic), (family.casefold(), False, italic),
                                           (family.casefold(), bold, False), (family.casefold(), False,
                                                                              False)) if k in files), None)
            self._made[key] = ImageFont.truetype(its[0], size, index=its[1]) if its is not None else None
        return self._made[key]

    def has(self, font, letter: str) -> bool:
        """Whether a font has a letter: it would draw something else than for one that no font has."""
        key = (font.path, font.index, letter)
        if key not in self._has:
            try:
                its, none = (bytes(font.getmask(c, "L")) for c in (letter, "\U0010fffe"))
                self._has[key] = letter.isspace() or its != none
            except (OSError, ValueError):
                self._has[key] = False
        return self._has[key]

    def runs(self, text: str, family: str, px: float, how: Iterable[str]) -> list[tuple[str, object]]:
        """A text in stretches that one font has all the letters of: [(the stretch, the font)]."""
        first = self.get(family, px, how)
        out: list[list] = []
        for c in text:
            font = first
            if first is None or not self.has(first, c):
                font = next((f for name in OTHERS if (f := self.get(name, px, how)) is not None and self.has(f, c)), first)
            if font is None:
                continue
            if out and out[-1][1] is font:
                out[-1][0] += c
            else:
                out.append([c, font])
        return [(t, f) for t, f in out]


def png(shapes: list[Shape], w: int, h: int, back: str, fonts: Fonts, stop: Callable[[], bool] = lambda: False):
    """The drawing as one of Pillow's pictures, or None if it was told to stop."""
    out = Image.new("RGB", (w, h), back)
    boxes = [s.box() for s in shapes]
    for top in range(0, h, TILE):
        for left in range(0, w, TILE):
            if stop():
                return None
            right, bottom = min(w, left + TILE), min(h, top + TILE)
            here = [s for s, b in zip(shapes, boxes) if b[0] < right and b[2] > left and b[1] < bottom and b[3] > top]
            if here:
                part = Image.new("RGB", ((right - left) * FINE, (bottom - top) * FINE), back)
                _paint(part, here, left, top, fonts)
                out.paste(part.reduce(FINE), (left, top))
    return out


def _paint(part, shapes: list[Shape], left: int, top: int, fonts: Fonts):
    """Draw shapes on a part of the picture that begins at this place."""
    d = ImageDraw.Draw(part)

    def at(p: Iterable[float]) -> list[float]:
        return [(v - (top if n & 1 else left)) * FINE for n, v in enumerate(p)]
    for s in shapes:
        if s.clip is not None:                          # (on a copy, of which only what's in the box is taken)
            b = [round(v) for v in at(s.clip)]
            b = [max(0, b[0]), max(0, b[1]), min(part.width, b[2]), min(part.height, b[3])]
            if b[2] > b[0] and b[3] > b[1]:
                copy = part.copy()
                _paint(copy, [replace(s, clip=None)], left, top, fonts)
                part.paste(copy.crop(b), b[:2])
            continue
        width = max(1, round(s.width * FINE))
        if s.kind in ("box", "oval"):
            b = at(s.points)
            (d.rectangle if s.kind == "box" else d.ellipse)(b, fill=s.fill or None,
                                                            outline=s.line if s.line and not s.dash else None,
                                                            width=width)
            if s.line and s.dash:
                x0, y0, x1, y1 = b
                _dashed(d, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], s, width, s.line)
        elif s.kind == "area":
            p = at(s.points)
            d.polygon(list(zip(p[0::2], p[1::2])), fill=s.fill or None, outline=s.line or None, width=width)
        elif s.kind == "line":
            p = at(_flat(s.points) if s.curved else s.points)
            pts = list(zip(p[0::2], p[1::2]))
            if s.dash:
                _dashed(d, pts, s, width, s.fill)
            else:
                d.line(pts, fill=s.fill, width=width, joint="curve")
        elif s.kind == "ink":
            for its in outline(s.points, s.nib):
                p = at(its)
                d.polygon(list(zip(p[0::2], p[1::2])), fill=s.fill)
            p = s.points
            if s.nib:
                thick = max(1, round(edge(p[2])[2] * FINE))
                for its in outline(p, s.nib):
                    q = at(its)
                    q = list(zip(q[0::2], q[1::2]))
                    d.line([*q, q[0]], fill=s.fill, width=thick)
            else:                                       # (the bends, which the sides of a stroke cut off)
                for n in range(0, len(p), 3):
                    x, y = at(p[n:n + 2])
                    r = p[n + 2] / 2 * FINE
                    d.ellipse((x - r, y - r, x + r, y + r), fill=s.fill)
        elif s.kind == "picture" and s.picture is not None:
            x0, y0, x1, y1 = (round(v) for v in at(s.points))
            size = max(1, x1 - x0), max(1, y1 - y0)
            seen = max(0, -x0), max(0, -y0), min(size[0], part.width - x0), min(size[1], part.height - y0)
            if seen[2] > seen[0] and seen[3] > seen[1]:
                kx, ky = s.picture.width / size[0], s.picture.height / size[1]
                its = s.picture.resize((seen[2] - seen[0], seen[3] - seen[1]), Image.Resampling.BICUBIC,
                                       box=(seen[0] * kx, seen[1] * ky, seen[2] * kx, seen[3] * ky))
                part.paste(its, (x0 + seen[0], y0 + seen[1]), its if its.mode == "RGBA" else None)
        elif s.kind == "text" and s.text.strip():
            _text(d, s, at(s.points), fonts)


def _text(d, s: Shape, at: list[float], fonts: Fonts):
    """Draw a text, as wide as it is on the screen."""
    family, px, *how = s.font
    x, y = at
    runs = fonts.runs(s.text, family, px * FINE, how)
    whole = sum(f.getlength(t) for t, f in runs) or 1.0
    # (the letters are where Tk had them: each stretch, or if it's off, word)
    k = s.wide * FINE / whole if s.wide > 0 else 1.0
    for text, font in runs:
        words, n = [], 0
        while n < len(text):
            m = n + 1
            while m < len(text) and not (text[m - 1].isspace() and not text[m].isspace()):
                m += 1
            words.append(text[n:m])
            n = m
        for word in words:
            d.text((x, y), word, fill=s.fill, font=font, anchor="ls")
            x += font.getlength(word) * k
    for word, up in (("underline", -.12), ("overstrike", .28)):
        if word in how:
            thick = max(1, round(px * FINE * .06))
            d.line((at[0], y - up * px * FINE, x, y - up * px * FINE), fill=s.fill, width=thick)


def _dashed(d, pts: list[tuple[float, float]], s: Shape, width: int, color: str):
    """A line with gaps in it."""
    gaps, k, left, on = [max(1.0, v * FINE) for v in s.dash], 0, 0.0, True
    left = gaps[0]
    for a, b in zip(pts, pts[1:]):
        far, done = math.dist(a, b), 0.0
        while done < far:
            step = min(left, far - done)
            if on:
                d.line([(a[0] + (b[0] - a[0]) * t / far, a[1] + (b[1] - a[1]) * t / far) for t in (done, done + step)],
                       fill=color, width=width)
            done, left = done + step, left - step
            if left <= 1e-9:
                k = (k + 1) % len(gaps)
                left, on = gaps[k], not on


def _flat(p: tuple[float, ...]) -> list[float]:
    """Bézier curves as short straight lines."""
    out = list(p[:2])
    for n in range(0, len(p) - 7, 6):
        ax, ay, bx, by, cx, cy, dx, dy = p[n:n + 8]
        many = max(6, min(80, int((math.dist((ax, ay), (bx, by)) + math.dist((bx, by), (cx, cy)) + math.dist((cx, cy),
                                                                                                             (dx, dy))) / 6)))
        for j in range(1, many + 1):
            t = j / many
            u = 1 - t
            out += [u ** 3 * ax + 3 * u * u * t * bx + 3 * u * t * t * cx + t ** 3 * dx,
                    u ** 3 * ay + 3 * u * u * t * by + 3 * u * t * t * cy + t ** 3 * dy]
    return out
