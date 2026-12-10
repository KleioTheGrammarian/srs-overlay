"""The decks Scriptorium comes with: each folder of card files in decks/ (Greek Top 1000,
Latin Top 1000; tools/make_top1000_decks.py writes them). Every copy adds each one to
its deck list once, on its first start after the deck arrived, turned off: tick it in
the deck list to start learning it. A deck you delete stays deleted.
"""
from __future__ import annotations

import json
import os

import paths

DECKS_DIR = os.path.join(paths.APP_DIR, "decks")     # (packaged: in its _internal folder)


def available(folder: str = DECKS_DIR) -> dict[str, list[str]]:
    """deck name → its card files, in order."""
    out = {}
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            d = os.path.join(folder, name)
            files = sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".tsv")) if os.path.isdir(d) else []
            if files:
                out[name] = files
    return out


def add_new(store, folder: str = DECKS_DIR) -> list[str]:
    """Add the shipped decks this copy hasn't had yet, turned off. Returns their names."""
    try:
        done = set(json.loads(store.setting("shipped_decks") or "[]"))
    except ValueError:
        done = set()
    added = []
    for name, files in available(folder).items():
        if name in done:
            continue
        for path in files:
            with open(path, encoding="utf-8-sig") as f:
                store.import_text(f.read(), name)
        store.set_paused(name, True)
        done.add(name)
        added.append(name)
    if added:
        store.set_setting("shipped_decks", json.dumps(sorted(done), ensure_ascii=False))
    return added
