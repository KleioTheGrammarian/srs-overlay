"""The rare words of a text: the ones that are in no other text of yours, and the ones that hardly any text of the catalogue
has (profiles.py). Names aren't counted, nor words no dictionary has, just as in the Library (core/vocab.py)."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import NamedTuple

from scriptorium.core.vocab import lemma_unit, parse_unit
from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts.profiles import Profiles

FEW = 0.01              # a word is rare if no more of the catalogue's other texts than this have it


class Rare(NamedTuple):
    """A headword of the text, as Vocab has it (L:key): how often it comes there, and in how many of your other texts it is,
    and of the catalogue's, as far as a sample of each tells."""
    unit: str
    times: int
    yours: int
    listed: int


class RareWords(NamedTuple):
    """The rare words of a text: `only` are in none of your other texts, the ones it has most often first, and `few` are in
    very few of the catalogue's, the rarest first. `others`: how many other texts you have in its language; `out_of`: how
    many others the catalogue has."""
    only: list[Rare]
    few: list[Rare]
    others: int
    out_of: int


def by_headword(counts: Counter) -> Counter:
    """The same with the forms you count as words of their own (Vocab's splits) under their headwords again."""
    out = Counter()
    for unit, n in counts.items():
        out[lemma_unit(parse_unit(unit)[0])] += n
    return out


def rare_words(urn: str, counts: Counter, others: Iterable[Counter], folder: str = "") -> RareWords:
    """What's rare in a text, from how often it has each word (Vocab.coverage) and the same for your other texts in its
    language. folder: where the catalogue's list is, if not where it's shipped."""
    counts, n, yours = by_headword(counts), 0, Counter()
    for its in others:
        n += 1
        yours.update(by_headword(its).keys() & counts.keys())
    listed, out_of = _in_catalogue(urn, counts, folder)
    words = [Rare(u, times, yours[u], listed.get(u, 0)) for u, times in counts.items()]
    only = [w for w in words if not w.yours] if n else []
    few = [w for w in words if w.listed <= FEW * out_of] if out_of else []
    return RareWords(sorted(only, key=lambda w: (-w.times, w.listed, w.unit)),
                     sorted(few, key=lambda w: (w.listed, -w.times, w.unit)), n, out_of)


def _in_catalogue(urn: str, counts: Counter, folder: str) -> tuple[dict[str, int], int]:
    """({a word: how many of the catalogue's texts have it, this one left out}, how many texts there are without this one)."""
    its = Profiles(lang_of_urn(urn), folder)
    try:
        if its.db is None:
            return {}, 0
        listed = {u: n for u, n in its.db.execute("SELECT unit, texts FROM words") if u in counts}
        out_of = its.db.execute("SELECT COUNT(*) FROM texts").fetchone()[0]
        if its.text(urn) is not None:
            out_of -= 1
            for u in its.words(urn):
                if u in listed:
                    listed[u] -= 1
        return listed, out_of
    finally:
        its.close()
