"""From what you wrote, and what the model said of it, to a Sentence the rules can look at."""
from __future__ import annotations

import os
import re
import sqlite3
import unicodedata

from scriptorium.lang import latin
from scriptorium.lang.greek import APOSTROPHES, WORD_RE, nfc
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.lemmafix import COMPATIBLE, Resolver, feats_dict, feats_string, possible_parse
from scriptorium.production.accents import Accents, letters, marks
from scriptorium.production.model import Sentence, Word, cng_of, finite_of
from scriptorium.production.words import ARTICLE, EITHER_GENDER, LATIN_FORMS, MISSING_FORMS, PERSONAL, SUBJUNCTIVES

SENTENCE = {"grc": re.compile(r"[^.;!?;\n]+[.;!?;]*[»”\"')\]]*"), "la": re.compile(r"[^.!?\n]+[.!?]*[»”\"')\]]*")}


def sentences(text: str, lang: str) -> list[tuple[int, str]]:
    """[(where it starts, the sentence)]"""
    out, open_at = [], None
    word = latin.WORD_RE if lang == "la" else WORD_RE
    for m in SENTENCE[lang].finditer(text):
        at = m.start() if open_at is None else open_at
        s = text[at:m.end()]
        if lang == "la" and re.search(r"(?:^|\s)(?:[A-Z]|Cn|Sp|Ti|Sex|Ser|App)\.$", s) and text[m.end():].strip():
            open_at = at                                    # M. Tullius: a first name cut short
            continue
        open_at = None
        if word.search(s):
            out.append((at + len(s) - len(s.lstrip()), s.strip()))
    return out


def as_read(text: str, lang: str) -> str:
    """A sentence as the models know them (the same letters in the same places): Latin
    without its long marks, Greek with one kind of apostrophe."""
    if lang == "la":
        out = []
        for ch in text:
            d = unicodedata.normalize("NFD", ch)
            out.append(d[0] if len(d) > 1 else ch)
        # LatinCy takes a short last word and its stop for an abbreviation (dat.)
        return re.sub(r"(?<=\w)([.!?]+)$", r" \1", "".join(out))
    return re.sub(rf"(?<=\w)[{APOSTROPHES}]", "’", text)


class SentenceBuilder:
    """Puts together what a model read and what the tables know. It opens the databases
    itself, so it can work in a thread of its own."""

    def __init__(self, lang: str, data_dir: str):
        self.lang = lang
        at = lambda name: os.path.join(data_dir, name)  # noqa: E731
        self.library = None
        if os.path.exists(at("library.db")):
            self.library = sqlite3.connect(f"file:{at('library.db')}?mode=ro", uri=True, check_same_thread=False)
        if lang == "la":
            from scriptorium.lang.latin_morph import LatinInContext
            self.latin = LatinInContext(at("latin.db"))
            self.morph = self.latin.morph
            self.accents = None
            self._genders: dict[str, str] = {}
        else:
            table = {}
            if self.library is not None:
                try:
                    table = {k: (l, p, f) for k, l, p, f in
                             self.library.execute("SELECT form_key, lemma, pos, freq FROM lookup")}
                except sqlite3.Error:
                    pass
            self.resolver = Resolver(at("lexicon.db"), at("morph.db"), table)
            self.morph = self.resolver.morph
            try:                        # the words of your own texts
                mine = {k for k, in self.library.execute("SELECT DISTINCT form_key FROM work_forms WHERE urn GLOB "
                                                         "'urn:cts:greekLit*'")} if self.library is not None else ()
            except sqlite3.Error:
                mine = ()
            self.accents = Accents(self.morph, self.library, {*table, *mine})

    @property
    def available(self) -> bool:
        """Are the tables of forms there? (Without them nothing can be checked.)"""
        return self.morph.available

    def close(self):
        """Let go of the databases."""
        for db in (self.library, self.morph.db, self.latin.db if self.lang == "la" else None):
            if db is not None:
                db.close()

    # words ------------------------------------------------------------------
    def sentence(self, text: str, tokens: list, start: int = 0) -> Sentence:
        """tokens: [[text, start, pos, dep, head, headword, form]] as read_sentences.py gives."""
        rows = self.latin.words(text, tokens) if self.lang == "la" else self._greek_rows(text, tokens)
        of = {}                                         # which word each token ended up in
        for n, (s, e, *_, covers) in enumerate(rows):
            for t in covers:
                of[t] = n
        words = []
        for n, (s, e, form, lemma, pos, feats, covers) in enumerate(rows):
            dep, head = "", None
            for t in covers:
                h = tokens[t][4]
                if h == t:                              # the main word
                    dep, head = "root", None
                    break
                if h in of and of[h] != n:
                    dep, head = tokens[t][3].lower(), of[h]
                    break
            readings = self.readings(form)
            w = Word(n, s, e, form, lemma, pos, feats, dep, head, readings, bool(readings))
            if self.lang == "grc" and w.key not in MISSING_FORMS and w.key not in PERSONAL and w.key not in ARTICLE \
                    and (not readings or marks(form) and not self.morph.analyses(form) and not self._subjunctive(w.key)):
                if self.accents.frequencies([w.key])[w.key]:    # ἕπομαι: not in the table, but in real texts
                    w.known, w.readings, w.kinds = True, [], set()
                elif readings:
                    w.spellings = self.accents.spellings(letters(form))
            self._what_it_can_be(w)
            words.append(w)
        sent = Sentence(self.lang, text, words, start)
        _mend(sent)
        return sent

    def _greek_rows(self, text: str, tokens: list) -> list:
        toks = [(t[1], t[1] + len(t[0]), t[0], t[5] or t[0], t[2], t[6]) for t in tokens]
        fixed = self.resolver.repair(toks, as_read(text, "grc"))
        out = []
        for s, e, form, lemma, pos, feats in fixed:
            if not any(ch.isalpha() for ch in form):
                continue
            key = match_key(form)
            if key in ARTICLE and (pos in ("DET", "PRON", "X") or lemma == "ὁ"):
                lemma = "ὁ"
            elif key in PERSONAL:
                lemma, case, num = PERSONAL[key]
                pos, feats = "PRON", f"Case={case}|Number={'Sing' if num == 's' else 'Plur'}"
            else:
                pos, feats = possible_parse(self.morph, form, match_key(lemma), pos, feats)
                if not feats:               # OdyCy said nothing about the form: what the tables agree on
                    from scriptorium.lang.lemmafix import shared_feats
                    tags = [t for l, t in self.readings(form) if match_key(l) == match_key(lemma)
                            and t[:1] in COMPATIBLE.get(pos, "")]
                    feats = shared_feats(tags)
            covers = [k for k, t in enumerate(tokens) if t[1] < e and t[1] + len(t[0]) > s]
            out.append((s, e, text[s:e], nfc(lemma), pos, feats, covers))
        return out

    def readings(self, form: str) -> list[tuple[str, str]]:
        """[(headword, tag)] for everything a form can be."""
        if self.lang == "la":
            return LATIN_FORMS.get(bare(form)) or \
                [(l, t) for l, t, _ in self.latin.readings(latin.strip_marks(form))]
        key = match_key(form)
        found = self._subjunctive(key) or list(self.morph.analyses(form, loose=form[-1:] not in APOSTROPHES))
        if key.endswith(("ει", "εῖ")):              # (the table has γράφει for γραφῇ too)
            found = [(l, t) for l, t in found if t[4:5] != "s"]
        if key.endswith("ή"):                       # (and ἐπιστολή for Homer's accusative of ἐπιστολεύς)
            found = [(l, t) for l, t in found if not match_key(l).endswith("εύς")]
        return found + MISSING_FORMS.get(key, [])

    def _subjunctive(self, key: str) -> list[tuple[str, str]]:
        """λάμπῃ, when the table has λάμπει and not the subjunctive."""
        for end, like, person in SUBJUNCTIVES:
            if key.endswith(end) and len(key) > len(end) + 1 and not self.morph.analyses(key):
                found = [(l, t) for l, t in self.morph.analyses(key[:-len(end)] + like)
                         if t[:1] == "v" and t[1:3] == person and t[3:5] == "pi"]
                return [(l, t[:4] + "s" + t[5:]) for l, t in found]
        return []

    def _what_it_can_be(self, w: Word) -> None:
        if self.lang == "grc":
            if w.key in ARTICLE:
                w.cng = set(ARTICLE[w.key])
                return
            if w.key in PERSONAL:
                _, case, num = PERSONAL[w.key]
                w.cng, w.known = {(case, num, g) for g in "mfn"}, True
                return
            w.known = w.known or bool(w.readings)
            for lemma, tag in w.readings:
                w.cng |= cng_of(tag)
                w.fin |= finite_of(tag)
                if tag[:1] == "n" and match_key(lemma) in EITHER_GENDER and tag[6:7] in "mf":
                    w.cng |= cng_of(tag[:6] + {"m": "f", "f": "m"}[tag[6:7]] + tag[7:])
            self._as_the_model_says(w)
            return
        w.known = w.pos != "X"
        if bare(w.form) in ("mecum", "tecum", "secum", "nobiscum", "uobiscum", "quocum", "quibuscum"):
            return
        for lemma, tag in w.readings:
            w.cng |= cng_of(tag, self._gender(lemma) if tag[:1] == "n" else "mfn")
            w.fin |= finite_of(tag)
        self._as_the_model_says(w)

    def _as_the_model_says(self, w: Word) -> None:
        """What the model read, for a name or a word the tables haven't got."""
        if w.readings and w.pos != "PROPN":
            return
        case, num = w.d.get("Case"), {"Sing": "s", "Plur": "p", "Dual": "d"}.get(w.d.get("Number", ""))
        if case and num:
            g = {"Masc": "m", "Fem": "f", "Neut": "n"}.get(w.d.get("Gender", ""), "mfn")
            w.cng |= {(case, num, x) for x in g}
        mood = {"Ind": "i", "Sub": "s", "Opt": "o", "Imp": "m"}.get(w.d.get("Mood", ""))
        if not w.readings and mood and num and w.d.get("Person") in ("1", "2", "3"):
            w.fin |= {(w.d["Person"], num, mood)}

    def _gender(self, lemma: str) -> str:
        """The genders a Latin noun can have (Whitaker's tables)."""
        k = match_key(lemma)
        if k not in self._genders:
            out = set()
            for (info,) in self.morph.db.execute("SELECT info FROM wh_entries WHERE pos='N' AND lemma=?", (lemma,)):
                out |= {"M": set("m"), "F": set("f"), "N": set("n"), "C": set("mf")}.get((info or " ")[:1], set("mfn"))
            self._genders[k] = "".join(sorted(out)) or "mfn"
        return self._genders[k]


def _mend(s: Sentence) -> None:
    """A subject that can't be one: with χρῶμαι, "I", τὸ βιβλίον is no subject."""
    for w in s.words:
        if w.dep.startswith("nsubj") and w.head is not None:
            v = s.words[w.head]
            if not v.fin or not v.is_finite or "Acc" not in w.cases or any(p == "3" for p, _, _ in v.fin):
                continue
            if w.lkey in PERSONAL or w.pos == "PRON":
                continue
            w.dep = "obj"
            w.feats = feats_string({**w.d, "Case": "Acc"})
            w.d = feats_dict(w.feats)
