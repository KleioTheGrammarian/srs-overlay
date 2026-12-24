"""How the graph's buttons can be, for Settings (ui/graph_settings.py) and the graph's own menu: {a setting: what it can
be}."""
from __future__ import annotations

from typing import NamedTuple


class Choice(NamedTuple):
    """One of the things a setting can be: what it's called, and what that's like."""
    name: str
    about: str


CHOICES: tuple[tuple[str, str, dict[str, Choice]], ...] = (
    ("graph_tools", "Where the tools are", {
        "side": Choice("Down the side", "A narrow strip at the left of the graph"),
        "bottom": Choice("Along the bottom", "A dock with the tools' names, and nothing over the graph"),
        "top": Choice("Along the top", "Everything in one bar over the graph")}),
    ("graph_nodes", "Where the nodes are listed", {
        "menus": Choice("Menus along the top", "The categories, each with a list under it"),
        "panel": Choice("A panel beside the graph", "All of them, to click or drag over; the folders are a tab beside it"),
        "button": Choice("Only the Add button", "The most room for the graph")}),
    ("graph_add", "What the Add button opens", {
        "search": Choice("A search", "Type a node's name, a word, or a line such as Il. 1.1"),
        "menu": Choice("A menu of categories", "Each category's list opens beside it"),
        "all": Choice("Everything at once", "All the nodes, side by side"),
        "wheel": Choice("A wheel", "The categories in a circle round the pointer")}))
TICKS: tuple[tuple[str, str, str], ...] = (
    ("graph_bar", "Show a small bar over what's selected", "Its colour, a line from it, what's related to it, and more"),
    ("graph_tints", "Give each node's title the colour of its category", "Blue for texts, green for words, and so on"))
