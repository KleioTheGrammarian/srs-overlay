"""Pictures on the graph, by themselves and in notes: read from their files when they're first in view, and made as large
as they are on the screen. Of one that's larger than the canvas only the part in view is made."""
from __future__ import annotations

import io
from collections import OrderedDict

from scriptorium.notebook.arrange import Box
from scriptorium.ui.pictures import photo

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:                                     # run from the sources without Pillow
    Image = ImageOps = ImageTk = None

LARGEST = 4096                                          # pixels: a picture is kept no larger than this
KEPT_READ, KEPT_MADE = 60_000_000, 80                   # pixels of pictures as they were read, and how many as they're shown
CELL = 512


class GraphPictures:
    """Pictures by where their files are. `master` is a widget."""

    def __init__(self, master):
        self.master = master
        self._read: OrderedDict[str, object] = OrderedDict()        # (None: it can't be read)
        self._made: OrderedDict[tuple, object] = OrderedDict()
        self._sizes: dict[str, tuple[int, int] | None] = {}

    def forget(self, path: str = ""):
        """A picture's file has changed; or with none, let go of them all."""
        if not path:
            self._read.clear()
            self._made.clear()
            self._sizes.clear()
        self._read.pop(path, None)
        self._sizes.pop(path, None)
        for key in [k for k in self._made if k[0] == path]:
            del self._made[key]

    def size(self, path: str) -> tuple[int, int] | None:
        """How large a picture is, in its own pixels, or None if it can't be read."""
        if path not in self._sizes:
            self._sizes[path] = self._size(path)
        return self._sizes[path]

    def _size(self, path: str) -> tuple[int, int] | None:
        if Image is None:
            made = self._file(path, (4000, 4000))
            return (made.width(), made.height()) if made is not None else None
        try:
            with Image.open(path) as im:
                w, h = im.size
                return (h, w) if im.getexif().get(0x0112, 1) >= 5 else (w, h)       # (a camera's note that it's on its side)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return None

    def _file(self, path: str, room: tuple[int, int]):
        """Without Pillow: a PNG as near to this size as Tk can make it."""
        try:
            with open(path, "rb") as f:
                return photo(f.read(), room, master=self.master)
        except OSError:
            return None

    def _picture(self, path: str):
        """A picture as it was read."""
        if path in self._read:
            self._read.move_to_end(path)
            return self._read[path]
        try:
            with open(path, "rb") as f:
                im = Image.open(io.BytesIO(f.read()))
            if im.format == "JPEG" and max(im.size) > 2 * LARGEST:
                im.draft("RGB", (LARGEST, LARGEST))
            im = ImageOps.exif_transpose(im)
            see_through = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
            im = im.convert("RGBA" if see_through else "RGB")
            if max(im.size) > LARGEST:
                im.thumbnail((LARGEST, LARGEST))
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            im = None
        self._read[path] = im
        while sum(i.width * i.height for i in self._read.values() if i is not None) > KEPT_READ and len(self._read) > 1:
            self._read.popitem(last=False)
        return im

    def ready(self, path: str) -> bool:
        """Whether a picture has been read."""
        return path in self._read or Image is None

    def shown(self, path: str, box: Box, view: Box) -> tuple | None:
        """A picture as large as a box of the canvas: (what Tk shows, its left, its top); only what's in view, and a little
        round it, if the box is much larger. None if it can't be read, or nothing of it is in view."""
        x0, y0, w, h = round(box[0]), round(box[1]), max(1, round(box[2] - box[0])), max(1, round(box[3] - box[1]))
        if w <= view[2] - view[0] + CELL and h <= view[3] - view[1] + CELL:
            part = 0, 0, w, h
        else:                                           # in steps, so that moving about a little needs no other
            part = (max(0, int((view[0] - x0) // CELL) * CELL), max(0, int((view[1] - y0) // CELL) * CELL),
                    min(w, (int((view[2] - x0) // CELL) + 1) * CELL), min(h, (int((view[3] - y0) // CELL) + 1) * CELL))
        if part[2] <= part[0] or part[3] <= part[1]:
            return None
        key = (path, w, h, part)
        made = self._made.get(key)
        if made is None:
            made = self._file(path, (w, h)) if Image is None else self._make(path, w, h, part)
            if made is None:
                return None
            self._made[key] = made
            while len(self._made) > KEPT_MADE:
                self._made.popitem(last=False)
        else:
            self._made.move_to_end(key)
        return made, x0 + part[0], y0 + part[1]

    def _make(self, path: str, w: int, h: int, part: tuple[int, int, int, int]):
        im = self._picture(path)
        if im is None:
            return None
        kx, ky = im.width / w, im.height / h
        size = part[2] - part[0], part[3] - part[1]
        how = Image.Resampling.LANCZOS if kx < 2.5 and size[0] * size[1] < 700_000 else Image.Resampling.BILINEAR
        out = im.resize(size, how, box=(part[0] * kx, part[1] * ky, min(im.width, part[2] * kx), min(im.height, part[3] * ky)),
                        reducing_gap=2.0)
        if out.mode == "RGBA":                          # (Tk is very slow with wholly see-through parts: these are almost)
            out.putalpha(out.getchannel("A").point([max(1, v) for v in range(256)]))
        return ImageTk.PhotoImage(out, master=self.master)
