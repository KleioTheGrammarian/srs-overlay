"""The words you may be mixing one up with: others on your cards that look like it, or mean nearly the same."""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import NamedTuple

from scriptorium.core.sides import meaning_side, senses
from scriptorium.core.vocab import Vocab, parse_unit
from scriptorium.lang.languages import bare, lang_of

ALIKE = 0.72                    # how alike two words' letters are to be mixed up, from 0 to 1
MOST = 4


class Mixup(NamedTuple):
    """Another card's word: the card, what it's like, and how much alike they are."""
    card_id: int
    front: str
    back: str
    looks: bool                 # they look alike; if not, they mean nearly the same
    alike: float


def alike(a: str, b: str) -> float:
    """How easily two words are taken for each other, from 0 to 1, by their letters: those at the start and at the end
    count for most."""
    ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
    start = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return min(1.0, ratio + 0.04 * min(start, 3))


def mixups(vocab: Vocab, card_id: int, most: int = MOST) -> list[Mixup]:
    """The words on your other cards that a card's word is easily mixed up with, the likeliest first. Those you've
    studied come before new ones, as you can't mix it up with what you haven't seen."""
    unit = vocab.unit_of(card_id)
    if not unit:
        return []
    word, form = parse_unit(unit)
    letters, lang = form or bare(word), lang_of(word)
    rows = {r["id"]: r for r in vocab.store.word_rows()}
    english = _english(rows[card_id], unit)
    mine = {s for s in senses(english) if len(s) > 2}
    found = []
    for other, ids in vocab.cards.items():
        key, its_form = parse_unit(other)
        if other == unit or lang_of(key) != lang:
            continue
        ids = [i for i in ids if vocab.units.get(i) == other]       # (ā, ab, abs counts for ab too, but it's one card)
        if not ids:
            continue
        studied = [i for i in ids if rows[i]["state"] != "new"]
        its = its_form or bare(key)
        short = min(len(its), len(letters))
        near = alike(letters, its) if short > 1 and abs(len(its) - len(letters)) <= 3 else 0.0
        row = rows[(studied or ids)[0]]
        same = mine and not mine.isdisjoint(senses(_english(row, other)))
        if near >= ALIKE or same:
            found.append((not studied, -max(near, 0.8 if same else 0.0), row["id"],
                          Mixup(row["id"], row["front"], row["back"], near >= ALIKE, near)))
    return [m for *_, m in sorted(found, key=lambda f: f[:3])[:most]]


def _english(row, unit: str) -> str:
    """The side of a card that isn't its word."""
    return meaning_side(row["front"], row["back"], unit)[1]
