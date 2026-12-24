"""Which part of a graph's plane is seen, and how large. A plane's units are as large as pixels when nothing is zoomed (and
the app's text is at its usual size)."""
from __future__ import annotations

from scriptorium.notebook.arrange import Box, Point

LEAST, MOST = 1e-6, 1e6                                 # zoom


class Camera:
    """The part of the plane that's seen. `x`, `y` is the place at the top left, `k` how many pixels a unit takes, and `size`
    how many pixels there are across and down. `s` is the size of the app's text (1.5 at 150%).

    When the view is shifted the canvas is scrolled, and what's drawn on it stays where it is. So the canvas's own places,
    which all the pixels here are, begin at `origin` at the top left of the screen."""

    def __init__(self, s: float):
        self.s = s
        self.x = self.y = 0.0
        self.k = s
        self.size = (800, 600)
        self.origin = (0, 0)

    @property
    def zoom(self) -> float:
        """How far it's zoomed in: 1 as usual."""
        return self.k / self.s

    @property
    def view(self) -> Box:
        """The part of the canvas that's on the screen."""
        (x, y), (w, h) = self.origin, self.size
        return x, y, x + w, y + h

    def box(self, b: Box) -> Box:
        """Where a box of the plane is on the canvas."""
        x, y, k = self.x, self.y, self.k
        ox, oy = self.origin
        return (b[0] - x) * k + ox, (b[1] - y) * k + oy, (b[2] - x) * k + ox, (b[3] - y) * k + oy

    def out(self, p: Point) -> Point:
        """Where a place of the plane is on the canvas."""
        return (p[0] - self.x) * self.k + self.origin[0], (p[1] - self.y) * self.k + self.origin[1]

    def into(self, px: float, py: float) -> Point:
        """The place of the plane that's at a place of the canvas."""
        return self.x + (px - self.origin[0]) / self.k, self.y + (py - self.origin[1]) / self.k

    def seen(self, margin: float = 0) -> Box:
        """The part of the plane that's seen, and this many pixels around it."""
        x0, y0, x1, y1 = self.view
        return *self.into(x0 - margin, y0 - margin), *self.into(x1 + margin, y1 + margin)

    @property
    def center(self) -> Point:
        """The place in the middle."""
        x0, y0, x1, y1 = self.view
        return self.into((x0 + x1) / 2, (y0 + y1) / 2)

    def shift(self, dx: int, dy: int):
        """Shift the view by so many pixels: what's seen goes right and down."""
        self.x, self.y = self.x - dx / self.k, self.y - dy / self.k
        self.origin = self.origin[0] - dx, self.origin[1] - dy

    def look_at(self, p: Point, zoom: float | None = None):
        """Put a place in the middle."""
        if zoom is not None:
            self.k = min(MOST, max(LEAST, zoom)) * self.s
        self.x, self.y = p[0] - self.size[0] / 2 / self.k, p[1] - self.size[1] / 2 / self.k

    def zoom_at(self, px: float, py: float, by: float):
        """Zoom in or out by this much, with what's at this place of the canvas staying where it is."""
        x, y = self.into(px, py)
        self.k = min(MOST, max(LEAST, self.zoom * by)) * self.s
        self.x, self.y = x - (px - self.origin[0]) / self.k, y - (py - self.origin[1]) / self.k

    def fit(self, b: Box, most: float = 1.0, margin: float = 40, covered: tuple[int, int] = (0, 0)):
        """Show all of a box, zoomed in no further than `most`. covered: how many pixels at the left and at the bottom have
        something over them."""
        w, h = max(b[2] - b[0], 1e-12), max(b[3] - b[1], 1e-12)
        left, low = covered
        room = max(20, self.size[0] - left - 2 * margin * self.s), max(20, self.size[1] - low - 2 * margin * self.s)
        self.look_at(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), min(most, room[0] / w / self.s, room[1] / h / self.s))
        self.x, self.y = self.x - left / 2 / self.k, self.y + low / 2 / self.k
