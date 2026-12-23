"""Answers you type (Review now, if you want it: Settings): what you typed against what the card says, and the rating
that suggests. You still choose. Where it can't tell, it says so, as a right answer must never be called wrong."""
from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

from scriptorium.core.sides import SAME, meaning_side, senses
from scriptorium.core.vocab import Vocab
from scriptorium.forms.model import say_all, terms
from scriptorium.lang.greek import beta_to_unicode
from scriptorium.lang.languages import LANGUAGES, bare, lang_of
from scriptorium.lang.lemmafix import has_accent

RIGHT, NEARLY, CLOSE, NOT_SAID, WRONG, BLANK = 7, 5, 4, 3, 2, 1         # the ratings suggested
FEW = 4                         # an answer of more words than this isn't one to be typed word for word

_LENGTHS = ("\u0304", "\u0306")         # long and short marks: a card's, that nobody types


class Verdict(NamedTuple):
    """What an answer came to: the rating it suggests, or None if that can't be told, and what to say of it."""
    rating: int | None
    said: str


def slips(a: str, b: str, most: int = 3) -> int:
    """How many letters are wrong, missing or too many, or two of them the wrong way round; `most` if it's more."""
    if abs(len(a) - len(b)) >= most:
        return most
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            n = min(row[j] + 1, now[-1] + 1, row[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and y == a[i - 2]:
                n = min(n, before[j - 2] + 1)
            now.append(n)
        before, row = row, now
    return min(row[-1], most)


def check_meaning(typed: str, answer: str, also: str = "") -> Verdict:
    """An answer in English against the card's. `also`: what a dictionary says it means, which is right too."""
    given = senses(typed)
    if not given:
        return Verdict(BLANK, "You left it empty.")
    wanted, more = senses(answer), senses(also)
    if any(g in wanted for g in given):
        return Verdict(RIGHT, "That's on the card.")
    if any(g in more for g in given):
        return Verdict(RIGHT, "Not how the card puts it, but the dictionary does.")
    if any(len(g) >= 4 and slips(g, w) <= (1 if len(w) < 8 else 2) for g in given for w in wanted + more):
        return Verdict(NEARLY, "Right, but for the spelling.")
    said = {w for sense in wanted for w in sense.split() if len(w) > 3}
    if any(w in said for g in given for w in g.split()):
        return Verdict(NEARLY, "Part of what the card says.")
    if not any(len(w.split()) <= FEW for w in wanted):
        return Verdict(None, "Compare it with the card yourself.")
    return Verdict(NOT_SAID, "Not on the card. If you meant the same, choose a higher number.")


def _strict(word: str) -> str:
    """A word as it's compared when accents count: only long and short marks, capitals and the kind of apostrophe
    don't, and in Latin u and v, i and j are the same."""
    text = unicodedata.normalize("NFD", word.translate(SAME).lower().replace("'", ""))
    text = unicodedata.normalize("NFC", "".join(c for c in text if c not in _LENGTHS)).replace("ς", "σ")
    return bare(text) if LANGUAGES[lang_of(word)].any_letters else text


def check_word(typed: str, wanted: list[str], accents: bool, lang: str, others: tuple[str, ...] = ()) -> Verdict:
    """An answer in Greek or Latin against the words it can be, the first being the one to show. `accents`: whether
    they and the breathings count. `others`: what's the right word, but not the form that's asked for."""
    typed = " ".join(typed.split()).strip(" .,;·!?")
    if not typed:
        return Verdict(BLANK, "You left it empty.")
    if LANGUAGES[lang].beta_code and typed.isascii():
        typed = beta_to_unicode(typed)

    def letters(word: str) -> str:
        return " ".join(bare(w) for w in word.translate(SAME).replace("'", "").split())

    if _strict(typed) in map(_strict, wanted):
        return Verdict(RIGHT, "That's right.")
    if letters(typed) in map(letters, wanted):
        return (Verdict(NEARLY, "Right, but for the accents or breathings.") if accents
                else Verdict(RIGHT, "That's right (accents aside)."))
    if letters(typed) in map(letters, others):
        return Verdict(CLOSE, f"The right word, but here it's {wanted[0]}.")
    if len(letters(typed)) >= 4 and any(slips(letters(typed), letters(w)) == 1 for w in wanted):
        return Verdict(CLOSE, "One letter off.")
    return Verdict(WRONG, "That isn't it.")


def check_form(card, typed: str, vocab: Vocab, accents: bool) -> Verdict:
    """What was typed for a card of a form (ui/form_card.py): what the form is, or, if the front has that, the form."""
    front, back = card.front.strip(), card.back.strip()
    first = back.split("\n")[0].strip()
    lang = lang_of(front.split("\n")[0])
    if "\n" not in front and LANGUAGES[lang_of(first)].any_letters:
        return _check_parse(typed, back)
    said = check_word(typed, [first], accents, lang)
    if said.rating not in (RIGHT, BLANK):               # another form that's as right: λύσαις for λύσειας
        morph, asked = vocab.lexicon.part(lang).morph, terms(front.partition("\n")[2])
        given = beta_to_unicode(typed) if LANGUAGES[lang].beta_code and typed.isascii() else typed
        both = set(morph.analyses(given.strip(), loose=not accents)) & set(morph.analyses(first))
        if accents and not LANGUAGES[lang].any_letters and not has_accent(given):
            both = set()                                # (the table of forms would find it whatever its accents are)
        if any(terms(what) <= asked for _, tag in both for what in say_all([tag])):
            return Verdict(RIGHT, f"That's right too. The card has {first}.")
    return said


def _check_parse(typed: str, back: str) -> Verdict:
    """What a form is, as typed ("gen. sg."), against each thing the card says it can be, a line for each."""
    given = terms(typed)
    if not typed.strip():
        return Verdict(BLANK, "You left it empty.")
    best = None
    for line in back.split("\n\n")[0].split("\n"):
        its = terms(line)
        either = set().union(*(terms(x) for x in re.findall(r"\w+(?:, \w+)* or \w+", line)))
        if given and given <= its:
            if its - either <= given and (not either or either & given):
                return Verdict(RIGHT, "That's on the card.")
            best = Verdict(NEARLY, "Right, as far as it goes.")
    return best or Verdict(None, "Compare it with the card yourself.")


def check(card, typed: str, vocab: Vocab, accents: bool, gap=None) -> Verdict:
    """What was typed for a card. `gap`: the sentence it was shown as, if it was one with a gap (texts/gaps.py)."""
    if card.kind == "form" and gap is None:
        return check_form(card, typed, vocab, accents)
    unit = vocab.units.get(card.id, "")
    word, english = meaning_side(card.front, card.back, unit)
    lang = lang_of(word)
    text = LANGUAGES[lang].text
    head, spellings = text.headword_from_card(word)
    if gap is not None:
        return check_word(typed, [gap.word], accents, gap.quote.lang, tuple(spellings))
    if unit and word is card.back and word is not card.front:           # English in front: the word is asked for
        return check_word(typed, spellings or [word], accents, lang)
    if not LANGUAGES[lang_of(card.back)].any_letters:                   # a phrase or a form, in Greek
        return check_word(typed, [card.back.split("\n")[0].strip()], accents, lang_of(card.back))
    return check_meaning(typed, card.back, vocab.lexicon.gloss(head) if unit and head else "")
