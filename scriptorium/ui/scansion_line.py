"""The line of verse on the Practice page's Scansion tab, with your marks over it: a box over each syllable, or the feet you
chose. Once it's checked, how it scans is over that, as the reader shows it."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import font as tkfont

from scriptorium.lang import scan_help
from scriptorium.lang.meter import LONG, MARK as SIGN, SHORT
from scriptorium.texts.scansion_drill import MARK, Line
from scriptorium.ui import keys
from scriptorium.ui.scansion_strips import FOOT_COLORS, FOOT_NAMES, bands, draw_bands, draw_mark, round_rect
from scriptorium.ui.theme import ACCENT_HI, BG, GOOD, MUTED, SURFACE_HI, TEXT, WARN, mix

SIZES = range(24, 9, -1)                # of the letters: the largest that the whole line fits in


class LineToScan(tk.Canvas):
    """The canvas. `marks` has your mark for each syllable ("L", "S", or "" for none yet), `feet` the foot you chose for each
    of Line.feet ("LSS", "LL" or ""), and `at` is the syllable the keys mark. changed() is called when you mark one, ask(k)
    when you click one after it's been checked, and say(text) with a foot's name while you point at it."""

    def __init__(self, parent, line: Line, way: str, family: str, s: float, changed: Callable[[], None],
                 ask: Callable[[int], None], say: Callable[[str], None]):
        super().__init__(parent, bg=BG, height=10, width=10, highlightthickness=0, bd=0, takefocus=1)
        self.line, self.way, self.s = line, way, s
        self.changed, self.ask, self.say = changed, ask, say
        self.marks = [""] * len(line.scansion.syllables)
        self.feet = [""] * len(line.feet)
        self.at = next((k for k in range(len(self.marks)) if k not in line.either), 0)
        self.checked = False
        self.unheard = scan_help.unheard(line.marked, line.lang, line.scansion)
        self.font = tkfont.Font(root=parent, family=family, size=SIZES[0])
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Button-1>", lambda e: self.focus_set())
        for action, do in {"back": lambda: self.move(-1), "next": lambda: self.move(1), "long": lambda: self.put(LONG),
                           "short": lambda: self.put(SHORT), "clear": self.back, "two": lambda: self.put_foot("LL"),
                           "three": lambda: self.put_foot("LSS")}.items():
            keys.bind(self, f"scan.{action}", lambda e, do=do: (do(), "break")[1])

    # ------------------------------------------------------------ your answer
    @property
    def ready(self) -> bool:
        """Whether everything that can be marked is."""
        if self.way == MARK:
            return all(m or k in self.line.either for k, m in enumerate(self.marks))
        return all(self.feet)

    @property
    def wrong(self) -> list[int]:
        """The syllables marked wrongly or not at all, or the feet."""
        line = self.line
        if self.way == MARK:
            return [k for k, m in enumerate(self.marks) if not line.right(k, m)]
        return [n for n, i in enumerate(line.feet) if line.foot(i) != self.feet[n]]

    def move(self, by: int):
        """Go to the next syllable that can be marked, or the one before."""
        k = self.at + by
        while 0 <= k < len(self.marks) and k in self.line.either:
            k += by
        if 0 <= k < len(self.marks) and self.way == MARK and not self.checked:
            self.at = k
            self.draw()

    def put(self, length: str):
        """Mark the syllable you're at, and go on to the next."""
        if self.way == MARK and not self.checked:
            self.marks[self.at] = length
            self.move(1)
            self.draw()
            self.changed()

    def back(self):
        """Take back the last mark, or the last foot."""
        if self.checked:
            return
        if self.way == MARK:
            if not self.marks[self.at]:
                self.move(-1)
            self.marks[self.at] = ""
        elif any(self.feet):
            self.feet[max(n for n, f in enumerate(self.feet) if f)] = ""
        self.draw()
        self.changed()

    def put_foot(self, foot: str, n: int | None = None):
        """Choose a foot: the nth, or the first that has none."""
        n = next((k for k, f in enumerate(self.feet) if not f), None) if n is None else n
        if self.way != MARK and n is not None and not self.checked:
            self.feet[n] = "" if self.feet[n] == foot else foot
            self.draw()
            self.changed()

    def click(self, k: int):
        """A click on a syllable: long, then short, then long again; or, once it's been checked, why it's as it is."""
        if self.checked:
            self.ask(k)
        elif self.way == MARK and k not in self.line.either:
            self.at = k
            self.marks[k] = SHORT if self.marks[k] == LONG else LONG
            self.draw()
            self.changed()

    def show_right(self):
        """It's been checked: show how the line scans."""
        self.checked = True
        self.draw()

    def spans(self) -> list[tuple[int, int, str]]:
        """The feet you've chosen from the start of the line on: (the first syllable, the one after the last, the foot)."""
        out, k = [], 0
        for i in range(max(self.line.feet) + 1):
            foot = self.feet[self.line.feet.index(i)] if i in self.line.feet else self.line.foot(i)
            if not foot or k >= len(self.marks):
                break
            out.append((k, min(k + len(foot), len(self.marks)), foot))
            k += len(foot)
        return out

    def left_over(self) -> int:
        """With every foot chosen, how many syllables too few they come to for the line; less than 0 if it's too many."""
        others = sum(len(self.line.foot(i)) for i in range(len(self.line.scansion.metre.slots)) if i not in self.line.feet)
        return len(self.marks) - others - sum(len(f) for f in self.feet)

    # ------------------------------------------------------------ drawing
    def draw(self):
        """Draw it all, with letters as large as there's room for."""
        room, s, text = self.winfo_width(), self.s, self.line.text
        if room < 20:
            return
        pad = int(4 * s)
        for size in SIZES:
            self.font.config(size=size)
            if self.font.measure(text) + 2 * pad <= room:
                break
        self.delete("all")
        high = max(16, int(size * 1.15 * s))
        gap, top = max(2, int(3 * s)), int(2 * s)
        lower = top + high + gap                                # where your marks are, under how it scans
        base = lower + high + gap
        self.config(height=base + self.font.metrics("linespace") + pad)
        x = [pad + self.font.measure(text[:i]) for i in range(len(text) + 1)]
        self._draw_text(text, x, base)
        row = bands(text, self.line.scansion, self.font, pad)
        edges = self._edges(text, x)
        if self.checked:
            draw_bands(self, row, s, size, top, high, self.say)
        centres = [m[0] for m in row["marks"]]
        if self.way == MARK:
            self._draw_boxes(edges, centres, lower, high)
        else:
            self._draw_feet(edges, centres, lower, high)
        for k in range(len(self.marks)):                        # clicking anywhere over a syllable, or on it, will do
            self.create_rectangle(edges[k], 0, edges[k + 1], base + self.font.metrics("linespace"), fill="", outline="",
                                  tags=(f"s{k}",))
            self.tag_bind(f"s{k}", "<ButtonRelease-1>", lambda e, k=k: self.click(k))
        self.tag_lower("text")
        self.config(cursor="hand2" if self.checked or self.way == MARK else "")

    def _edges(self, text: str, x: list[int]) -> list[int]:
        """Where each syllable begins, and the last one ends."""
        out = []
        for syl in self.line.scansion.syllables:
            i = syl.onset
            out.append((x[i - 1] + x[i]) // 2 if i and text[i - 1].isspace() else (x[i] + x[i + 1]) // 2 if text[i].isspace()
                       else x[i])
        return [*out, x[-1]]

    def _draw_text(self, text: str, x: list[int], y: int):
        """The line, with what isn't heard in grey."""
        at = 0
        for start, end in [*self.unheard, (len(text), len(text))]:
            for a, b, color in ((at, start, TEXT), (start, end, MUTED)):
                if b > a:
                    self.create_text(x[a], y, text=text[a:b], anchor="nw", font=self.font, fill=color, tags=("text",))
            at = end

    def _draw_boxes(self, edges: list[int], centres: list[int], y: int, high: int):
        """A box over each syllable, with your mark."""
        s, wrong = self.s, set(self.wrong) if self.checked else set()
        for k, mark in enumerate(self.marks):
            free = k in self.line.either
            color = MUTED if free else WARN if k in wrong else GOOD if self.checked else ACCENT_HI
            here = k == self.at and not self.checked
            fill = BG if free else mix(BG, color, 0.2) if self.checked else SURFACE_HI
            x1, x2 = edges[k] + max(1, round(s)), edges[k + 1] - max(1, round(s))
            round_rect(self, x1, y + 1, x2, y + high - 1, 4 * s, fill=fill, outline=color if here else "")
            if mark or free:
                hw = max(3, min(int(high * 0.3), (x2 - x1) // 2 - 2))
                draw_mark(self, "×" if free else SIGN[mark], min(max(centres[k], x1 + hw + 2), x2 - hw - 2),
                          y + high // 2 + round(s), hw, max(2, round(1.8 * s)), color)

    def _draw_feet(self, edges: list[int], centres: list[int], y: int, high: int):
        """The feet you've chosen, laid along the line from its start."""
        s, wrong = self.s, set(self.wrong) if self.checked else set()
        gap = max(2, round(3 * s))
        for n, (a, b, foot) in enumerate(self.spans()):
            color = FOOT_COLORS.get(FOOT_NAMES.get(foot, ""), MUTED)
            if self.checked:
                color = WARN if n < len(self.feet) and self.line.feet[n] == n and n in wrong else GOOD
            round_rect(self, edges[a] + (gap if a else 0), y + 1, edges[b] - gap, y + high - 1, 5 * s, fill=mix(BG, color, 0.2),
                       outline="")
            for k, length in zip(range(a, b), foot):
                hw = max(3, min(int(high * 0.3), (edges[k + 1] - edges[k]) // 2 - 2))
                mx = min(max(centres[k], edges[a] + gap + hw + 2), edges[b] - gap - hw - 2)
                draw_mark(self, SIGN[length], mx, y + high // 2 + round(s), hw, max(2, round(1.8 * s)), color)
