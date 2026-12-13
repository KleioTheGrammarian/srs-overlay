"""Fetching files, and saying what's going on: the app shows what's printed here."""
from __future__ import annotations

import os
import urllib.request


def log(*a):
    """Print a line at once, as the app is waiting to read it."""
    print(*a, flush=True)


def fetch(url: str, first: int | None = None) -> bytes:
    """Download a file, or only its first `first` bytes."""
    headers = {"User-Agent": "scriptorium-library/1.0"}
    if first:
        headers["Range"] = f"bytes=0-{first - 1}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(first) if first else r.read()


def fetch_to(url: str, path: str, what: str = ""):
    """Download a file, unless it's there already."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return
    log(f"Downloading {what or os.path.basename(path)}…")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "scriptorium/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = r.read()
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)
