"""Makes resources/greek_latin/across.db: the Greek–Latin and Latin–Greek dictionaries, and the Greek and Latin Bible,
verse by verse (texts/across.py; resources/greek_latin/README.md).

    python -m maintenance.build_greek_latin bible LIBRARY.db [LIBRARY.db…]     match the verses, and keep the answer in a file
    python -m maintenance.build_greek_latin write [--look N]                   put everything together

`bible` wants libraries with the Greek New Testament and Septuagint and the Vulgate, imported with OdyCy and LatinCy by
the app's own tool (tools/build_library.py). `write` reads what that found, the dictionaries of the data folder
(SCRIPTORIUM_DATA), and the lists written by hand beside this file: greek_latin_common.tsv and latin_greek_common.tsv, the
commonest words of each language; greek_latin_kin.tsv, words of one origin; and greek_latin_wrong.tsv, what's to be left
out. --look prints N pairs at random of those the dictionary is sure of, to be judged."""
from __future__ import annotations

import argparse
import json
import math
import os
import pickle
import random
import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from maintenance import greek_latin_bible as bible
from maintenance.greek_latin_pairs import SAME, all_said
from scriptorium import paths
from scriptorium.forms.words import Forms
from scriptorium.importing.download import log
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.latin import strip_marks
from scriptorium.lang.latin_morph import plain_head as latin_head
from scriptorium.texts import across
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.meanings import Meanings, senses

HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = {"grc": "greek_latin_common.tsv", "la": "latin_greek_common.tsv"}
FOUND = "greek_latin_bible.pickle"                      # what `bible` leaves for `write`, in the data folder
GUESSES = 4                                             # words of like meaning for each word, at most
GUESS_FROM = 3                                          # texts of the catalogue: a word in fewer gets none
LIKELY = .30                                            # how alike two words' English must be for a guess
PLACES = 100                                            # verses kept for a pair, of those put from the Greek and of the rest


@dataclass
class Pair:
    """All that's known of a Greek and a Latin word together."""
    # {"grc": its place among the Latin for the Greek word, "la": …}
    by_hand: dict[str, int] = field(default_factory=dict)
    said: dict[str, str] = field(default_factory=dict)          # {a dictionary that puts the two together: the English for it}
    taken: str = ""                                             # "la<grc" or "grc<la"
    kin: bool = False
    spelled: str = ""                                           # as the list written by hand spells it: fūror is not furor
    entries: set[int] = field(default_factory=set)              # of the Latin dictionaries, that say Latin took it over
    from_greek: int = 0                                         # times in the books put into Latin from the Greek
    from_hebrew: int = 0                                        # and in those that both have from the Hebrew
    alike: float = 0.0                                          # how alike their English is
    places: list = field(default_factory=list)


def shorter(gloss: str) -> str:
    """A meaning in no more than a line."""
    its = re.sub(r"\s+", " ", gloss).strip()
    return its if len(its) <= 90 else its[:89].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def by_hand(name: str) -> list[tuple[str, list[str], str]]:
    """The rows of a list written by hand: (a word, those of the other language, a note)."""
    out = []
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        for row in f:
            if not row.startswith("#") and row.strip():
                word, *rest = row.rstrip("\n").split("\t")
                others = [w.strip() for w in rest[0].split(",") if w.strip()] if rest else []
                out.append((word, others, rest[1] if len(rest) > 1 else ""))
    return out


# ---------------------------------------------------------------- the Bible

def match_bible(libraries: list[str], to: str):
    """Match the verses, and keep which words go together: [(verse, [(Greek word's number, Latin word's)])]."""
    greek = [p for p in libraries if _has(p, "greekLit")]
    latin = [p for p in libraries if _has(p, "latinLit")]
    verses = bible.verses(greek, latin)
    log(f"{len(verses):,} verses in both")
    pairs = [([w.key for w in v.g], [w.key for w in v.l]) for v in verses]
    there = bible.Model(pairs)
    log("From the Greek side: done")
    back = bible.Model([(l, g) for g, l in pairs])
    log("From the Latin side: done")
    with open(to, "wb") as f:
        pickle.dump([(tuple(v[:5]), [tuple(w) for w in v.g], [tuple(w) for w in v.l], bible.match(there, back, g, l))
                     for v, (g, l) in zip(verses, pairs)], f)


def _has(path: str, kind: str) -> bool:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        return db.execute("SELECT 1 FROM works WHERE urn LIKE ? LIMIT 1", (f"%:{kind}:%",)).fetchone() is not None


# ---------------------------------------------------------------- putting it together

class Maker:
    """Gathers the pairs and writes the file."""

    def __init__(self, data: str, found: str):
        self.lex = Lexicon(os.path.join(data, "lexicon.db"))
        log("Reading what the dictionaries say…")
        self.heads, self.said = all_said(self.lex)
        self.forms = Forms(self.lex)
        with open(found, "rb") as f:
            self.verses = pickle.load(f)
        self.pairs: dict[tuple[str, str], Pair] = defaultdict(Pair)
        self.shown = {"grc": dict(self.heads.greek), "la": dict(self.heads.latin)}      # {key: headword}
        self.notes: dict[tuple[str, str], str] = {}
        self.common = {self.heads.of_greek(g) for g, _, _ in by_hand(COMMON["grc"])}
        self._variants: dict[tuple[str, str], list] = {}
        self.phrases: dict[tuple[str, str], list] = defaultdict(list)       # {(language, key): [(place, a phrase)]}
        self.totals = {"grc": (Counter(), Counter()), "la": (Counter(), Counter())}
        self.meanings = {lang: Meanings(self.lex.part(lang).path, lang) for lang in ("grc", "la")}
        self._kinds: dict[tuple[str, str], set[str]] = {}
        self._entries: dict[str, set[str]] = {"grc": set(), "la": set()}

    def key(self, lang: str, word: str) -> str | None:
        """The key a word of either language goes by here."""
        its = self.heads.of_greek(word) if lang == "grc" else self.heads.of_latin(word.strip("-"))
        return its

    def gather(self):
        """Everything known of every pair."""
        wrong = {(self.heads.of_greek(g), match_key(l[0])) for g, l, _ in by_hand("greek_latin_wrong.tsv") if l}
        for its in self.said:
            if its.how == "kin" or (its.greek, its.latin) in wrong:
                continue
            pair = self.pairs[its.greek, its.latin]
            if its.how != "means":
                pair.taken = pair.taken or its.how
            pair.said.setdefault(its.by, its.sense)
            if its.how == "la<grc":
                pair.entries.add(its.entry)
        for lang, name in COMMON.items():
            other = "la" if lang == "grc" else "grc"
            for word, others, note in by_hand(name):
                key = self.key(lang, word) or match_key(word.strip("-"))
                if lang == "grc" or word.startswith("-") or key not in self.shown[lang]:
                    self.shown[lang][key] = word
                if note:
                    self.notes[lang, key] = note
                for n, w in enumerate(others):
                    there = None if " " in w else self.key(other, w)
                    if there is None or other == "la" and there != SAME.get(match_key(w.strip("-")), match_key(w.strip("-"))):
                        self.phrases[lang, key].append((n, w))          # (a phrase, or a form: videor)
                        continue
                    pair = self.pairs[(key, there) if lang == "grc" else (there, key)]
                    pair.by_hand.setdefault(lang, n)
                    if other == "la" and strip_marks(w) != w and match_key(w) == there and \
                            nfc(w) != self.heads.latin[there]:
                        pair.spelled = w
        for g, others, _ in by_hand("greek_latin_kin.tsv"):
            for l in others:
                a, b = self.key("grc", g), self.key("la", l)
                if a and b:
                    # (neither took it from the other: genus, γένος)
                    self.pairs[a, b].kin, self.pairs[a, b].taken = True, ""
        for (book, cite, by, greek, latin), g, l, links in self.verses:
            its, theirs = self._heads(g, "grc"), self._heads(l, "la")
            for lang, keys in (("grc", its), ("la", theirs)):
                self.totals[lang][not by].update(k for k in keys if k)
            for i, j in links:
                if its[i] and theirs[j] and (its[i], theirs[j]) not in wrong:
                    pair = self.pairs[its[i], theirs[j]]
                    if by:
                        pair.from_greek += 1
                    else:
                        pair.from_hebrew += 1
        for (a, b), pair in self.pairs.items():
            pair.alike = self.like(a, b)
        log(f"{len(self.pairs):,} pairs")

    def _heads(self, words: list, lang: str) -> list[str | None]:
        """The key each word of a verse goes by here, None for one that isn't a word of the dictionaries."""
        out = []
        for _, _, key, lemma, pos in words:
            key, lemma = MISREAD.get(key, (key, lemma))
            k = key if key in self.shown[lang] else self.key(lang, lemma)
            out.append(k if k and (len(k) > 1 or k in SHORT) else None)
        return out

    def like(self, a: str, b: str) -> float:
        """How alike the English of a Greek and a Latin word is, from 0 to 1."""
        g, l = self.meanings["grc"], self.meanings["la"]
        mine, its = g.of.get(a), l.of.get(b)
        if not mine or not its:
            return 0.0
        return min(1.0, sum(v * its[s] * g.idf(s, l) ** 2 for s, v in mine.items() if s in its) / (
            g.long(mine, l) * l.long(its, g)))

    def kinds(self, lang: str, key: str) -> set[str]:
        """What a word can be: n, a, v."""
        if (lang, key) not in self._kinds:
            word = self.shown[lang].get(key, key)
            self._kinds[lang, key] = self.forms.letters(lang, word) - {"p"} if self.forms.available(lang) else set()
        return self._kinds[lang, key]

    def same_kind(self, a: str, b: str) -> bool:
        """Whether a Greek and a Latin word can be the same part of speech, as far as the tables know."""
        its, theirs = self.kinds("grc", a), self.kinds("la", b)
        return not its or not theirs or bool(its & theirs)

    def shares(self, a: str, b: str, pair: Pair) -> tuple[float, float]:
        """What part of the times that each word turns up in the Bible it's this pair: of the Greek word's, of the Latin
        one's."""
        n = pair.from_greek + pair.from_hebrew
        return tuple(n / max(1, sum(t[k] for t in self.totals[lang])) for lang, k in (("grc", a), ("la", b)))

    def by_bible(self, a: str, b: str, pair: Pair) -> bool:
        """Whether the verses alone are enough to be sure of a pair."""
        n, share = pair.from_greek + pair.from_hebrew, max(self.shares(a, b, pair))
        if not n or not self.same_kind(a, b) or a in EMPTY_GREEK:
            return False
        if self.shown["grc"].get(a, a)[:1].isupper() != self.shown["la"].get(b, b)[:1].isupper():       # (Δάν is not Daniēl)
            return False
        if pair.alike >= .15 and share >= .02:
            return True
        if not pair.from_greek:                                 # (where both are from the Hebrew they often go their own ways)
            return n >= 5 and share >= .2 or n >= 12 and share >= .08
        return n >= 3 and share >= .2 or n >= 5 and share >= .1 or n >= 12 and share >= .05

    def sure(self, a: str, b: str, pair: Pair) -> int:
        """How a pair is known, as across.py's marks, 0 if it isn't sure."""
        how = 0
        if pair.by_hand:
            how |= across.USUAL
        if pair.taken == "la<grc":
            how |= across.FROM_GREEK
        if pair.taken == "grc<la":
            how |= across.FROM_LATIN
        # (what's said of a little word is mostly said of a phrase that it's in: ὑπό τι, "Lat. aliquatenus")
        little = a in self.common and not self.kinds("grc", a)
        if pair.said and not pair.taken and (not little or how):
            how |= across.STATED
        if pair.kin:
            how |= across.KIN
        if self.by_bible(a, b, pair):
            how |= across.BIBLE
        return how

    def worth(self, lang: str, a: str, b: str, pair: Pair) -> float:
        """Where a pair stands among those of a word of this language: the greater, the higher."""
        share = self.shares(a, b, pair)[lang != "grc"]
        n = pair.from_greek + pair.from_hebrew
        other = ("la", b) if lang == "grc" else ("grc", a)
        out = 0.0
        if lang in pair.by_hand:
            out += 5000 - 500 * pair.by_hand[lang]                  # (more than all the rest can come to)
        elif pair.by_hand:
            out += 60 - 12 * min(4, *pair.by_hand.values())
        out += 40 * len([d for d in pair.said if d in ("ml", "lsj")]) + 20 * bool(pair.taken) + 60 * pair.alike
        out += (120 * share + 6 * math.log1p(n)) if self.same_kind(a, b) else 0
        return out + 3 * math.log1p(self.meanings[other[0]].texts.get(other[1], 0))

    def is_entry(self, lang: str, key: str) -> bool:
        """Whether a dictionary has an entry for it: the core lists have forms too, such as ἰσχύος."""
        if not self._entries[lang]:
            self._entries[lang] = {k for (k,) in self.lex.part(lang).db.execute("SELECT key FROM entries WHERE gloss NOT LIKE 'see %'")}
        return key in self._entries[lang]

    def guesses(self, sure: dict[str, dict[str, set]]) -> list[tuple[str, str, float]]:
        """[(Greek, Latin, how alike)] for words that have no sure one, by their English."""
        out: dict[tuple[str, str], float] = {}
        for lang, other in (("grc", "la"), ("la", "grc")):
            mine, its = self.meanings[lang], self.meanings[other]
            for key in mine.of:
                if mine.texts.get(key, 0) < GUESS_FROM or len(sure[lang].get(key, ())) > 1 or key not in self.shown[lang]:
                    continue

                def same(x: str, y: str) -> bool:
                    a, b = match_key(x), match_key(y)
                    return self.same_kind(a, b) if lang == "grc" else self.same_kind(b, a)
                have = sure[lang].get(key, set())
                for like in mine.like(mine.heads[key], GUESSES + len(have), same, its):
                    k = match_key(like.word)
                    if like.alike >= LIKELY and k not in have and k in self.shown[other] and self.is_entry(other, k):
                        a, b = (key, k) if lang == "grc" else (k, key)
                        out[a, b] = max(out.get((a, b), 0.0), like.alike)
        return [(a, b, n) for (a, b), n in out.items()]

    # ------------------------------------------------------------ the file
    def write(self, path: str):
        """Write across.db."""
        sure = {k: h for k, p in self.pairs.items() if (h := self.sure(*k, p))}
        linked: dict[str, dict[str, set]] = {"grc": defaultdict(set), "la": defaultdict(set)}
        for a, b in sure:
            if sure[a, b] != across.KIN:
                linked["grc"][a].add(b)
                linked["la"][b].add(a)
        guesses = self.guesses(linked)
        log(f"{len(sure):,} sure pairs, {len(guesses):,} guesses")
        used = {"grc": {a for a, _ in sure} | {a for a, _, _ in guesses} | {k for l, k in (*self.notes,
                                                                                           *self.phrases) if l == "grc"},
                "la": {b for _, b in sure} | {b for _, b, _ in guesses} | {k for l, k in (*self.notes,
                                                                                          *self.phrases) if l == "la"}}
        ids: dict[tuple[str, str], int] = {}
        if os.path.exists(path):
            os.remove(path)
        db = sqlite3.connect(path)
        db.execute("PRAGMA page_size = 32768")                          # (so that it wastes less)
        db.executescript(across.SCHEMA)
        n = 0
        for lang in ("grc", "la"):
            for key in sorted(used[lang], key=lambda k: (bare(self.shown[lang].get(k, k)), k)):
                n += 1
                ids[lang, key] = n
                head = self.shown[lang].get(key, key)
                times = [t[key] for t in self.totals[lang]]
                phrases = sorted(self.phrases.get((lang, key), ()))
                db.execute("INSERT INTO words VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                    n, lang, key, bare(head), head, self.about(lang, head), self.gloss(lang, key),
                    self.notes.get((lang, key), ""),
                    json.dumps(phrases, ensure_ascii=False) if phrases else "", times[0], times[1]))
        books = self.books(db)
        places = self.places(sure, books)
        for (a, b), how in sure.items():
            p = self.pairs[a, b]
            db.execute("INSERT INTO pairs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                ids["grc", a], ids["la", b], how, self.sayings(a, b, p), p.from_greek,
                p.from_hebrew, self.worth("grc", a, b, p), self.worth("la", a, b, p), places.get((a, b), b"")))
        # what the verses have besides, for the window that shows every way a word was put
        rest = [k for k, p in self.pairs.items() if k not in sure and p.from_greek + p.from_hebrew
                and ("grc", k[0]) in ids and ("la", k[1]) in ids]
        places = self.places(rest, books)
        for a, b in rest:
            p = self.pairs[a, b]
            db.execute("INSERT INTO pairs VALUES (?, ?, 0, '', ?, ?, ?, ?, ?)", (
                ids["grc", a], ids["la", b], p.from_greek, p.from_hebrew, self.worth("grc", a, b, p),
                self.worth("la", a, b, p), places.get((a, b), b"")))
        have = {(ids["grc", a], ids["la", b]) for a, b in (*sure, *rest)}
        for a, b, alike in guesses:
            i, j = ids["grc", a], ids["la", b]
            row = (across.GUESS, 100 * alike, 100 * alike, i, j)
            if (i, j) in have:
                db.execute("UPDATE pairs SET how=how|?, worth_g=worth_g+?, worth_l=worth_l+? WHERE g=? AND l=?", row)
            else:
                db.execute("INSERT INTO pairs (how, worth_g, worth_l, g, l, said, greek, hebrew, places) "
                           "VALUES (?, ?, ?, ?, ?, '', 0, 0, x'')", row)
        db.execute("INSERT INTO meta VALUES ('version', ?)", (str(across.VERSION),))
        db.commit()
        db.execute("VACUUM")
        db.close()
        log(f"{path}: {os.path.getsize(path) / 1e6:.1f} MB, {len(used['grc']):,} Greek words, {len(used['la']):,} Latin ones")
        return sure

    def sayings(self, a: str, b: str, pair: Pair) -> str:
        """What the file keeps of who says a pair, how the Latin word is spelled in it, and which of two words that are spelled
        the same it's about: mundus is "clean" for καθαρός."""
        its = pair.said | ({"as": pair.spelled} if pair.spelled else {})
        for lang, key, other, there, mark in (("la", b, "grc", a, "gl"), ("grc", a, "la", b, "gg")):
            if (one := self.variant(lang, key, other, there, pair)) is not None:
                head, gloss = one
                its[mark] = gloss
                if lang == "la" and head != self.shown["la"].get(key):
                    its.setdefault("as", head)
        return json.dumps(its, ensure_ascii=False) if its else ""

    def variant(self, lang: str, key: str, other: str, there: str, pair: Pair) -> tuple[str, str] | None:
        """(headword, meaning) of the one of several words with the same letters that a pair is about, if it isn't the
        first."""
        if (lang, key) not in self._variants:
            rows = self.lex.part(lang).db.execute("SELECT head, hom, gloss FROM entries WHERE key=? AND gloss != '' AND gloss NOT "
                                                  "LIKE 'see %' ORDER BY dict IN ('lsj', 'ls'), id", (key,)).fetchall()
            self._variants[lang, key] = [(nfc(latin_head(h) if lang == "la" else h.rstrip("0123456789")), n, g) for h, n,
                                         g in rows] \
                if len({n for _, n, _ in rows}) > 1 else []
        its = self._variants[lang, key]
        if not its:
            return None
        if lang == "la" and pair.spelled:
            return next(((h, shorter(g)) for h, _, g in its if h == pair.spelled), None)
        if lang == "la" and pair.entries:
            return self.of_entries(key, pair.entries)
        theirs = self.meanings[other].of.get(there, {})
        wanted = set(theirs) | {w for s in pair.said.values() for w in senses(s)}
        wanted |= {w for s in wanted for w in s.split()}

        def shared(gloss: str) -> float:
            its = [w for s in senses(gloss) for w in {s, *s.split()}]
            return sum(1 / (1 + n * .1) for n, w in enumerate(its) if w in wanted)
        if shared(self.gloss(lang, key)):
            return None
        best = max(its, key=lambda x: shared(x[2]))
        return (best[0], shorter(best[2])) if shared(best[2]) else None

    def of_entries(self, key: str, entries: set[int]) -> tuple[str, str] | None:
        """The same, of a word that Latin took over from Greek: the dictionary says so in the entry of one of them. (opus is
        work, and it's Opūs, a town, that is Ὀποῦς.)"""
        def words(gloss: str | None) -> set[str]:
            return {w for s in senses(gloss or "") for w in s.split()}
        rows = self.lex.la.db.execute("SELECT id, dict, head, gloss FROM entries WHERE key=? ORDER BY id", (key,)).fetchall()
        main, others = words(self.gloss("la", key)), []
        for i, name, head, gloss in rows:
            if i not in entries:
                continue
            first = next(r for r in rows if r[1] == name)           # (the commonest of them mostly comes first)
            if main & words(gloss) and (first[0] == i or first[3] and not main & words(first[3])):
                return None
            others.append((nfc(latin_head(head)), shorter(gloss or "")))
        head, gloss = max(others, key=lambda x: len(x[1]))
        gloss = gloss or "a name" * head[:1].isupper()
        return (head, gloss) if gloss and len(rows) > len(others) else None

    def about(self, lang: str, head: str) -> str:
        """What a dictionary has after a headword: its endings and article or gender."""
        ends, art = self.lex.part(lang).lsj_forms(head) if match_key(head) == self.key(lang, head) else ([], "")
        out = ", ".join(e for e in ends if len(e) < 16)
        if lang == "la":
            card = self.lex.la.card_front(head)
            return card.partition(",")[2].strip() if "," in card and len(card) < 60 else ""
        out = ", ".join(x for x in (out, art) if x)[:60]
        return out if art or len(out) > 1 and self.kinds(lang, match_key(head)) else ""

    def gloss(self, lang: str, key: str) -> str:
        """A word's meaning, in a few words."""
        its = self.lex.part(lang).gloss(self.shown[lang].get(key, key)) or ""
        return shorter(its)

    def books(self, db: sqlite3.Connection) -> dict[int, int]:
        """Write the Bible, a book to a row; {a verse's number in self.verses: its number in the file}."""
        rows: dict[str, list] = defaultdict(list)
        for n, ((book, *_), *_) in enumerate(self.verses):
            rows[book].append(n)
        out = {}
        for number, (book, its) in enumerate(rows.items(), 1):
            columns: tuple = ([], [], [], [])
            for at, n in enumerate(its):
                (_, cite, by, greek, latin), g, l, links = self.verses[n]
                out[n] = number * across.IN_A_BOOK + at
                for column, x in zip(columns, (cite, " ".join(greek.split("\n")), " ".join(latin.split("\n")), "|".join(
                        across.steps([w[k][0] for k in side]) for w, side in zip((g, l), zip(*links))))):
                    column.append(x)
            db.execute("INSERT INTO books VALUES (?, ?, ?, ?, ?, ?, ?)", (number, book, by, *map(across.squeeze, columns)))
        return out

    def places(self, wanted, numbers: dict[int, int]) -> dict[tuple[str, str], bytes]:
        """Where each pair is: (verse, the Greek word's place in it, the Latin one's), those from the Greek first."""
        done: dict[tuple[str, str], list] = {k: [] for k in wanted}
        for side in ("grc", ""):
            out: dict[tuple[str, str], list] = {k: [] for k in wanted}
            for n, ((book, cite, by, *_), g, l, links) in enumerate(self.verses):
                if by != side:
                    continue
                its, theirs = self._heads(g, "grc"), self._heads(l, "la")
                for i, j in links:
                    if len(at := out.get((its[i], theirs[j]), FULL)) < PLACES:
                        at.append((numbers[n], g[i][0], l[j][0]))
            for k, at in out.items():
                done[k] += at
        return {k: across.pack(v) for k, v in done.items() if v}


FULL = [None] * PLACES
MISREAD = {"ueneo": ("uenio", "venio")}                 # (LatinCy takes venite, come, for vēneō, be sold)
SHORT = {"ὁ", "ὦ", "ἤ", "ὅς", "a", "e", "o"}
EMPTY_GREEK = {"ὁ"}


def look(maker: Maker, sure: dict, n: int, seed: int):
    """Print pairs at random of those that are sure, to be judged."""
    random.seed(seed)
    for a, b in random.sample(sorted(k for k, h in sure.items() if h != across.KIN), n):
        p = maker.pairs[a, b]
        print(f"{maker.shown['grc'][a]} ({maker.gloss('grc', a)[:34]}) – {maker.shown['la'][b]} ({maker.gloss('la', b)[:34]}) "
              f"[{across.names(sure[a, b])}] {p.from_greek}+{p.from_hebrew}")


def main():
    """Do what the command line asks."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["bible", "write"])
    ap.add_argument("libraries", nargs="*")
    ap.add_argument("--look", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--to", default=across.PATH)
    args = ap.parse_args()
    found = os.path.join(paths.data_dir(), FOUND)
    if args.what == "bible":
        match_bible(args.libraries, found)
        return
    maker = Maker(paths.data_dir(), found)
    maker.gather()
    sure = maker.write(args.to)
    if args.look:
        look(maker, sure, args.look, args.seed)


if __name__ == "__main__":
    main()
