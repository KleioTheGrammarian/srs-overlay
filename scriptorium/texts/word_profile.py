"""How a word is used: which texts have it and how often, in which forms, and which words are near it more often than chance
would have it. Its headword and parses are the ones the reader shows, with your corrections (parsed.py).

profile() reads your library with a connection of its own, and the catalogue's list of words (profiles.py), so it's for the
background; nothing here touches Tk."""
from __future__ import annotations

import math
import sqlite3
import threading
import unicodedata
from collections import Counter
from typing import NamedTuple

from scriptorium.lang.languages import lang_of_urn
from scriptorium.lang.parses import ASKED_NAMES, can_ask, describe_morph, parse_is
from scriptorium.texts.parsed import Parsed
from scriptorium.texts.profiles import Profiles
from scriptorium.texts.search import Test, Text, of_headwords, sentences_with

NEAR = 4                        # words this far off, in the same sentence, count as being with it
LEAST = 3                       # fewer times together says nothing
SURE = 10.83                    # Dunning's log-likelihood for "less than once in a thousand by chance"
MOST_WITH = 60                  # words listed with it
PER = 10_000


class Use(NamedTuple):
    """A text that has the word: how often, of how many words."""
    urn: str
    times: int
    of: int

    @property
    def rate(self) -> float:
        """How often that is in PER words."""
        return PER * self.times / self.of if self.of else 0.0


class InForm(NamedTuple):
    """A form it's in, as a parse says it: how often, the spellings it has with how often each is, and the parse itself."""
    said: str
    times: int
    spelt: list[tuple[str, int]]
    pos: str
    feats: str


class Beside(NamedTuple):
    """A word that's near it: how often, how often chance would have it so, and how sure it is that it's not chance."""
    lemma: str
    key: str
    times: int
    chance: float
    sure: float


class Profile(NamedTuple):
    """All of it. `texts`: how many texts of the language there are, and `rate`, how often it comes in PER words of them.
    `listed`, `out_of`: how many of the catalogue's texts have it, in a sample of each, and how many there are; and
    `most`, the ones that have it most: [(author, title, how often in PER words)]."""
    times: int
    texts: int
    rate: float
    uses: list[Use]
    forms: list[InForm]
    beside: list[Beside]
    shares: list[tuple[str, list[tuple[str, int]]]]
    listed: int = 0
    out_of: int = 0
    most: list[tuple[str, str, float]] = []


def likelihood(together: int, near: int, elsewhere: int, rest: int) -> float:
    """Dunning's log-likelihood: how unlikely it is that a word that comes `together` times in `near` words, and `elsewhere`
    times in the `rest`, is as common in both. Below 0 when it's rarer near it."""
    p = (together + elsewhere) / (near + rest)
    expected, other = near * p, rest * p
    out = 2 * sum(n * math.log(n / e) for n, e in ((together, expected), (elsewhere, other)) if n)
    return out if together > expected else -out


def shares(forms: list[InForm], lang: str) -> list[tuple[str, list[tuple[str, int]]]]:
    """How its forms share out: [("Tense", [("aorist", 40), …]), …], for what it has more than one of."""
    out = []
    for key in ("tense", "mood", "voice", "case", "number"):
        n = Counter()
        for value, name in can_ask(lang)[key].items():
            n[name] = sum(f.times for f in forms if parse_is(f.pos, f.feats, {key: value}, lang)
                          and (key != "voice" or "MidPass" not in f.feats))
        its = [(name, k) for name, k in n.most_common() if k]
        if len(its) > 1 and 5 * sum(n.values()) >= sum(f.times for f in forms):     # (καί was once read as a nominative)
            out.append((ASKED_NAMES[key], its))
    return out


def in_catalogue(lang: str, key: str, folder: str = "") -> tuple[int, int, list[tuple[str, str, float]]]:
    """(how many of the catalogue's texts have a word, how many there are, the ones that have it most)."""
    its = Profiles(lang, folder)
    try:
        if its.db is None:
            return 0, 0, []
        out_of = its.db.execute("SELECT COUNT(*) FROM texts").fetchone()[0]
        rows = its.db.execute("SELECT id, texts FROM words WHERE unit = ? OR unit LIKE ?", (f"L:{key}", f"F:{key}|%")).fetchall()
        if not rows:
            return 0, out_of, []
        ids, found = {i for i, _ in rows}, []
        for t in its.texts():
            words, times = its.counts(t.urn)
            n = sum(k for i, k in zip(words, times) if i in ids)
            if n:
                found.append((PER * n / t.sample if t.sample else 0.0, n, *t.names()))
        found.sort(reverse=True)
        return len(found), out_of, [(author, title, rate) for rate, n, author, title in found if n >= LEAST][:10]
    finally:
        its.close()


def profile(path: str, key: str, parsed: Parsed, stop: threading.Event | None = None, folder: str = "") -> Profile | None:
    """How the word with this headword (its key) is used in the library at `path`. None if it was stopped. folder: where the
    catalogue's list is, if not where it's shipped."""
    db, lang = sqlite3.connect(path, timeout=15), parsed.lang
    try:
        db.execute("PRAGMA query_only = 1")
        want = of_headwords(db, {key}, parsed, {})
        test = Test(want, parsed)
        sizes = {urn: n or 0 for urn, n in db.execute("SELECT urn, n_tokens FROM works") if lang_of_urn(urn) == lang}
        uses, forms, near, n_near = [], {}, Counter(), 0
        for urn in sorted(want.texts & sizes.keys()):
            text, own, times = Text(db, urn), parsed.has_own(urn), 0
            for which, _ in sentences_with(text, test, own, stop):
                words = text.sentence(which).words
                reads = [parsed.word(text.passages[w.pidx][3][w.start:w.end], w.lid, w.mid,
                                     *((urn, text.passages[w.pidx][0], w.start) if own else ())) for w in words]
                its = [k for k, r in enumerate(reads) if r.key == key]
                times += len(its)
                for k in its:
                    w = words[k]
                    forms.setdefault((reads[k].pos, reads[k].feats), Counter())[
                        text.passages[w.pidx][3][w.start:w.end]] += 1
                beside = {j for k in its for j in range(max(0, k - NEAR), min(len(words), k + NEAR + 1))} - set(its)
                n_near += len(beside)
                near.update((reads[j].key, reads[j].pos == "PROPN") for j in beside)
            if stop is not None and stop.is_set():
                return None
            if times:
                uses.append(Use(urn, times, sizes[urn]))
        its = _in_forms(forms, parsed)
        total = sum(u.times for u in uses)
        whole = sum(sizes.values())
        listed, out_of, most = in_catalogue(lang, key, folder)
        uses.sort(key=lambda u: (-u.rate, u.urn))
        return Profile(total, len(sizes), PER * total / whole if whole else 0.0, uses, its,
                       _beside(db, near, n_near, whole, parsed), shares(its, lang), listed, out_of, most)
    finally:
        db.close()


def _in_forms(forms: dict[tuple[str, str], Counter], parsed: Parsed) -> list[InForm]:
    """Its forms, the commonest first. A noun's gender goes without saying, and so do two parses that sound the same."""
    said: dict[str, list] = {}
    for (pos, feats), spelt in forms.items():
        less = "|".join(p for p in feats.split("|") if not (pos in ("NOUN", "PROPN") and p.startswith("Gender=")))
        words = describe_morph("" if less else pos, less, parsed.lang) or "—"
        said.setdefault(words, [pos, feats, Counter()])[2].update(spelt)
    out = []
    for words, (pos, feats, spelt) in said.items():
        same: dict[str, Counter] = {}               # λόγον and λὸγον, Λόγον at the start of a line: one spelling
        for form, n in spelt.items():
            same.setdefault(parsed.form_key(form), Counter())[form] += n
        each = [(_usual(c), sum(c.values())) for c in same.values()]
        out.append(InForm(words, sum(spelt.values()), sorted(each, key=lambda x: (-x[1], x[0])), pos, feats))
    return sorted(out, key=lambda f: (-f.times, f.said))


def _usual(spelt: Counter) -> str:
    """The spelling to show of a form: λόγον, rather than λογὸν before another word or Λόγον at the start of a line."""
    return max(spelt, key=lambda f: (f[:1].islower(), "\u0300" not in unicodedata.normalize("NFD", f), spelt[f]))


def _beside(db: sqlite3.Connection, near: Counter, n_near: int, whole: int, parsed: Parsed) -> list[Beside]:
    """The words that are near it more often than by chance, the surest first."""
    by_key: dict[str, int] = {}
    for lid, n in db.execute("SELECT lemma_id, SUM(count) FROM work_forms GROUP BY lemma_id"):
        k = parsed.lemmas.get(lid, ("", "", ""))[1]
        by_key[k] = by_key.get(k, 0) + n
    names = {k: lemma for lemma, k, _ in parsed.lemmas.values()}
    times: Counter = Counter()
    for (k, _), n in near.items():
        times[k] += n
    out = []
    for k, n in times.items():
        if n < LEAST or not k:
            continue
        everywhere = max(by_key.get(k, 0), n)
        sure = likelihood(n, n_near, everywhere - n, max(1, whole - n_near))
        if sure >= SURE:
            out.append(Beside(names.get(k, k), k, n, everywhere * n_near / whole, sure))
    return sorted(out, key=lambda b: -b.sure)[:MOST_WITH]
