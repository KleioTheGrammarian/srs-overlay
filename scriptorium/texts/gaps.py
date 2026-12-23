"""Fill-the-gap cards: a sentence from your own texts with the word a card teaches left out. The card is the one you
have, with its schedule; only what it shows is different, and it's another sentence each time."""
from __future__ import annotations

import random
from typing import NamedTuple

from scriptorium.core.sides import meaning_side
from scriptorium.core.vocab import Vocab
from scriptorium.lang.languages import LANGUAGES, lang_of
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.quotes import Quote
from scriptorium.texts.sentences import as_quote, places_of, with_word

BLANK = "_____"                 # always as wide, so it doesn't give the word's length away
CHOICE = 6                      # it's one of the best so many
SHORT, LONG = 5, 20             # a sentence of fewer words or more is only used if there's no other


class Gap(NamedTuple):
    """A sentence with a word left out."""
    quote: Quote                            # the whole sentence, and where it's from
    spans: tuple[tuple[int, int], ...]      # where the word is in it: more than once, perhaps

    @property
    def word(self) -> str:
        """What's missing, as it's written there."""
        a, b = self.spans[0]
        return self.quote.text[a:b]

    @property
    def text(self) -> str:
        """The sentence without it."""
        out, at = "", 0
        for a, b in self.spans:
            out += self.quote.text[at:a] + BLANK
            at = b
        return out + self.quote.text[at:]

    @property
    def place(self) -> str:
        """Where it's from: "Plato, Republic 327a"."""
        return f"{self.quote.source} {self.quote.cite}".strip()


def clue(card, unit: str, lexicon: Lexicon) -> str:
    """What the missing word means: what its card says, or the dictionary if the card has the word itself there too."""
    word, english = meaning_side(card.front, card.back, unit)
    if not LANGUAGES[lang_of(word)].any_letters and lang_of(english) == lang_of(word):
        head, _ = LANGUAGES[lang_of(word)].text.headword_from_card(word)
        return (lexicon.gloss(head) if head else "") or "(its card says the word itself)"
    return english


def gap_for(path: str, vocab: Vocab, library, unit: str, avoid: str = "", rng=random) -> Gap | None:
    """A sentence with a word to fill in, from the list at `path` (Sentences.path): one in which few other words are new
    to you, not a long one, and not the one that says `avoid` if there's another. None if no sentence has the word."""
    found = with_word(path, vocab, unit, rng=rng)
    found = [f for f in found if SHORT <= f.n <= LONG] or found
    if not found:
        return None
    # the best, and those that are as good as the last of them
    best = [f for f in found if len(f.new) <= len(found[min(CHOICE, len(found)) - 1].new)][:2 * CHOICE]
    rng.shuffle(best)
    last = None
    for f in best:
        quote = as_quote(f, library)
        if quote is None:
            continue
        spans = places_of(unit, quote, vocab)
        if spans:
            last = Gap(quote, spans)
            if quote.text != avoid:
                break
    return last
