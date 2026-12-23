"""Starts the app: chooses how it looks, then loads it.

The windows take their colours as they're loaded (core/look.py), so what's chosen in Settings → Appearance is read
first, before app.py brings them in."""
from __future__ import annotations


def main() -> None:
    """Start the app, looking as you've chosen."""
    from scriptorium.core import look
    from scriptorium.paths import data_dir
    from scriptorium.ui.platform import system
    theme, size = look.saved(data_dir())
    look.choose(system.prefers_light() if theme == look.SYSTEM else theme == look.LIGHT, size)

    from scriptorium.app import main as run
    run()
