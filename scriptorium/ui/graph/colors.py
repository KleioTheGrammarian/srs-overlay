"""The colours of a graph: what the canvas is, what lies on it, and the six that a node or a line can have."""
from __future__ import annotations

from scriptorium.core.look import pick

# the six colours of the format, as Obsidian has them: red, orange, yellow, green, cyan, purple
COLORS = {"1": pick("#E5605E", "#C0322F"), "2": pick("#E9973F", "#B35F00"), "3": pick("#E0C64A", "#8A6D00"),
          "4": pick("#5FB46B", "#2E7D3A"), "5": pick("#4FB8BE", "#127A80"), "6": pick("#A585F0", "#6D45CF")}
COLOR_NAMES = {"1": "Red", "2": "Orange", "3": "Yellow", "4": "Green", "5": "Blue-green", "6": "Purple"}
BOARD = pick("#17181C", "#FFFFFF")                      # what the canvas is
CARD = pick("#23242B", "#F7F5F0")                       # and a note on it
PANEL = pick("#212228", "#FFFFFF")                      # what floats over it: the tools, a menu
EDGE = pick("#42444F", "#C9C4B7")                       # and the line round that
# the categories of what can be put on it (notebook/nodes: CATEGORIES), and what's the graph's own
CATEGORY_COLORS = {
    "basics": pick("#9AA3B2", "#5B6474"), "texts": pick("#5FA8F5", "#1F6FC4"), "words": pick("#63C07A", "#2A7F42"),
    "grammar": pick("#E3B341", "#8A6500"), "pages": pick("#E08A55", "#A9521C"), "study": pick("#E77FB3", "#B23A78"),
    "actions": pick("#A585F0", "#6D45CF"), "mine": pick("#4FBFC4", "#0F7A80")}


def color_of(color: str, usual: str) -> str:
    """The colour that a node's or an edge's says, or the usual one."""
    if color in COLORS:
        return COLORS[color]
    if len(color) == 7 and color[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in color[1:]):
        return color
    return usual
