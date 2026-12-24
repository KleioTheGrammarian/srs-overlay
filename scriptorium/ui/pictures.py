"""Pictures on cards, ready to be shown: cutouts' (texts/cutouts.py) and the images of your own put on cards
(core/store.py's card_images), fitted to the room there is and kept once made. And an image of your own made
ready to keep, from a picture file or one copied (prepare_image(), image_file(), clipboard_image()).

With Pillow (the installed program has it) any picture can be shown and made any size. Without it only PNGs can
be (Tk reads those itself), made smaller by whole steps; the manuscript window saves cutouts as PNG then, and only
PNG images can be put on cards."""
from __future__ import annotations

import base64
import hashlib
import io
import math
import os
import tkinter as tk
from collections import OrderedDict

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:             # run from the sources without Pillow
    Image = ImageOps = ImageTk = None

KEPT = 300                      # pictures kept made, the longest unused going first
MAX_IMAGE = 1600                # an image of your own on a card is kept at most this many pixels a side
MAX_NOTES_IMAGE = 4096          # and one among your notes, where you can come nearer to it
MAX_BYTES = 30 * 1024 * 1024    # a picture file larger than this isn't read
IMAGE_TYPES = (("Pictures", "*.png *.jpg *.jpeg *.gif *.bmp *.webp *.tif *.tiff"), ("All files", "*.*"))


def prepare_image(data: bytes, most: int = MAX_IMAGE) -> bytes:
    """An image of your own made ready to keep: turned the way the camera meant, at most so many pixels
    a side, as a PNG if it has see-through parts and a JPEG if not. ValueError, saying why, if it can't be."""
    if Image is None:
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Without Pillow, only PNG pictures can be put in.")
        return data
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        im = ImageOps.exif_transpose(im)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise ValueError("That isn't a picture that can be read.") from e
    see_through = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
    im = im.convert("RGBA" if see_through else "RGB")
    if max(im.size) > most:
        k = most / max(im.size)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if see_through:
        im.save(buf, "PNG", optimize=True)
    else:
        im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def image_file(path: str, most: int = MAX_IMAGE) -> bytes:
    """A picture file made ready to keep (prepare_image()). ValueError, saying why, if it can't be."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ValueError(f"That file is too large: a picture can have {MAX_BYTES // 1024 ** 2} MB at most.")
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise ValueError(f"It couldn't be read: {e.strerror or e}.") from e
    return prepare_image(data, most)


def clipboard_image(most: int = MAX_IMAGE) -> bytes | None:
    """The image that's been copied (from a browser, say, or a picture file copied in Explorer), made ready to keep;
    None if there's none, or no Pillow to read it with. ValueError if what's copied can't be read."""
    if Image is None:
        return None
    try:
        from PIL import ImageGrab
        got = ImageGrab.grabclipboard()
    except (ImportError, OSError, NotImplementedError):
        return None
    if isinstance(got, list):                   # files copied: the first that's a picture
        for path in got:
            if isinstance(path, str) and os.path.isfile(path):
                try:
                    return image_file(path, most)
                except ValueError:
                    continue
        return None
    if got is None:
        return None
    buf = io.BytesIO()
    got.save(buf, "PNG")
    return prepare_image(buf.getvalue(), most)


def fitted(size: tuple[int, int], room: tuple[int, int], most: float = 1.0) -> tuple[int, int]:
    """The size a picture is shown at to fit in the room (width, height), at most `most` times its own size."""
    w, h = max(1, size[0]), max(1, size[1])
    k = min(room[0] / w, room[1] / h, most)
    return max(1, round(w * k)), max(1, round(h * k))


def photo(data: bytes, room: tuple[int, int], most: float = 1.0, master=None) -> tk.PhotoImage | None:
    """A picture (JPEG or PNG) fitted in the room, for a Label or a Canvas; None if it can't be shown here: a JPEG
    without Pillow, or a damaged picture."""
    try:
        if Image is not None:
            im = Image.open(io.BytesIO(data))
            im.load()
            if im.mode not in ("RGB", "L", "RGBA"):
                im = im.convert("RGBA" if "A" in im.mode or "transparency" in im.info else "RGB")
            size = fitted(im.size, room, most)
            if size != im.size:
                im = im.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(im, master=master)
        if not data.startswith(b"\x89PNG"):
            return None
        pic = tk.PhotoImage(master=master, data=base64.b64encode(data).decode("ascii"))
        k = math.ceil(max(pic.width() / max(1, room[0]), pic.height() / max(1, room[1]), 1))
        return pic.subsample(k) if k > 1 else pic
    except (OSError, ValueError, SyntaxError, tk.TclError):
        return None


class Pictures:
    """The pictures on cards as they've been shown, cutouts' and your own images, so each is made once for each
    size. One for the app: pictures_of(app) gives it."""

    def __init__(self, app):
        self.app = app
        self._made: OrderedDict[tuple, tk.PhotoImage | None] = OrderedDict()

    def get(self, cutout_id: int, room: tuple[int, int], most: float = 1.0) -> tk.PhotoImage | None:
        """A cutout's picture fitted in the room (at most `most` times its own size), or None if there's no such
        cutout or it can't be shown here."""
        key = (cutout_id, int(room[0]), int(room[1]), round(most, 3))
        if key in self._made:
            self._made.move_to_end(key)
            return self._made[key]
        data = self.app.cutouts.picture(cutout_id)
        made = self._made[key] = photo(data, room, most, self.app.root) if data else None
        while len(self._made) > KEPT:
            self._made.popitem(last=False)
        return made

    def image(self, data: bytes, room: tuple[int, int], most: float = 1.0) -> tk.PhotoImage | None:
        """An image of your own (as a card keeps it) fitted in the room, at most `most` times its own size; None if
        it can't be shown here."""
        key = ("image", hashlib.sha1(data).digest(), int(room[0]), int(room[1]), round(most, 3))
        if key in self._made:
            self._made.move_to_end(key)
            return self._made[key]
        made = self._made[key] = photo(data, room, most, self.app.root)
        while len(self._made) > KEPT:
            self._made.popitem(last=False)
        return made

    def forget(self, cutout_id: int):
        """A cutout has gone: let its pictures go too."""
        for key in [k for k in self._made if k[0] == cutout_id]:
            del self._made[key]


def pictures_of(app) -> Pictures:
    """The app's Pictures, made the first time."""
    p = getattr(app, "pictures", None)
    if p is None:
        p = app.pictures = Pictures(app)
    return p
