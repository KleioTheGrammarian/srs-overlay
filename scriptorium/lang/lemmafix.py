"""A second opinion on the lemmatizer's headwords.

OdyCy reads each word in its sentence, but about one word in ten comes back
with a headword no dictionary has: elided forms (οὐδ’ → "οὐδ"), names it
lower-cases (Κλέαρχος → "κλέαρχος"), forms it copies unchanged (φιλεῖται)
and stems it invents (ἡγοῦνται → "ἡγοῦ"). Resolver checks every headword
against Middle Liddell, LSJ and the short definitions and repairs the ones
that aren't there, using Morpheus, the Perseus morphological analyser,
which lists every form it can parse with its headword.

Whatever is still not a dictionary word afterwards is left as it is: the
reader marks it as unrecognised and you can choose the headword yourself.

Standard library only: the import tool runs this from OdyCy's Python too.
"""
from __future__ import annotations

import os
import re
import sqlite3
import time
import unicodedata
import zipfile
from collections import Counter, defaultdict

from scriptorium.lang.greek import ACCENTS, ACUTE, APOSTROPHES, ELISION, GREEK_LETTER, WORD_RE, nfc
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.shared import Shared
from scriptorium.lang.tis import settle
from scriptorium.upstream import raw

MORPHEUS_URL = raw("gcelano/LemmatizedAncientGreekXML", "Morpheus/MorpheusUnicode.xml.zip")
MORPH_VERSION = "1"

# Morpheus part-of-speech letters (first letter of its 9-letter tag)
MORPH_POS = {"n": "NOUN", "v": "VERB", "t": "VERB", "a": "ADJ", "d": "ADV", "l": "DET", "g": "PART",
             "c": "CCONJ", "r": "ADP", "p": "PRON", "x": "PRON", "m": "NUM", "i": "INTJ", "e": "INTJ"}
# Morpheus letters that agree with each part of speech OdyCy gives
COMPATIBLE = {"VERB": "vt", "AUX": "vt", "NOUN": "n", "PROPN": "n", "ADJ": "atpmx", "DET": "lpax",
              "PRON": "plx", "ADV": "dg", "ADP": "rd", "CCONJ": "cgd", "SCONJ": "cd", "PART": "gd",
              "NUM": "ma", "INTJ": "ie"}
SKIP_POS = {"PUNCT", "SYM", "SPACE"}
# Words Morpheus reads as something else: compound particles (ἐάντε is ἐάν τε,
# not ἐάω) and crasis with καί (κἀγώ is καὶ ἐγώ, not ἀγός)
FIXED = {"εαντε": ("ἐάν", "SCONJ"), "ηντε": ("ἐάν", "SCONJ"), "αντε": ("ἄν", "PART"),
         "καγω": ("ἐγώ", "PRON"), "καμοι": ("ἐγώ", "PRON"), "καμε": ("ἐγώ", "PRON"),
         "καμου": ("ἐγώ", "PRON"), "καν": ("ἄν", "PART")}
# ... and one that OdyCy takes for many words, none of them right: ῥ’ (Homer's ῥα, ἄρα)
CUT_SHORT = {"ρ": ("ἄρα", "PART")}
# the forms of εἷς (one) that OdyCy sometimes gives a headword there isn't, εἵς
ONE = {"ενοσ", "ενι", "ενα", "εν", "μιασ", "μια", "μιαν"}
# δεῖ is always the present: the past is ἔδει, but the tables have δεῖ for that too, and OdyCy believes them
DEI = "Mood=Ind|Number=Sing|Person=3|Tense=Pres|VerbForm=Fin|Voice=Act"
VOWELS = set("αεηιουω")
# before a word that would have a capital anyway: the beginning of a sentence, or of what's said in one
STARTS = re.compile(r"(?:^|[.;·!?:\u0387\u037e—–\"“”«»†<>(\[])\s*$")
# An elided word lost its last vowel; before a rough breathing π τ κ became φ θ χ
ELIDED_VOWELS = "αεοι"
DEASPIRATE = {"φ": "π", "θ": "τ", "χ": "κ"}


def has_accent(word: str) -> bool:
    """Whether any letter of the word has an accent (a breathing isn't one)."""
    return any(ch in ACCENTS for ch in unicodedata.normalize("NFD", word))

_TENSE = {"p": ("Pres", None), "i": ("Past", "Imp"), "a": ("Past", "Perf"), "r": ("Pres", "Perf"),
          "l": ("Pqp", None), "f": ("Fut", None), "t": ("Fut", "Perf")}
_MOOD = {"i": ("Mood", "Ind"), "s": ("Mood", "Sub"), "o": ("Mood", "Opt"), "m": ("Mood", "Imp"),
         "n": ("VerbForm", "Inf"), "p": ("VerbForm", "Part"),
         "g": ("VerbForm", "Gdv"), "d": ("VerbForm", "Ger"), "u": ("VerbForm", "Sup")}   # Latin
_SLOTS = [  # (position in the tag, feature, letter -> value)
    (1, "Person", {"1": "1", "2": "2", "3": "3"}),
    (2, "Number", {"s": "Sing", "p": "Plur", "d": "Dual"}),
    (5, "Voice", {"a": "Act", "m": "Mid", "p": "Pass", "e": "MidPass"}),
    (6, "Gender", {"m": "Masc", "f": "Fem", "n": "Neut"}),
    (7, "Case", {"n": "Nom", "g": "Gen", "d": "Dat", "a": "Acc", "v": "Voc", "b": "Abl", "l": "Loc"}),
    (8, "Degree", {"c": "Cmp", "s": "Sup"}),
]


def morph_feats(tag: str) -> dict[str, str]:
    """'v3spie---' -> {'Person': '3', 'Number': 'Sing', 'Tense': 'Pres', 'Mood': 'Ind', ...}"""
    tag = (tag or "").ljust(9, "-")
    d = {}
    for i, name, values in _SLOTS:
        if tag[i] in values:
            d[name] = values[tag[i]]
    if tag[3] in _TENSE:
        t, a = _TENSE[tag[3]]
        d["Tense"] = t
        if a:
            d["Aspect"] = a
    if tag[4] in _MOOD:
        k, v = _MOOD[tag[4]]
        d[k] = v
    return d


def feats_string(d: dict[str, str]) -> str:
    """Features as Universal Dependencies writes them: "Case=Nom|Number=Sing", in alphabetical order."""
    return "|".join(f"{k}={v}" for k, v in sorted(d.items()))


def shared_feats(tags: list[str]) -> str:
    """The features every analysis agrees on (λόγον: all of them; δῶρα: not the case)."""
    dicts = [morph_feats(t) for t in tags]
    if not dicts:
        return ""
    common = {k: v for k, v in dicts[0].items() if all(d.get(k) == v for d in dicts[1:])}
    return feats_string(common)


# ---------------------------------------------------------------- impossible parses

_VERBAL = ("VERB", "AUX")
_VOICES = {"Act": {"Act"}, "Mid": {"Mid"}, "Pass": {"Pass"}, "MidPass": {"Mid", "Pass"}}


def feats_dict(feats: str) -> dict[str, str]:
    """'Case=Gen|Number=Sing' -> {'Case': 'Gen', 'Number': 'Sing'}"""
    return dict(p.split("=", 1) for p in (feats or "").split("|") if "=" in p)


def tense_of(d: dict[str, str]) -> str:
    """The tense as a grammar names it ('aorist'), or '' when the features don't say."""
    t, a = d.get("Tense"), d.get("Aspect")
    return {("Past", "Imp"): "imperfect", ("Past", "Perf"): "aorist", ("Past", None): "",
            ("Pres", "Perf"): "perfect", ("Pres", None): "present", ("Pres", "Imp"): "present",
            ("Fut", "Perf"): "future perfect", ("Fut", None): "future", ("Pqp", None): "pluperfect",
            ("Pqp", "Perf"): "pluperfect"}.get((t, a), "")


def tag_feats(tag: str) -> dict[str, str]:
    """morph_feats, with the verb form Morpheus leaves to the first letter spelled out."""
    d = morph_feats(tag)
    if tag[:1] == "t":
        d["VerbForm"] = "Gdv" if tag[4:5] == "g" else "Part"          # Whitaker's: delendus
    elif "Mood" in d:
        d["VerbForm"] = "Fin"
    return d


def clashes(d: dict[str, str], a: dict[str, str]) -> int:
    """How many things features d say that a reading a rules out."""
    n = sum(1 for k in ("Case", "Number", "Person", "Mood", "VerbForm", "Degree")
            if d.get(k) and a.get(k) and a[k] not in d[k].split(","))
    if bool(d.get("Case")) != bool(a.get("Case")) and (d.get("Case") or d.get("VerbForm") or d.get("Mood")):
        n += 1                      # a genitive can't be a finite verb
    if tense_of(d) and tense_of(a) and tense_of(d) != tense_of(a):
        n += 1
    if d.get("Voice") and a.get("Voice") and not _VOICES.get(d["Voice"], set()) & _VOICES.get(a["Voice"], set()):
        n += 1
    return n


def filled(feats: str, d: dict[str, str], readings: list[dict]) -> str:
    """Features d, right as far as they go, with what they leave out and every reading
    that fits them agrees on: εἶδε, "past", is an aorist."""
    more = {}
    if d.get("Tense") and not tense_of(d) and len({tense_of(a) for a in readings}) == 1 and tense_of(readings[0]):
        more = {k: readings[0][k] for k in ("Tense", "Aspect") if k in readings[0]}
    for k in ("Case", "Number"):
        if not d.get(k) and d.get("VerbForm") != "Inf" and len({a.get(k) for a in readings}) == 1 and readings[0].get(k):
            more[k] = readings[0][k]
    return feats_string({**d, **more}) if more else feats


def possible_parse(morph, form: str, key: str, pos: str, feats: str) -> tuple[str, str]:
    """A word's part of speech and features, put right when Morpheus says they can't be:
    βουλώμεθα read as an indicative can only be a subjunctive. The lemmatizer guesses a
    word's form from its sentence and is sometimes wrong about the form itself; Morpheus
    knows every form a headword (key) has, but not which of them a sentence wants. So its
    readings of this headword are only used when none of them fits, and then the nearest
    ones to the guess are kept, with just the features those share."""
    if key == "δεῖ" and match_key(form) == key:
        return "VERB", DEI
    if morph is None or not morph.available or pos not in ("VERB", "AUX", "NOUN", "ADJ"):
        return pos, feats               # (its table of pronouns and articles has gaps)
    found = [(l, t) for l, t in morph.analyses(form) if t[:1] in "vtna"]
    tags = [t for l, t in found if match_key(l) == key]
    if not tags and pos in _VERBAL and all(t[:1] in "vt" for _, t in found):
        tags = [t for _, t in found]    # a verb the two file differently: εἰρήκασι, λέγω and ἐρῶ
    d = feats_dict(feats)
    if not tags or not d:
        return pos, feats
    readings = [tag_feats(t) for t in tags]
    scores = [clashes(d, a) for a in readings]
    low = min(scores)
    if not low:
        return pos, filled(feats, d, [a for a, n in zip(readings, scores) if not n])
    if pos in _VERBAL and any(t[:1] in "vt" for t in tags) and \
            any(t[:1] in "vt" and not clashes(d, tag_feats(t)) for l, t in found):
        return pos, feats               # right, but filed under another headword (δεῖ under δέω)
    near = [i for i, n in enumerate(scores) if n == low]
    if d.get("Gender"):                 # the guess's gender, if one of them has it
        near = [i for i in near if readings[i].get("Gender") in d["Gender"].split(",")] or near
    if d.get("Voice"):
        near = [i for i in near if readings[i].get("Voice") == d["Voice"]] or near
    first = readings[near[0]]
    out = {k: v for k, v in first.items() if all(readings[i].get(k) == v for i in near[1:])}
    if out.get("Voice") == "MidPass" and d.get("Voice") in ("Mid", "Pass"):
        out["Voice"] = d["Voice"]
    if tense_of(d) and tense_of(first) and len({tense_of(readings[i]) for i in near}) > 1:
        out.pop("Tense", None), out.pop("Aspect", None)
    letters = {tags[i][:1] for i in near}
    if letters <= {"v", "t"}:
        pos = pos if pos in _VERBAL else "VERB"
    elif letters <= {"n"} or letters <= {"a"}:
        pos = "NOUN" if "n" in letters else "ADJ"
    return pos, feats_string(out)


def _prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


# ---------------------------------------------------------------- the Morpheus table

def build_morph_db(zip_path: str, db_path: str, log=print) -> None:
    """Turn MorpheusUnicode.xml.zip (220 MB of XML) into a small lookup table."""
    t0 = time.time()
    tag_re = re.compile(r"\s*<(f|l|p)>(.*)</\1>\s*$")
    rows: set[tuple[str, str, str]] = set()
    cur: dict[str, str] = {}
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if n.endswith(".xml"))
        with z.open(name) as fh:
            for raw in fh:
                line = raw.decode("utf-8", "replace")
                if line.startswith("  <t>"):
                    cur = {}
                elif line.startswith("  </t>"):
                    if cur.get("f") and cur.get("l"):
                        rows.add((match_key(cur["f"]), nfc(cur["l"]), cur.get("p") or ""))
                else:
                    m = tag_re.match(line)
                    if m:
                        cur[m.group(1)] = m.group(2)
    tmp = db_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript("""
        CREATE TABLE forms (key TEXT NOT NULL, bare TEXT NOT NULL, lemma TEXT NOT NULL, tag TEXT NOT NULL);
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    """)
    db.executemany("INSERT INTO forms VALUES (?, ?, ?, ?)",
                   sorted((k, bare(k), l, t) for k, l, t in rows))
    db.execute("CREATE INDEX forms_key ON forms(key)")
    db.execute("CREATE INDEX forms_bare ON forms(bare)")
    db.execute("INSERT INTO meta VALUES ('version', ?)", (MORPH_VERSION,))
    db.commit()
    db.close()
    os.replace(tmp, db_path)
    log(f"Morpheus table: {len(rows):,} analyses ({time.time() - t0:.0f}s)")


def morph_ready(db_path: str) -> bool:
    """Whether morph.db is there, can be read, and is the version this program builds."""
    if not os.path.exists(db_path):
        return False
    try:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        row = db.execute("SELECT value FROM meta WHERE key='version'").fetchone()
        db.close()
        return bool(row) and row[0] == MORPH_VERSION
    except sqlite3.Error:
        return False


class Morph:
    """Read access to the Morpheus table: every headword a form can belong to."""

    def __init__(self, db_path: str):
        self.db = Shared(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)) \
            if morph_ready(db_path) else None
        self._cache: dict[str, list[tuple[str, str]]] = {}

    @property
    def available(self) -> bool:
        """Whether morph.db is there to look things up in."""
        return self.db is not None

    def analyses(self, form: str, loose: bool = False) -> list[tuple[str, str]]:
        """[(headword, Morpheus tag)] for a form. Accents are part of the word
        (κριτῶν is not Κρίτων), so they're ignored only for a form written
        without any (an enclitic like νυν) or when loose is set."""
        if self.db is None:
            return []
        k = match_key(form)
        ck = (k, loose)
        rows = self._cache.get(ck)
        if rows is None:
            rows = self.db.execute("SELECT lemma, tag FROM forms WHERE key=?", (k,)).fetchall()
            if not rows and (loose or not has_accent(k)):
                rows = self.db.execute("SELECT lemma, tag FROM forms WHERE bare=?", (bare(k),)).fetchall()
            self._cache[ck] = rows
        return rows

    def load(self, forms):
        """Read the analyses of many forms at once (a whole text's), which is quicker than
        one at a time as analyses() is asked for them."""
        if self.db is None:
            return
        keys = [k for k in {match_key(f) for f in forms} if (k, False) not in self._cache]
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            found: dict[str, list] = {}
            rows = self.db.execute(f"SELECT key, lemma, tag FROM forms WHERE key IN ({','.join('?' * len(chunk))})",
                                   chunk).fetchall()
            for key, lemma, tag in rows:
                found.setdefault(key, []).append((lemma, tag))
            for k in chunk:
                if k in found or has_accent(k):     # one written without accents is looked for without them
                    self._cache[(k, False)] = found.get(k, [])

    def headwords(self, form: str, loose: bool = True) -> list[tuple[str, str]]:
        """[(headword, part of speech)] in a stable order, one per headword."""
        out: dict[str, str] = {}
        for lemma, tag in self.analyses(form, loose):
            out.setdefault(lemma, MORPH_POS.get(tag[:1], ""))
        return list(out.items())


# ---------------------------------------------------------------- dictionary headwords

class Headwords:
    """Which headwords the dictionaries have, and which of them are names."""

    def __init__(self, lexicon_path: str):
        self.heads: dict[str, str] = {}             # key -> headword with a short definition
        self.entry_keys: set[str] = set()           # keys of every Middle Liddell / LSJ entry
        self.bare_heads: dict[str, set[str]] = defaultdict(set)
        self.name_keys: dict[str, str] = {}         # key -> name (every entry with this key is capitalised)
        self.capital_heads: dict[str, set[str]] = defaultdict(set)   # bare -> capitalised headwords
        self._namesakes: dict[str, list[str]] = {}  # key -> its capitalised headwords, where there's a small one too
        if not os.path.exists(lexicon_path):
            return
        db = sqlite3.connect(f"file:{lexicon_path}?mode=ro", uri=True)
        caps: dict[str, list] = defaultdict(lambda: [0, 0, ""])
        spelled: dict[str, list[str]] = defaultdict(list)
        for head, key, b in db.execute("SELECT head, key, bare FROM shortdefs ORDER BY rank DESC"):
            self.heads[key] = head
            self.bare_heads[b].add(head)
            spelled[key].append(head)
            caps[key][head[:1].isupper()] += 1
            caps[key][2] = caps[key][2] or head
        for head, key in db.execute("SELECT head, key FROM entries"):
            self.entry_keys.add(key)
            spelled[key].append(head)
            caps[key][head[:1].isupper()] += 1
            caps[key][2] = caps[key][2] or head
        self.name_keys = {k: h for k, (lower, upper, h) in caps.items() if upper and not lower}
        self._namesakes = {k: [h for h in heads if h[:1].istitle()] for k, heads in spelled.items()
                           if len({h[:1].istitle() for h in heads}) == 2}
        for h in self.name_keys.values():
            self.capital_heads[bare(h)].add(h)
        db.close()

    @property
    def available(self) -> bool:
        """Whether the dictionaries are built. Without them, nothing is known."""
        return bool(self.heads)

    def known(self, lemma: str) -> bool:
        """Whether any dictionary has this headword (accents count)."""
        k = match_key(lemma)
        return k in self.heads or k in self.entry_keys

    def is_name(self, lemma: str) -> bool:
        """Whether the dictionaries have this headword only with a capital."""
        return match_key(lemma) in self.name_keys

    def namesakes(self, lemma: str) -> list[str]:
        """The names that differ from this headword only by their capital: Μῆδος (a Mede), of μῆδος (a counsel)."""
        return self._namesakes.get(match_key(lemma), [])

    def name(self, lemma: str) -> str:
        """The dictionary's capitalised spelling of a name (σωκράτης -> Σωκράτης)."""
        return self.name_keys.get(match_key(lemma), lemma)


# ---------------------------------------------------------------- the repair step

class Resolver:
    """Repairs headwords that aren't in any dictionary. `lookup` is the
    treebank frequency table: form key -> (lemma, pos, frequency)."""

    def __init__(self, lexicon_path: str, morph_path: str, lookup: dict | None = None):
        self.words = Headwords(lexicon_path)
        self.morph = Morph(morph_path)
        self.lookup = lookup or {}
        self.lemma_freq: Counter = Counter()
        for lemma, _pos, freq in self.lookup.values():
            self.lemma_freq[match_key(lemma)] += freq or 0
        self.stats: Counter = Counter()
        self._cache: dict[tuple, tuple] = {}

    @property
    def available(self) -> bool:
        """Whether there are dictionaries to check headwords against."""
        return self.words.available

    # tokens ---------------------------------------------------------------
    def repair(self, toks: list[tuple], text: str) -> list[tuple]:
        """toks: [(start, end, form, lemma, pos, feats)] for one chunk of text.
        Puts back together what the tokenizer split (οὐδ + ’, κἀ + γὼ, ʼ + μοῦ),
        then checks every headword, and tells τις from τίς."""
        out = self._repair(toks, text)
        for i, (s, e, form, lemma, pos, feats) in enumerate(out):
            name = self.name_for(form, lemma, text[max(0, s - 4):s]) if pos not in SKIP_POS else None
            if name:
                self.stats["capital-name"] += 1
                out[i] = (s, e, form, name, "PROPN", feats)
        return settle(out, text)

    def name_for(self, form: str, lemma: str, before: str) -> str | None:
        """The name that a form of an ordinary headword is, if it is one. A capital means a name in these texts, so of
        what differs only by its capital it's that one: Μῆδοι are the Medes (Μῆδος), not counsels (μῆδος). Where a
        sentence begins (`before`: the letters before it), only if the form can't come from the other."""
        names = self.words.namesakes(lemma) if form[:1].istitle() else []
        if not names or lemma in names:
            return lemma if names else None
        can_be = {l for l, _ in self.morph.analyses(form)}
        if STARTS.search(before) and (not can_be or any(
                l[:1].islower() and match_key(l) == match_key(lemma) for l in can_be)):
            return None
        return next((n for n in names if n in can_be), names[0])

    def _repair(self, toks: list[tuple], text: str) -> list[tuple]:
        toks = [list(t) for t in toks]
        out: list[tuple] = []
        i, n = 0, len(toks)
        while i < n:
            s, e, form, lemma, pos, feats = toks[i]
            i += 1
            nxt = toks[i] if i < n else None
            if not form:
                continue
            # prodelision: ʼμοῦ is ἐμοῦ
            if form[0] in APOSTROPHES and len(form) > 1 and WORD_RE.fullmatch(form[1:]):
                w = form[1:]
                out.append((s + 1, e, w, *self.resolve(w, lemma, pos, feats, prodelided=True)))
                continue
            if form in APOSTROPHES:
                attached = bool(out) and out[-1][1] == s
                if not attached and nxt and nxt[0] == e and WORD_RE.fullmatch(nxt[2]):
                    s2, e2, w, l2, p2, f2 = nxt
                    i += 1
                    out.append((s2, e2, w, *self.resolve(w, l2, p2, f2, prodelided=True)))
                else:
                    out.append((s, e, form, lemma, pos, feats))
                continue
            if pos in SKIP_POS or not any(ch.isalpha() for ch in form):
                out.append((s, e, form, lemma, pos, feats))
                continue
            if WORD_RE.fullmatch(form) and form[-1] not in APOSTROPHES and nxt and nxt[0] == e:
                # crasis the tokenizer cut in two: κἀ + γὼ, τἆ + λλα
                if nxt[2][:1] not in APOSTROPHES and WORD_RE.fullmatch(form + nxt[2]):
                    whole = text[s:nxt[1]]
                    hit = self.resolve(whole, whole, "X", "", joined=True)
                    if hit is not None:
                        i += 1
                        out.append((s, nxt[1], whole, *hit))
                        continue
                # elision the tokenizer cut off: οὐδ + ’
                elif nxt[2][:1] in APOSTROPHES:
                    whole = text[s:e + 1]
                    hit = self.resolve(whole, lemma, pos, feats, merged=True)
                    if hit is not None:
                        out.append((s, e + 1, whole, *hit))
                        if len(nxt[2]) > 1:          # ’. : the rest is punctuation
                            toks[i] = [e + 1, nxt[1], nxt[2][1:], nxt[3], "PUNCT", ""]
                        else:
                            i += 1
                        continue
            if not WORD_RE.fullmatch(form):
                # punctuation inside a token (ἄνδρες,(δεῖ): each word on its own
                for m in WORD_RE.finditer(form):
                    w = m.group()
                    out.append((s + m.start(), s + m.end(), w, *self.resolve(w, w, "X", "")))
                continue
            out.append((s, e, form, *self.resolve(form, lemma, pos, feats)))
        return out

    def resolve(self, form: str, lemma: str, pos: str, feats: str, merged: bool = False,
                prodelided: bool = False, joined: bool = False):
        """-> (lemma, pos, feats) with the headword a dictionary has, where it can be found.
        merged: the lemmatizer saw this word without its apostrophe, so what it
        said about it is a guess; returns None if the apostrophe turns out not
        to be an elision (a closing quote, say). prodelided: ʼμοῦ for ἐμοῦ.
        joined: two tokens put back together; None if it isn't one word after all."""
        if pos in SKIP_POS or not self.available or not WORD_RE.fullmatch(form):
            return lemma, pos, feats
        key = (form, lemma, pos, feats, merged, prodelided, joined)
        if key in self._cache:
            self.stats["cached"] += 1
            return self._cache[key]
        if prodelided:
            full = nfc("ἐ" + form)
            hit, how = self._resolve(full, full, "X", "", False)
            if how == "unknown":
                hit, how = self._resolve(form, nfc(lemma or form), pos, feats, False)
            else:
                how = "prodelision"
        else:
            hit, how = self._resolve(form, nfc(lemma or form), pos, feats, merged)
            stem = bare(form.rstrip(APOSTROPHES))
            if how == "unknown" and (joined or (merged and stem[-1:] in VOWELS and stem[-1:] != "ι")):
                hit, how = None, "not-joined"     # a quote mark after a word, not an elision
        self._cache[key] = hit
        self.stats[how] += 1
        return hit

    def _resolve(self, form, lemma, pos, feats, merged):
        words = self.words
        cap = form[:1].istitle()                    # (isupper() says no to ᾍδης)
        fixed = FIXED.get(bare(form))
        if form[-1:] in APOSTROPHES:
            fixed = CUT_SHORT.get(bare(form), fixed)
        if fixed:
            return (fixed[0], fixed[1], ""), "fixed"
        if lemma == "εἵς" and bare(form) in ONE:
            return ("εἷς", pos, feats), "fixed"
        if pos == "PROPN" and not cap and self._is_word(lemma):     # (these texts write a name with a capital)
            pos, feats = self._pos_for(form, lemma)
        # 1. the lemmatizer's headword is in a dictionary
        trust = not merged or self._fits_elision(form, lemma)
        if trust and words.known(lemma) and pos == "X":
            pos, feats = self._pos_for(form, lemma)
        if trust and words.known(lemma) and pos != "X":
            if cap and words.is_name(lemma):
                return (words.name(lemma), "PROPN", feats), "name"
            return (lemma, pos, feats), "ok"
        # 2. the same word spelt differently: οὕτω(ς), accents
        if pos != "X" and not merged:
            for alt in self._spellings(lemma):
                if words.known(alt):
                    return (alt, pos, feats), "spelling"
        # 3. Morpheus
        pick = self._choose(form, lemma, pos, merged)
        if pick:
            new, tags = pick
            letters = {t[:1] for t in tags}
            if new[:1].isupper() or (cap and words.is_name(new)):
                return (words.name(new), "PROPN", ""), "morpheus-name"
            fits = pos in COMPATIBLE and letters & set(COMPATIBLE[pos])
            if fits and not merged:
                return (new, pos, feats), "morpheus"
            mpos = Counter(MORPH_POS.get(t[:1], "X") for t in tags).most_common(1)[0][0]
            return (new, mpos, shared_feats(tags)), "morpheus"
        # 4. capitalised and in no dictionary: a name
        if cap:
            name = lemma if lemma[:1].isupper() else lemma[:1].upper() + lemma[1:]
            return (name if bare(name)[:2] == bare(form)[:2] else form, "PROPN", ""), "capital"
        # 5. give up: the reader shows it as unrecognised
        if merged or pos == "X":
            return (form if merged else lemma, "X", ""), "unknown"
        return (lemma, pos, feats), "unknown"

    def _is_word(self, lemma: str) -> bool:
        """Whether a dictionary has this headword, and not only as a name."""
        return lemma[:1].islower() and self.words.known(lemma) and not self.words.is_name(lemma)

    def _fits_elision(self, form: str, lemma: str) -> bool:
        """Could this headword have been elided to this form? (ἄρ’: ἄρα yes; οὐδ’: "οὐδ" no)"""
        stem = bare(form.rstrip(APOSTROPHES))
        lb = bare(lemma)
        if stem and stem[-1] in DEASPIRATE:
            stem = stem[:-1] + DEASPIRATE[stem[-1]]
        return len(lb) > len(stem) and lb.startswith(stem)

    def _pos_for(self, form: str, lemma: str) -> tuple[str, str]:
        """A part of speech for a form the lemmatizer gave a headword but no part of speech."""
        an = self.morph.analyses(form)
        tags = [t for l, t in an if match_key(l) == match_key(lemma)] or [t for _, t in an]
        if tags:
            return Counter(MORPH_POS.get(t[:1], "X") for t in tags).most_common(1)[0][0], shared_feats(tags)
        tb = self.lookup.get(match_key(form))
        if tb and tb[1] and tb[1] not in SKIP_POS:
            return tb[1], ""
        return "X", ""

    def _spellings(self, lemma: str) -> list[str]:
        out = []
        if "(" in lemma:
            out += [re.sub(r"\(([^)]*)\)", r"\1", lemma), re.sub(r"\([^)]*\)", "", lemma)]
        stripped = re.sub(rf"[^{GREEK_LETTER}̀-ͯ{ELISION}]", "", lemma)
        if stripped and stripped != lemma:
            out.append(stripped)
        heads = self.words.bare_heads.get(bare(lemma))
        if heads and len(heads) == 1:
            out.append(next(iter(heads)))
        return [nfc(x) for x in out if x]

    def _choose(self, form, lemma, pos, merged):
        """The Morpheus headword for a form, when the evidence points to one."""
        elided = form[-1:] in APOSTROPHES
        cap = form[:1].istitle()
        by_lemma: dict[str, list[str]] = defaultdict(list)
        for l, tag in self.morph.analyses(form):
            by_lemma[l].append(tag)
        if elided and not by_lemma:
            return self._restore(form)
        if not by_lemma:
            return None
        cands = [l for l in by_lemma if self.words.known(l)] or list(by_lemma)
        if cap and pos in ("NOUN", "PROPN", "ADJ", "X"):
            # a capitalised word the lemmatizer took for a noun is a name unless
            # Morpheus knows a name it could be (Μέλητε is Meletus, not μέλω)
            cands = [l for l in cands if l[:1].isupper() or self.words.is_name(l)]
            if not cands:
                return None
        elif not cap:       # and one with a small letter isn't a name: οὐράνια, the things in heaven, not the Muse Οὐρανία
            # (but the dictionaries have some words only with a capital: ἀφροδίσιος)
            cands = [l for l in cands if self._is_word(l) or bare(l) == bare(lemma)] or cands
        if len(cands) == 1:
            return cands[0], by_lemma[cands[0]]
        # the lemmatizer's own guess, if Morpheus agrees it's possible
        lk, lb = match_key(lemma), bare(lemma)
        for same in (lambda l: match_key(l) == lk, lambda l: bare(l) == lb):
            hits = [l for l in cands if same(l)]
            if len(hits) == 1:
                return hits[0], by_lemma[hits[0]]
        if elided:
            # which full form is it? the vowel that makes the most common word
            return self._restore(form, cands) or self._by_frequency(cands, by_lemma)
        # the treebanks' usual headword for this spelling
        tb = self.lookup.get(match_key(form))
        if tb:
            for l in cands:
                if match_key(l) == match_key(tb[0]):
                    return l, by_lemma[l]
        # the only one that fits the part of speech (not for elided words: OdyCy
        # saw them without their apostrophe, so its part of speech is a guess)
        if pos in COMPATIBLE and not merged:
            fit = [l for l in cands if any(t[:1] in COMPATIBLE[pos] for t in by_lemma[l])]
            if len(fit) == 1:
                return fit[0], by_lemma[fit[0]]
        # the headword that shares most of the form's letters (εἴκοσιν: εἴκοσι, not ἔοικα)
        fb = bare(form)
        scored = sorted(((_prefix(fb, bare(l)), l) for l in cands), reverse=True)
        if scored[0][0] >= 4 and scored[0][0] > scored[1][0]:
            return scored[0][1], by_lemma[scored[0][1]]
        # a much more common word
        return self._by_frequency(cands, by_lemma)

    def _restore(self, form: str, among: list[str] | None = None):
        """Put back an elided vowel: ποτ’ -> ποτε (ποτέ), πάντ’ -> πάντα (πᾶς),
        ταῦθ’ -> ταῦτα (οὗτος). Of the forms Morpheus knows, take the one the
        treebanks have most often, and its headword."""
        stem = nfc(form.rstrip(APOSTROPHES))
        stems = [stem]
        if stem[-1:] in DEASPIRATE:
            stems.append(stem[:-1] + DEASPIRATE[stem[-1]])
        accented = has_accent(stem)
        best: dict[str, int] = {}
        tags: dict[str, list[str]] = defaultdict(list)
        for st in stems:
            for v in ELIDED_VOWELS:
                for full in ([st + v] if accented else [st + v, nfc(st + v + ACUTE)]):
                    an = self.morph.analyses(full)
                    if not an:
                        continue
                    tb = self.lookup.get(match_key(full))
                    freq = tb[2] if tb else 0
                    lemmas = {l for l, _ in an if self.words.known(l)} or {l for l, _ in an}
                    if among:
                        lemmas = {l for l in lemmas if l in among}
                    if tb and any(match_key(l) == match_key(tb[0]) for l in lemmas):
                        lemmas = {l for l in lemmas if match_key(l) == match_key(tb[0])}
                    for l in lemmas:
                        best[l] = max(best.get(l, 0), freq)
                        tags[l] += [t for x, t in an if x == l]
        if not best:
            return None
        ranked = sorted(best.items(), key=lambda kv: -kv[1])
        if len(ranked) == 1 or ranked[0][1] > ranked[1][1]:
            return ranked[0][0], tags[ranked[0][0]]
        top = [l for l, f in ranked if f == ranked[0][1]]
        return self._by_frequency(top, tags)

    def _by_frequency(self, cands: list[str], tags: dict):
        """A headword much more common than the others (αἰσθάνομαι, not ἀίσθω)."""
        freq = sorted(((self.lemma_freq[match_key(l)], l) for l in cands), reverse=True)
        if freq[0][0] >= 10 and freq[0][0] >= 3 * max(1, freq[1][0]):
            return freq[0][1], tags[freq[0][1]]
        return None
