"""How the app looks, as chosen in Settings → Appearance: dark or light, and how big everything is.

Each module takes its colours as it's loaded, with pick(), so the choice has to be made before any window's module
is: start.py reads it from cards.db and gives it to choose(). That's why a change needs the app to start again.
Without start.py (the tests, the tools) it's the dark theme at its usual size. Nothing here needs a window, as the
words' colours (vocab.py) come in two sets as well.
"""
from __future__ import annotations

import os
import sqlite3

DARK, LIGHT, SYSTEM = "dark", "light", "system"     # the settings "theme" can have; SYSTEM: whichever the system uses
SIZES = (100, 110, 125, 135, 150, 175)              # and "text_size", in %
LEAST_WIDTH, LEAST_HEIGHT = 980, 560                # the smallest the main window can be, at 100% on a usual screen

_chosen = {"light": False, "size": 100}
_pairs: dict[str, str] = {}                         # {a colour of the dark theme: the light one's in its place}


def choose(light: bool, size: int) -> None:
    """Use the light theme or the dark one, at this size. Before any window's module is loaded."""
    _chosen.update(light=bool(light), size=size if size in SIZES else 100)


def is_light() -> bool:
    """Whether this run uses the light theme."""
    return _chosen["light"]


def size() -> int:
    """How big everything is in this run, in %: one of SIZES."""
    return _chosen["size"]


def pick(dark: str | None, light: str | None) -> str | None:
    """The first of two colours in the dark theme, the second in the light one."""
    if dark and light:
        pair(dark, light)
    return light if _chosen["light"] else dark


def pair(dark: str, light: str) -> None:
    """These two stand for each other in the two themes: for what's shown in the one and saved in the other."""
    _pairs.setdefault(dark.upper(), light)


def light_for(color: str) -> str:
    """The light theme's colour in place of one of the dark theme's; one that isn't the theme's stays as it is."""
    return _pairs.get(color.upper(), color)


def setting(name: str) -> str:
    """The setting that keeps colours of your own in this run's theme: a colour chosen to show on black is hard to
    read on white, so each theme has its own."""
    return name + "_light" if _chosen["light"] else name


def saved(folder: str) -> tuple[str, int]:
    """What's chosen in this data folder's cards.db: the theme (DARK, LIGHT or SYSTEM) and the size. The usual ones
    if there's no such file yet, or it can't be read now."""
    found = {}
    path = os.path.join(folder, "cards.db")
    if os.path.exists(path):
        try:
            db = sqlite3.connect(path, timeout=1)
            try:
                found = dict(db.execute("SELECT key, value FROM settings WHERE key IN ('theme', 'text_size')"))
            finally:
                db.close()
        except sqlite3.Error:
            pass
    theme, percent = found.get("theme", DARK), found.get("text_size", "100")
    return (theme if theme in (DARK, LIGHT, SYSTEM) else DARK,
            int(percent) if percent.isdigit() and int(percent) in SIZES else 100)


def sizes_that_fit(scale: float, width: int, height: int) -> list[int]:
    """The sizes at which the main window fits a screen of so many pixels, whose own scale is `scale` (1.0 at 96
    pixels an inch). The usual size is always there."""
    return [p for p in SIZES if p == 100 or (LEAST_WIDTH * scale * p <= width * 100
                                             and LEAST_HEIGHT * scale * p <= (height - 80) * 100)]
