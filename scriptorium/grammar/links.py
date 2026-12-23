"""Links between your texts and the grammars, both ways. Nothing here touches Tk.

From a word in a text (the reader's Grammar tab):
  quotes()      where the grammar quotes this very text (citations.py)
  topics()      the topics the word belongs to by its headword and form (rules.py)
From a section of a grammar (the Grammars page):
  with_links()  its citations of texts you have, as links
  searches()    what in your texts it is about: "optatives with ἄν in the sentence"
  find()        runs one of those through your texts, like concordance.search
  quoted()      the places in your texts that it quotes, the same way

A Greek word's form comes from the lemmatizer, put right where Morpheus says it can't be
(lemmafix.possible_parse). A Latin word's is the one LatinCy gave it in its sentence, if
Whitaker's Words says the word can be that; the others it could be come after it, marked as
possible. In a text read without LatinCy, or where the two don't agree, all of them are only
possible: urbis may be one of two cases.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import zlib
from bisect import bisect_right
from dataclasses import dataclass, field, replace

from scriptorium.grammar import rules as grammar_rules
from scriptorium.lang.languages import LANGUAGES, bare, lang_of_urn, match_key
from scriptorium.lang.latin_morph import LatinMorph
from scriptorium.lang.lemmafix import Morph, clashes, feats_dict, possible_parse, tag_feats
from scriptorium.lang.parses import UNCASED
from scriptorium.texts import citations
from scriptorium.texts.concordance import LIMIT, Gatherer, Place
from scriptorium.texts.passages import paginate, sentence_around, shorten

BOOK_FOR = {l.code: l.grammar for l in LANGUAGES.values()}
BOOK_NAME = {"smyth": "Smyth", "ag": "Allen and Greenough"}
BOOK_SHORT = {"smyth": "Smyth", "ag": "A&G"}
STOP = re.compile(r"[.;·:!?;·]")              # where a word's sentence ends, for what's around it
CASE_NAMES = {"Gen": "genitive", "Dat": "dative", "Acc": "accusative", "Abl": "ablative"}


# ------------------------------------------------------------------ rules, read once

@dataclass
class Cue:
    """One "+" part of what points to an entry: any of its alternatives will do."""
    words: frozenset            # headword keys
    feats: list                 # [{feature: wanted}]
    where: str                  # where to look: "" the sentence, or one of PLACES
    forms: frozenset = frozenset()          # words as they're written (bare)
    unless: bool = False        # points to it when it's not there
    named: tuple = ()           # the words, as the rules write them


@dataclass
class Entry:
    """One line of a topic in rules.py: the sections it points to, what they're about, and the cues in a
    sentence that point to them."""
    ref: str                    # "1824-1834", "1689/gen", "221=ab"
    text: str
    cues: list
    hidden: bool                # only listed when its cue is there
    weak: bool = False          # its cue is worth marking, not worth saying under the text
    unsought: bool = False      # nothing in a text tells it for certain, so it's no search
    loose: bool = False         # a search for it takes words that only could be it

    def label(self, topic: "Topic") -> str:
        """What the line says in the app. The topic's overview goes by the topic's own title."""
        return topic.title if self.text == "overview" else self.text


@dataclass
class Topic:
    """One topic from rules.py, read into sets: what it matches in a word (headwords, forms, features, an
    ending) and its entries."""
    title: str
    many: str
    pos: frozenset
    words: frozenset            # headword keys
    forms: frozenset            # words as they're written (bare)
    but: frozenset              # and not these
    feats: dict
    ending: str
    entries: list
    kind: str

    @property
    def by_word(self) -> bool:
        """Whether it goes by which word it is, not by the word's form."""
        return bool(self.words or self.forms)


def _feats(spec: str) -> dict:
    return dict(p.split("=", 1) for p in spec.split("&"))


PLACES = ("before", "after", "near", "shortly", "prev", "last", "next", "beside", "verb", "self", "case")


def _cue(text: str) -> Cue:
    unless = text.startswith("not ")
    where, colon, rest = text.removeprefix("not ").partition(":")
    if not colon:
        where, rest = "", where
    elif where not in PLACES:
        raise ValueError(f"no such place in a sentence: {text}")
    words, forms, feats, named = set(), set(), [], []
    for t in rest.split():
        if where == "case":
            feats.append({"Case": t})
        elif t.startswith("@"):
            feats.append(_feats(t[1:]))
        else:
            named.append(t.lstrip("'"))
            if t.startswith("'"):
                forms.add(bare(t[1:]))
            else:
                word, slash, pos = t.partition("/")
                words.add((match_key(word), pos) if slash else match_key(word))
                named[-1] = word
    return Cue(frozenset(words), feats, where, frozenset(forms), unless, tuple(named))


def _topic(t: grammar_rules.T) -> Topic:
    match, pos, words, forms, but, feats, ending = t.match, "", set(), set(), set(), {}, ""
    if match.startswith("~"):
        ending = bare(match[1:])
    elif "=" in match:
        feats = _feats(match)
    else:
        if ":" in match:
            pos, match = match.split(":", 1)
        for w in match.split():
            if w[0] == "'":
                forms.add(bare(w[1:]))
            elif w[0] == "!":
                but.add(bare(w[1:]))
            else:
                words.add(match_key(w))
    if t.kind == "verb":
        pos = "VERB AUX"
    entries = []
    for line in t.lines.strip().split("\n"):
        line, _, cues = line.partition("|")
        ref, _, text = line.strip().partition(" ")
        marks = ref[:len(ref) - len(ref.lstrip("!?-~"))]
        entries.append(Entry(ref[len(marks):], text.strip(), [_cue(c.strip()) for c in cues.split(" + ") if c.strip()],
                             "!" in marks, "?" in marks, "-" in marks, "~" in marks))
    return Topic(t.title, t.many, frozenset(pos.split()), frozenset(words), frozenset(forms), frozenset(but), feats,
                 ending, entries, t.kind)


_topics: dict[str, list[Topic]] = {}


def topics_of(book: str) -> list[Topic]:
    """A grammar's topics from rules.py. Read once and kept."""
    if book not in _topics:
        _topics[book] = [_topic(t) for t in grammar_rules.BOOKS[book]]
    return _topics[book]


def holds(reading: dict, want: dict) -> bool:
    """Whether a reading ({'Case': 'Gen', ...}) has the wanted features."""
    for k, v in want.items():
        have = reading.get(k)
        if v == "-":
            if have:
                return False
        elif v.startswith("!"):
            if have == v[1:]:
                return False
        elif have is None or have not in v.split("|"):
            return False
    return True


# ------------------------------------------------------------------ words in a text

def read_in_context(lang: str, engine: str | None) -> bool:
    """Whether a text was read sentence by sentence, told by what the library says read it (works.engine)."""
    return engine == LANGUAGES[lang].model.engine


@dataclass
class Word:
    """A word of a text as the rules see it."""
    pidx: int
    start: int
    end: int
    form: str
    key: str                    # its headword's key
    pos: str
    readings: list              # every form it can be here; just one for Greek, and for Latin read in its sentence
    others: list = field(default_factory=list)      # what the form could be in another sentence


class Words:
    """The words of one text, with their forms put right. in_context: it was read sentence by sentence
    (read_in_context), so in a language whose words have every form they can (Language.many_forms) a word's parse says
    which of them it has there."""

    def __init__(self, lang: str, passages: list, lemmas: dict, morphs: dict, morph, read=None, in_context=False):
        self.lang, self.passages, self.lemmas, self.morphs, self.morph = lang, passages, lemmas, morphs, morph
        self.read = read                # (pidx, token) -> the word after your fixes (a texts/parsed.Read)
        self.in_context = in_context
        # what's been worked out stays with the Morph, so the next search is quicker
        kept = {"seen": {}, "readings": {}} if morph is None else morph.__dict__.setdefault(
            "_for_words", {"seen": {}, "readings": {}})
        self._seen: dict[tuple, tuple[str, list, list]] = kept["seen"]
        self._shared: dict[tuple, list] = kept["readings"]

    def word(self, pidx: int, k: int) -> Word | None:
        """Word k of a passage with its headword, your own fixes included, and every form it can be. None for
        punctuation and anything else without a headword."""
        _, _, _, text, toks = self.passages[pidx]
        s, e, lid, mid = toks[k]
        if lid is None:
            return None
        lemma, key, lpos = self.lemmas.get(lid, ("", "", ""))
        pos, feats = self.morphs.get(mid, (lpos, ""))
        form, yours = text[s:e], None
        if self.read is not None:
            yours = self.read(pidx, toks[k])
            key = yours.key or key
            if yours.parse_fixed:
                pos, feats = yours.pos, yours.feats
        at = (form, key, pos, feats, "yours" if yours and yours.parse_fixed else self.in_context)
        if at not in self._seen:
            self._seen[at] = self._readings(form, key, pos, feats, at[-1] == "yours")
        return Word(pidx, s, e, form, key, *self._seen[at])

    def _readings(self, form: str, key: str, pos: str, feats: str, yours: bool = False) -> tuple[str, list, list]:
        """(part of speech, the forms it can be here, those it could be elsewhere). yours: it's a parse you chose."""
        found, others = [], []
        if yours:
            found = [feats_dict(feats)]
        elif LANGUAGES[self.lang].many_forms:
            if self.morph is not None and self.morph.available and pos not in ("PROPN", "X"):
                for lemma, tag in self.morph.analyses(form):
                    if match_key(lemma) == key:
                        d = tag_feats(tag)
                        if d and d not in found:
                            found.append(d)
                found = USUAL.get(self.lang, lambda form, key, its: its)(form, key, found)
            said = feats_dict(feats)
            if self.in_context and said and len(found) > 1:
                here = [d for d in found if not clashes(said, d)]
                if here:
                    found, others = here, [d for d in found if d not in here]
            found = found or [said]
        else:
            pos, feats = possible_parse(self.morph, form, key, pos, feats)
            found = [feats_dict(feats)]
        deponent = pos in ("VERB", "AUX") and bare(key).endswith(DEPONENT[self.lang])
        for d in found + others:
            if d.get("Tense") == "Pres" and d.get("Aspect") == "Imp":
                del d["Aspect"]
            if deponent:
                d["Deponent"] = "Yes"
        # thousands of forms have the same parse: one copy of it does for them all
        return pos, *(self._shared.setdefault(tuple(tuple(d.items()) for d in part), part) for part in (found, others))

    def prepare(self, wanted=None):
        """Look up every word of the text at once, or those wanted(lemma id, parse id)."""
        if not hasattr(self.morph, "load"):
            return
        forms = set()
        for *_, text, toks in self.passages:
            for s, e, lid, mid in toks:
                if lid is not None and (wanted is None or wanted(lid, mid)):
                    _, key, lpos = self.lemmas.get(lid, ("", "", ""))
                    if (text[s:e], key, *self.morphs.get(mid, (lpos, "")), self.in_context) not in self._seen:
                        forms.add(text[s:e])
        self.morph.load(forms)

    def sentence(self, pidx: int, k: int, limit: int = 40) -> tuple[list[Word], int]:
        """(the words of its sentence, or of as much as is between two stops; which is it).
        In verse a sentence runs over the lines; in prose it stays in its paragraph."""
        before, after = [], []
        for step, out in ((-1, before), (1, after)):
            i, j = pidx, k
            while len(out) < limit:
                toks, text = self.passages[i][4], self.passages[i][3]
                n = j + step
                here = toks[j] if toks else (0, 0)
                if 0 <= n < len(toks):
                    gap = text[toks[n][1]:here[0]] if step < 0 else text[here[1]:toks[n][0]]
                    if STOP.search(gap):
                        break
                    j = n
                else:
                    gap = text[:here[0]] if step < 0 else text[here[1]:]
                    i += step
                    if STOP.search(gap) or self.passages[pidx][2] != "l" or not 0 <= i < len(self.passages) or \
                            self.passages[i][2] != "l" or not self.passages[i][4]:
                        break
                    j = 0 if step > 0 else len(self.passages[i][4]) - 1
                    if step < 0 and STOP.search(self.passages[i][3][self.passages[i][4][j][1]:]):
                        break
                w = self.word(i, j)
                if w is not None:
                    out.append(w)
        out = before[::-1] + [self.word(pidx, k)] + after
        two = TWO_WORDS.get(self.lang)
        if two and not self.in_context:
            for i, w in enumerate(out):
                if w is not None and w.key in two:
                    out[i] = replace(w, pos=two[w.key](out, i))
        return out, len(before)


# ------------------------------------------------------------------ what differs from language to language

LOCATIVES = {"domus", "rus", "humus", "bellum", "militia", "animus", "uesper"}


def _usual_latin(form: str, key: str, found: list[dict]) -> list[dict]:
    """Without the forms the tables allow but texts hardly have: a locative of any noun
    (regni), a vocative like its nominative, a nominative plural in -is (urbis), a dative in -e (urbe)."""
    cases = {(d.get("Case"), d.get("Number")) for d in found}
    keep = [d for d in found if not (
        d.get("Case") == "Loc" and key not in LOCATIVES
        or d.get("Case") == "Dat" and bare(form).endswith("e") and ("Abl", "Sing") in cases
        or d.get("Case") == "Voc" and ("Nom", d.get("Number")) in cases
        or d.get("Case") == "Nom" and d.get("Number") == "Plur" and bare(form).endswith("is")
        and ("Gen", "Sing") in cases)]
    return keep or found


def _cum(sent: list[Word], i: int) -> str:
    """The part of speech of a cum. It's the preposition when what follows can be an ablative, and can't be
    the subject or object of a clause."""
    for w in sent[i + 1:i + 3]:
        cases = {r.get("Case") for r in w.readings} - {None}
        if cases and w.pos not in ("VERB", "AUX"):
            return "ADP" if "Abl" in cases and not cases & {"Nom", "Acc"} else "SCONJ"
    return "SCONJ"


DEPONENT = {"grc": "μαι", "la": "or"}           # how the headword of a deponent verb ends (bare)
USUAL = {"la": _usual_latin}                    # the forms to keep of all the tables allow, where they allow too many
# two words that are one in a text read a word at a time, and what tells which it is there: its part of speech
TWO_WORDS = {"la": {"cum": _cum}}
# cases so often alike that a word sure to be one of the two will do: rebus adductis
ALIKE = {"la": {"Abl": "Abl|Dat"}}
# what a verb can be made up with, to find it in a grammar's list under the verb it's made of
PREFIXES = {
    "grc": "αμφι αμφ ανα αν αντι αντ ανθ απο απ αφ δια δι εισ εσ εν εμ εγ ελ εκ εξ επι επ εφ κατα κατ καθ μετα μετ μεθ "
           "παρα παρ περι προ προσ συν συμ συγ συλ συρ συσ συ ξυν ξυμ ξυγ υπερ υπο υπ υφ".split(),
    "la": "ab abs a ad ac af ag al ap ar as at com con co col cor de dis di ex e ef in im il ir ob oc of op per prae pro "
          "prod re red sub suc suf sug sup sus trans tra inter intro circum super ante post satis".split()}
# bare headwords that only look like a compound of a verb in the lists
NOT_COMPOUND = {"απειλεω", "απαταω", "επισταμαι", "αντλεω", "ανυω", "ερωταω", "appello", "deleo", "impero", "persono"}


# ------------------------------------------------------------------ matching

SMALL = {"grc": {match_key(w) for w in "δέ μέν γάρ τε γε δή οὖν ἄρα περ ἄν κέ καί".split()},
         "la": {"que", "enim", "autem", "uero", "quidem"}}


def governs(sent: list[Word], k: int, lang: str, cases=None) -> str | None:
    """The case after the preposition sent[k], as the next word that has one shows it."""
    for w in sent[k + 1:k + 5]:
        if w.key in SMALL[lang]:
            continue
        if w.pos in ("VERB", "AUX") and not any(r.get("Case") for r in w.readings) or w.pos in ("ADP", "SCONJ"):
            return None
        have = {r["Case"] for r in w.readings if r.get("Case")}
        if cases:
            have &= cases
        if len(have) == 1:
            return have.pop()
        if have:
            return None
    return None


def preposition_of(sent: list[Word], k: int, lang: str) -> int | None:
    """Which word of the sentence is the preposition sent[k] goes with, if one does."""
    mine = {r.get("Case") for r in sent[k].readings} - {None}
    the = match_key("ὁ")
    if not mine or sent[k].pos in UNCASED:
        return None
    for j in range(k - 1, max(-1, k - 6), -1):
        w = sent[j]
        if sent[j + 1].pos in ("VERB", "AUX") and w.pos != "ADP" and w.key != the:
            return None                 # a participle of its own: πρὸς ἐκεῖνον ψευσάμενον
        if w.pos == "ADP":
            case = governs(sent, j, lang, CASES_OF[lang].get(w.key))
            return j if case in mine else None
        if w.pos in ("VERB", "AUX", "SCONJ") and not any(r.get("Case") for r in w.readings):
            return None
    return None


CASES_OF = {
    "grc": {match_key(p): {c.capitalize() for c in cases.split()} for p, _, cases in grammar_rules.PREPOSITIONS},
    "la": {p: {"Acc", "Abl"} if p in ("in", "sub", "subter", "super") else
           {"Abl"} if p in "a ab abs absque coram cum de e ex prae pro sine tenus".split() else {"Acc"}
           for p in ("a ab abs absque coram cum de e ex prae pro sine tenus in sub subter super ad aduersus aduersum ante "
                     "apud circa circiter circum cis citra contra erga extra infra inter intra iuxta ob penes per pone "
                     "post praeter prope propter secundum supra trans uersus ultra").split()}}


def matches(topic: Topic, w: Word) -> str:
    """"" when a word isn't of a topic, "sure" when it is, "maybe" when one of the forms
    it could be is."""
    if topic.pos and w.pos not in topic.pos:
        return ""
    if topic.by_word:
        if w.key not in topic.words and bare(w.form) not in topic.forms:
            return ""
        return "" if bare(w.form) in topic.but else "sure"
    if topic.ending:            # ποιητέος, filed under itself or under ποιέω
        return "sure" if w.pos in ("ADJ", "VERB") and (
            bare(w.key).endswith(topic.ending) or any(r.get("VerbForm") == "Gdv" for r in w.readings)) else ""
    if "Case" in topic.feats and w.pos in UNCASED:
        return ""
    n = sum(holds(r, topic.feats) for r in w.readings)
    return "" if not n else "sure" if n == len(w.readings) else "maybe"


# words that start a clause of their own, whatever part of speech they were given
OPENS_CLAUSE = {"grc": {match_key(w) for w in "ὅς ὅστις ὅσος ὅτι ὡς ὥστε ἐπεί ὅτε ἵνα ὅπως ἤ".split()}, "la": {"qui"}}


def _is_verb(w: Word) -> bool:
    """Whether a word is a form of a verb, participles and infinitives too."""
    return any(r.get("Mood") or r.get("VerbForm") for r in w.readings)


def _beside(sent: list[Word], k: int, lang: str) -> list[int]:
    """The words round sent[k] as far as the next verb or the start of another clause on each side, those
    included, the nearest first."""
    out = []
    for step in (-1, 1):
        j = k + step
        while 0 <= j < len(sent):
            out.append(j)
            if _is_verb(sent[j]) or sent[j].pos == "SCONJ" or sent[j].key in OPENS_CLAUSE[lang]:
                break
            j += step
    return sorted(out, key=lambda j: abs(j - k))


def _next_to(sent: list[Word], k: int, step: int) -> list[int]:
    """The word before or after sent[k], and the one or two beyond it as long as only particles and adverbs
    come between: ὁ δὲ καλῶς λέγων."""
    out = []
    for j in range(k + step, k + 4 * step, step):
        if not 0 <= j < len(sent):
            break
        out.append(j)
        if sent[j].pos not in UNCASED and (_is_verb(sent[j]) or any(r.get("Case") for r in sent[j].readings)):
            break
    return out


def cues_met(cues: list[Cue], sent: list[Word], k: int, lang: str, topic: Topic | None = None,
             strict: bool = False) -> int | None:
    """How far away the nearest thing that points to an entry is (0 the word itself), or
    None when not everything that should is there. strict: a word that could be several
    forms only counts when they'd all do."""
    best = 0
    for cue in cues:
        far = _there(cue, sent, k, lang, topic, strict)
        if (far is None) != cue.unless:
            return None
        if far and (far < best or not best):
            best = far
    return best


def _there(cue: Cue, sent: list[Word], k: int, lang: str, reading_of: Topic | None, strict: bool) -> int | None:
    """How many words from sent[k] a cue is, the nearest if it's there more than once."""
    where, me = cue.where, sent[k]
    if where == "case":
        case = governs(sent, k, lang, CASES_OF[lang].get(me.key))
        return 1 if any(f["Case"] == case for f in cue.feats) else None
    n = len(sent)
    if where in ("last", "next"):
        near = _next_to(sent, k, 1 if where == "next" else -1)
    elif where == "beside":
        near = _beside(sent, k, lang)
    elif where == "verb":
        near = [j for j in range(k + 1, n) if any(r.get("Mood") for r in sent[j].readings)][:1]
    elif where in ("near", ""):
        near = sorted(range(k - 4, k + 5) if where else range(n), key=lambda j: abs(j - k))
    else:
        near = {"self": [k], "prev": [k - 1], "shortly": [k - 1, k - 2], "before": range(k - 1, -1, -1),
                "after": range(k + 1, n)}[where]
    mine = [r for r in me.readings if reading_of is None or not reading_of.feats or holds(r, reading_of.feats)]
    for j in near:
        if not 0 <= j < n or j == k and where != "self":
            continue
        w = sent[j]
        if w.key in cue.words or (w.key, w.pos) in cue.words or cue.forms and bare(w.form) in cue.forms:
            return abs(j - k)
        readings = mine if where == "self" else w.readings
        for f in cue.feats:
            same = [key for key, v in f.items() if v == "="]
            f = {key: v for key, v in f.items() if v != "="}
            if strict and f.get("Case") in ALIKE.get(lang, ()):
                f["Case"] = ALIKE[lang][f["Case"]]
            if readings and (all if strict else any)(
                    holds(r, f) and (not same or any(all(m.get(x) == r.get(x) for x in same) for m in mine))
                    for r in readings):
                return abs(j - k)
    return None


@dataclass
class Found:
    """A topic a word belongs to."""
    topic: Topic
    sure: bool
    entries: list               # [(Entry, pointed to by something in the sentence)], those first


def topics(book: str, words: Words, pidx: int, k: int) -> list[Found]:
    """The topics of one word of a text: those of its headword, then of its form, the ones
    something in the sentence points to first, and last the forms it could have had. A noun
    after a preposition has the preposition's before them all."""
    lang = grammar_rules.LANG[book]
    sent, me = words.sentence(pidx, k)
    w = sent[me]
    if w is None:
        return []
    out = []
    other = replace(w, readings=w.others)
    elsewhere = sent[:me] + [other] + sent[me + 1:]
    prep = preposition_of(sent, me, lang)
    if prep is not None:
        for t in topics_of(book):
            if t.kind == "prep" and matches(t, sent[prep]):
                f = _found(t, "sure", sent, prep, lang)
                f.entries = [(e, met) for e, met in f.entries if met] or f.entries[:1]
                out.append(f)
    for by_word in (True, False):
        group = []
        for t in topics_of(book):
            if t.by_word == by_word:
                how = matches(t, w)
                if how or w.others and matches(t, other):
                    f = _found(t, how or "maybe", sent if how else elsewhere, me, lang)
                    if f.entries:
                        group.append(f)
        out += sorted(group, key=lambda f: (not f.sure, not any(met and not e.weak for e, met in f.entries)))
    return out


def _found(t: Topic, how: str, sent: list[Word], k: int, lang: str) -> Found:
    entries = [(e, cues_met(e.cues, sent, k, lang, t) if e.cues else None) for e in t.entries]
    entries = [(e, far) for e, far in entries if far is not None or not e.hidden]
    entries.sort(key=lambda x: (x[1] is None, not x[0].hidden, x[1] or 0))          # the nearest cue first
    return Found(t, how == "sure", [(e, far is not None) for e, far in entries])


def pointer(found: list[Found]) -> tuple[str, str] | None:
    """(what it's about, the section) for the line under the text. What the sentence points
    to comes first, with a question mark: it's a guess, except the case after a preposition."""
    best = None
    for f in found:
        if not f.sure:
            continue
        e, met = f.entries[0]
        prep = f.topic.kind == "prep"
        if not prep:
            f_hit = next((x for x, m in f.entries if m and not x.weak and (
                x.hidden or any(c.where != "self" for c in x.cues))), None)
            e, met = (f_hit, True) if f_hit else (next((x for x in f.topic.entries), e), False)
        rank = (0 if prep else 1 if met else 2 if f.topic.by_word else
                3 if "Case" not in f.topic.feats else 5 if f.topic.feats["Case"] == "Nom" else 4)
        if best is None or rank < best[0]:
            text = f.topic.title if not met else f"{f.topic.title} {e.text}" if prep else e.text + "?"
            best = (rank, text[:1].lower() + text[1:], e.ref)
    return None if best is None else best[1:]


# ------------------------------------------------------------------ a grammar's sections

class Book:
    """Where the sections of one grammar are, and its citations. It opens grammar.db for
    itself, so it can be made and used in the background."""

    def __init__(self, path: str, book: str):
        self.path, self.book, self.lang = path, book, grammar_rules.LANG[book]
        db = self._connect()
        try:
            rows = db.execute("SELECT ord, n, page FROM sections WHERE book=? ORDER BY ord", (book,)).fetchall()
            self.heads = {p: [h[1] for h in json.loads(heads)] for p, heads in db.execute(
                "SELECT page, heads FROM pages WHERE book=?", (book,))}
        finally:
            db.close()
        self.ords = [r[0] for r in rows]
        self.page = {r[0]: r[2] for r in rows}
        self.on_page: dict[int, list[int]] = {}
        self.n: dict[int, str] = {}                 # section -> the number it has, or is under
        self.number: dict[str, int] = {}            # number -> section
        last = ""
        for o, n, p in rows:
            self.on_page.setdefault(p, []).append(o)
            if n:
                last = n
                self.number.setdefault(n, o)
            self.n[o] = last
        self.numbered = sorted(self.number.values())
        self._cites: dict[str, list] | None = None
        self._ranges: list | None = None
        self._verbs: dict[str, tuple[int, str]] | None = None
        self._lock = threading.Lock()

    def _connect(self):
        return sqlite3.connect("file:" + self.path.replace("\\", "/").replace("%", "%25").replace("?", "%3f")
                               .replace("#", "%23") + "?mode=ro", uri=True, timeout=15)

    @property
    def ok(self) -> bool:
        """Whether the grammar has been built, so there's something to link to."""
        return bool(self.ords)

    def resolve(self, ref: str) -> int | None:
        """The section an entry is about (its ord)."""
        ref = ref.partition("=")[0]
        num, _, case = ref.partition("/")
        o = self.number.get(num.partition("-")[0])
        if o is None or not case:
            return o
        want = {"gen": "Genitive", "dat": "Dative", "acc": "Accusative"}[case]
        for p in range(self.page[o], self.page[o] + 5):
            if any(want in h and " with the " in h for h in self.heads.get(p, ())):
                return self.on_page[p][0] if p in self.on_page else None
        return None

    def span(self, ref: str) -> tuple[int, int] | None:
        """The first and last section an entry covers."""
        a = self.resolve(ref)
        if a is None:
            return None
        if "/" in ref:
            return a, self.on_page[self.page[a]][-1]
        last = self.number.get(ref.partition("=")[0].partition("-")[2]) or a
        i = bisect_right(self.numbered, last)
        end = self.numbered[i] if i < len(self.numbered) else self.ords[-1] + 1
        return a, self.ords[bisect_right(self.ords, end - 1) - 1]

    def number_label(self, ref: str) -> str:
        """§ 1824, or § 1689 for the part of it about one case"""
        return "§ " + re.match(r"\d+", ref).group()

    def headings(self, ord_: int) -> list[str]:
        """The headings of a section's page, or of the last page before it with any."""
        for p in range(self.page[ord_], -1, -1):
            if self.heads.get(p):
                return self.heads[p]
        return []

    def after(self, ord_: int, most: int = 12) -> list[int]:
        """A section and what follows it under the same heading."""
        page = self.on_page[self.page[ord_]]
        return page[page.index(ord_):][:most]

    def blocks(self, ords: list[int]) -> list[tuple[int, str, list]]:
        """[(place in the book, number, blocks)] for these sections. It opens grammar.db for itself, so it can
        be called from any thread."""
        db = self._connect()
        try:
            return [(o, n, json.loads(zlib.decompress(b))) for o, n, b in db.execute(
                f"SELECT ord, n, blocks FROM sections WHERE book=? AND ord IN ({','.join('?' * len(ords))}) ORDER BY ord",
                (self.book, *ords))]
        finally:
            db.close()

    # ---------------------------------------------------------------- citations
    def citations(self) -> dict[str, list]:
        """{work: [Cite]}: every citation in the book, in order."""
        with self._lock:
            if self._cites is None:
                out: dict[str, list] = {}
                db = self._connect()
                try:
                    for o, b in db.execute("SELECT ord, blocks FROM sections WHERE book=? ORDER BY ord", (self.book,)):
                        for c in citations.find(self.book, json.loads(zlib.decompress(b))):
                            c.ord = o
                            out.setdefault(c.urn, []).append(c)
                finally:
                    db.close()
                self._cites = out
            return self._cites

    def quotes(self, urn: str, text: citations.Text) -> list["Quote"]:
        """Where this grammar quotes a text, in the text's order."""
        out, seen = [], set()
        for c in self.citations().get(urn, ()):
            at = text.locate(c)
            if at and (c.ord, at) not in seen:
                seen.add((c.ord, at))
                out.append(Quote(c, *at))
        out.sort(key=lambda q: (q.pidx, q.start))
        return out

    # ---------------------------------------------------------------- the list of verbs
    def verbs(self) -> dict[str, tuple[int, str]]:
        """{bare headword: (section, as it's written there)} from the book's list of verbs
        and their principal parts."""
        with self._lock:
            if self._verbs is None:
                self._verbs = self._read_verbs()
            return self._verbs

    def _read_verbs(self) -> dict[str, tuple[int, str]]:
        out: dict[str, tuple[int, str]] = {}
        if self.book == "smyth":
            pages = [p for p, h in self.heads.items() if any(x.startswith("Verbs beginning with") for x in h)]
            ords = [o for p in pages for o in self.on_page.get(p, ())]
            for o, _, blocks in self.blocks(ords) if ords else ():
                head = []
                for text, style, *_ in blocks[0][1] if blocks and blocks[0][0] == "p" else ():
                    if style in ("g", "gb"):
                        head.append(text)
                    elif text.strip() in ("", "*", "and", "or", ",", "(", ")", "-"):
                        head.append(" ")
                    else:
                        break
                names = re.sub(r"(?<=\w)[-‐]\s?(?=\w)", "", " ".join(head)).split()[:3]
                for i, name in enumerate(names):
                    key = bare(name.strip("*(),."))
                    if key and (i == 0 or key[-1:] in "ωι"):
                        out.setdefault(key, (o, name.strip("*(),.")))
        else:
            ords = [self.number[n] for n in ("191", "192", "209", "210", "211", "212") if n in self.number]
            for o, _, blocks in self.blocks(ords) if ords else ():
                for kind, data in blocks:
                    for cell in (c for row in data for c in row) if kind == "t" else ():
                        if cell and cell[0][1] == "lab" and ("," in "".join(r[0] for r in cell)):
                            name = cell[0][0].strip(" ,")
                            if re.fullmatch(r"\w+", name) and bare(name).endswith(("o", "or")):
                                out.setdefault(bare(name), (o, name))
        return out

    def verb(self, key: str) -> tuple[int, str, bool] | None:
        """(section, name there, whether it's the verb itself and not the one it's made of)"""
        verbs, b = self.verbs(), bare(key)
        if b in verbs:
            return (*verbs[b], True)
        for p in sorted(PREFIXES[self.lang], key=len, reverse=True):
            if b.startswith(p) and len(b) - len(p) >= 3 and b[len(p):] in verbs and b not in NOT_COMPOUND:
                return (*verbs[b[len(p):]], False)
        return None

    # ---------------------------------------------------------------- from a section
    def searches(self, ord_: int) -> list["Search"]:
        """What in a text a section is about, narrowest first. Only what can be told from
        the text: a section on the genitive of possession has none, the first one on the
        genitive has every genitive."""
        if self._ranges is None:
            ranges = []
            for t in topics_of(self.book):
                for i, e in enumerate(t.entries):
                    if e.unsought or not (t.by_word or t.ending or e.cues or i == 0) or \
                            e.ref.startswith(("220", "221")) and "=" not in e.ref:
                        continue
                    span = self.span(e.ref)
                    if span:
                        ranges.append((*span, t, e))
            self._ranges = ranges
        out, seen = [], set()
        for a, b, t, e in sorted((r for r in self._ranges if r[0] <= ord_ <= r[1]), key=lambda r: r[1] - r[0]):
            s = Search(self.book, t, e)
            if s.title not in seen:
                seen.add(s.title)
                out.append(s)
        return out


def paragraph(blocks: list, word: str) -> int | None:
    """The paragraph of a section that starts with a word (221: "ā, ab, away from …")."""
    for i, (kind, runs) in enumerate(blocks):
        if kind == "p" and bare(word) in [bare(w) for w in re.findall(r"\w+", "".join(r[0] for r in runs)[:20])[:2]]:
            return i
    return None


def with_links(book: str, ord_: int, blocks: list, urns) -> tuple[list, dict[str, citations.Cite]]:
    """A section's blocks with each citation of one of these texts made a link (an "x"
    run), and {its target: the citation}."""
    cites = {f"c{ord_}.{i}": c for i, c in enumerate(citations.find(book, blocks)) if c.urn in urns}
    for c in cites.values():
        c.ord = ord_
    if not cites:
        return blocks, cites
    out = []
    for i, (kind, data) in enumerate(blocks):
        here = [(c.start, c.end, target) for target, c in cites.items() if c.block == i]
        out.append([kind, citations.linked(data, here) if here else data])
    return out, cites


@dataclass
class Quote:
    """A place in a text that a grammar quotes."""
    cite: citations.Cite
    pidx: int
    start: int
    pidx2: int
    end: int

    def covers(self, pidx: int, start: int, end: int) -> bool:
        """Whether any of the word or words from start to end in passage pidx is inside the quotation."""
        return (self.pidx, self.start) < (pidx, end) and (pidx, start) < (self.pidx2, self.end)


@dataclass
class Search:
    """Something to look for in every text of a grammar's language."""
    book: str
    topic: Topic
    entry: Entry

    @property
    def title(self) -> str:
        """"optatives in a sentence with ἄν", "πρίν" """
        t, e = self.topic, self.entry
        what = t.many or t.title
        says = {"": "in a sentence with ", "before": "with {} earlier in the sentence", "after": "with {} later in the "
                "sentence", "near": "near ", "beside": "beside ", "prev": "just after ", "last": "after ",
                "shortly": "after ", "next": "followed by ", "verb": "with ", "case": "with the ", "self": ""}
        for where in ("case", "self", "prev", "last", "shortly", "next", "verb", "beside", "near", "before", "after", ""):
            for c in e.cues:
                if c.where != where or c.unless:
                    continue
                text = CASE_NAMES[c.feats[0]["Case"]] if where == "case" else self._cue_text(c, where, e.loose)
                if text:
                    what += " " + (says[where].format(text) if "{}" in says[where] else says[where] + text)
        return what

    @staticmethod
    def _cue_text(cue: Cue, how: str, loose: bool = False) -> str:
        names = {"Case": CASE_NAMES, "VerbForm": {"Part": "participle", "Inf": "infinitive", "Gdv": "gerundive"},
                 "Mood": {"Opt": "optative", "Sub": "subjunctive", "Ind": "indicative", "Imp": "imperative"},
                 "Degree": {"Cmp": "comparative", "Sup": "superlative"}, "Voice": {"Pass": "passive"}}
        tenses = {("Pres", "Perf"): "perfect", ("Past", "Perf"): "aorist", ("Past", "Imp"): "imperfect",
                  ("Pres", "-"): "present", ("Fut", None): "future"}
        order = ("Case", "Voice", "Mood", "Degree", "VerbForm")
        out = []
        for f in cue.feats:
            tense = tenses.get((f.get("Tense"), f.get("Aspect")))
            s = " ".join([tense] * bool(tense) + [names[k][f[k]] for k in order if k in f and f[k] in names.get(k, {})])
            if "Case" in f and f.get("VerbForm") == "-":
                s = "noun in the " + s
            if s:
                out.append(("an " if s[0] in "aeiou" else "a ") + s if how != "self" else
                           "that can be " + s if loose else f"in the {s}")
        if cue.named:
            shown = ", ".join(cue.named[:4]) + (" …" if len(cue.named) > 4 else "")
            out.append(f"({shown})" if how == "self" else shown)
        return " or ".join(out[:3])

    @property
    def number(self) -> str:
        """§§ 1824–1834"""
        n = self.entry.ref.partition("=")[0].partition("/")[0].replace("-", "–")
        return ("§§ " if "–" in n else "§ ") + n

    def key(self) -> tuple:
        """What tells this search from any other, for keeping its results."""
        return "search", self.book, self.topic.title, self.entry.ref, self.title


def find(path: str, search: Search, morph, lemmas: dict, morphs: dict, urns=None, limit: int | None = LIMIT,
         stop: threading.Event | None = None, parsed=None):
    """Every place a search finds in the texts of its language, told as concordance.search
    tells it: ("place", Place), ("work", urn, how many), and last ("more",) if there were
    more than the limit. Words that only might be what's looked for are left out. parsed: a
    texts/parsed.Parsed of that language, for your fixes to count."""
    lang, topic, strict = grammar_rules.LANG[search.book], search.topic, not search.entry.loose
    wanted = {lid for lid, (_, key, _) in lemmas.items() if key in topic.words}
    verbal = any(k in topic.feats for k in ("Mood", "Tense", "VerbForm", "Voice", "Aspect", "Deponent"))
    can_be = {"VERB", "AUX", "ADJ", "NOUN", ""}             # possible_parse can make one of these another
    db = sqlite3.connect(path, timeout=15)
    try:
        found, any_pos = Gatherer(limit), replace(topic, pos=())
        engines = dict(db.execute("SELECT urn, engine FROM works"))
        for urn, passages, sections in _texts(db, lambda u: lang_of_urn(u) == lang and (urns is None or u in urns)):
            if stop is not None and stop.is_set():
                return
            found.text(urn, passages, sections)
            read = your_words(urn, passages, parsed)
            words = Words(lang, passages, lemmas, morphs, morph, read, read_in_context(lang, engines[urn]))
            no: set[tuple] = set()              # (form, lemma, parse) that isn't what's looked for
            if not topic.by_word:
                words.prepare(lambda lid, mid: (morphs.get(mid) or ("",))[0] in can_be)
            for pidx, p in enumerate(passages):
                if stop is not None and stop.is_set():
                    return
                if p[2] not in ("p", "l"):
                    continue
                for k, (s, e, lid, mid) in enumerate(p[4]):
                    same = (p[3][s:e], lid, mid)
                    if same in no:
                        continue
                    if read is None and (topic.by_word and lid not in wanted and not (
                            topic.forms and bare(same[0]) in topic.forms) or verbal and
                            (morphs.get(mid) or ("",))[0] not in can_be):
                        no.add(same)
                        continue
                    w = words.word(pidx, k)
                    if w is None or matches(any_pos, w) != "sure":
                        if read is None:
                            no.add(same)
                        continue
                    if topic.by_word and w.key in TWO_WORDS.get(lang, ()):
                        w = (lambda sent, me: sent[me])(*words.sentence(pidx, k))
                    if matches(topic, w) != "sure":
                        continue
                    if search.entry.cues:
                        sent, me = words.sentence(pidx, k)
                        if cues_met(search.entry.cues, sent, me, lang, topic, strict) is None:
                            continue
                    ev = found.add(pidx, w.start, w.end)
                    if ev:
                        yield ev
            ev = found.end()
            if ev:
                yield ev
            if found.count:
                yield ("work", urn, found.count)
            cache = getattr(morph, "_cache", None)
            if cache:
                cache.clear()               # the parses are kept (Words._seen), not how they were come by
        if found.more:
            yield ("more",)
    finally:
        db.close()


def _texts(db: sqlite3.Connection, wanted):
    """(urn, passages, sections) of each text wanted(urn) says yes to, by author and title."""
    db.execute("PRAGMA query_only = 1")
    order = [u for (u,) in db.execute(
        "SELECT urn FROM works ORDER BY author COLLATE NOCASE, title COLLATE NOCASE, urn")]
    for urn in order:
        if not wanted(urn):
            continue
        passages = [(seq, cite or "", kind, text, json.loads(toks)) for seq, cite, kind, text, toks in db.execute(
            "SELECT seq, cite, kind, text, toks FROM passages WHERE urn=? ORDER BY seq", (urn,))]
        sections: dict[int, list] = {}
        try:
            for seq, at, n in db.execute("SELECT seq, at, n FROM sections WHERE urn=? ORDER BY seq, at", (urn,)):
                sections.setdefault(seq, []).append((at, n))
        except sqlite3.OperationalError:                # a library from before sections were kept
            pass
        yield urn, passages, sections


_morphs: dict[str, object] = {}


def morph_for(lang: str, data_dir: str):
    """Every form a word can be, for searches: kept, as working out a Latin text's forms
    takes some seconds the first time."""
    if lang not in _morphs or not _morphs[lang].available:
        _morphs[lang] = MORPHS[lang](data_dir)
    return _morphs[lang]


MORPHS = {"grc": lambda data_dir: Morph(os.path.join(data_dir, "morph.db")),
          "la": lambda data_dir: LatinMorph(os.path.join(data_dir, "latin.db"), preload=True)}


def your_words(urn: str, passages: list, parsed):
    """What Words needs to give each word the headword and the parse you chose for it in the reader: (passage, token) →
    its texts/parsed.Read. None when you haven't corrected any."""
    if parsed is None or not any(parsed.fixes):
        return None

    def read(pidx, tok):
        s, e, lid, mid = tok
        return parsed.word(passages[pidx][3][s:e], lid, mid, urn, passages[pidx][0], s)

    return read


def quoted(path: str, cites: list, lang: str, urns=None, limit: int | None = LIMIT, stop: threading.Event | None = None):
    """The places some citations (Cite) are to, told as find tells them. One whose words
    aren't there as printed is given by its number."""
    wanted = {c.urn for c in cites}
    db = sqlite3.connect(path, timeout=15)
    try:
        for urn, passages, sections in _texts(db, lambda u: u in wanted and (urns is None or u in urns)):
            text = citations.Text(lang, passages, sections)
            pages, seen = paginate(passages), set()
            for c in cites:
                if stop is not None and stop.is_set():
                    return
                at = cited_at(text, c) if c.urn == urn else None
                if at is not None and at not in seen:
                    seen.add(at)
                    yield ("place", place_of(urn, passages, sections, pages, at))
            if seen:
                yield ("work", urn, len(seen))
    finally:
        db.close()


def cited_at(text: citations.Text, cite: citations.Cite) -> tuple[int, int, int, int] | None:
    """What a citation quotes, or the first word of the place it names."""
    at = text.locate(cite)
    if at is None:
        r = text.region(cite.loc)
        if r is not None and r[0] < len(text.at):
            i, s, e = text.at[r[0]]
            at = (i, s, i, e)
    return at


def place_of(urn, passages, sections, pages, at) -> Place:
    """A quotation as a Place, for the list of results. `at` is where it is, as cited_at() gives it; one that
    runs on into another passage is cut at the end of its first."""
    pidx, start, pidx2, end = at
    if pidx2 != pidx:
        end = len(passages[pidx][3])
    bounds = pages[max(0, bisect_right([a for a, _ in pages], pidx) - 1)]
    text, off, cite, _ = sentence_around(passages, pidx, start, end - start, bounds, sections)
    cut, kept = shorten(text, [(off, min(len(text), off + end - start))])
    return Place(urn, pidx, start, passages[pidx][3][start:end], cut, cite, kept)


def opened(data_dir: str, book: str, cache: dict = {}) -> Book | None:
    """A grammar's Book, made once and again whenever grammar.db is replaced; None when
    that grammar isn't set up."""
    path = os.path.join(data_dir, "grammar.db")
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return None
    have = cache.get((path, book))
    if have is None or have[0] != stamp:
        try:
            have = cache[(path, book)] = (stamp, Book(path, book))
        except (sqlite3.Error, ValueError):
            return None
    return have[1] if have[1].ok else None
