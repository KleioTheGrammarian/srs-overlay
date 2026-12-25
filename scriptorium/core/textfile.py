"""A text file's words, whatever encoding it was saved in. Excel saves "Unicode Text" as UTF-16, and older Greek programs
used Windows's Greek encoding; both came out as nonsense when they were taken for Western European."""
from __future__ import annotations

import codecs
import re
import unicodedata

MARKS = ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"),
         (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16"))        # (UTF-32's first: it begins as UTF-16's does)
_HIGH = re.compile(rb"[\x80-\xff]+")


def read(path: str) -> str:
    """The text in a file, with its lines ended one way. An OSError if it can't be read."""
    with open(path, "rb") as f:
        return decode(f.read()).replace("\r\n", "\n").replace("\r", "\n")


def decode(data: bytes) -> str:
    """The text that these bytes are, by the mark at their start, or by what they look like. It always gives something: what
    isn't text at all has its zero bytes in it still."""
    for mark, name in MARKS:
        if data.startswith(mark):
            return data.decode(name, "replace")
    if b"\0" in data:
        wide = _wide(data)
        if wide is not None:
            return wide
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1253" if _greek(data) else "cp1252", "replace")


def _wide(data: bytes) -> str | None:
    """UTF-16 without a mark: letters of this alphabet or the Greek one, in one of the two orders. None if it isn't."""
    if len(data) % 2:
        return None
    zeros = data[1::2].count(0), data[::2].count(0)
    try:
        text = data.decode("utf-16-le" if zeros[0] >= zeros[1] else "utf-16-be")
    except UnicodeDecodeError:
        return None
    some = text[:20_000]
    good = sum(c in "\t\r\n" or c < "\u2100" and unicodedata.category(c)[0] in "LMNPSZ" for c in some)
    return text if good >= 0.98 * len(some) else None


def _greek(data: bytes) -> bool:
    """Whether a file that isn't UTF-8 is in Greek (Windows-1253): whole words in it are letters that English hasn't got. In
    French or German, those come singly."""
    runs = [len(m.group()) for m in _HIGH.finditer(data)]
    if not runs or sum(n for n in runs if n >= 3) <= sum(runs) / 2:
        return False
    letters = [c for c in data.decode("cp1253", "replace") if c > "\x7f"]
    return sum("\u0370" <= c <= "\u03ff" for c in letters) > 0.8 * len(letters)
