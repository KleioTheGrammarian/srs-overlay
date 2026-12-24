"""Latin word forms: what a form can be, and which headword it belongs to.

The analyser is William Whitaker's Words (public domain, via the
mk270/whitakers-words repository): about 39,000 dictionary entries, each with
up to four stems (amo: am, am, amav, amat), and 1,800 endings, each saying
which stem it goes on. A form is analysed by trying every split into stem +
ending. Its tables live in latin.db (built by tools/build_latin.py).

Tags use the same nine letters as Morpheus's for Greek (part of speech,
person, number, tense, mood, voice, gender, case, degree), with b for the
ablative, l for the locative, g for the gerundive and u for the supine, so the
rest of the app reads both alike.

LatinLemmatizer picks one headword for each word of a text, without
context: a few very common forms that could be two words are fixed by hand
(est is sum, not edo), then LatinCy's table of forms (forms it is sure of),
then the commonest headword Whitaker allows.

Standard library only: the import tool runs this from any Python.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections import defaultdict

from scriptorium.lang.latin import WORD_RE, bare, match_key, split_enclitic, strip_marks

FREQ_LETTERS = "ABCDEF"          # A: very common … F: very rare; anything else (I, M, N…) rarer still
POS_LETTER = {"N": "n", "ADJ": "a", "V": "v", "VPAR": "t", "SUPINE": "v", "PRON": "p", "NUM": "m",
              "ADV": "d", "PREP": "r", "CONJ": "c", "INTERJ": "i"}
UPOS = {"n": "NOUN", "a": "ADJ", "v": "VERB", "t": "VERB", "p": "PRON", "m": "NUM", "d": "ADV",
        "r": "ADP", "c": "CCONJ", "i": "INTJ"}
ENTRY_POS = {"VPAR": "V", "SUPINE": "V"}
CASES = {"NOM": "n", "GEN": "g", "DAT": "d", "ACC": "a", "VOC": "v", "ABL": "b", "LOC": "l"}
NUMBERS = {"S": "s", "P": "p"}
GENDERS = {"M": "m", "F": "f", "N": "n"}
TENSES = {"PRES": "p", "IMPF": "i", "FUT": "f", "PERF": "r", "PLUP": "l", "FUTP": "t"}
MOODS = {"IND": "i", "SUB": "s", "IMP": "m", "INF": "n", "PPL": "p"}
VOICES = {"ACTIVE": "a", "PASSIVE": "p"}
DEGREES = {"COMP": "c", "SUPER": "s"}
# feature names after part of speech, which and var, for each kind of ending
INFL_FIELDS = {
    "N": ["case", "num", "gender"], "ADJ": ["case", "num", "gender", "comp"],
    "V": ["tense", "voice", "mood", "person", "num"],
    "VPAR": ["case", "num", "gender", "tense", "voice", "mood"], "SUPINE": ["case", "num", "gender"],
    "PRON": ["case", "num", "gender"], "NUM": ["case", "num", "gender", "sort"],
}
NUM_SORTS = ("CARD", "ORD", "DIST", "ADVERB")

# Entries Whitaker's program builds in code rather than in DICTLINE.
EXTRA_ENTRIES = [
    # stems, pos, which, var, info, freq, meaning
    (("s", "", "fu", "fut"), "V", 5, 1, "TO_BE", 0, "be; exist; (also used to form verb perfect passive tenses)"),
    (("poss", "pot", "potu", None), "V", 5, 2, "X", 0, "be able, can; [multum posse => have much influence]"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS wh_entries (
    id INTEGER PRIMARY KEY, lemma TEXT NOT NULL, pos TEXT NOT NULL, which INTEGER, var INTEGER,
    info TEXT, freq INTEGER, meaning TEXT);
CREATE TABLE IF NOT EXISTS wh_stems (stem TEXT NOT NULL, n INTEGER NOT NULL, entry INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS wh_stems_stem ON wh_stems(stem);
CREATE TABLE IF NOT EXISTS wh_infl (
    pos TEXT NOT NULL, which INTEGER, var INTEGER, feats TEXT, stem INTEGER, ending TEXT, freq INTEGER);
"""


def freq_index(letter: str) -> int:
    """Whitaker's frequency letter as a number: 0 for A (very common) to 5 for F, and 6 for anything else.
    Lower is commoner."""
    i = FREQ_LETTERS.find(letter)
    return i if i >= 0 else 6


# prefixes as Perseus texts often spell them, and as Whitaker's tables do (folded: u for v)
PREFIX_SPELLINGS = [
    ("inm", "imm"), ("inp", "imp"), ("inb", "imb"), ("inl", "ill"), ("inr", "irr"),
    ("conl", "coll"), ("conm", "comm"), ("conr", "corr"), ("conp", "comp"), ("conb", "comb"),
    ("adc", "acc"), ("adf", "aff"), ("adg", "agg"), ("adl", "all"), ("adp", "app"), ("adr", "arr"),
    ("ads", "ass"), ("adt", "att"), ("obp", "opp"), ("obf", "off"), ("obc", "occ"),
    ("subm", "summ"), ("subp", "supp"), ("subf", "suff"), ("subc", "succ"), ("subg", "sugg"),
    ("exs", "ex"), ("imm", "inm"), ("imp", "inp"), ("coll", "conl"), ("acc", "adc"), ("aff", "adf"),
]
# shortened perfects, written out in full: amasse amauisse, amarunt amauerunt,
# petii petiui, norunt nouerunt, quierunt quieuerunt
SYNCOPE = [(re.compile(p), r) for p, r in [
    (r"([aeo])(sse|ssem|sset|ssent|sti|stis)$", r"\1ui\2"),
    (r"([aeo])(runt|ram|ras|rat|ramus|ratis|rant|rim|ris|rit|rimus|ritis|rint|ro)$", r"\1ue\2"),
    (r"ii(sse|ssem|sset|ssent|sti|stis)$", r"iui\1"),
    (r"ii(t|mus|stis|erunt|ere|eram|eras|erat|erant|ero|erim|erit|issem|isset)?$", r"iui\1"),
    (r"ie(runt|ram|ras|rat|rant|rim|rit)$", r"ieue\1"),
    (r"i(sse|ssem|sset|ssent|sti|stis)$", r"iui\1"),
]]
# comparatives and adverbs of adjectives Whitaker gives only in the positive
DERIVED = [(re.compile(p), bases, tag) for p, bases, tag in [
    (r"(.+?)(?:ior|ioris|iori|iorem|iore|iores|iorum|ioribus|iora)", ("us", "is", "er"), "a-------c"),
    (r"(.+?)(?:issim|errim|illim)(?:us|a|um|i|o|ae|am|is|os|as|orum|arum)", ("us", "is", "er"), "a-------s"),
    (r"(.+?)(?:ius)", ("us", "is", "er"), "d-------c"),
    (r"(.+?)(?:issime|errime|illime)", ("us", "is", "er"), "d-------s"),
    (r"(.+?)(?:iter|ter)", ("is", "us"), "d-------p"),
    (r"(.+?)e", ("us", "er"), "d-------p"),
]]


def fold(s: str) -> str:
    """A form as the tables are searched for it: latin.bare(), so no macrons or capitals, and u for v."""
    return bare(s)


# ---------------------------------------------------------------- reading Whitaker's files

class Infl:
    """One ending from Whitaker's INFLECTS: the part of speech and the declension or conjugation (which) and
    its variant (var) it's for, what it means (f: case, num, tense and so on), which of the entry's four
    stems it goes on, and how common it is."""
    __slots__ = ("pos", "which", "var", "f", "stem", "ending", "freq")

    def __init__(self, pos, which, var, f, stem, ending, freq):
        self.pos, self.which, self.var, self.f = pos, which, var, f
        self.stem, self.ending, self.freq = stem, ending, freq


class Entry:
    """One dictionary entry from Whitaker's DICTLINE: its four stems (None where it has none), part of speech,
    declension or conjugation (which) and variant (var), more about it (info: a noun's gender, a verb's
    kind), how common it is and what it means."""
    __slots__ = ("id", "stems", "pos", "which", "var", "info", "freq", "meaning", "lemma")

    def __init__(self, stems, pos, which, var, info, freq, meaning, eid=0, lemma=""):
        self.stems, self.pos, self.which, self.var = stems, pos, which, var
        self.info, self.freq, self.meaning, self.id, self.lemma = info, freq, meaning, eid, lemma


def parse_inflects(path: str) -> list[Infl]:
    """Every ending in Whitaker's INFLECTS file."""
    out = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            t = line.split("--")[0].split()
            if len(t) < 4:
                continue
            pos = t[0]
            freq = freq_index(t[-1])
            if t[-3].isdigit():
                ending, stem, rest = "", int(t[-4]), t[1:-4]
            else:
                ending, stem, rest = t[-3].lower(), int(t[-5]), t[1:-5]
            f: dict[str, str] = {}
            which = var = 0
            if pos in INFL_FIELDS:
                which, var = int(rest[0]), int(rest[1])
                f = dict(zip(INFL_FIELDS[pos], rest[2:]))
            elif pos == "ADV":
                f = {"comp": rest[0]}
            elif pos == "PREP":
                f = {"case": rest[0]}
            elif pos not in ("CONJ", "INTERJ"):
                continue
            out.append(Infl(pos, which, var, f, stem, fold(ending), freq))
    return out


def parse_dictline(path: str) -> list[Entry]:
    """Every entry in Whitaker's DICTLINE file, and EXTRA_ENTRIES. Abbreviations, and pronouns that only exist
    with something added (quidam), are left out; a numeral is four entries, one for each kind (unus,
    primus, singuli, semel)."""
    out = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            if len(line) < 110:
                continue
            stems = []
            for i in range(4):
                s = line[19 * i:19 * i + 19].strip()
                stems.append(None if s in ("", "zzz") else "" if s == "." else s)
            t = line[76:100].split()
            codes = line[100:110].split()
            if not t or len(codes) < 4:
                continue
            pos, rest = t[0], t[1:]
            info, which, var = "", 0, 0
            try:
                if pos in ("N", "ADJ", "V", "PRON", "NUM"):
                    which, var = int(rest[0]), int(rest[1])
                    info = " ".join(rest[2:])
                elif pos in ("ADV", "PREP"):
                    info = rest[0] if rest else ""
                elif pos not in ("CONJ", "INTERJ"):
                    continue                 # PACK: pronoun packets that need a tackon (quidam)
            except (ValueError, IndexError):
                continue
            if which == 9 and var == 8:
                continue                     # abbreviations (d. for diem)
            if pos == "PRON" and which == 4 and var == 2:
                continue                     # the i- of idem, only with -dem
            meaning = line[110:].strip()
            if pos == "ADJ" and which == 0 and info in ("COMP", "SUPER") and stems[1] is None:
                # propior, proximus: the one stem is the comparative's (3) or the superlative's (4)
                stems = [None, None, stems[0], None] if info == "COMP" else [None, None, None, stems[0]]
            if pos == "NUM" and info.split()[:1] == ["X"]:
                for sort in NUM_SORTS:       # one entry each for unus, primus, singuli, semel
                    out.append(Entry(stems, pos, which, var, sort, freq_index(codes[3]), meaning))
                continue
            out.append(Entry(stems, pos, which, var, info, freq_index(codes[3]), meaning))
    for stems, pos, which, var, info, freq, meaning in EXTRA_ENTRIES:
        out.append(Entry([None if s is None else s for s in stems], pos, which, var, info, freq, meaning))
    return out


def compatible(i: Infl, e: Entry) -> bool:
    """Whether an ending can go on an entry's stems: the same part of speech, declension or conjugation,
    gender, and so on. 0 and X in Whitaker's tables mean any."""
    if ENTRY_POS.get(i.pos, i.pos) != e.pos:
        return False
    if i.which and i.which != e.which:
        return False
    if i.var and i.var != e.var:
        return False
    f = i.f
    if e.pos == "N":
        g, eg = f.get("gender", "X"), (e.info.split() or ["X"])[0]
        if g == "X" or eg == "X":
            return True
        if g == "C":
            return eg in ("M", "F", "C")
        return g == eg or (eg == "C" and g in ("M", "F"))
    if e.pos == "ADJ":
        if e.info in ("COMP", "SUPER"):
            return f.get("comp") == e.info
        return True
    if e.pos == "ADV":            # bene, melius, optime: one entry, three stems (X)
        c = f.get("comp", "X")
        return c == "X" if e.info == "X" else c == (e.info or "POS")
    if e.pos == "PREP":
        return f.get("case") == e.info
    if e.pos == "NUM":
        return f.get("sort") == e.info.split()[0] if e.info else True
    return True


def tag_of(i: Infl, e: Entry) -> str:
    """The nine-letter tag (see the top of this file) of a form made from this entry and this ending."""
    f = i.f
    p = POS_LETTER.get(i.pos, "-")
    if e.pos == "NUM" and e.info.split()[:1] == ["ORD"]:
        p = "a"
    mood = MOODS.get(f.get("mood", ""), "-")
    if i.pos == "SUPINE":
        mood = "u"
    elif i.pos == "VPAR" and f.get("tense") == "FUT" and f.get("voice") == "PASSIVE":
        mood = "g"
    deg = DEGREES.get(f.get("comp", ""), "-")
    if i.pos == "ADV" and f.get("comp") == "X":
        deg = {2: "c", 3: "s"}.get(i.stem, "-")
    return "".join([p, f.get("person", "-") if f.get("person", "0") != "0" else "-",
                    NUMBERS.get(f.get("num", ""), "-"), TENSES.get(f.get("tense", ""), "-"), mood,
                    VOICES.get(f.get("voice", ""), "-"), GENDERS.get(f.get("gender", ""), "-"),
                    CASES.get(f.get("case", ""), "-"), deg])


# ---------------------------------------------------------------- dictionary forms

def _want(e: Entry) -> list[dict]:
    """The forms a dictionary gives as an entry's headword, in order of preference."""
    if e.pos == "N":
        return [{"case": "NOM", "num": "S"}, {"case": "NOM", "num": "P"}]
    if e.pos == "ADJ":
        comp = e.info if e.info in ("COMP", "SUPER") else "POS"
        return [{"case": "NOM", "num": "S", "gender": g, "comp": c}
                for c in (comp, "X") for g in ("M", "C", "X")] + [{"case": "NOM", "num": "P"}]
    if e.pos == "PRON":
        return [{"case": "NOM", "num": "S", "gender": g} for g in ("M", "C", "X")] + [
            {"case": "NOM", "num": "P"}, {"case": "GEN", "num": "S"}]
    if e.pos == "NUM":
        sort = e.info.split()[0] if e.info else "CARD"
        return [{"case": "NOM", "num": n, "gender": g, "sort": sort} for n in ("S", "P")
                for g in ("M", "C", "X")]
    if e.pos == "V":
        kind = e.info
        pres1 = {"tense": "PRES", "mood": "IND", "person": "1", "num": "S"}
        if kind == "DEP":
            first = [dict(pres1, voice="PASSIVE")]
        elif kind == "IMPERS":
            first = [{"tense": "PRES", "mood": "IND", "person": "3", "num": "S", "voice": v}
                     for v in ("ACTIVE", "PASSIVE")]
        elif kind == "PERFDEF":
            first = [{"tense": "PERF", "mood": "IND", "person": "1", "num": "S"}]
        else:
            first = [dict(pres1, voice="ACTIVE")]
        return first + [dict(pres1, voice="PASSIVE"), {"tense": "PRES", "mood": "INF"},
                        {"tense": "PERF", "mood": "IND", "person": "1", "num": "S"}]
    return []


def headword_candidates(e: Entry, by_pos: dict) -> list[str]:
    """The forms that could be an entry's headword, the best first: a noun's nominative singular or else
    plural, and so on (see _want). by_pos has the endings, by part of speech."""
    if e.pos in ("ADV", "PREP", "CONJ", "INTERJ"):
        return [e.stems[0]] if e.stems[0] is not None else []
    if e.pos == "NUM" and e.info.split()[:1] == ["ADVERB"]:
        return [e.stems[3]] if e.stems[3] else []
    out = []
    pos_infls = by_pos.get(e.pos, [])
    # exactly the form wanted; failing that, an ending good for any case, number…
    # (decem, quot, nēquam: the same in every case, written X X X)
    for loose in (False, True):
        for want in _want(e):
            best = None
            for i in pos_infls:
                if i.pos != e.pos or any(i.f.get(k) != v and not (loose and i.f.get(k) == "X")
                                         for k, v in want.items()):
                    continue
                stem = e.stems[i.stem - 1] if 1 <= i.stem <= 4 else None
                if stem is None or not compatible(i, e):
                    continue
                if best is None or i.freq < best[0]:
                    best = (i.freq, stem + i.ending)
            if best and best[1] not in out:
                out.append(best[1])
        if out:
            break
    return out


def assign_lemmas(entries: list[Entry], infls: list[Infl], dict_keys: set[str], core: set[str] = frozenset()):
    """Give every entry the headword a dictionary would list it under (moenia,
    not moene: the core list's, then the dictionaries')."""
    by_pos = defaultdict(list)
    for i in infls:
        by_pos[i.pos].append(i)
    for e in entries:
        cands = headword_candidates(e, by_pos)
        e.lemma = next((c for c in cands if match_key(c) in core),
                       next((c for c in cands if match_key(c) in dict_keys), cands[0] if cands else ""))


def build_tables(db: sqlite3.Connection, dictline: str, inflects: str, dict_keys: set[str], log=print,
                 core: set[str] = frozenset()):
    """Whitaker's entries, stems and endings into latin.db."""
    infls = parse_inflects(inflects)
    entries = parse_dictline(dictline)
    assign_lemmas(entries, infls, dict_keys, core)
    entries = [e for e in entries if e.lemma]
    db.executescript(SCHEMA)
    db.execute("DELETE FROM wh_entries")
    db.execute("DELETE FROM wh_stems")
    db.execute("DELETE FROM wh_infl")
    rows, stems = [], []
    for n, e in enumerate(entries, 1):
        e.id = n
        rows.append((n, e.lemma, e.pos, e.which, e.var, e.info, e.freq, e.meaning))
        for k, s in enumerate(e.stems, 1):
            if s is not None:
                stems.append((fold(s), k, n))
    db.executemany("INSERT INTO wh_entries VALUES (?,?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO wh_stems VALUES (?,?,?)", stems)
    db.executemany("INSERT INTO wh_infl VALUES (?,?,?,?,?,?,?)",
                   [(i.pos, i.which, i.var, " ".join(f"{k}={v}" for k, v in i.f.items()), i.stem, i.ending,
                     i.freq) for i in infls])
    log(f"  Whitaker's Words: {len(entries):,} entries, {len(stems):,} stems, {len(infls):,} endings")
    return entries


# ---------------------------------------------------------------- analysing forms

class LatinMorph:
    """Read access to Whitaker's tables in latin.db. Same interface as
    lemmafix.Morph (analyses, headwords, available)."""

    def __init__(self, db_path: str, preload: bool = False):
        self.db = None
        self._one = threading.Lock()                    # (asked by several threads at the same time: see lemmafix.Morph)
        self.by_end: dict[str, list[Infl]] = defaultdict(list)
        self.max_end = 0
        self.entries: dict[int, Entry] = {}
        self._stems: dict[str, list[tuple[int, int]]] | None = None
        self._cache: dict[str, list] = {}
        if not os.path.exists(db_path):
            return
        try:
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
            rows = db.execute("SELECT pos, which, var, feats, stem, ending, freq FROM wh_infl").fetchall()
        except sqlite3.Error:
            return
        if not rows:
            return
        self.db = db
        for pos, which, var, feats, stem, ending, freq in rows:
            f = dict(p.split("=", 1) for p in feats.split() if "=" in p)
            self.by_end[ending].append(Infl(pos, which, var, f, stem, ending, freq))
            self.max_end = max(self.max_end, len(ending))
        if preload:
            self._stems = defaultdict(list)
            for stem, n, entry in db.execute("SELECT stem, n, entry FROM wh_stems"):
                self._stems[stem].append((n, entry))

    @property
    def available(self) -> bool:
        """Whether latin.db has Whitaker's tables."""
        return self.db is not None

    def _entry(self, eid: int) -> Entry:
        e = self.entries.get(eid)
        if e is None:
            with self._one:
                r = self.db.execute("SELECT id, lemma, pos, which, var, info, freq, meaning FROM wh_entries "
                                    "WHERE id=?", (eid,)).fetchone()
            e = self.entries[eid] = Entry(None, r[2], r[3], r[4], r[5] or "", r[6], r[7], r[0], r[1])
        return e

    def _stem(self, stem: str) -> list[tuple[int, int]]:
        if self._stems is not None:
            return self._stems.get(stem, [])
        with self._one:
            return self.db.execute("SELECT n, entry FROM wh_stems WHERE stem=?", (stem,)).fetchall()

    def scored(self, form: str) -> list[tuple[str, str, tuple, str]]:
        """[(headword, tag, (entry frequency, ending frequency), meaning)], best first."""
        if self.db is None:
            return []
        f = fold(strip_marks(form))
        out = self._cache.get(f)
        if out is not None:
            return out
        out = self._scored(f)
        if not out:
            out = self._respelled(f)
        if len(self._cache) > 50000:
            self._cache.clear()
        self._cache[f] = out
        return out

    def _respelled(self, f: str) -> list:
        """What Whitaker's program finds by rule rather than in its tables: prefixes
        spelt unassimilated (inminet, conlocare, adcendit), shortened perfects (petii,
        amasse, norunt, quierunt), comparatives and adverbs of plain adjectives
        (generosior, insigniter, pigre)."""
        for a, b in PREFIX_SPELLINGS:
            if f.startswith(a):
                out = self._scored(b + f[len(a):]) or self._respelled_perfect(b + f[len(a):])
                if out:
                    return out
        out = self._respelled_perfect(f)
        if out:
            return out
        for pat, bases, tag in DERIVED:
            m = pat.fullmatch(f)
            if not m:
                continue
            for base in bases:
                adj = [a for a in self._scored(m.group(1) + base) if a[1][:1] == "a"]
                if adj:
                    a = adj[0]
                    return [(a[0], tag, (a[2][0], 9), a[3])]
        return []

    def _respelled_perfect(self, f: str) -> list:
        for pat, rep in SYNCOPE:
            g = pat.sub(rep, f, count=1)
            if g != f:
                out = self._scored(g)
                if out:
                    return out
        return []

    def _scored(self, f: str) -> list:
        best: dict[tuple, tuple] = {}          # (headword, tag) -> the commonest entry giving it
        for n in range(0, min(len(f), self.max_end) + 1):
            ending = f[len(f) - n:] if n else ""
            infls = self.by_end.get(ending)
            if not infls:
                continue
            for k, eid in self._stem(f[:len(f) - n]):
                e = self._entry(eid)
                for i in infls:
                    if i.stem == k and compatible(i, e):
                        key = (e.lemma, tag_of(i, e))
                        score = (e.freq, i.freq)
                        if key not in best or score < best[key][2]:
                            best[key] = (e.lemma, key[1], score, e.meaning)
        return sorted(best.values(), key=lambda a: a[2])

    def analyses(self, form: str, loose: bool = False) -> list[tuple[str, str]]:
        """[(headword, tag)] for a form, best first. `loose` is there because Greek's Morph has it; Latin has
        no accents to be loose about."""
        return [(l, t) for l, t, _, _ in self.scored(form)]

    def headwords(self, form: str, loose: bool = True) -> list[tuple[str, str]]:
        """[(headword, part of speech)] for a form, best first, each headword once. `loose` changes nothing,
        as in analyses()."""
        out: dict[str, str] = {}
        for lemma, tag, _, _ in self.scored(form):
            out.setdefault(lemma, UPOS.get(tag[:1], ""))
        return list(out.items())


# ---------------------------------------------------------------- lemmatizing a text

# Very common forms that could be two words: the reading that's nearly always right.
FIXED = {
    "est": ("sum", "AUX"), "es": ("sum", "AUX"), "esse": ("sum", "AUX"), "estis": ("sum", "AUX"),
    "esset": ("sum", "AUX"), "essent": ("sum", "AUX"), "essem": ("sum", "AUX"), "esses": ("sum", "AUX"),
    "este": ("sum", "AUX"), "esto": ("sum", "AUX"),
    "a": ("ab", "ADP"), "abs": ("ab", "ADP"), "e": ("ex", "ADP"),
    "quae": ("qui", "PRON"), "quod": ("qui", "PRON"), "qui": ("qui", "PRON"), "quam": ("qui", "PRON"),
    "quem": ("qui", "PRON"), "quo": ("qui", "PRON"), "qua": ("qui", "PRON"), "cui": ("qui", "PRON"),
    "quibus": ("qui", "PRON"), "quorum": ("qui", "PRON"), "quarum": ("qui", "PRON"),
    "se": ("sui", "PRON"), "sese": ("sui", "PRON"), "sibi": ("sui", "PRON"),
    "eo": ("is", "PRON"), "ea": ("is", "PRON"), "eam": ("is", "PRON"), "ei": ("is", "PRON"),
    "eum": ("is", "PRON"), "eius": ("is", "PRON"), "eorum": ("is", "PRON"), "earum": ("is", "PRON"),
    "eis": ("is", "PRON"), "iis": ("is", "PRON"), "id": ("is", "PRON"), "ii": ("is", "PRON"),
    "cum": ("cum", "SCONJ"), "ut": ("ut", "SCONJ"), "uti": ("ut", "SCONJ"), "si": ("si", "SCONJ"),
    "et": ("et", "CCONJ"), "in": ("in", "ADP"), "non": ("non", "ADV"), "ad": ("ad", "ADP"),
    "de": ("de", "ADP"), "ex": ("ex", "ADP"), "ab": ("ab", "ADP"), "per": ("per", "ADP"),
    "sed": ("sed", "CCONJ"), "nec": ("neque", "CCONJ"), "neque": ("neque", "CCONJ"),
    "hic": ("hic", "PRON"), "hoc": ("hic", "PRON"), "haec": ("hic", "PRON"),
    "uis": ("uis", "NOUN"), "ui": ("uis", "NOUN"), "uim": ("uis", "NOUN"),
    "mihi": ("ego", "PRON"), "me": ("ego", "PRON"), "te": ("tu", "PRON"), "tibi": ("tu", "PRON"),
    "nobis": ("nos", "PRON"), "uobis": ("uos", "PRON"),
    "sua": ("suus", "DET"), "suo": ("suus", "DET"), "suis": ("suus", "DET"), "suum": ("suus", "DET"),
    "suam": ("suus", "DET"), "suae": ("suus", "DET"), "suos": ("suus", "DET"), "suas": ("suus", "DET"),
    "modo": ("modo", "ADV"), "tum": ("tum", "ADV"), "iam": ("iam", "ADV"), "tamen": ("tamen", "ADV"),
    "dum": ("dum", "SCONJ"), "nam": ("nam", "CCONJ"), "enim": ("enim", "CCONJ"), "ne": ("ne", "SCONJ"),
    "ac": ("atque", "CCONJ"), "atque": ("atque", "CCONJ"), "aut": ("aut", "CCONJ"), "uel": ("uel", "CCONJ"),
    "ubi": ("ubi", "ADV"), "ibi": ("ibi", "ADV"), "nunc": ("nunc", "ADV"), "sic": ("sic", "ADV"),
    "post": ("post", "ADP"), "ante": ("ante", "ADP"), "inter": ("inter", "ADP"), "sub": ("sub", "ADP"),
    "pro": ("pro", "ADP"), "contra": ("contra", "ADP"), "apud": ("apud", "ADP"), "ob": ("ob", "ADP"),
    "res": ("res", "NOUN"), "rem": ("res", "NOUN"), "rei": ("res", "NOUN"), "re": ("res", "NOUN"),
    "rebus": ("res", "NOUN"), "rerum": ("res", "NOUN"),
    # Whitaker's UNIQUES: forms its program knows by heart rather than by rule
    "di": ("deus", "NOUN"), "dii": ("deus", "NOUN"), "dis": ("deus", "NOUN"), "diis": ("deus", "NOUN"),
    "mecum": ("ego", "PRON"), "tecum": ("tu", "PRON"), "secum": ("sui", "PRON"),
    "nobiscum": ("nos", "PRON"), "uobiscum": ("uos", "PRON"),
    "quocum": ("qui", "PRON"), "quacum": ("qui", "PRON"), "quicum": ("qui", "PRON"),
    "quibuscum": ("qui", "PRON"), "quacumque": ("quicumque", "PRON"),
    "idem": ("idem", "DET"), "quidquid": ("quisquis", "PRON"), "quicquid": ("quisquis", "PRON"),
    "quisquis": ("quisquis", "PRON"), "quoquo": ("quisquis", "PRON"),
    "ima": ("imus", "ADJ"), "imus": ("imus", "ADJ"), "imi": ("imus", "ADJ"),
    "imis": ("imus", "ADJ"), "imos": ("imus", "ADJ"), "imas": ("imus", "ADJ"), "imum": ("imus", "ADJ"),
    "imae": ("imus", "ADJ"), "imam": ("imus", "ADJ"),
    "uultis": ("uolo", "VERB"), "uoltis": ("uolo", "VERB"), "uolt": ("uolo", "VERB"),
}

for _end in ("us", "a", "um", "i", "o", "ae", "am", "is", "os", "as", "orum", "arum"):
    FIXED.setdefault("summ" + _end, ("summus", "ADJ"))      # Whitaker has only suprēmus for superus

# words made of a pronoun and a fixed ending (Whitaker's TACKONS): (ending, the
# pronoun it's added to, the word). -dem and -dam turn a final m into n (eundem).
TACKONS = [
    ("cumque", "qui", "quicumque"), ("dem", "is", "idem"), ("dam", "qui", "quidam"),
    ("dam", "quis", "quidam"), ("que", "quis", "quisque"), ("que", "qui", "quisque"),
    ("que", "uter", "uterque"), ("quam", "quis", "quisquam"), ("piam", "quis", "quispiam"),
    ("nam", "quis", "quisnam"), ("libet", "qui", "quilibet"), ("uis", "qui", "quiuis"),
]
# -que after these is quisque (suum cuique); after quae, quod, quam… it's "and which"
QUISQUE_HOSTS = {"quis", "quid", "quic", "quem", "cui", "cuius"}
# Roman first names written short: C. Cn. L. M. P. Q. Sex. Ti. …
ABBREV = re.compile(r"[A-Z]|Cn|Sp|Ti|Sex|Ser|App|Mam|Oct|Kal|Non|Id")
RELATIVE_HOSTS = {"quae", "quod", "quam", "qui", "qua", "quos", "quas", "quibus", "quorum", "quarum"}
ROMAN = re.compile(r"(?=[MDCLXVI])M{0,4}(CM|CD|D?C{0,4})(XC|XL|L?X{0,4})(IX|IV|V?I{0,4})")
NOUN_ENDINGS = [("ae", "a"), ("am", "a"), ("arum", "a"), ("as", "a"), ("is", "us"), ("i", "us"),
                ("o", "us"), ("um", "us"), ("orum", "us"), ("os", "us"), ("e", "us"), ("o", "um"),
                ("i", "um"), ("i", "i"), ("is", "a"), ("orum", "i"), ("os", "i"), ("is", "i"), ("em", ""),
                ("is", ""), ("i", ""), ("e", ""), ("es", ""), ("ibus", ""), ("um", ""), ("en", "")]


class LatinLemmatizer:
    """Headwords for Latin text, without context (see the module notes)."""
    name = "whitaker"

    def __init__(self, db_path: str):
        self.morph = LatinMorph(db_path, preload=True)
        self.db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) if os.path.exists(db_path) else None
        self.heads: dict[str, str] = {}          # key -> headword as a dictionary spells it (amō)
        self.names: dict[str, str] = {}          # key -> name (Aenēās)
        self.all_names: dict[str, str] = {}      # the same, with names that are also words (Lūcius)
        self.core: dict[str, int] = {}           # key -> rank in the core list
        self._table: dict[str, str | None] = {}
        if self.db is None:
            return
        try:
            for key, head in self.db.execute("SELECT key, head FROM core"):
                if match_key(head) == key:          # not ā for ab (the list's 'ā ab abs')
                    self.heads.setdefault(key, head)
            for head, key, d in self.db.execute("SELECT head, key, dict FROM entries ORDER BY dict='ls', id"):
                h = plain_head(head)
                if h[:1].isupper():
                    self.names.setdefault(key, h)
                else:
                    self.heads.setdefault(key, h)
            for head, key in self.db.execute("SELECT head, key FROM shortdefs ORDER BY rank"):
                if not head[:1].isupper():
                    self.heads.setdefault(key, head)
            self.core = {k: r for k, r in self.db.execute("SELECT key, rank FROM core")}
        except sqlite3.Error:
            pass
        self.all_names = dict(self.names)
        for k in list(self.names):
            if k in self.heads:
                del self.names[k]                # a common word that is also a name: the word

    @property
    def available(self) -> bool:
        """Whether latin.db has the tables it needs."""
        return self.morph.available

    def table(self, key: str) -> str | None:
        """LatinCy's headword for a form it's sure of."""
        if key not in self._table:
            row = None
            if self.db is not None:
                try:
                    row = self.db.execute("SELECT lemma FROM lookup WHERE form_key=?", (key,)).fetchone()
                except sqlite3.Error:
                    row = None
            self._table[key] = row[0] if row else None
        return self._table[key]

    def head(self, lemma: str) -> str:
        """The dictionary's spelling of a headword (amo → amō), or the headword as given."""
        k = match_key(lemma)
        if lemma[:1].isupper():
            return self.all_names.get(k) or self.heads.get(k) or lemma
        return self.heads.get(k) or self.names.get(k) or lemma

    def known(self, lemma: str) -> bool:
        """Whether the dictionaries have this headword, as a word or a name."""
        k = match_key(lemma)
        return k in self.heads or k in self.names

    def _name(self, form: str) -> str | None:
        k = match_key(form)
        if k in self.names:
            return self.names[k]
        for end, new in NOUN_ENDINGS:
            if k.endswith(end) and len(k) - len(end) >= 3:
                cand = k[:len(k) - len(end)] + new
                if cand in self.names:
                    return self.names[cand]
        return None

    def guess(self, form: str, sentence_start: bool = False, after_prep: bool = False) -> tuple[str, str, str]:
        """(headword, part of speech, features) for one word. after_prep: it follows
        a preposition, so a noun or adjective in the accusative or ablative is likelier
        (ex loco: locus, not locō)."""
        from scriptorium.lang.lemmafix import shared_feats
        k = match_key(form)
        cap = form[:1].isupper()
        if len(form) > 1 and form.isupper() and ROMAN.fullmatch(form):
            return form, "NUM", ""                        # XV, IIII, DC
        scored = self.morph.scored(form)
        if not cap:                                       # maria is mare, not Marīa
            scored = [a for a in scored if not a[0][:1].isupper()] or scored
        # the supine (equitatu) is rare: the noun (equitātus) first
        scored = [a for a in scored if a[1][4:5] != "u"] or scored
        if after_prep:
            scored = [a for a in scored if a[1][:1] in "nap" and a[1][7:8] in ("a", "b")] or scored
        common = [a for a in scored if a[2][0] <= 2 and not a[0][:1].isupper()]   # Whitaker's A to C
        if cap and not (sentence_start and common):
            names = [a for a in scored if a[0][:1].isupper()]
            name = self._name(form)
            if names and k not in self.core:             # Whitaker's names first: Iovis is Iuppiter
                best = names[0]
                if best[1][:1] == "a" and name:          # Latio: Latium in the dictionaries, not Latius
                    return name, "PROPN", ""
                return self.head(best[0]), "PROPN", ""
            if name and k not in self.core:      # Latio is Latium, not lātiō; but Amor may be amor
                return name, "PROPN", ""
            if not sentence_start and scored and all(a[2][1] == 9 for a in scored):
                return form, "PROPN", ""          # Opimius: no word, only a guessed adverb
            if not sentence_start and scored and all(a[1][:1] in "na" for a in scored) \
                    and not any(match_key(a[0]) in self.core for a in scored):
                # a capital inside a sentence is a name (Lucius, not lūcius the pike; Calvum,
                # the orator Calvus, not calvus): Whitaker's word, as a name
                best = scored[0]
                lemma = best[0] if best[0][:1].isupper() else best[0][:1].upper() + best[0][1:]
                return plain_head(lemma), "PROPN", ""
        if k in FIXED:
            lemma, pos = FIXED[k]
            tags = [t for l, t, _, _ in scored if match_key(l) == match_key(lemma)]
            return self.head(lemma), pos, shared_feats(tags)
        if not scored or all(a[1][:1] in "dc" for a in scored):    # eadem, eodem: idem, not the adverb
            tack = self.tackon(form)
            if tack:
                return tack
        if scored:
            lemmas: dict[str, list] = {}
            for l, t, sc, _ in scored:
                lemmas.setdefault(match_key(l), []).append((l, t, sc))
            tk = match_key(self.table(k) or "")
            top = min(sc[0] for _, _, sc, _ in scored)      # the commonest entry's frequency

            def rank(lk):
                # a word in its dictionary form (genus, cano, patientia) is that word, if it's
                # common enough; then Whitaker's frequency, the core list and LatinCy's table
                best = min(sc for _, _, sc in lemmas[lk])
                return (not (lk == k and (best[0] <= min(3, top + 1) or lk in self.core)), best[0],
                        lk not in self.core,
                        lk != tk, self.core.get(lk, 9999), best[1], not self.known(lk))
            choice = min(lemmas, key=rank)
            group = lemmas[choice]
            tags = [t for _, t, _ in group]
            pos = UPOS.get(group[0][1][:1], "X")
            if pos == "VERB" and choice == "sum":
                pos = "AUX"
            head = self.head(group[0][0])
            if head[:1].isupper() and (choice not in self.heads or pos == "NOUN"):
                pos = "PROPN"                    # Iūnō, Gallia, Dēmosthenēs: names in the dictionaries
            return head, pos, shared_feats(tags)
        tk = self.table(k)
        if tk:
            if cap and (tk[:1].isupper() or not sentence_start):
                return self.head(tk[:1].upper() + tk[1:]), "PROPN", ""       # Dardanidae, Tyrrhena
            pos = next((p for l, p in self.morph.headwords(tk) if match_key(l) == match_key(tk)), "")
            return self.head(tk), pos or ("NOUN" if self.known(tk) else "X"), ""
        if cap:
            return self._name(form) or form, "PROPN", ""
        return form, "X", ""

    def tackon(self, form: str) -> tuple[str, str, str] | None:
        """quisque, uterque, eundem, quaedam, quibuscumque: a pronoun and a fixed ending."""
        from scriptorium.lang.lemmafix import shared_feats
        hit = self.tackon_tags(form)
        if not hit:
            return None
        word, tags = hit
        return self.head(word), "DET" if word in ("idem", "quisque", "uterque") else "PRON", shared_feats(tags)

    def tackon_tags(self, form: str) -> tuple[str, list[str]] | None:
        """(the word, every form it can be) for a pronoun with a fixed ending."""
        f = fold(strip_marks(form))
        for end, base, word in TACKONS:
            if not f.endswith(end) or len(f) == len(end):
                continue
            host = f[:-len(end)]
            if end in ("dem", "dam") and host.endswith("n"):
                host = host[:-1] + "m"                   # eundem, quendam
            if word == "quisque" and host not in QUISQUE_HOSTS:
                continue
            tags = [t for l, t, _, _ in self.morph.scored(host) if match_key(l) == base]
            if tags:
                return word, tags
        return None

    def lemmatize(self, chunks: list[str]):
        """For each piece of text, a list of its words: (start, end, word, headword, part of speech,
        features). An enclitic counts as a word of its own, so uirumque is two."""
        for text in chunks:
            row = []
            last = None
            prev_pos = prev_word = ""
            for m in WORD_RE.finditer(text):
                # a capital after a full stop, or opening a passage or a verse line, needn't be a name
                start = last is None or bool(re.search(r"[.?!:;\n]", text[last:m.start()]))
                if start and last is not None and ABBREV.fullmatch(prev_word) \
                        and re.fullmatch(r"\.\s*", text[last:m.start()]):
                    start = False                 # L. Opimius, Cn. Pompeius: a first name cut short
                after_prep = prev_pos == "ADP" and not start
                prev_word = m.group()
                pos0 = m.start()
                for part, enclitic in self.split(m.group()):
                    if enclitic:
                        lemma, pos = ENCLITIC_HEADS[bare(part)]
                        feats = ""
                    elif bare(part) == "una":       # ūnā cum, together with; else ūnus, one
                        from scriptorium.lang.lemmafix import shared_feats
                        want = "una" if re.match(r"\s+cum(?![a-z])", text[m.end():], re.I) else "unus"
                        tags = [t for l, t, _, _ in self.morph.scored(part) if match_key(l) == want]
                        lemma, pos, feats = self.head(want), "ADV" if want == "una" else "NUM", shared_feats(tags)
                    else:
                        lemma, pos, feats = self.guess(part, start, after_prep)
                    row.append((pos0, pos0 + len(part), part, lemma, pos, feats))
                    pos0 += len(part)
                    prev_pos = pos
                last = m.end()
            yield row

    def split(self, word: str) -> list[tuple[str, bool]]:
        """[(word, False)], or [(host, False), (enclitic, True)] for uirumque, Romane, neue."""
        sp = split_enclitic(word)
        if not sp:
            return [(word, False)]
        k = match_key(word)
        host, enc = sp
        hk = match_key(host)
        if k in FIXED or any(a[2][0] <= 3 for a in self.morph.scored(word)) or self.tackon(word):
            return [(word, False)]                # a word of its own (itaque, bene, omne, quemque…)
        if enc == "que" and hk in RELATIVE_HOSTS:
            return [(host, False), (enc, True)]   # quaeque ipse miserrima vidi: and which
        if self.table(k):
            return [(word, False)]
        if hk in FIXED or self.table(hk) or self.morph.scored(host) or self._name(host):
            return [(host, False), (enc, True)]
        return [(word, False)]


ENCLITIC_HEADS = {"que": ("que", "CCONJ"), "ne": ("ne", "PART"), "ue": ("ue", "CCONJ")}
LOCATIVES = {"domus", "rus", "humus", "bellum", "militia", "animus", "uesper"}
# parts of speech LatinCy and Whitaker's tables give the same words differently
LATIN_POS = {"VERB": "vt", "AUX": "v", "NOUN": "n", "PROPN": "n", "ADJ": "atpmn", "DET": "pam", "PRON": "pn",
             "ADV": "da", "ADP": "r", "CCONJ": "cd", "SCONJ": "cd", "PART": "dc", "NUM": "ma", "INTJ": "i"}


class LatinInContext(LatinLemmatizer):
    """Headwords and forms for Latin read in its sentence: LatinCy says what a word is
    there, and Whitaker's tables what it can be. LatinCy alone gives headwords that don't
    exist (rosa from *rodo*) and now and then a form the word can't have; the tables alone
    can't tell puella from puellā."""
    name = "latincy"

    def readings(self, form: str) -> list[tuple[str, str, tuple]]:
        """[(headword, tag, how rare)] for every form a word can be, without those the tables
        allow but texts hardly have: locatives of any noun (regni), datives in -e."""
        out = [(l, t, sc) for l, t, sc, _ in self.morph.scored(form)
               if sc[1] < 2 and not (t[7:8] == "l" and match_key(l) not in LOCATIVES)
               and not (t[7:8] == "d" and t[2:3] == "s" and sc[1] and bare(form).endswith("e"))]
        have = {(match_key(l), t[2:3], t[7:8]) for l, t, _ in out}
        out = [(l, t, sc) for l, t, sc in out if not (
            t[7:8] in ("n", "v") and (
                t[2:3] == "p" and bare(form).endswith("is") and (match_key(l), "s", "g") in have        # urbis
                or t[2:3] == "s" and bare(form).endswith("os") and (match_key(l), "p", "a") in have))]  # seruos
        if not out or all(t[:1] in "dc" for _, t, _ in out):
            tack = self.tackon_tags(form)
            if tack:
                out += [(tack[0], t, (0, 0)) for t in tack[1]]
        return out or [(l, t, sc) for l, t, sc, _ in self.morph.scored(form)]

    def in_context(self, form: str, lemma: str, pos: str, feats: str, start: bool = False,
                   after_prep: bool = False) -> tuple[str, str, str]:
        """(headword, part of speech, form) from LatinCy's reading of a word and the tables.
        start: it opens a sentence, so a capital needn't make it a name."""
        from scriptorium.lang.lemmafix import clashes, filled, feats_dict, feats_string, shared_feats, tag_feats
        d = feats_dict(feats)
        # the tables' way of putting tenses: the perfect is a present of a finished action
        if d.get("Tense") == "Past" and d.get("Aspect") == "Perf":
            d["Tense"] = "Pres"
        elif d.get("Tense") in ("Pres", "Fut") and d.get("Aspect") == "Imp":
            del d["Aspect"]
        feats = feats_string(d)
        k = match_key(form)
        plain = self.guess(form, start, after_prep)
        if plain[1] in ("PROPN", "NUM") and (form[:1].isupper() or k not in self.heads) or len(k) < 2 \
                or k in ("est", "es", "esse", "sunt", "esset", "essent", "a", "e", "ab", "ex"):
            if plain[1] == "PROPN" and pos in ("NOUN", "PROPN", "ADJ") and feats:
                return plain[0], "PROPN", feats
            return plain if plain[2] or pos not in LATIN_POS else (plain[0], plain[1], feats)
        if k in FIXED and plain[1] == "CCONJ":
            return plain                        # ac and atque, nec and neque: one headword
        if k in FIXED and plain[1] == "PRON" and k.endswith("cum"):
            return plain[0], "PRON", "Case=Abl"             # mēcum, vōbīscum
        found = [r for r in self.readings(form) if form[:1].isupper() or not r[0][:1].isupper()]
        if not found:
            if plain[1] == "X" and self.known(lemma) and pos in LATIN_POS:
                return self.head(lemma), pos, feats
            return plain
        lk, fixed = match_key(lemma), match_key(plain[0])
        letters = LATIN_POS.get(pos, "")

        def rank(r):
            head, tag, (rare, odd) = r
            hk = match_key(head)
            return (clashes(d, tag_feats(tag)) + 2 * (tag[:1] not in letters) - 2 * (hk == lk) - (hk == fixed)
                    + 0.4 * rare + 0.2 * odd)
        best = min(found, key=rank)
        mine = [t for l, t, _ in found if match_key(l) == match_key(best[0]) and
                (t[:1] in "vt") == (best[1][:1] in "vt")]
        fits = [t for t in mine if not clashes(d, tag_feats(t))]
        upos = pos if best[1][:1] in letters and pos != "PROPN" else UPOS.get(best[1][:1], "X")
        if match_key(best[0]) == fixed and k in FIXED and plain[1] in ("PRON", "DET", "ADP"):
            upos = pos if pos in ("PRON", "DET", "SCONJ", "ADP") else plain[1]
        if match_key(best[0]) == "sum" and upos == "VERB":
            upos = "AUX"
        if not d:
            feats = feats_string(tag_feats(best[1]))
        elif fits:
            feats = filled(feats, d, [tag_feats(t) for t in fits])
        else:
            low = min(clashes(d, tag_feats(t)) for t in mine)
            got = feats_dict(shared_feats([t for t in mine if clashes(d, tag_feats(t)) == low]))
            if d.get("Gender") and not got.get("Gender") and got.get("Case"):
                got["Gender"] = d["Gender"]
            feats = feats_string(got)
        return self.head(best[0]), upos, feats


    def words(self, text: str, tokens: list) -> list[tuple]:
        """What LatinCy read ([[text, start, pos, dep, head, headword, form]]: see
        tools/read_sentences.py) as this text's words, each with the headword and form it has
        there: [(start, end, word, headword, pos, feats, [its tokens])]."""
        out, prev, last, prev_word = [], "", None, ""
        for k, t in enumerate(tokens):
            m = WORD_RE.search(text[t[1]:t[1] + len(t[0])])
            if not m:
                prev = ""
                continue
            s, e = t[1] + m.start(), t[1] + m.end()
            form = text[s:e]
            joined = k and tokens[k - 1][1] + len(tokens[k - 1][0]) == s and bare(form) in ENCLITIC_HEADS
            if joined:
                out.append((s, e, form, *ENCLITIC_HEADS[bare(form)], "", [k]))
                prev, last, prev_word = t[2], e, form
                continue
            start = last is None or bool(re.search(r"[.?!:;\n]", text[last:s]))
            if start and last is not None and ABBREV.fullmatch(prev_word) and re.fullmatch(r"\.\s*", text[last:s]):
                start = False                           # L. Opimius: a first name cut short
            plain, after_prep = strip_marks(form), prev == "ADP" and not start
            parts = self.split(plain) if t[2] == "X" or len(m.group()) < len(t[0]) or \
                bare(form)[-2:] in ENCLITIC_HEADS and not self.readings(form) and not self._name(plain) else []
            if len(parts) == 2:                         # estne: the model leaves some in one piece
                cut = s + len(parts[0][0])
                out.append((s, cut, text[s:cut], *self.guess(parts[0][0], start, after_prep), [k]))
                out.append((cut, e, text[cut:e], *ENCLITIC_HEADS[bare(parts[1][0])], "", []))
            elif len(m.group()) < len(t[0]):            # "dat.", a word with its full stop
                out.append((s, e, form, *self.guess(plain, start, after_prep), [k]))
            else:
                lemma, pos, feats = self.in_context(plain, t[5], t[2], t[6], start, after_prep)
                if bare(form) == "cum":                 # with, or when
                    pos = "ADP" if t[3].lower() == "case" or t[2] == "ADP" and t[3].lower() != "mark" else "SCONJ"
                out.append((s, e, form, lemma, pos, feats, [k]))
            prev, last, prev_word = t[2], e, form
        return out


def plain_head(head: str) -> str:
    """A dictionary headword as the reader shows it: no breves, no hyphens
    (in-nŏcŭus → innocuus, -que → que)."""
    return strip_breves(re.sub(r"(?<=\w)-(?=\w)", "", head)).strip("-")


def strip_breves(s: str) -> str:
    """Lewis & Short marks short vowels too (ămo); headwords keep only the macrons."""
    import unicodedata
    d = unicodedata.normalize("NFD", s)
    return unicodedata.normalize("NFC", d.replace("̆", ""))
