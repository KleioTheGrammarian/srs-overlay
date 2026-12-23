"""Every language's forms in one place: a word's paradigm, and what a form of it can be."""
from __future__ import annotations

from scriptorium.forms.greek import OTHERWISE, GreekForms
from scriptorium.forms.latin import LatinForms
from scriptorium.forms.model import Paradigm, plain, say_all
from scriptorium.lang import dialect
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.lemmafix import clashes, feats_dict, tag_feats
from scriptorium.texts.dictionaries import Lexicon

# {a language: what makes its paradigms, from (its dictionaries, their table of forms)}
MAKERS = {"grc": lambda part, morph: GreekForms(part.morph_path, part.path),
          "la": lambda part, morph: LatinForms(part.path, morph)}
# the paradigms a word of a text can have, by the part of speech its parse gives it
ELISION = "'’᾽ʼ"
LETTERS = {"NOUN": "n", "PROPN": "n", "ADJ": "ap", "VERB": "v", "AUX": "v", "PRON": "pa", "DET": "pa", "NUM": "pa"}


def same_word(a: str, b: str) -> bool:
    """Whether two headwords are one: πράττω and πράσσω are."""
    a, b = match_key(OTHERWISE.get(a, a)), match_key(OTHERWISE.get(b, b))
    return a == b or a.replace("σσ", "ττ") == b.replace("σσ", "ττ")


def here_only(tags: set[str], feats: str) -> set[str]:
    """What a form is where its parse has these features, of everything it can be."""
    return {t for t in tags if not clashes(feats_dict(feats), tag_feats(t))} if feats else set()


class Forms:
    """The forms of every language that has tables of them. Its answers may be asked for in the background."""

    def __init__(self, lexicon: Lexicon):
        self.lexicon = lexicon
        self._parts: dict = {}

    def _part(self, lang: str):
        """(what makes a language's paradigms, its table of forms), opened again when the table has been built since."""
        part = self.lexicon.part(lang)
        have = self._parts.get(lang)
        if have is None or have[1] is not part.morph:
            have = self._parts[lang] = (MAKERS[lang](part, part.morph), part.morph)
        return have

    def available(self, lang: str) -> bool:
        """Whether there's a table of a language's forms."""
        return lang in MAKERS and self._part(lang)[0].available

    def paradigm(self, lang: str, lemma: str, pos: str = "") -> Paradigm | None:
        """The forms of a headword, or None if they can't be made. pos: the part of speech of a word in a text (NOUN),
        if it's known."""
        if not lemma or not self.available(lang):
            return None
        make = self._part(lang)[0].paradigm
        return next((p for letter in LETTERS.get(pos, "") if (p := make(lemma, letter))), None) if pos else make(lemma)

    def letters(self, lang: str, lemma: str) -> set[str]:
        """What a headword can be, by the first letter of a tag: n, a, v or p. Quicker than its paradigm."""
        its = {t[0] for l, t in self.analyses(lang, lemma) if same_word(l, lemma)}
        return {{"t": "v", "l": "p", "m": "p"}.get(x, x) for x in its} & set("navp")

    def usual(self, lang: str, lemma: str, letter: str) -> bool:
        """Whether a headword is this above all, where it can be two words: errō is a verb, though "a tramp" is errō too."""
        its = self.letters(lang, lemma)
        return letter in its and (len(its) == 1 or (p := self.paradigm(lang, lemma)) is None or p.pos == letter)

    def analyses(self, lang: str, form: str, loose: bool = False) -> list[tuple[str, str]]:
        """[(headword, what it is)] for a form, as the table of forms has it."""
        return self._part(lang)[1].analyses(form, loose)

    def in_table(self, p: Paradigm, form: str, loose: bool = False) -> set[str]:
        """What the table of forms says a form of this word can be. It has other dialects' forms too, and mistakes."""
        its = "vt" if p.pos == "v" else "n" if p.pos == "n" else "almpt"
        return {t for l, t in self.analyses(p.lang, form, loose) if t[0] in its and same_word(l, p.lemma)}

    def said(self, lang: str, lemma: str, form: str, pos: str = "", feats: str = "") -> list[str]:
        """What a form of a text is, in words: what its parse there says, or, if it says nothing that the form can be,
        everything it can be. [] if there's no telling."""
        p = self.paradigm(lang, lemma, pos)
        tags = self.of(p, form) if p else set()
        if not tags and lang in MAKERS:                 # another dialect's: what the table of forms has
            tags = {t for l, t in self.analyses(lang, form) if same_word(l, lemma) and
                    (not pos or {"t": "v", "l": "p", "m": "p"}.get(t[0], t[0]) in LETTERS.get(pos, ""))}
        here = here_only(tags, feats)
        return say_all(here or tags, bool(p and p.either_voice))

    def dialect(self, lemma: str, form: str, pos: str = "", feats: str = "", urn: str = "") -> dialect.Dialect | None:
        """What a Greek form of another dialect is in Attic, or None if it's Attic, or if there's no telling. urn: the
        text it's in."""
        by = dialect.writer(urn)
        own = dialect.own_word(lemma, form, by)
        if own:
            return own
        p = self.paradigm("grc", lemma, pos) if pos in LETTERS else None
        if p is None:
            return None
        if form[-1:] in ELISION:                        # τεύχε’: τεύχεα, if that's what the table of forms has
            whole = {self._in_attic(p, form[:-1] + end, feats, by, True) for end in ("α", "ε", "ο", "ι", "αι")} - {None}
            return whole.pop() if len(whole) == 1 else None
        return self._in_attic(p, form, feats, by)

    def _in_attic(self, p: Paradigm, form: str, feats: str, by: str, known: bool = False) -> dialect.Dialect | None:
        """What a form of another dialect is in Attic. known: only say so if the table of forms has it."""
        here = {t for t in p.forms if feats and not clashes(feats_dict(feats), tag_feats(t))}
        its = self.of(p, form)
        if its & here or its and not (by and here):
            return None
        table = {x for t in self.in_table(p, form) for x in p.forms if plain(x) & plain(t)}
        if its or known or not by:
            here &= table                               # it could be Attic, or it's in an Attic text: only if it's known
        elif table:
            here = here & table or table
        return dialect.explain(p.lemma, form, [(t, f) for t in here & p.sure for f in p.forms[t]], by)

    @staticmethod
    def of(p: Paradigm, form: str, loose: bool = False) -> set[str]:
        """What a form of this word can be, by its paradigm. loose: whatever its accents are."""
        return p.readings(form, bare if loose else match_key)
