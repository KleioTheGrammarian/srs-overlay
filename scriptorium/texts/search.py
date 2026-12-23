"""Searching your texts for up to three words at once: each is a word in all its forms, a form as it's typed, or anything
with a certain parse, and they're next to each other, near each other or in one sentence. "ut" with a subjunctive within
ten words, or an aorist participle of λαμβάνω.

A sentence is what the Sentences tab counts as one (sentences.py), over the ends of lines, and the words have to be in the
same. Headwords and parses are the ones the reader shows, with your corrections (parsed.py). The search starts from
whichever of the words is rarest, and looks for the others in its sentences.

find() reads the library with a connection of its own, so it can run in the background; nothing here touches Tk.
"""
from __future__ import annotations

import bisect
import itertools
import json
import re
import sqlite3
import threading
import unicodedata
from collections.abc import Callable, Iterator
from typing import NamedTuple

from scriptorium.lang.greek import beta_to_unicode
from scriptorium.lang.languages import LANGUAGES, bare, lang_of, lang_of_urn, match_key
from scriptorium.lang.parses import describe_asked, parse_is
from scriptorium.texts.concordance import LIMIT, Place
from scriptorium.texts.parsed import Parsed
from scriptorium.texts.passages import cite_at, shorten
from scriptorium.texts.sentences import capitals_begin, ends_in

MOST = 3                        # parts in one search
NEAR = ("next", "within", "sentence")
FURTHEST = 50                   # "within … words"
MANY = 40                      # more headwords than this, and each word is looked at instead
OFTEN = 3000                    # when the rarest part comes more often, a text's words are all looked up at once


class Part(NamedTuple):
    """One of the words looked for: `text` in every form of it, or with `exact` just as it's typed, where * can be any
    letters; and what its parse is (parses.parse_is). Without a text, any word with that parse."""
    text: str = ""
    exact: bool = False
    asked: tuple[tuple[str, str], ...] = ()

    def said(self, lang: str) -> str:
        """The part in words: "ut", "λόγος, genitive", "any subjunctive"."""
        parse = describe_asked(dict(self.asked), lang)
        if not self.text:
            return f"any {parse}" if "pos" in dict(self.asked) else f"any {parse} form"
        return ", ".join(filter(None, (f"“{self.text}”" if self.exact else self.text, parse)))


class Query(NamedTuple):
    """A search: the language, its parts, how near they have to be ("next" to each other, "within" so many words, the first
    to the last, or in one "sentence"), whether they come in this order, and where: ("", "") is all your texts, and
    otherwise an "author", a "category" (its number) or a "text"."""
    lang: str
    parts: tuple[Part, ...]
    near: str = "within"
    words: int = 10
    ordered: bool = False
    scope: tuple[str, str] = ("", "")

    def said(self) -> str:
        """The search in words: "ut + any subjunctive form, within 10 words"."""
        what = " + ".join(p.said(self.lang) for p in self.parts)
        if len(self.parts) < 2:
            return what
        near = {"next": "next to each other", "within": f"within {self.words} word{'' if self.words == 1 else 's'}",
                "sentence": "in one sentence"}[self.near]
        return f"{what}, {near}" + (", in this order" if self.ordered else "")

    def text(self) -> str:
        """The search as it's saved."""
        return json.dumps(self, ensure_ascii=False, separators=(",", ":"))


def from_text(text: str) -> Query | None:
    """The search that Query.text() saved, or None if it can't be read."""
    try:
        lang, parts, near, words, ordered, scope = json.loads(text)
        q = Query(lang, tuple(Part(t, bool(x), tuple((str(k), str(v)) for k, v in asked)) for t, x, asked in parts), near,
                  int(words), bool(ordered), (str(scope[0]), str(scope[1])))
        return q if lang in LANGUAGES and near in NEAR and 0 < len(q.parts) <= MOST else None
    except (ValueError, TypeError, IndexError):
        return None


def in_scope(library, scope: tuple[str, str]) -> set[str] | None:
    """The texts that a search is in, or None for all of them. A category has the ones of the categories in it too."""
    kind, which = scope
    if not kind:
        return None
    if kind == "text":
        return {which}
    if kind == "author":
        return {w["urn"] for w in library.works() if w["author"] == which}
    inside = library.inside(int(which)) | {int(which)}
    return {urn for urn, cid in library.category_of().items() if cid in inside}


def typed(text: str, lang: str) -> str:
    """What was typed, in the language's own letters: "logos" is λογος in a search of Greek texts."""
    text = text.strip()
    return beta_to_unicode(text) if LANGUAGES[lang].beta_code and text.isascii() else text


class Unknown(ValueError):
    """There's no such word in your texts. The message is the word."""


# ---------------------------------------------------------------- which words a part is

class Wanted(NamedTuple):
    """What a part comes to in this library: the headwords' keys (None: whatever its headword), the forms' (None: any), and
    what its parse has to be. `ids`, the numbers of the headwords it can be filed under, or None when that says nothing."""
    keys: frozenset[str] | None
    forms: frozenset[str] | None
    asked: dict[str, str]
    ids: frozenset[int] | None
    texts: frozenset[str] | None    # the texts with such a word, by what the library counted; None: maybe any
    times: float                    # about how often it comes


def marked(text: str) -> bool:
    """Whether something is typed with accents or breathings, which count then. (The marks for long vowels never do.)"""
    return any(unicodedata.combining(c) for c in unicodedata.normalize("NFD", match_key(text)))


def pattern(text: str, letters: Callable[[str], str] = bare) -> Callable[[str], bool]:
    """Whether a form's key is what's typed, where * is any letters. Accents and breathings count if there are any. letters:
    bare(), or Parsed.letters, which keeps what it says."""
    strict = marked(text)

    def even(word: str) -> str:                 # with one letter for every sigma: one before a * isn't a last one
        return match_key(word).replace("ς", "σ")
    looks = re.compile(".*".join(re.escape((even if strict else bare)(p)) for p in text.split("*")))
    fold = even if strict else letters
    return lambda key: looks.fullmatch(fold(key)) is not None


def headwords(text: str, parsed: Parsed, form_ids: Callable[[str], set[int]]) -> set[str]:
    """The keys of the headwords that a word is: itself if it's one, with its accents if it's typed with any, and otherwise
    the ones it's a form of. A headword you chose for a word may not be in any text by itself."""
    lang, lemmas, moved, letters, key = parsed.lang, parsed.lemmas, parsed.fixes.heads, bare(text), match_key(text)
    known = {k for _, k, _ in lemmas.values()} | {match_key(lemma) for lemma, _ in moved.values()}
    keys = {k for k in known if k and parsed.letters(k) == letters and lang_of(k) == lang}
    if key in keys and marked(text):
        return {key}                            # typed with its accents: εἶμι isn't εἰμί
    if keys:
        return keys
    out = {lemmas[i][1] for i in form_ids(text) if i in lemmas}
    return out | {match_key(lemma) for (form, _), (lemma, _) in moved.items() if form == key or bare(form) == letters}


def _wanted(db: sqlite3.Connection, q: Query, part: Part, parsed: Parsed) -> Wanted:
    asked, text = dict(part.asked), typed(part.text, q.lang)
    if not text:
        return Wanted(None, None, asked, None, None, 1e9)

    def forms_like(text: str) -> dict[str, list]:
        """{a form's key: [(headword's number, text, times)]}, of the forms that look so."""
        if "*" not in text and marked(text):
            forms = [match_key(text)]
        else:
            looks = pattern(text, parsed.letters)
            forms = [form for form, in db.execute("SELECT DISTINCT form_key FROM work_forms") if looks(form)]
        out: dict[str, list] = {}
        for some in _batched(forms, 500):
            for form, lid, urn, n in db.execute("SELECT form_key, lemma_id, urn, SUM(count) FROM work_forms WHERE form_key IN "
                                                f"({','.join('?' * len(some))}) GROUP BY form_key, lemma_id, urn", some):
                out.setdefault(form, []).append((lid, urn, n))
        return out

    if part.exact:
        found = forms_like(text)
        rows = [r for its in found.values() for r in its if lang_of_urn(r[1]) == q.lang]
        return Wanted(None, frozenset(found), asked, frozenset(lid for lid, _, _ in rows),
                      frozenset(urn for _, urn, _ in rows), sum(n for _, _, n in rows))
    keys = headwords(text, parsed, lambda t: {r[0] for its in forms_like(t).values() for r in its})
    if not keys:
        raise Unknown(text)
    return of_headwords(db, keys, parsed, asked)


def of_headwords(db: sqlite3.Connection, keys: set[str], parsed: Parsed, asked: dict[str, str]) -> Wanted:
    """What to look for to find every form of these headwords (their keys), with this parse."""
    fixes = parsed.fixes
    ids = _filed_under(keys, parsed.lemmas, fixes)
    rows = []
    for some in _batched(sorted(ids), 500):
        rows += db.execute(f"SELECT urn, SUM(count) FROM work_forms WHERE lemma_id IN ({','.join('?' * len(some))}) "
                           "GROUP BY urn", some)
    here = {urn for (urn, _, _), (lemma, *_) in fixes.heads_here.items() if match_key(lemma) in keys}
    return Wanted(frozenset(keys), None, asked, ids, frozenset({u for u, _ in rows} | here), sum(n for _, n in rows))


def _batched(items: list, n: int):
    """Some at a time (itertools.batched, which 3.10 hasn't got)."""
    return (items[i:i + n] for i in range(0, len(items), n))


def _filed_under(keys: set[str], lemmas: dict, fixes) -> frozenset[int]:
    """The lemmatizer's headwords whose words can turn out to be one of these, after your corrections."""
    also = {orig for (_, orig), (lemma, _) in fixes.heads.items() if match_key(lemma) in keys}
    return frozenset(i for i, (_, k, _) in lemmas.items() if k in keys or k in also)


class Test:
    """Whether a word of a text is what a part looks for."""

    def __init__(self, want: Wanted, parsed: Parsed):
        self.want, self.parsed = want, parsed
        self.parses: dict[tuple[str, str], bool] = {}

    def __call__(self, form: str, lid: int, mid: int, where: tuple) -> bool:
        want = self.want
        if want.forms is not None and self.parsed.form_key(form) not in want.forms:
            return False
        if want.keys is None and not want.asked:
            return True
        if want.keys is not None and lid not in want.ids and not where:
            return False
        read = self.parsed.word(form, lid, mid, *where)
        if want.keys is not None and read.key not in want.keys:
            return False
        if not want.asked:
            return True
        at = read.pos, read.feats
        ok = self.parses.get(at)
        if ok is None:
            ok = self.parses[at] = parse_is(*at, want.asked, self.parsed.lang)
        return ok


# ---------------------------------------------------------------- a text

class Token(NamedTuple):
    """A word of a sentence: where it is, and its headword's and parse's numbers."""
    pidx: int
    start: int
    end: int
    lid: int
    mid: int
    at: int                     # where it starts in its sentence


class Sentence(NamedTuple):
    """A sentence with its words."""
    text: str
    words: list[Token]


class Text:
    """A text's passages, whose words and sentences are only read where they're asked for."""

    def __init__(self, db: sqlite3.Connection, urn: str):
        self.urn, self.lang = urn, lang_of_urn(urn)
        self.passages = db.execute("SELECT seq, cite, kind, text, toks FROM passages WHERE urn=? ORDER BY seq",
                                   (urn,)).fetchall()
        self.sections: dict[int, list] = {}
        try:
            for seq, at, n in db.execute("SELECT seq, at, n FROM sections WHERE urn=? ORDER BY seq, at", (urn,)):
                self.sections.setdefault(seq, []).append((at, n))
        except sqlite3.OperationalError:                # a library from before sections were kept
            pass
        self._words: dict[int, list] = {}
        self._pieces: dict[int, tuple] = {}
        self._capitals: bool | None = None
        self._first: dict[int, int] = {}                # a passage: the first of those that run on into it
        first = None
        for i, p in enumerate(self.passages):
            first = (i if first is None else first) if p[2] in ("p", "l") else None
            if first is not None:
                self._first[i] = first

    def words(self, i: int) -> list:
        """A passage's words: [start, end, headword's number, parse's number]."""
        got = self._words.get(i)
        if got is None:
            got = self._words[i] = json.loads(self.passages[i][4]) if i in self._first else []
        return got

    def all_words(self) -> set[tuple[str, int, int]]:
        """Every different word of the text: (form, headword's number, parse's number)."""
        return {(self.passages[i][3][s:e], lid, mid) for i in self._first for s, e, lid, mid in self.words(i)}

    def _piece(self, first: int) -> tuple[str, list[int], list[int]]:
        """The passages that follow each other from this one on, with nothing between, as one text: (it, where each starts,
        where its sentences end)."""
        got = self._pieces.get(first)
        if got is None:
            texts, starts, at, i = [], [], 0, first
            while self._first.get(i) == first:
                starts.append(at)
                texts.append(self.passages[i][3])
                at += len(texts[-1]) + 1
                i += 1
            text = " ".join(texts)
            if self._capitals is None:
                self._capitals = capitals_begin([p[3] for p in self.passages if p[2] in ("p", "l")], self.lang)
            got = self._pieces[first] = text, starts, ends_in(text, self.lang, self._capitals)
        return got

    def sentences(self) -> Iterator[tuple[int, int, int]]:
        """Every sentence, in order, as sentence_of() gives it."""
        for first in sorted(set(self._first.values())):
            text, _, ends = self._piece(first)
            at = 0
            for end in (*ends, len(text)):
                if text[at:end].strip():
                    yield first, at, end
                at = max(at, end)

    def sentence_of(self, i: int, start: int) -> tuple[int, int, int]:
        """Which sentence a place is in: (the first passage of its piece, where the sentence starts and ends in that)."""
        first = self._first[i]
        text, starts, ends = self._piece(first)
        at = starts[i - first] + start
        k = bisect.bisect_right(ends, at)
        return first, ends[k - 1] if k else 0, ends[k] if k < len(ends) else len(text)

    def sentence(self, which: tuple[int, int, int]) -> Sentence:
        """A sentence with its words."""
        first, a, b = which
        text, starts, _ = self._piece(first)
        a += len(text[a:b]) - len(text[a:b].lstrip(" —-\n\t"))
        words = []
        for k in range(bisect.bisect_right(starts, a) - 1, len(starts)):
            if starts[k] >= b:
                break
            for s, e, lid, mid in self.words(first + k):
                at = starts[k] + s
                if a <= at < b:
                    words.append(Token(first + k, s, e, lid, mid, at - a))
        return Sentence(text[a:b].rstrip(), words)

    def cite(self, i: int, start: int) -> str:
        """The citation of a place."""
        seq, cite, kind = self.passages[i][:3]
        return cite or "" if kind == "l" else cite_at(cite or "", self.sections.get(seq, ()), start)


# ---------------------------------------------------------------- the search

def groups(hits: list[list[int]], most: int | None, ordered: bool) -> list[tuple[int, ...]]:
    """For each word that the first part is, the nearest words that the others are: hits are the places in the sentence
    that each part is found at. No word is two parts at once. most: how far the first of a group can be from the last."""
    out = []
    for i in hits[0]:
        best = None
        near = hits[1:] if most is None else [[k for k in its if abs(k - i) <= most] for its in hits[1:]]
        for rest in itertools.product(*near):
            its = i, *rest
            if len(set(its)) < len(its) or ordered and any(b < a for a, b in zip(its, its[1:])):
                continue
            far = max(its) - min(its)
            if (most is None or far <= most) and (best is None or (far, min(its)) < best[0]):
                best = (far, min(its)), its
        if best:
            out.append(best[1])
    return out


def find(path: str, q: Query, parsed: Parsed, urns=None, limit: int | None = LIMIT, stop: threading.Event | None = None):
    """Look for the words in the library at path, text by text (by author and title), told as concordance.search tells it:
    ("place", Place) for each sentence, the first `limit` of them, ("work", urn, n) after each text, n being how many of
    the first part's words were found with the others, and last ("more",) if there were more sentences than the limit.
    urns: just these texts. Raises Unknown for a word that no text has."""
    db = sqlite3.connect(path, timeout=15)
    try:
        db.execute("PRAGMA query_only = 1")
        wanted = [_wanted(db, q, p, parsed) for p in q.parts]
        tests = [Test(w, parsed) for w in wanted]
        rare = min(range(len(wanted)), key=lambda i: wanted[i].times)
        most = {"next": len(wanted) - 1, "within": q.words, "sentence": None}[q.near]
        shown, more = 0, False
        for (urn,) in db.execute(
                "SELECT urn FROM works ORDER BY author COLLATE NOCASE, title COLLATE NOCASE, urn").fetchall():
            if lang_of_urn(urn) != q.lang or urns is not None and urn not in urns or \
                    any(w.texts is not None and urn not in w.texts for w in wanted):
                continue
            if stop is not None and stop.is_set():
                return
            text, count = Text(db, urn), 0
            own = parsed.has_own(urn)
            if wanted[rare].times > OFTEN and any(w.asked for w in wanted):
                parsed.prepare(text.all_words())
            just_count: set | None = set() if len(tests) == 1 else None
            for which in sentences_with(text, tests[rare], own, stop):
                if just_count is not None and limit is not None and shown >= limit:
                    count, more = count + which[1], True        # past the limit: counted, not shown
                    continue
                its = text.sentence(which[0])
                found = groups(_hits(text, its, tests, rare, most, own), most, q.ordered)
                if not found:
                    continue
                count += len(found)
                if limit is not None and shown >= limit:
                    more = True
                    continue
                shown += 1
                yield "place", _place(text, its, sorted({k for g in found for k in g}))
            if stop is not None and stop.is_set():
                return
            if count:
                yield "work", urn, count
        if more:
            yield ("more",)
    finally:
        db.close()


def _hits(text: Text, its: Sentence, tests: list[Test], rare: int, most: int | None, own: bool) -> list[list[int]]:
    """Where in a sentence each part is, by the numbers of the words. Only the ones near enough to one of the rarest part's
    are looked at for the others; if a part isn't there, there's none of any."""
    out: list[list[int]] = [[] for _ in tests]
    look: list[int] | range = range(len(its.words))
    for t in sorted(range(len(tests)), key=lambda t: t != rare):
        for k in look:
            w = its.words[k]
            p = text.passages[w.pidx]
            if tests[t](p[3][w.start:w.end], w.lid, w.mid, (text.urn, p[0], w.start) if own else ()):
                out[t].append(k)
        if not out[t]:
            return [[] for _ in tests]
        if t == rare and most is not None:
            near = {j for k in out[t] for j in range(k - most, k + most + 1)}
            look = [k for k in look if k in near]
    return out


def sentences_with(text: Text, test: Test, own: bool, stop):
    """The sentences with a word that passes the test, in order, each with how many it has."""
    ids = test.want.ids
    looks = re.compile(rf",(?:{'|'.join(map(str, ids))}),\d+\]") if ids and len(ids) <= MANY and not own else None
    passes = {w for w in text.all_words() if test(*w, ())} if ids is None and not own else None
    last, n = None, 0
    for i, (seq, _, kind, letters, toks) in enumerate(text.passages):
        if kind not in ("p", "l") or looks is not None and looks.search(toks) is None:
            continue
        if stop is not None and stop.is_set():
            return
        for s, e, lid, mid in text.words(i):
            if ids is not None and lid not in ids and not own:
                continue
            if (letters[s:e], lid, mid) in passes if passes is not None else \
                    test(letters[s:e], lid, mid, (text.urn, seq, s) if own else ()):
                which = text.sentence_of(i, s)
                if which != last:
                    if last is not None:
                        yield last, n
                    last, n = which, 0
                n += 1
    if last is not None:
        yield last, n


def _place(text: Text, its: Sentence, found: list[int]) -> Place:
    """A sentence as the list of places shows it, with the words found in it."""
    first = its.words[found[0]]
    spans = [(w.at, w.at + w.end - w.start) for w in (its.words[k] for k in found)]
    sentence, words = shorten(its.text, spans, every=True)
    return Place(text.urn, first.pidx, first.start, text.passages[first.pidx][3][first.start:first.end], sentence,
                 text.cite(first.pidx, first.start), words)
