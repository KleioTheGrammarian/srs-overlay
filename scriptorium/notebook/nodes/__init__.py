"""What the app has that can be put on a graph: a passage, a dictionary entry, a card, a statistic. Each kind is a Source
(base.py), and KINDS has them all."""
from __future__ import annotations

from scriptorium.notebook.nodes import learning, texts, words
from scriptorium.notebook.nodes.base import Chart, Offer, Shown, Source, Things

GROUPS = {"From your texts": texts.SOURCES, "Words": words.SOURCES, "Grammar": learning.GRAMMAR,
          "Your own work": learning.SOURCES}
KINDS: dict[str, Source] = {s.kind: s for its in GROUPS.values() for s in its}

__all__ = ["GROUPS", "KINDS", "Chart", "Offer", "Shown", "Source", "Things", "shown"]


def shown(things: Things, of: dict) -> Shown | None:
    """What a node shows, by what it says it's of; or None if that isn't there any more, or it says something that can't be so
    (a graph can come from anybody): its copy is shown then."""
    source = KINDS.get(of.get("kind")) if isinstance(of.get("kind"), str) else None
    if source is None:
        return None
    try:
        return source.shown(things, of)
    except (KeyError, ValueError, TypeError, IndexError, AttributeError, OverflowError):
        return None
