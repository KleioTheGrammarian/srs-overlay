"""Double clicks, told more patiently than Tk does: it wants both clicks within half a second and five pixels of each other,
which is easily missed. For places where two clicks at the same spot can't mean anything else."""
from __future__ import annotations

WITHIN = 900                                            # thousandths of a second from the first press to the second
NEAR = 12                                               # and how many pixels apart they can be, at the usual size


class TwoClicks:
    """Tells which presses are the second of a double click. `s` is the size of the app's text (1.5 at 150%)."""

    def __init__(self, s: float):
        self.near = NEAR * s
        self._last: tuple[int, int, int] | None = None  # when the last press was, and where on the screen

    def second(self, e) -> bool:
        """Call this with every press: whether it's the second of two. A third begins again."""
        last, self._last = self._last, (e.time, e.x_root, e.y_root)
        if last is None or not 0 <= e.time - last[0] <= WITHIN or abs(e.x_root - last[1]) > self.near or \
                abs(e.y_root - last[2]) > self.near:
            return False
        self._last = None
        return True

    def forget(self):
        """The last press meant something of its own (it followed a link): the next isn't its second."""
        self._last = None
