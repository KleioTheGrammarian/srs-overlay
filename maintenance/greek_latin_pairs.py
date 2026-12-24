"""What the dictionaries say of Greek and Latin words that go together, for build_greek_latin.py.

Middle Liddell and LSJ give a Latin word for many a Greek one ("to surprise, catch, find, Lat. deprehendo"), and say where the
two have one origin ("cf. Lat. pater") and which words Greek took from Latin ("= Lat. titulus"). Lewis and Lewis & Short say
which words Latin took from Greek ("= φιλοσοφία")."""
from __future__ import annotations

import difflib
import re
import unicodedata
from collections import defaultdict
from typing import Iterator, NamedTuple

from scriptorium.forms.words import Forms
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.latin_morph import plain_head
from scriptorium.texts.dictionaries import Lexicon

GREEK = "\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f"
WORD = re.compile(rf"[{GREEK}]+(?:-[{GREEK}]+)*")
# how a Latin word is made out of a Greek one, near enough to tell whether it was
SOUNDS = (("ου", "u"), ("αι", "ae"), ("οι", "oe"), ("ει", "i"), ("φ", "ph"), ("θ", "th"), ("χ", "ch"), ("ψ", "ps"),
          ("γγ", "ng"),
          ("γκ", "nc"), ("γχ", "nch"), ("ξ", "x"), ("ζ", "z"))
LETTERS = str.maketrans("αβγδεηικλμνοπρστυωϝ", "abgdeeiclmnoprstyou")
ENDS = ((r"os$", "us"), (r"on$", "um"), (r"e$", "a"), (r"es$", "a"))
KIN = re.compile(r"(?:Skt\.|Sanscr|akin|cogn|[cC]f\.|[Rr]oot|same as|Lith\.|Germ\.|Goth\.|O ?E\.|OHG|\b[Ff]rom)[^;]{0,45}$")
MARKS = {"\u0300": "\u0301"}
A_WORD = 2                                              # letters: a shorter one is a stray
SAME = {"a": "ab", "abs": "ab", "e": "ex", "ec": "ex"}  # words that are another one, before some letters


class Said(NamedTuple):
    """That a dictionary puts a Greek and a Latin word together. how: "la<grc" (Latin took it from Greek), "grc<la", "kin" (of
    one origin) or "means" (the one is what the other is in that language). sense: the English it's said of, or "". entry: the
    number of the entry of a Latin dictionary that says so, as several words can have the same letters."""
    greek: str
    latin: str
    how: str
    by: str
    sense: str = ""
    alike: float = 0.0
    entry: int = 0


def latinized(greek: str) -> str:
    """How Latin would have written a Greek word, about: φιλοσοφία → philosophia."""
    d = unicodedata.normalize("NFD", greek.lower().replace("ς", "σ"))
    out = "".join(c for c in d if not unicodedata.combining(c))
    for a, b in SOUNDS:
        out = out.replace(a, b)
    out = out.translate(LETTERS)
    for a, b in ENDS:
        out = re.sub(a, b, out)
    return ("h" if "\u0314" in d[:4] else "") + out


def alike(greek: str, latin: str) -> float:
    """How like a Latin word is to a Greek one that has been written in Latin letters, from 0 to 1."""
    a, b = (re.sub("h|(?<=s)i(?=a$)", "", x) for x in (latinized(greek), bare(latin)))
    return difflib.SequenceMatcher(None, a, b).ratio()


class Heads:
    """Every headword of both languages, by its key, spelled as the smaller dictionary spells it."""

    def __init__(self, lex: Lexicon):
        self.lex = lex
        self.greek: dict[str, str] = {}
        self._bare: dict[str, set[str]] = defaultdict(set)
        for head, key, plain in lex.grc.db.execute("SELECT head, key, bare FROM entries ORDER BY dict = 'lsj', id"):
            head = head.rstrip("0123456789")
            if " " not in head:
                # (μελέτη, not the Muse)
                if key not in self.greek or self.greek[key][:1].isupper() and head[:1].islower():
                    self.greek[key] = head
                self._bare[plain].add(key)
        self.latin: dict[str, str] = {}
        for head, key in lex.la.db.execute("SELECT head, key FROM entries ORDER BY dict = 'ls', id"):
            head = nfc(plain_head(head).lstrip("†* "))
            if head[:1].isalpha() and " " not in head:
                if key not in self.latin or self.latin[key][:1].isupper() and head[:1].islower():
                    self.latin[key] = head
        for (head,) in lex.la.db.execute("SELECT head FROM core"):          # (furor, rage, before fūror, steal)
            self.latin[match_key(head)] = nfc(head)
        self._forms: dict[str, str | None] = {}

    def of_greek(self, word: str, new: bool = False) -> str | None:
        """The key of a Greek word as a dictionary writes it, or None. `new`: one that no dictionary has will do."""
        word = nfc(unicodedata.normalize("NFD", word.strip("-")).replace("\u0300", "\u0301"))
        key = match_key(word)
        if key in self.greek and self.greek[key][:1].isupper() == word[:1].isupper():
            return key
        same = [k for k in self._bare.get(bare(word), ()) if self.greek[k][:1].isupper() == word[:1].isupper()]
        if len(same) == 1:
            return same[0]
        if not new or len(word) < 3:
            return key if key in self.greek else None
        self.greek.setdefault(key, word)
        return key

    def of_latin(self, word: str) -> str | None:
        """The key of the headword that a Latin word is, or is a form of, or None."""
        if word not in self._forms:
            key = match_key(word.replace("-", ""))
            key = SAME.get(key, key)
            self._forms[word] = key if key in self.latin else next(
                (match_key(l) for l, _ in self.lex.la.morph.headwords(word) if match_key(l) in self.latin), None)
        return self._forms[word]


def _in_brackets(text: str) -> list[int]:
    """How deep in square brackets each letter of an entry is."""
    out, deep = [], 0
    for c in text:
        deep += c == "["
        out.append(deep)
        deep = max(0, deep - (c == "]"))
    return out


def _open(text: str) -> str:
    """What follows the last round bracket that hasn't been closed: "(Cf. Skt. pitár-, "."""
    deep = 0
    for k in range(len(text) - 1, max(-1, len(text) - 400), -1):
        deep += (text[k] == ")") - (text[k] == "(")
        if deep < 0:
            return text[k + 1:][:40]
    return ""


def greek_says(heads: Heads) -> Iterator[Said]:
    """What Middle Liddell and LSJ say."""
    lex = heads.lex
    for by in ("ml", "lsj"):
        for entry, head, key in lex.grc.db.execute("SELECT id, head, key FROM entries WHERE dict=?", (by,)).fetchall():
            runs = lex.grc.runs(entry)
            if key not in heads.greek or not any("Lat" in t for t, _ in runs):
                continue
            text = "".join(t for t, _ in runs)
            deep, at, last, greek_before = _in_brackets(text), 0, "", False
            for n, (t, style) in enumerate(runs):
                for m in re.finditer(r"\bLat\.\s*", t):
                    rest = t[m.end():]
                    k = n + 1
                    while not rest.strip() and k < len(runs) and k < n + 3:     # LSJ has a sense's letter in between
                        rest = "" if runs[k][1] == "n" else runs[k][0]
                        k += 1
                    before = text[:at + m.start()]
                    line = before[before.rfind("\n") + 1:]
                    # said of a phrase, or of another word than the one the entry's for
                    phrase = greek_before and not t[:m.start()].strip(" ,=:;()") or bool(
                        re.search(rf"[{GREEK}]\W*$", line)) and match_key(WORD.findall(line)[-1]) != key
                    words = re.match(r"([^\W\d_]+(?:-[^\W\d_]+)*)((?: or [^\W\d_]+)*)(?=\s*(?:[,;.:()\[\]]|$| or | and |=))", rest.strip())
                    if not words:
                        continue
                    origin = deep[at + m.start()] or by == "lsj" and (KIN.search(before) or KIN.search(_open(before)))
                    for w in [words[1], *re.findall(r" or (\S+)", words[2])]:
                        latin = heads.of_latin(w)
                        if latin is None or len(w) < A_WORD:
                            break
                        near = alike(head, heads.latin[latin])
                        if origin:
                            yield Said(key, latin, "kin", by, "", near)
                            break
                        if phrase:
                            break
                        taken = by == "lsj" and near >= .6 and len(line) < 45
                        yield Said(key, latin, "grc<la" if taken else "means", by, "" if taken else tidy(last), near)
                at += len(t)
                if style in ("tr", "n"):
                    last = t if style == "tr" else ""
                if t.strip(" ,;:.()"):
                    greek_before = style == "g"


def tidy(sense: str) -> str:
    """An English meaning as a dictionary has it, without what's round it."""
    its = re.sub(r"\s+", " ", sense).strip(" ,;:.()").replace("oneʼs", "one's")
    return "" if re.search(r"[\[\]*\d]", its) else its


def latin_says(heads: Heads) -> Iterator[Said]:
    """What Lewis and Lewis & Short say."""
    lex = heads.lex
    for by in ("lewis", "ls"):
        for entry, head, key in lex.la.db.execute("SELECT id, head, key FROM entries WHERE dict=?", (by,)).fetchall():
            if key not in heads.latin:
                continue
            runs = lex.la.runs(entry)
            text = "".join(t for t, _ in runs)
            first = re.search(r"\s(?:I|A)\.\s", text)
            top = first.start() if first and by == "ls" else 60 if by == "lewis" else 200      # before its first meaning
            at, last = 0, ""
            for t, style in runs:
                if style == "g":
                    before = text[max(0, at - 45):at]
                    origin = "[" in before and "]" not in before.rsplit("[", 1)[1] or bool(re.search(
                        r"(?:\bGr\.|\bcf\.?:?|root|kindr|akin|Sanscr|cognate|\bv\.|whence|from the)\s*[^=]{0,25}$", before))
                    same = bool(re.search(r"=\s*$", before))
                    for part in re.split(r"[,;]\s*", t)[:3]:
                        words = [w for w in WORD.findall(part) if match_key(w) not in ARTICLES]
                        if len(words) != 1 or not (part.strip(" ()").startswith(words[0]) or at < 60):
                            break                           # (a phrase)
                        up = at <= top
                        near = alike(words[0], head)
                        taken = up and near >= .58 and (same or by == "lewis" and not origin)
                        greek = heads.of_greek(words[0], new=taken)
                        if greek is None:
                            break
                        if taken:
                            yield Said(greek, key, "la<grc", by, "", near, entry)
                            break                           # (the rest are its other forms)
                        if up and origin and not same:
                            yield Said(greek, key, "kin", by, "", near, entry)
                            break
                        if same and up or same and last == "tr" and re.search(r"[a-z)],? =\s*$", before) or by == "lewis" and (
                                up or last == "tr") and not origin:
                            yield Said(greek, key, "means", by, "" if up else tidy(sense), near, entry)
                at += len(t)
                if t.strip(" ,;:.()="):
                    last = style
                    if style == "tr":
                        sense = t


ARTICLES = {match_key(w) for w in "ὁ ἡ τό τά οἱ αἱ".split()}


def all_said(lex: Lexicon) -> tuple[Heads, list[Said]]:
    """Every headword, and everything the four dictionaries say of a Greek and a Latin word that go together, all but where
    one of them can't be what the other is: a noun and a verb."""
    heads = Heads(lex)
    forms = Forms(lex)
    kinds: dict[tuple[str, str], set[str]] = {}

    def kind(lang: str, word: str) -> set[str]:
        if (lang, word) not in kinds:
            kinds[lang, word] = forms.letters(lang, word) - {"p"} if forms.available(lang) else set()
        return kinds[lang, word]
    out = []
    for its in (*greek_says(heads), *latin_says(heads)):
        a, b = kind("grc", heads.greek[its.greek]), kind("la", heads.latin[its.latin])
        if its.how != "means" or not a or not b or a & b:
            out.append(its)
    return heads, list(dict.fromkeys(out))
