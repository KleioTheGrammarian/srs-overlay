"""The words of your texts with the headword and the parse the reader shows for them: the model's, put right when the form
can't be that, with what you've corrected yourself. The reader, searches, word profiles and exports all ask here, so they
agree with each other.

Corrections are of two kinds, headwords and parses, and each is for one word in one place or for a form everywhere. One for
a parse goes with the headword the word has once its headword is corrected, and, everywhere, only with the parse it's said
to be wrong for: with "λόγω is a dual, not a dative" the ones already read as duals stay as they are."""
from __future__ import annotations

from typing import NamedTuple

from scriptorium.lang.languages import LANGUAGES, bare, match_key
from scriptorium.lang.lemmafix import COMPATIBLE, MORPH_POS, feats_string, possible_parse, shared_feats, tag_feats


class Fixes(NamedTuple):
    """What you've corrected, as Vocab reads it from your cards' file. `heads` {(form's key, the lemmatizer's headword's
    key): (headword, part of speech)} and `parses` {(form's key, headword's key, part of speech, parse): (part of speech,
    parse)} hold everywhere; `heads_here` and `parses_here`, {(urn, passage, letter): the same, and what it was for}, for
    one word."""
    heads: dict = {}
    heads_here: dict = {}
    parses: dict = {}
    parses_here: dict = {}


class Read(NamedTuple):
    """A word's headword, its key, its part of speech and its parse ("Case=Gen|Number=Sing"). `fixed` and `parse_fixed` say
    whether you corrected them: "here", "everywhere" or ""."""
    lemma: str
    key: str
    pos: str
    feats: str
    fixed: str = ""
    parse_fixed: str = ""


NOTHING = Read("", "", "", "")


def can_be(morph, form: str, key: str, pos: str, lang: str) -> list[tuple[str, str]]:
    """What a form of a headword can be, by the tables of forms: [(part of speech, parse)], the singulars first and the
    cases in a grammar's order. pos: the part of speech it was read as, which it keeps where the table allows it."""
    if morph is None or not morph.available:
        return []
    out = {}
    for lemma, tag in morph.analyses(form, loose=True):
        if match_key(lemma) == key:
            feats = feats_string(tag_feats(tag))
            if feats:
                out[pos if tag[:1] in COMPATIBLE.get(pos, "") else MORPH_POS.get(tag[:1], pos), feats] = tag_feats(tag)
    cases = ("", *LANGUAGES[lang].text.CASES)

    def place(item):
        (its, feats), d = item
        return (its != pos, d.get("Number", "") == "Plur", cases.index(d["Case"]) if d.get("Case") in cases else 0,
                ("Masc", "Fem", "Neut").index(d["Gender"]) if d.get("Gender") else 0, feats)
    return [parse for parse, _ in sorted(out.items(), key=place)]


def as_was(pos: str, feats: str) -> str:
    """A parse as the table of your corrections has the one that was wrong."""
    return f"{pos} {feats}"


class Parsed:
    """The words of a language's texts, as the reader shows them. What's found out about a word is kept, as most words come
    many times: make a new one when the library or your corrections change. morph: the language's table of forms
    (lang/lemmafix.py's Morph, or lang/latin_morph.py's), or None."""

    def __init__(self, lang: str, lemmas: dict, morphs: dict, morph, fixes: Fixes = Fixes()):
        self.lang, self.lemmas, self.morphs, self.morph, self.fixes = lang, lemmas, morphs, morph, fixes
        self.many_forms = LANGUAGES[lang].many_forms
        self._kept: dict[tuple, Read] = {}
        self._keys: dict[str, str] = {}                 # a form's key
        self._letters: dict[str, str] = {}              # a key's letters
        self._texts = {urn for urn, _, _ in (*fixes.heads_here, *fixes.parses_here)}

    def has_own(self, urn: str) -> bool:
        """Whether you've corrected single words in this text."""
        return urn in self._texts

    def form_key(self, form: str) -> str:
        """languages.match_key, kept."""
        got = self._keys.get(form)
        if got is None:
            got = self._keys[form] = match_key(form)
        return got

    def letters(self, key: str) -> str:
        """languages.bare, kept: a search for part of a word needs it for every form there is."""
        got = self._letters.get(key)
        if got is None:
            got = self._letters[key] = bare(key)
        return got

    def prepare(self, words: set[tuple[str, int, int]]):
        """Look up many words at once, which is quicker than one at a time: {(form, headword's number, parse's number)}."""
        if not self.many_forms and self.morph is not None and self.morph.available:
            self.morph.load({w[0] for w in words if w not in self._kept})

    def word(self, form: str, lid: int | None, mid: int | None, urn: str = "", seq: int = -1, start: int = -1) -> Read:
        """What a word of a text is: its form, and its headword's and parse's numbers in the library. With where it is
        (the text, its passage's seq and its first letter there), what you corrected just there counts too."""
        if urn in self._texts:
            head = self.fixes.heads_here.get((urn, seq, start))
            parse = self.fixes.parses_here.get((urn, seq, start))
            if head or parse:
                got = self._read(form, lid, mid, head) if head else self.word(form, lid, mid)
                if parse and parse[2] == got.key:       # (not if you've chosen another headword since)
                    got = got._replace(pos=parse[0], feats=parse[1], parse_fixed="here")
                return got
        got = self._kept.get((form, lid, mid))
        if got is None:
            got = self._kept[form, lid, mid] = self._read(form, lid, mid, None)
        return got

    def as_read(self, form: str, lid: int | None, mid: int | None) -> tuple[str, str, str, str]:
        """(headword, its key, part of speech, parse) as the lemmatizer has them."""
        lemma, key, lpos = self.lemmas.get(lid, ("", "", ""))
        pos, feats = self.morphs.get(mid, ("", ""))
        return lemma, key, pos or lpos, feats

    def before(self, form: str, lid: int | None, mid: int | None, urn: str, seq: int, start: int) -> Read:
        """What a word was before you corrected its parse: with its headword as you chose it, if you did."""
        return self._read(form, lid, mid, self.fixes.heads_here.get((urn, seq, start)), False)

    def _read(self, form: str, lid, mid, here, yours: bool = True) -> Read:
        lemma, key, pos, feats = self.as_read(form, lid, mid)
        fk = self.form_key(form) if self.fixes.heads or self.fixes.parses else ""
        head = here or self.fixes.heads.get((fk, key))
        if head:
            lemma, was = head[0], pos
            key, pos = match_key(lemma), head[1]
            tags = [t for l, t in self.morph.analyses(form, loose=True) if match_key(l) == key] if self.morph else []
            feats = shared_feats(tags) if tags else (feats if pos == was else "")
        elif not self.many_forms:       # the lemmatizer's parse, unless the form can't be that
            pos, feats = possible_parse(self.morph, form, key, pos, feats)
        got = Read(lemma, key, pos, feats, ("here" if here else "everywhere") if head else "")
        parse = self.fixes.parses.get((fk, key, pos, feats)) if yours else None
        return got._replace(pos=parse[0], feats=parse[1], parse_fixed="everywhere") if parse else got
