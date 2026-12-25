"""The scansion over the reader's verse lines: a strip of marks for each line, its feet as coloured bands."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
import unicodedata
from collections.abc import Callable
from typing import TYPE_CHECKING

from scriptorium.core.look import pick
from scriptorium.lang import lyric, meter
from scriptorium.ui.platform import notches
from scriptorium.ui.theme import ACCENT_HI, BG, F_SMALL, MUTED, WARN, mix

if TYPE_CHECKING:
    from scriptorium.ui.reader import Reader

# scansion: each foot's band and marks take the colour of its kind of foot
FOOT_COLORS = {"dactyl": ACCENT_HI, "spondee": pick("#4FC1C9", "#007680")}
OTHER_FOOT = pick("#B4B6C4", "#5A5C68")
FOOT_NAMES = {"LSS": "dactyl", "LL": "spondee", "SL": "iamb", "LS": "trochee", "SSS": "tribrach",
              "SSL": "anapaest", "SSSS": "proceleusmatic", "L": "half foot", "X": "half foot"}


def round_rect(c: tk.Canvas, x1, y1, x2, y2, r, **kw):
    r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def bands(text: str, sc: meter.Scansion, font: tkfont.Font, x0: int) -> dict:
    """Where the marks of a line go, that starts at x0: its feet (or a lyric line's parts) as bands {x1, x2, name, signs,
    final}; each syllable's mark (x, '–', '⏑' or '×', its foot); and the caesura's x."""
    widths: dict[int, int] = {}

    def x(i: int) -> int:
        if i not in widths:
            widths[i] = font.measure(text[:i])
        return widths[i]

    def boundary(i: int) -> int:
        """Where a foot beginning at offset i starts: mid-gap, when it starts a word."""
        if text[i].isspace():
            return x0 + (x(i) + x(i + 1)) // 2
        if i > 0 and text[i - 1].isspace():
            return x0 + (x(i - 1) + x(i)) // 2
        return x0 + x(i)

    metre, sylls = sc.metre, sc.syllables
    last = len(sylls) - 1
    groups: list[list[int]] = []
    for k, syl in enumerate(sylls):
        if not groups or (syl.first_in_slot and (metre.feet or syl.slot in metre.bars)):
            groups.append([])
        groups[-1].append(k)
    feet, marks = [], []
    for n, g in enumerate(groups):
        first = sylls[g[0]]
        x1 = boundary(first.onset) if n else x0 + x(first.onset)
        if n + 1 < len(groups):
            x2 = boundary(sylls[groups[n + 1][0]].onset)
        else:                               # to the end of the last word
            e = sylls[g[-1]].end
            while e < len(text) and (text[e].isalnum() or unicodedata.combining(text[e])):
                e += 1
            x2 = x0 + x(e)
        signs = ["X" if k == last or sylls[k].anceps else sylls[k].length for k in g]
        pat = "".join(signs)
        name = FOOT_NAMES.get(pat.replace("X", "L") if len(pat) > 1 else pat, "foot") if metre.feet else ""
        for k, sign in zip(g, signs):
            syl = sylls[k]
            marks.append((x0 + (x(syl.start) + x(syl.end)) // 2, "×" if sign == "X" else meter.MARK[sign], n))
        feet.append({"x1": x1, "x2": x2, "name": name, "final": g[-1] == last,
                     "signs": " ".join("×" if sign == "X" else meter.MARK[sign] for sign in signs)})
    cx = None if sc.caesura is None else x0 + (x(sc.caesura) + x(sc.caesura + 1)) // 2
    return {"feet": feet, "marks": marks, "caesura": cx, "by_foot": metre.feet, "metre": metre.name}


def draw_mark(c: tk.Canvas, sign: str, mx: float, mid: float, hw: float, width: float, color: str, tag=()):
    """A bar for a long syllable, a cup for a short one, or × for one that may be either. hw: half how wide it may be."""
    if sign == "–":
        c.create_line(mx - hw, mid, mx + hw, mid, fill=color, width=width + 0.6, tags=tag)
    elif sign == "⏑":
        r = hw * 0.8
        c.create_arc(mx - r, mid - 1.6 * r, mx + r, mid + 0.4 * r, start=180, extent=180, style="arc", outline=color,
                     width=width, tags=tag)
    else:
        r = hw * 0.6
        c.create_line(mx - r, mid - r, mx + r, mid + r, fill=color, width=width, tags=tag)
        c.create_line(mx - r, mid + r, mx + r, mid - r, fill=color, width=width, tags=tag)


def draw_bands(c: tk.Canvas, row: dict, s: float, size: int, top: int, h: int, say: Callable[[str], None]):
    """Draw a line's bands and marks on a canvas, h high, from `top` down: each foot a rounded band of its own, with a gap
    before the next, tinted by the kind of foot (dactyl violet, spondee teal, any other grey; a lyric line's parts all
    violet, or grey if its metre has no name); and an orange double line at the caesura. Pointing at a foot names it, with
    say(); going away from it says ""."""
    feet, marks = row["feet"], row["marks"]
    gap = max(3, round(3.5 * s))            # each side of a boundary
    half = max(4, int(size * 0.3 * s))
    lw = max(2, round(1.8 * s))
    mid = top + h // 2 + max(1, round(s))
    colors, inside = [], []
    whole = 0
    for n, ft in enumerate(feet):
        color = FOOT_COLORS.get(ft["name"], OTHER_FOOT) if row["by_foot"] else ACCENT_HI if row["metre"] else OTHER_FOOT
        colors.append(color)
        x1 = ft["x1"] + (gap if n else 0)
        x2 = ft["x2"] - (gap if n + 1 < len(feet) else 0)
        inside.append((x1 + 2, x2 - 2))
        round_rect(c, x1, top + 1, x2, top + h - 1, max(3, round(5 * s)), fill=mix(BG, color, 0.17 if n % 2 else 0.24),
                   outline="", tags=(f"f{n}",))
        if row["by_foot"]:
            if ft["name"] == "half foot":
                tip = f"Half foot:  {ft['signs']}"
            else:
                whole += 1
                tip = f"Foot {whole}: {ft['name']}   {ft['signs']}"
            if ft["final"] and ft["signs"].endswith("×"):
                tip += "   (the line's last syllable may be long or short)"
        elif not row["metre"]:
            tip = f"Long and short as its words are; no metre the app can name:   {ft['signs']}"
        elif row.get("sung"):
            tip = f"{row['metre']}:   " + "  |  ".join(x["signs"] for x in feet)
        else:
            tip = f"Part {n + 1} of the line:   {ft['signs']}"
        c.tag_bind(f"f{n}", "<Enter>", lambda e, tip=tip: say(tip))
        c.tag_bind(f"f{n}", "<Leave>", lambda e: say(""))
    for j, (mx, m, n) in enumerate(marks):
        near = min((abs(mx - marks[i][0]) for i in (j - 1, j + 1)
                    if 0 <= i < len(marks) and marks[i][2] == n), default=4 * half)
        hw = max(3, min(half, near // 2 - 1))       # crowded marks shrink rather than touch
        lo, hi = inside[n]                          # and stay inside their own foot's band
        hw = max(3, min(hw, (hi - lo) // 2))
        mx = min(max(mx, lo + hw), hi - hw)
        color, tag = colors[n], (f"f{n}",)
        draw_mark(c, m, mx, mid, hw, lw, color, tag)
    if row["caesura"] is not None:
        cx = row["caesura"]
        c.create_line(cx - 2, top, cx - 2, top + h, fill=WARN, width=max(1, round(s)))
        c.create_line(cx + 1, top, cx + 1, top + h, fill=WARN, width=max(1, round(s)))


class ScansionStrips:
    """Makes the strips, and keeps them until the page is drawn again."""

    def __init__(self, reader: Reader, text: tk.Text):
        self.r, self.text, self.s = reader, text, reader.s
        self._scan_canvases: list[tuple[tk.Canvas, int]] = []       # each strip, and how wide it would like to be
        self._ends: list[int] = []              # where each line that scans ends, from the left of the text area
        self._room = 0                          # and how far one could go when the page was drawn

    def measure(self, font: tkfont.Font, left: int):
        """The verse font, and where a line starts, from the left of the text area."""
        self._vfont, self._verse_x0 = font, left

    def clear(self):
        """Take the strips away, before the page is drawn again."""
        for c, _ in self._scan_canvases:
            c.destroy()
        self._scan_canvases, self._ends = [], []

    def trim(self, room: int):
        """Keep the strips within this much room: one that's wider than the text area would let the text slide sideways."""
        for c, width in self._scan_canvases:
            if int(c.cget("width")) != min(width, room):
                c.config(width=min(width, room))

    def other_lines_fit(self, room: int) -> bool:
        """Whether other lines than when the page was drawn would have a strip, with this much room."""
        return any((end > room) != (end > self._room) for end in self._ends)

    def marks_row(self, pidx: int, text: str, room: int):
        """What goes over a verse line, x from the left of the text area: its feet (or a
        lyric line's parts) as bands {x1, x2, name, signs, final}; each syllable's mark
        (x, '–', '⏑' or '×', its foot); and the caesura's x. None when the line doesn't
        scan or wouldn't fit on one screen line."""
        sc = self.r.metres.scan(pidx, text)
        if sc is None:
            return None
        f, x0 = self._vfont, self._verse_x0
        self._room = room
        self._ends.append(x0 + f.measure(text))
        if self._ends[-1] > room:
            return None
        return {**bands(text, sc, f, x0), "room": room, "sung": lyric.kind_of(sc) != "" or not sc.metre.name,
                "heading": self.r.metres.heading(pidx)}

    def marks_canvas(self, row) -> tk.Canvas:
        """A strip as wide as the line, with its bands and marks (draw_bands). Pointing at a foot names it in the status
        line. Where a sung metre begins, its name is after the line."""
        s, size, t = self.s, self.r.font_size, self.text
        h = max(12, int(size * 0.8 * s))
        width = (row["feet"][-1]["x2"] if row["feet"] else 0) + int(size * s)
        c = tk.Canvas(t, width=width, height=h, bg=BG, highlightthickness=0, bd=0, cursor="arrow")
        draw_bands(c, row, s, size, 0, h, lambda tip: self.r.status.config(text=tip) if tip else self.r.hint())
        if row["heading"]:
            name = c.create_text(width, h // 2, text=row["heading"], anchor="w", font=F_SMALL, fill=MUTED)
            end = c.bbox(name)[2]
            if end <= row["room"]:
                width = end
            else:
                c.delete(name)
        c.config(width=min(width, row["room"]))
        # the strip mustn't stop the text scrolling under the mouse
        c.bind("<MouseWheel>", lambda e: (t.yview_scroll(int(-notches(e)) * 4, "units"), "break")[1])
        self._scan_canvases.append((c, width))
        return c
