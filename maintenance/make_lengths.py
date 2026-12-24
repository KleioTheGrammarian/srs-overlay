"""Makes resources/lengths/greek.tsv: how long the α, ι and υ of Greek words are, learned from the verse that scans, so
that sung lines can be read too (lang/lyric.py; resources/lengths/README.md).

    python -m maintenance.make_lengths LIBRARY.db [LIBRARY.db…]

The libraries are the ones that `maintenance.make_profiles read` makes, with a sample of every text of the catalog, or
any library.db with verse in it. In a hexameter or a trimeter, a vowel that its spelling doesn't settle is as long as its
place in the line asks. A length is listed where one use in tragedy or comedy shows it, or two elsewhere, and four in five
agree; the spoken lines come first, as Homer lengthens vowels that others don't."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

from scriptorium.lang import meter
from scriptorium.lang.greek import bare
from scriptorium.lang.meter import LONG, SHORT
from scriptorium.texts.scansion import LENGTHS

SURE_LINE = 1.6             # what a line may cost: one that hardly fits shows nothing
AGREE = 0.8


def count(path: str, votes: dict[str, Counter]) -> int:
    """Count what the lines of a library show, and return how many scanned. votes: {"headword|letters>next": (length, is
    it a spoken line) -> how often}."""
    lines = 0
    with closing(sqlite3.connect(f"file:{path.replace(os.sep, '/')}?mode=ro", uri=True)) as db:
        keys = dict(db.execute("SELECT id, key FROM lemmas"))
        for urn, in db.execute("SELECT urn FROM works WHERE urn LIKE '%greekLit%'").fetchall():
            rows = db.execute("SELECT text, toks FROM passages WHERE urn = ? AND kind = 'l' ORDER BY seq", (urn,)).fetchall()
            names = meter.detect([text for text, _ in rows]) if len(rows) >= 20 else []
            for text, toks in rows if names else ():
                sc = meter.scan_line(text, names)
                if sc is not None and sc.cost <= SURE_LINE:
                    lines += 1
                    _count_line(text, json.loads(toks), sc, keys, votes)
    return lines


def _count_line(line: str, toks: list, sc: meter.Scansion, keys: dict[int, str], votes: dict[str, Counter]):
    letters = meter.letters_of(line)
    nuclei = meter.nuclei_of(letters)
    meter.accent_hints(nuclei, letters)
    at = {s.start: s for s in sc.syllables}
    for n, after in zip(nuclei, nuclei[1:]):
        s = at.get(n.start)
        if (n.nature != "?" or s is None or s.anceps or s.end != n.end or meter._cluster(letters, n.last, after.first)[0] > 1
                or sc.metre is meter.TRIMETER and s.slot % 4 == 0):         # (a trimeter's free places say nothing)
            continue
        word = next((t for t in toks if t[0] <= n.start < t[1]), None)
        if word is not None:
            form, k = bare(line[word[0]:word[1]]), len(bare(line[word[0]:n.start]))
            key = form if n.word_final else f"{form[:k + 1]}>{form[k + 1:k + 2]}"
            votes[f"{keys.get(word[2], '')}|{key}"][s.length, sc.metre is meter.TRIMETER] += 1


def verdict(c: Counter) -> str | None:
    """LONG or SHORT, where the lines agree well enough."""
    spoken, other = ((c[LONG, x], c[SHORT, x]) for x in (True, False))
    for (long, short), least in ((spoken, 2), (other, 3), ((spoken[0] + other[0], spoken[1] + other[1]), 2), (spoken, 1)):
        if long + short >= least and max(long, short) / (long + short) >= AGREE:
            return LONG if long > short else SHORT
    return None


def choose(votes: dict[str, Counter]) -> dict[str, str]:
    """The list: a length for the letters up to a vowel, and another for those before a certain letter, where it isn't the
    same there (λύω, but λύσω)."""
    out, stems = {}, defaultdict(list)
    for key, c in votes.items():
        if ">" in key:
            stems[key.split(">")[0] + ">"].append((key, c))
        elif (length := verdict(c)) is not None:
            out[key] = length
    for stem, its in stems.items():
        length = verdict(sum((c for _, c in its), Counter()))
        if length is not None:
            out[stem] = length
        out.update((key, own) for key, c in its if key != stem and (own := verdict(c)) is not None and own != length)
    return out


def main():
    """The command: what's at the top of this file."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("libraries", nargs="+")
    votes: dict[str, Counter] = defaultdict(Counter)
    lines = sum(count(path, votes) for path in ap.parse_args().libraries)
    words: dict[str, dict[str, list[str]]] = defaultdict(lambda: {LONG: [], SHORT: []})
    for key, length in choose(votes).items():
        head, letters = key.split("|")
        words[head][length].append(letters)
    os.makedirs(LENGTHS, exist_ok=True)
    with open(os.path.join(LENGTHS, "greek.tsv"), "w", encoding="utf-8", newline="\n") as f:
        for head, its in sorted(words.items()):
            f.write("\t".join((head, " ".join(sorted(its[LONG])), " ".join(sorted(its[SHORT])))).rstrip("\t") + "\n")
    print(f"{lines:,} lines; {len(words):,} words.")


if __name__ == "__main__":
    main()
