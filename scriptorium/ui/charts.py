"""A small bar chart for Tk: thin bars with rounded tops, recessive grid,
values on hover."""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont

from scriptorium.core.look import pick
from scriptorium.ui.theme import BG, F_SMALL, LINE, MUTED, SURFACE, TEXT

BASELINE = pick("#4A4B57", "#A9A598")       # the line a chart stands on
UNDER = pick("#2D2E37", "#E6E3DA")          # behind the bar the mouse is on


def _nice_max(v: float) -> float:
    if v <= 0:
        return 1
    exp = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * exp:
            return m * exp
    return 10 * exp


class BarChart(tk.Canvas):
    """bars: list of (x_label, value, color, tooltip_text)."""

    def __init__(self, parent, scale: float, height: int = 180, label_every: int = 1, **kw):
        super().__init__(parent, height=int(height * scale), bg=SURFACE,
                         highlightthickness=0, **kw)
        self.s = scale
        self.bars: list = []
        self.label_every = label_every
        self._geom: list = []
        self._hover = None
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))

    def set_data(self, bars, label_every: int | None = None):
        """Show other bars, and label only every so many of them."""
        self.bars = bars
        if label_every:
            self.label_every = label_every
        self._hover = None
        self.draw()

    def draw(self):
        """Draw it all again, at the size it has now."""
        self.delete("all")
        s = self.s
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or not self.bars:
            return
        top_val = _nice_max(max(v for _, v, _, _ in self.bars))
        widest = tkfont.Font(root=self, font=F_SMALL).measure(f"{top_val:,.0f}")
        left, right, top, bottom = max(34 * s, widest + 8 * s), 6 * s, 10 * s, 22 * s
        pw, ph = w - left - right, h - top - bottom
        base = top + ph

        for frac in (0, 0.5, 1):
            y = base - ph * frac
            self.create_line(left, y, w - right, y, fill=LINE if frac else BASELINE)
            val = top_val * frac
            txt = f"{val:,.0f}" if val == int(val) else f"{val:.1f}"
            self.create_text(left - 6 * s, y, text=txt, anchor="e", fill=MUTED, font=F_SMALL)

        n = len(self.bars)
        slot = pw / n
        gap = max(2 * s, slot * 0.22)
        bw = max(2.0, slot - gap)
        r = min(4 * s, bw / 2)
        self._geom = []
        for i, (label, value, color, _) in enumerate(self.bars):
            x0 = left + i * slot + gap / 2
            x1 = x0 + bw
            bh = ph * value / top_val
            y0 = base - bh
            self._geom.append((x0 - gap / 2, x0 + slot - gap / 2, x0, x1, y0))
            if value > 0:
                self._bar(x0, y0, x1, base, min(r, bh / 2), color, tags=("bar", f"b{i}"))
            if i % self.label_every == 0 or i == n - 1 and self.label_every == 1:
                name = self.create_text((x0 + x1) / 2, base + 5 * s, text=label, anchor="n", fill=MUTED, font=F_SMALL)
                self.move(name, min(0, w - 2 - self.bbox(name)[2]), 0)          # the last one can be wider than its bar
        if self._hover is not None:
            self._draw_tooltip(self._hover)

    def _bar(self, x0, y0, x1, y1, r, color, tags):
        if r < 1:
            self.create_rectangle(x0, y0, x1, y1, fill=color, outline="", tags=tags)
            return
        self.create_rectangle(x0, y0 + r, x1, y1, fill=color, outline="", tags=tags)
        self.create_rectangle(x0 + r, y0, x1 - r, y0 + r, fill=color, outline="", tags=tags)
        for cx in (x0, x1 - 2 * r):
            self.create_oval(cx, y0, cx + 2 * r, y0 + 2 * r, fill=color, outline="", tags=tags)

    def _motion(self, e):
        idx = None
        for i, (sx0, sx1, *_rest) in enumerate(self._geom):
            if sx0 <= e.x < sx1:
                idx = i
                break
        self._set_hover(idx)

    def _set_hover(self, idx):
        if idx == self._hover:
            return
        self._hover = idx
        self.delete("tip")
        self.delete("hl")
        if idx is not None:
            self._draw_tooltip(idx)

    def _draw_tooltip(self, idx):
        s = self.s
        sx0, sx1, x0, x1, y0 = self._geom[idx]
        h = self.winfo_height()
        self.create_rectangle(sx0, 10 * s, sx1, h - 22 * s, fill=UNDER, outline="", tags="hl")
        self.tag_lower("hl")
        text = self.bars[idx][3]
        tid = self.create_text(0, 0, text=text, anchor="nw", fill=TEXT, font=F_SMALL, tags="tip")
        bx0, by0, bx1, by1 = self.bbox(tid)
        tw, th = bx1 - bx0, by1 - by0
        pad = 6 * s
        cx = (x0 + x1) / 2
        tx = min(max(cx - tw / 2, pad), self.winfo_width() - tw - pad)
        ty = max(pad, min(y0, h - 22 * s) - th - 3 * pad)
        self.coords(tid, tx, ty)
        rect = self.create_rectangle(tx - pad, ty - pad / 1.5, tx + tw + pad, ty + th + pad / 1.5,
                                     fill=BG, outline=LINE, tags="tip")
        self.tag_raise(tid, rect)
