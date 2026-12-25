"""error.log: what went wrong, the newest at the end."""
from __future__ import annotations

import os
import time

MOST, KEPT = 1_000_000, 500_000         # bytes: what it can come to, and how much of it stays then


def add(path: str, text: str) -> None:
    """Write something in the log, with the time. When there's a megabyte of it, the older half goes."""
    try:
        if os.path.getsize(path) > MOST:
            with open(path, "rb") as f:
                f.seek(-KEPT, os.SEEK_END)
                _, begins, newest = f.read().partition(b"\n[")      # (from the beginning of what was written at one time)
            with open(path + ".part", "wb") as f:
                f.write(begins + newest)
            os.replace(path + ".part", path)
    except OSError:                     # (there's none yet, or something else is reading it: another time)
        pass
    with open(path, "a", encoding="utf-8") as f:
        f.write(time.strftime("\n[%Y-%m-%d %H:%M:%S]\n") + text.rstrip() + "\n")
