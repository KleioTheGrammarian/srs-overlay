"""Cards for the words your other language gives you a start on (texts/greek_and_latin.py: half_known), through the window
that makes cards before you read (reader_dialogs.PreReadDialog)."""
from __future__ import annotations

from scriptorium.core.vocab import ToLearn, lemma_unit
from scriptorium.lang.languages import LANG_NAMES, match_key
from scriptorium.texts.across import SIDES
from scriptorium.ui.reader_dialogs import Offer, PreReadDialog

POS = {"n": "NOUN", "v": "VERB", "a": "ADJ", "p": "PRON"}       # as the texts' parses call them


def to_learn(app, lang: str, words: list[str]) -> ToLearn:
    """Headwords as the window wants them."""
    units, sample = [], {}
    for word in words:
        unit = lemma_unit(match_key(word))
        letters = app.forms.letters(lang, word) if app.forms.available(lang) else set()
        if unit not in sample:
            units.append((unit, 1))
            sample[unit] = (word, POS.get(next(iter(sorted(letters)), ""), "") if len(letters) == 1 else "", word, "")
    return ToLearn(lang, units, sample, 0, len(units))


def offer_cards(app, parent, lang: str, rows, on_done=None) -> PreReadDialog:
    """Open the window for these (HalfKnown)."""
    name = LANG_NAMES[lang]
    offer = Offer(f"{name} words your {SIDES[lang].name} gives you", "this list", to_learn(app, lang, [h.word for h in rows]),
                  f"{name} from {SIDES[lang].name}")
    return PreReadDialog(app, parent, lambda _: offer, on_done=on_done, page=True)
