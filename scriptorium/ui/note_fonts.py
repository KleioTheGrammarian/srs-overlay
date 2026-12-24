"""The type a note is set in, for its formatted view and its editor alike: the app's font, with Greek in the Greek one and
code in a fixed-width one, in the sizes of headings."""
from __future__ import annotations

import re
import tkinter as tk

from scriptorium.notebook.layout import GREEK_LARGER, SIZES, SMALL, UNIT
from scriptorium.notebook.markdown import BOLD, CODE, ITALIC
from scriptorium.ui.theme import MONO_FAMILY, ui_font, ui_semibold


def font(family: str, level: int = 0, style: str = "", greek: bool = False, zoom: float | None = None) -> tuple:
    """The font for a heading's level (0: the text), a run's style and its letters. `family` is the one for Greek. With a
    `zoom`, its size is in pixels: so many for each of the graph's units."""
    size, styles = SIZES[level], ["italic"] * (ITALIC in style)
    bold = BOLD in style or level not in (0, SMALL)
    if greek:
        its = (family, size + GREEK_LARGER, *["bold"] * bold, *styles)
    elif CODE in style:
        its = (MONO_FAMILY, size - 1)
    else:
        its = ui_semibold(size, *styles) if bold else ui_font(size, *styles)
    return its if zoom is None else (its[0], -max(1, round(its[1] * UNIT * zoom)), *its[2:])


class NoteFonts:
    """The fonts, as tags of a text box, each made when it's first wanted. `zoom` is as font() has it."""

    def __init__(self, text: tk.Text, family: str, zoom: float | None = None):
        self.text, self.family, self.zoom = text, family, zoom
        self._made: dict[str, tuple[int, str, bool]] = {}

    def font(self, level: int = 0, style: str = "", greek: bool = False) -> tuple:
        """The font for a heading's level (0: the text), a run's style and its letters."""
        return font(self.family, level, style, greek, self.zoom)

    def resize(self, zoom: float):
        """Make every font larger or smaller."""
        self.zoom = zoom
        for name, its in self._made.items():
            self.text.tag_configure(name, font=self.font(*its))

    def tag(self, level: int = 0, style: str = "", greek: bool = False) -> str:
        """The tag that puts text in that font."""
        name = f"f{level}{re.sub(f'[^{BOLD}{ITALIC}{CODE}]', '', style)}{'g' * greek}"
        if name not in self._made:
            self._made[name] = level, style, greek
            self.text.tag_configure(name, font=self.font(level, style, greek))
            if "sel" in self.text.tag_names():
                self.text.tag_raise("sel")
        return name
