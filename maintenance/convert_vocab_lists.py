"""Convert 'word : meaning' vocabulary lists into Scriptorium deck files.

    python -m maintenance.convert_vocab_lists <input folder> <output folder> "Athenaze 1"

Each .txt file becomes one .tsv deck file (front, back, deck). Lines starting
with # are comments; a header like '# ... Chapter 01A' names the deck
'<prefix>::Ch 01A', otherwise the file name is used.
"""
from __future__ import annotations

import glob
import os
import re
import sys
import unicodedata

SEP = re.compile(r"\s+:\s+")
CHAPTER = re.compile(r"Chapter\s+(\w+)", re.I)
GREEK = r"Ͱ-Ͽἀ-῿"

# Lines in the source with the colon in the wrong place, fixed by hand.
FIXES = {
    "μέλλωI am about to, I intend to, I am destined to (+ inf.) :":
        ("μέλλω", "I am about to, I intend to, I am destined to (+ inf.)"),
    "δοκεῖ, δóξει, ἔδοξε(ν) (impers.) it seems; it seems good to X (+dat.) :":
        ("δοκεῖ, δόξει, ἔδοξε(ν) (impers.)", "it seems; it seems good to X (+dat.)"),
    "δοκεῖ, δóξει, ἔδοξε(ν) (impers.) it seems; it seems good to X (person; +dat.); "
    "it seems good to do X (+ inf) :":
        ("δοκεῖ, δόξει, ἔδοξε(ν) (impers.)",
         "it seems; it seems good to X (person; +dat.); it seems good to do X (+ inf)"),
}


def clean_greek(text: str) -> str:
    """Swap Latin accented letters that slipped into Greek words (e.g. Latin 'ó'
    in 'Δικαιóπολις') for the Greek ones, then normalise to NFC."""
    text = re.sub(rf"(?<=[{GREEK}])ó|ó(?=[{GREEK}])", "ό", text)
    text = re.sub(rf"(?<=[{GREEK}])á|á(?=[{GREEK}])", "ά", text)
    text = re.sub(rf"(?<=[{GREEK}])é|é(?=[{GREEK}])", "έ", text)
    return unicodedata.normalize("NFC", text)


def parse(path: str) -> tuple[str | None, list[tuple[str, str]], list[str]]:
    chapter, cards, problems = None, [], []
    with open(path, encoding="utf-8-sig") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                m = CHAPTER.search(line)
                if m and chapter is None:
                    chapter = m.group(1).upper()
                continue
            if line in FIXES:
                front, back = FIXES[line]
            else:
                parts = SEP.split(line, maxsplit=1)
                if len(parts) != 2 or not parts[0] or not parts[1]:
                    problems.append(line)
                    continue
                front, back = parts
            cards.append((clean_greek(front.strip()), clean_greek(back.strip())))
    return chapter, cards, problems


def main(src: str, dst: str, prefix: str) -> None:
    os.makedirs(dst, exist_ok=True)
    total = 0
    for path in sorted(glob.glob(os.path.join(src, "*.txt"))):
        stem = os.path.splitext(os.path.basename(path))[0]
        chapter, cards, problems = parse(path)
        deck = f"{prefix}::Ch {chapter}" if chapter else f"{prefix}::{stem}"
        out = os.path.join(dst, f"{stem}.tsv")
        with open(out, "w", encoding="utf-8", newline="") as f:
            f.write("front\tback\tdeck\n")
            for front, back in cards:
                f.write(f"{front}\t{back}\t{deck}\n")
        total += len(cards)
        note = f"  ({len(problems)} skipped: {problems})" if problems else ""
        print(f"{stem}: {len(cards):3d} cards -> {deck}{note}")
    print(f"{total} cards written to {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
