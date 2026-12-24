"""How a sentence fits together: its clauses, their verbs, and what goes with what.

The model (OdyCy, LatinCy) says which word each word goes with, and is wrong about it in three words of ten in Greek and two
in Latin. So it's only one of the witnesses here. The finite verbs are the ones the reader shows, and the words that open
clauses are known (lang/openers.py): every opener is given its verb so that clauses lie side by side or one inside the
other, never crossing, with the model deciding what that leaves open. And a word's link is only told when the two words'
forms allow it: an adjective agrees, a subject is nominative and has its verb's number.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from scriptorium.lang.languages import LANGUAGES, bare, match_key
from scriptorium.lang.lemmafix import feats_dict
from scriptorium.lang.openers import IMPERSONAL, SAYS, Opener, opener

FINITE = ("Ind", "Sub", "Opt", "Imp")
MOODS = {"i": "Ind", "s": "Sub", "o": "Opt", "m": "Imp"}         # in the tables' tags: v3spia---
MAIN = "main clause"
STRONG = ("·", ";", ":", ".", "?", "!")


@dataclass
class Word:
    """A word of a sentence: as the reader has it, and what the model says it goes with."""
    form: str
    lemma: str
    key: str
    pos: str
    feats: str
    after: str = ""                 # what's between it and the next word
    dep: str = ""
    head: int | None = None         # None: the model has it as the main word
    can: tuple[str, ...] = ()       # the tags the table of forms has for it (lemmafix.Morph.analyses)
    opens: Opener | None = None
    d: dict = field(default_factory=dict)
    finite: bool = False            # whether it's a finite verb

    @property
    def stop(self) -> str:
        """The punctuation after it."""
        return self.after.strip()


@dataclass
class Clause:
    """A clause. `opens` and `verb` are words' numbers; a main clause has no opener, and one may have its verb left out."""
    opens: int | None
    verb: int | None
    parent: int | None = None       # the number of the clause it's in
    words: list[int] = field(default_factory=list)
    beside: int | None = None       # the clause it's joined to, with "and" or the like, under the same opener
    sure: bool = True               # the model and the rules agree
    aside: bool = False             # "he said", put into what someone says


@dataclass
class Layout:
    """A sentence laid out: its words, and its clauses in the order they begin."""
    words: list[Word]
    clauses: list[Clause]
    of: list[int]                   # which clause each word is in

    def depth(self, c: int) -> int:
        """How many clauses a clause is inside."""
        n, seen = 0, set()
        while self.clauses[c].parent is not None and c not in seen:
            seen.add(c)
            c = self.clauses[c].parent
            n += 1
        return n

    def label(self, k: int) -> str:
        """What's over a clause: what its opener means, or that it's a main clause."""
        c = self.clauses[k]
        if c.aside:
            return "aside"
        if c.beside is not None:
            return "and with the same opening word"
        if c.opens is None:
            return MAIN if c.verb is not None else "main clause, with its verb left out"
        opens = self.words[c.opens]
        kind = {"relative": "a relative clause", "question": "what's asked"}.get(opens.opens.kind)
        return f"{opens.form}: {kind or opens.opens.means}"


def words_of(lang: str, words: list[Word]) -> list[Word]:
    """Fill in what's worked out about each word."""
    for k, w in enumerate(words):
        w.d = feats_dict(w.feats)
        nxt = words[k + 1].form if k + 1 < len(words) else ""
        w.opens = opener(lang, match_key(w.form), w.key, w.pos, k == 0, nxt)
        w.finite = w.d.get("Mood") in FINITE and w.pos in ("VERB", "AUX")
        if w.finite and k and LANGUAGES[lang].capital_is_name and w.form[:1].isupper() and not words[k - 1].stop:
            w.finite = False                            # ὦ Μέλητε: a name, not a verb
        moods = {MOODS.get(t[4:5], "") if t[:1] == "v" else "" for t in w.can}
        if w.can and "" not in moods and not w.finite and w.pos in ("VERB", "AUX", "PROPN", "NOUN") and (
                w.pos != "PROPN" or not k or words[k - 1].stop):
            w.finite = True                             # nothing else has this form, whatever the lemmatizer made of it
            w.d = {**w.d, "Mood": moods.pop() if len(moods) == 1 else "Ind"}
    return words


def gather(text: str, spans: list[tuple[int, int]], reads: list, cans: list, tokens: list[list]) -> list[Word]:
    """A sentence's words, with what the model said of them. text: the sentence; spans: where its words are; reads: what each
    is (parsed.Read); cans: its analyses in the table of forms, [(headword, tag)]; tokens: the model's, which may be more
    than the words (it takes ἔτ’ for two)."""
    words, of = [], {}
    for k, ((a, b), r, can) in enumerate(zip(spans, reads, cans)):
        after = text[b:spans[k + 1][0] if k + 1 < len(spans) else len(text)]
        words.append(Word(text[a:b], r.lemma, r.key, r.pos, r.feats, after, can=tuple(t for _, t in can)))
        of.update({j: k for j, t in enumerate(tokens) if a <= t[1] < b})
    for j, k in of.items():
        form, _, _, dep, head = tokens[j][:5]
        to = of.get(head)
        if to == k and head != j or words[k].dep and len(form) == 1:
            continue                                    # a part of a word that goes with the rest of it
        words[k].dep, words[k].head = dep, None if to == k else to
    return words


def climb(words: list[Word], i: int) -> int | None:
    """The finite verb the model puts a word under: going up from it, the first that's one, or that has one as its copula or
    helper."""
    kids: dict[int, list[int]] = {}
    for k, w in enumerate(words):
        if w.head is not None and w.dep.startswith(("cop", "aux")) and w.finite:
            kids.setdefault(w.head, []).append(k)
    seen, at = set(), words[i].head
    if kids.get(i):
        return kids[i][0]
    while at is not None and at not in seen:
        seen.add(at)
        if words[at].finite:
            return at
        if kids.get(at):
            return kids[at][0]
        at = words[at].head
    return None


def _pairs(words: list[Word], openers: list[int], verbs: list[int], above: list) -> dict[int, int | None]:
    """Each opener's verb, by what costs least."""
    best: tuple[float, dict] = (1e9, {})

    def cost(o: int, v: int | None) -> float:
        op = words[o].opens
        if v is None:
            return 3.0 if op.needs else 0.8
        c = 0.0
        mood = words[v].d.get("Mood")
        if op.moods and mood not in op.moods:
            c += 3
        if op.kind != "relative" and mood == "Imp":
            c += 3
        if above[o] == v:
            c -= 2.2
        between = [x for x in words[o:v] if x.stop[:1] in STRONG]
        return c + 2 * len(between)

    def go(k: int, taken: dict[int, int | None], so_far: float):
        nonlocal best
        if so_far >= best[0] + 3:
            return
        if k < 0:
            c = so_far
            claimed = {v for v in taken.values() if v is not None}
            for o, v in taken.items():
                if v is None:
                    continue
                # a verb passed over that no clause inside has: the nearest one is likelier
                skipped = [x for x in verbs if o < x < v and x not in claimed]
                c += 1.6 * len(skipped)
                # commas between an opener and its verb, that aren't round a clause inside it
                inside = [(a, b) for a, b in taken.items() if b is not None and o < a and b < v]
                commas = [i for i in range(o, v) if words[i].stop.startswith(",") and not any(a - 1 <= i <= b for a,
                                                                                              b in inside)]
                c += 0.7 * len(commas)
            if verbs and claimed >= set(verbs):         # nothing left for the main clause
                c += 2.5
            if c < best[0]:
                best = c, dict(taken)
            return
        o = openers[k]
        for v in [x for x in verbs if x > o][:5] + [None]:
            if v is not None:
                if any(b is not None and (v == b or a < v < b) for a, b in taken.items()):
                    continue                            # another's verb, or it would cross a clause that begins later
            go(k - 1, {**taken, o: v}, so_far + cost(o, v))
    go(len(openers) - 1, {}, 0.0)
    return best[1]


def lay_out(lang: str, words: list[Word]) -> Layout:
    """Find a sentence's clauses."""
    words_of(lang, words)
    asides = _asides(lang, words)
    verbs = [i for i, w in enumerate(words) if w.finite and i not in asides]
    above = [climb(words, i) for i in range(len(words))]
    openers = [i for i, w in enumerate(words) if w.opens and (w.opens.kind != "question" or _asks_inside(words, i, verbs))]
    openers = [i for i in openers if not (words[i].opens.kind == "conjunction" and (_if_not(words, i) or _no_clause(words,
                                                                                                                    i)))]
    openers = [i for i in openers if i - 1 not in openers or words[i].opens.kind != "question"]
    pairs = _pairs(words, openers[-9:], verbs, above)
    clauses = [Clause(o, v, sure=above[o] == v) for o, v in sorted(pairs.items()) if v is not None]
    if clauses and len(clauses) == len(verbs) and clauses[0].opens <= 2 and \
            words[clauses[0].opens].opens.kind == "relative" and not any(w.stop for w in words[:clauses[0].opens]):
        clauses[0].opens = None                         # Quae cum ita sint: "and this", not "which"
    claimed = {c.verb: c for c in clauses if c.opens is not None}
    for v in verbs:                                     # the verbs no opener has: a main clause's, or joined to another's
        if any(c.verb == v for c in clauses):
            continue
        to = _joined(words, v, claimed, above)
        clauses.append(Clause(None, v, beside=to))
        if to is not None:
            claimed[v] = clauses[-1]
    if not any(c.opens is None and c.beside is None for c in clauses):
        clauses.append(Clause(None, None))              # its main verb is left out
    return _spread(words, clauses, above, asides)


def _asides(lang: str, words: list[Word]) -> dict[int, tuple[int, int]]:
    """Each "he said" that's put into what's said: {the verb: (its first word, its last)}."""
    out = {}
    for i, w in enumerate(words):
        if w.finite and w.key in SAYS[lang]:
            a = next((k + 1 for k in range(i - 1, -1, -1) if words[k].stop), 0)
            b = next((k for k in range(i, len(words)) if words[k].stop), len(words) - 1)
            if 0 < a and b - a < 4 and b < len(words) - 1 or 0 < a <= i and b - a < 4 and words[a - 1].stop[:1] == ",":
                out[i] = a, b
    return out


def _if_not(words: list[Word], i: int) -> bool:
    """εἰ δὲ μή, si minus: "otherwise", with no verb."""
    return any(words[k].stop and match_key(words[k].form) in ("μή", "minus") for k in range(i + 1, min(i + 4, len(words))))


def _asks_inside(words: list[Word], i: int, verbs: list[int]) -> bool:
    """Whether a word that asks opens a clause of its own ("he asked who came"), and not a question."""
    a = next((k + 1 for k in range(i - 1, -1, -1) if words[k].stop[:1] in STRONG), 0)
    b = next((k for k in range(i, len(words)) if words[k].stop[:1] in STRONG), len(words) - 1)
    near = [v for v in verbs if a <= v <= b]
    if i and words[i - 1].finite and not words[i - 1].stop and any(v > i for v in near):
        return True                                     # λέξον τίς ἐστιν
    return i > a and words[b].stop[:1] not in (";", "?") and any(v > i for v in near) and len(near) > 1


def _joined(words: list[Word], v: int, claimed: dict[int, Clause], above: list) -> int | None:
    """The verb with an opener that this one is joined to: ut veniret et videret."""
    mood = words[v].d.get("Mood")
    near = [x for x in claimed if x < v]
    if not near:
        return None
    x = max(near)
    if words[x].d.get("Mood") != mood or any(w.stop[:1] in STRONG for w in words[x:v]):
        return None
    if words[v].dep == "conj" and above[v] == x:
        return x
    return x if mood in ("Sub", "Opt") else None


def _no_clause(words: list[Word], i: int) -> bool:
    """ὅτι τάχιστα, quam maximus: "as … as possible"; ὡς διαφθείροντος: "on the ground that". Neither opens a clause."""
    if i + 1 >= len(words):
        return True
    nxt = words[i + 1].d
    return nxt.get("Degree") == "Sup" or not words[i].opens.needs and nxt.get("VerbForm") == "Part"


def _spread(words: list[Word], clauses: list[Clause], above: list, asides: dict) -> Layout:
    """Put every word in a clause."""
    n = len(words)
    by_verb = {c.verb: c for c in clauses if c.verb is not None}
    order = sorted(clauses, key=lambda c: c.opens if c.opens is not None else c.verb if c.verb is not None else n)
    inside: list[Clause | None] = [None] * n
    spans = [(_start(words, c.opens), c.verb, c) for c in clauses if c.opens is not None]
    spans += [(_joint(words, c.beside, c.verb, spans), c.verb, c) for c in clauses if c.beside is not None]
    for a, b, c in sorted(spans, key=lambda s: s[0]):   # the ones inside come later, and win
        for i in range(a, b + 1):
            inside[i] = c

    for v, (a, b) in asides.items():
        c = Clause(None, v, aside=True)
        clauses.append(c)
        inside[a:b + 1] = [c] * (b + 1 - a)

    def under(i: int) -> Clause | None:
        return by_verb.get(i if words[i].finite else above[i])

    # what comes after an opened clause's verb is still in it as far as the model and the punctuation say
    for a, b, c in sorted(spans, key=lambda s: -s[0]):
        end = b + 1
        while end < n and inside[end] is None and end not in by_verb or end < n and inside[end] is not None and inside[end].aside:
            end += 1
        best, last = None, b
        for e in range(b, end):
            score = sum(1 if under(i) is c else -1 for i in range(b + 1, e + 1))
            score += 2.5 if words[e].stop else 0
            score -= sum(6 for i in range(b, e) if words[i].stop)
            if e == n - 1 or inside[e + 1] is not None if e + 1 < n else True:
                score += 1
            if best is None or score > best:
                best, last = score, e
        for i in range(b + 1, last + 1):
            inside[i] = inside[i] or c
    # the rest is the main clauses' and those joined to others: cut between two verbs where it's likeliest
    free = [c for c in order if c.opens is None and c.beside is None]
    if free:
        k = 0
        for one, two in itertools.pairwise(free):
            cut = _cut(words, one, two, inside, under)
            for i in range(k, cut):
                inside[i] = inside[i] or one
            k = cut
        for i in range(k, n):
            inside[i] = inside[i] or free[-1]
    clauses = sorted(clauses, key=lambda c: next((i for i in range(n) if inside[i] is c), n))
    clauses = [c for c in clauses if c in inside or c.verb is not None]
    number = {id(c): k for k, c in enumerate(clauses)}
    of = [number[id(inside[i])] for i in range(n)]
    for i, k in enumerate(of):
        clauses[k].words.append(i)
    lay = Layout(words, clauses, of)
    for k, c in enumerate(clauses):
        c.parent = _parent(lay, k, spans, above, by_verb, number)
    return lay


@dataclass
class Link:
    """What a word goes with, as far as their forms bear it out."""
    to: int
    what: str                       # one of LINKS


LINKS = {"subject": "the subject of", "object": "the object of", "agrees": "goes with", "with": "goes with",
         "after": "after the preposition",
         "of": "belongs to"}
_CASES = {"n": "Nom", "g": "Gen", "d": "Dat", "a": "Acc", "v": "Voc", "b": "Abl", "l": "Loc"}
_NUMBERS = {"s": "Sing", "p": "Plur", "d": "Dual"}
_GENDERS = {"m": "Masc", "f": "Fem", "n": "Neut"}


def _shapes(w: Word) -> set[tuple[str, str, str]]:
    """The (case, number, gender)s a word can be: what it's read as, or, if that doesn't say, all its forms."""
    case, number, gender = (w.d.get(k, "") for k in ("Case", "Number", "Gender"))
    can = {(_CASES[t[7]], _NUMBERS.get(t[2], ""), _GENDERS.get(t[6], "")) for t in w.can if t[7:8] in _CASES}
    if case:
        fits = {(c, n, g) for c, n, g in can if c == case and (n == number or not number)}
        return fits or {(case, number, gender)}
    return can


def _agree(a: Word, b: Word) -> bool:
    """Whether two words can be the same case, number and gender."""
    return any(x[0] == y[0] and x[1] == y[1] and (x[2] == y[2] or not x[2] or not y[2]) for x in _shapes(a) for y in _shapes(b))


DEPONENT = ("or", "μαι")         # the headwords of verbs that are passive in form alone: cohortor, βούλομαι
NOUNS = ("NOUN", "PROPN", "PRON", "NUM")
_ADJECTIVES = ("DET", "ADJ", "NUM", "VERB", "PRON")


def links(lang: str, lay: Layout) -> dict[int, Link]:
    """What each word goes with, for the words where their forms agree with the model, or leave no doubt without it."""
    words, out = lay.words, {}
    for i, w in enumerate(words):
        if w.finite or w.pos in ("CCONJ", "SCONJ", "PART", "ADV", "INTJ", "ADP"):
            continue
        cases = {c for c, _, _ in _shapes(w)}
        got = _after(words, i, cases) or _with_noun(lay, i) or _as_noun(lang, lay, i, cases)
        if got and (lay.of[i] == lay.of[got.to] or got.what == "agrees" or got.what == "of"):
            out[i] = got
    # of two accusatives before an infinitive, the second is its object: cohortes montem ascendere
    for i, k in list(out.items()):
        if k.what == "subject" and not words[k.to].finite and any(
                j < i and x.what == "subject" and x.to == k.to for j, x in out.items()) and words[i - 1].pos != "CCONJ":
            out[i] = Link(k.to, "object")
    # ταῦτα ἔδοξε: a neuter that could be either, where nothing else is the subject
    for i, k in list(out.items()):
        if k.what == "object" and words[k.to].finite and words[k.to].d.get("Person", "3") == "3" and \
                words[k.to].d.get("Number") == "Sing" and {"Nom",
                                                           "Acc"} <= {_CASES[t[7]] for t in words[i].can if t[7:8] in _CASES} \
                and not any(x.what == "subject" and x.to == k.to for x in out.values()):
            del out[i]
    return out


def _after(words: list[Word], i: int, cases: set[str]) -> Link | None:
    """The preposition a noun comes after."""
    w = words[i]
    if w.pos not in NOUNS and w.d.get("VerbForm") != "Part" and w.pos != "ADJ":
        return None
    for k in range(i - 1, max(-1, i - 6), -1):
        x = words[k]
        if x.stop or x.finite:
            return None
        if x.pos == "ADP":
            if not cases & {"Gen", "Dat", "Acc", "Abl"}:
                return None
            between = [words[j] for j in range(k + 1, i)]
            if any(b.pos in ("DET", "ADJ") and b.d.get("Case") != "Gen" and not _agree(b, w) for b in between) or \
                    between and between[0].pos == "DET" and not _agree(between[0], w):
                return None                             # περὶ τῆς ἄλλης αὐτοῦ βιοτῆς
            if x.head == i or all(b.pos in ("DET", "ADJ", "PART", "ADV", "NUM",
                                            "CCONJ") or b.d.get("Case") == "Gen" for b in between) \
                    and not any(b.head == i and b.pos == "ADP" for b in between) and x.head in (None, *range(k + 1, i + 1)):
                return Link(k, "after") if x.head == i else None
            return None
    return None


def _with_noun(lay: Layout, i: int) -> Link | None:
    """The noun that an article, an adjective or a participle agrees with, or a genitive belongs to."""
    words, w = lay.words, lay.words[i]
    h = w.head
    if h is None:
        return None
    x = words[h]
    describes = w.dep.split(":")[0] in ("det", "amod", "nummod", "acl", "advcl", "nmod", "appos") and w.pos in _ADJECTIVES
    joined = any(words[k].pos == "CCONJ" or words[k].stop[:1] in STRONG for k in range(min(i, h) + 1, max(i, h)))
    if describes and x.pos in NOUNS + ("ADJ", "VERB") and not x.finite and _agree(w, x) and not (joined and h > i):
        return Link(h, "agrees")
    if w.pos == "DET" or w.dep.split(":")[0] == "amod":       # the model's word doesn't agree: the nearest one that does
        near = [k for k in lay.clauses[lay.of[i]].words
                if abs(k - i) <= 5 and k != i and words[k].pos in ("NOUN", "PROPN") and _agree(w, words[k])]
        if near:
            return Link(min(near, key=lambda k: (k < i, abs(k - i))), "agrees")
        return None
    if w.dep.split(":")[0] in ("nmod", "det") and "Gen" in {c for c, _, _ in _shapes(w)} and x.pos in ("NOUN", "PROPN",
                                                                                                       "ADJ", "PRON") \
            and w.pos in NOUNS and not any(words[k].stop for k in range(min(i, h), max(i, h))):
        return Link(h, "of")
    return None


def _as_noun(lang: str, lay: Layout, i: int, cases: set[str]) -> Link | None:
    """The verb that a word is the subject or object of."""
    words, w = lay.words, lay.words[i]
    dep, h = w.dep.split(":")[0], w.head
    v = lay.clauses[lay.of[i]].verb
    if h is None or w.pos == "ADJ" and dep not in ("nsubj", "obj"):
        return None
    if dep == "nsubj":
        if "Nom" in cases and v is not None and words[v].key not in IMPERSONAL[lang] and \
                match_key(words[v].form) not in IMPERSONAL[lang]:
            n, m = {n for c, n, _ in _shapes(w) if c == "Nom"}, words[v].d.get("Number", "")
            neuter = any(g == "Neut" for c, _, g in _shapes(w) if c == "Nom")
            if any(words[k].stop[:1] in STRONG for k in range(min(i, v), max(i, v))):
                return None
            if not m or m in n or neuter and m == "Sing" or "Dual" in (m, *n):
                return Link(v, "subject")
        elif "Acc" in cases and words[h].d.get("VerbForm") == "Inf":
            return Link(h, "subject")
    if dep in ("obj", "iobj") and words[h].pos in ("VERB", "AUX") and not any(
            words[k].stop[:1] in STRONG for k in range(min(i, h), max(i, h))):
        if "Acc" in cases and (words[h].d.get("Voice") != "Pass" or bare(words[h].lemma).endswith(DEPONENT)):
            return Link(h, "object")
        if "Dat" in cases or "Gen" in cases and not any(x.pos == "ADP" for x in words[max(0, i - 6):i]):
            return Link(h, "with")
    return None


def _joint(words: list[Word], a: int, b: int, spans: list) -> int:
    """Where a clause begins that's joined to another: at the "and" between their two verbs, or after the punctuation."""
    for x, y, _ in spans:                               # (not at one inside a clause between them)
        if a < x <= y < b:
            a = y
    joins = [k for k in range(a + 1, b + 1) if words[k].pos == "CCONJ"]
    stops = [k + 1 for k in range(a, b) if words[k].stop]
    at = joins[-1] if joins else stops[-1] if stops else a + 1
    return at - 1 if at - 1 > a and _glued(words, at) else at


def _glued(words: list[Word], k: int) -> bool:
    """Whether a word is written on the end of the one before it: the que of resque, whose clause begins with res."""
    return k > 0 and not words[k - 1].after and words[k].pos == "CCONJ"


def _start(words: list[Word], o: int) -> int:
    """Where a clause begins: at its opener, or at the preposition before a relative (δι’ ὅν, in quo)."""
    return o - 1 if o and words[o].opens.kind != "conjunction" and words[o - 1].pos == "ADP" and not words[o - 1].stop else o


def _cut(words: list[Word], one: Clause, two: Clause, inside: list, under) -> int:
    """Where the second of two clauses begins, that have no opener."""
    a = one.verb if one.verb is not None else -1
    b = two.verb if two.verb is not None else len(words)
    best, at = None, b
    for k in range(a + 1, b + 1):
        if k < len(words) and inside[k] is not None and k and inside[k - 1] is inside[k]:
            continue
        score = sum(under(i) is one for i in range(a + 1, k) if inside[i] is None) + \
            sum(under(i) is two for i in range(k, b) if inside[i] is None)
        stop = words[k - 1].stop[:1] if k else ""
        score += 4 if stop in STRONG else 2 if stop else 0
        if k < len(words) and _glued(words, k):
            score -= 3
        elif k + 1 < len(words) and _glued(words, k + 1):
            score += 1.5
        elif k < len(words) and words[k].pos == "CCONJ":
            score += 1.5
        elif k + 1 < len(words) and match_key(words[k + 1].form) in SECOND:
            score += 1.5
        if best is None or score > best:
            best, at = score, k
    return at


# words that come second in a clause
SECOND = frozenset(map(match_key, "δέ δ’ δὲ γάρ γὰρ μέν μὲν οὖν ὦν autem enim uero igitur".split()))


def _parent(lay: Layout, k: int, spans, above, by_verb, number) -> int | None:
    """The clause one is in, or None for a main clause."""
    c = lay.clauses[k]
    if c.beside is not None:
        return _parent(lay, number[id(by_verb[c.beside])], spans, above, by_verb, number)
    if c.opens is None:
        if c.aside:
            near = lay.of[c.words[0] - 1] if c.words[0] else k
            return near if near != k else None
        return None
    a = _start(lay.words, c.opens)
    holds = [(x, y, o) for x, y, o in spans if o is not c and x < a <= y]
    if holds:
        return number[id(max(holds, key=lambda s: s[0])[2])]
    up = above[c.verb]
    if up is not None and up in by_verb and by_verb[up] is not c:
        got = by_verb[up]
        if got.opens is None or got.opens < c.opens:
            return number[id(got)]
    mains = [i for i, x in enumerate(lay.clauses) if x.opens is None and x.beside is None and not x.aside]
    before = [i for i in mains if lay.clauses[i].words and lay.clauses[i].words[0] < a]
    return (before or mains or [None])[-1 if before else 0]
