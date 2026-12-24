"""The type a note is set in, for its formatted view and its editor alike: the app's font, with Greek in the Greek one and
code in a fixed-width one, in the sizes of headings."""
from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Iterator

from scriptorium.notebook.markdown import BOLD, CODE, ITALIC
from scriptorium.notebook.words import GREEK_PART
from scriptorium.ui.theme import MONO_FAMILY, ui_font, ui_semibold

SIZE = 11                                               # points, of the text
SMALL = 7                                               # the "level" of small print: footnotes, what's said at the top
SIZES = {0: SIZE, 1: 20, 2: 16, 3: 14, 4: 12, 5: 11, 6: 11, SMALL: 9}          # by a heading's level
GREEK_LARGER = 2                                        # Greek letters are smaller, for their size in points


def by_script(text: str) -> Iterator[tuple[str, bool]]:
    """A text cut into (a part, is it Greek?)."""
    at = 0
    for m in GREEK_PART.finditer(text):
        if m.start() > at:
            yield text[at:m.start()], False
        yield m.group(), True
        at = m.end()
    if at < len(text):
        yield text[at:], False


class NoteFonts:
    """The fonts, as tags of a text box, each made when it's first wanted."""

    def __init__(self, text: tk.Text, family: str):
        self.text, self.family = text, family
        self._made: set[str] = set()

    def font(self, level: int = 0, style: str = "", greek: bool = False) -> tuple:
        """The font for a heading's level (0: the text), a run's style and its letters."""
        size = SIZES[level]
        styles = ["italic"] * (ITALIC in style)
        bold = BOLD in style or 0 < level < SMALL
        if greek:
            return (self.family, size + GREEK_LARGER, *["bold"] * bold, *styles)
        if CODE in style:
            return (MONO_FAMILY, size - 1)
        return ui_semibold(size, *styles) if bold else ui_font(size, *styles)

    def tag(self, level: int = 0, style: str = "", greek: bool = False) -> str:
        """The tag that puts text in that font."""
        name = f"f{level}{re.sub(f'[^{BOLD}{ITALIC}{CODE}]', '', style)}{'g' * greek}"
        if name not in self._made:
            self._made.add(name)
            self.text.tag_configure(name, font=self.font(level, style, greek))
            if "sel" in self.text.tag_names():
                self.text.tag_raise("sel")
        return name
