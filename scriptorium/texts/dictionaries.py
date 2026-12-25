"""The dictionaries (lexicon.db for Greek, latin.db for Latin, built by tools/build_lexicon.py and build_latin.py),
and the table of Greek forms (morph.db): looking words up."""
from __future__ import annotations

import contextlib
import json
import os
import re
import sqlite3
import zlib
from functools import cached_property

from scriptorium.lang import grade
from scriptorium.lang.greek import LETTER, beta_to_unicode, nfc
from scriptorium.lang.languages import bare, lang_of, match_key
from scriptorium.lang.latin import tidy_card
from scriptorium.lang.lemmafix import Morph

LATIN_ID_BASE = 10_000_000      # Latin dictionary entries are numbered from here (latin.db)

# Lewis's Greek is in Beta Code, but with th for θ, and so for τη too: tha/lamos, but krath/r. It's θ before another vowel
# than an accented η, and before λ μ ν ρ, all but in these
LEWIS_THETA = re.compile(r"th(?=[aeiouwhlmnr])")
LEWIS_ETA = ("a)rthri/a", "au)sthro/s", "triethri")
LEWIS_MISPRINTS = {"graiko/stas<*>s": "graiko/stasis", "gu/ysos": "gu/yos", "pa/thh": "fa/th", "a)lw/thc": "a)lw/phc",
                   "o)/stresn": "o)/streon", "filulogi/a": "filologi/a", "do/gos": "do/los", "mustogwgo/s": "mustagwgo/s",
                   "koto/rthwma": "kato/rqwma", "kerkopi/thkos": "kerkopi/thhkos"}
# What a latin.db built before 2.0.0 has without its ȳ, which Lewis's file writes in a way the tool didn't know: aslum
LOST_Y = ("Abȳdēnus Amphrȳsius Amphrȳsos Amphrȳsus Amȳclae Amȳclaeus apodȳtērium asȳlum bombȳcinus bombȳx chrȳsolithos "
          "chrȳsophrȳs collȳrium conchȳlium conchȳliātus Cōcȳtus cōlȳphia cōrȳtos cȳclas cȳclicus cȳgnus depȳgis Dionȳsia "
          "enthȳmēma grȳpis grȳps gōrȳtos gȳrus Harpȳia Hȳmēn mȳtilus mȳtulus orȳza papȳrifer papȳrus peristȳlum phȳ "
          "phȳlarchus psȳchomantīum pȳga pȳgargus pȳramis Pȳrēnaeus Pȳthagoricus Pȳthagorēus Pȳthia Pȳthicus Pȳthius "
          "pȳtisma pȳtīsō sandȳx sȳcophanta Thȳas Thȳias thȳius tȳrotarīchos").split()


def lewis_greek(text: str) -> str:
    """The Greek in Lewis's dictionary, out of the Beta Code its file has it in: 'filosofi/a' → φιλοσοφία. Greek letters
    stay as they are."""
    if LETTER.search(text) or not re.search("[A-Za-z]", text):
        return text
    text = LEWIS_MISPRINTS.get(text.strip(), text)
    return beta_to_unicode(text if text.startswith(LEWIS_ETA) else LEWIS_THETA.sub("q", text))


class Dictionaries:
    """One language's dictionaries: for Greek Middle Liddell, LSJ and short definitions. Another language's are a
    class like this one that says what's different."""
    LANG = "grc"
    FILE = "lexicon.db"
    DICTS = {"ml": "Middle Liddell", "lsj": "LSJ"}
    SMALL, BIG = "ml", "lsj"            # the one opened first, and the full one
    LOOKED_UP_IN = "lsj"                # the one a word clicked elsewhere is looked up in, if none is open
    FORMS_FROM = "lsj"                  # the one a headword's endings and article are taken from (lsj_forms)
    MORPH_NAME = "Morpheus"             # who says what a form can come from
    FIRST_ID = 0                        # its entries are numbered from here, so a number says which language it's in

    def __init__(self, path: str, morph_path: str | None = None):
        self.path = path
        self.db = sqlite3.connect(path, timeout=15) if os.path.exists(path) else None
        self._short: dict[str, str | None] = {}
        self._names: dict[str, str] = {}
        self._known: dict[str, bool] = {}          # headword as written -> in a dictionary?
        self._keys: set[str] | None = None         # every dictionary key, loaded once
        self.morph_path = morph_path or os.path.join(os.path.dirname(path), "morph.db")
        self._morph: Morph | None = None
        self._core: set[str] | None = None

    def reopened(self) -> "Dictionaries":
        """The same dictionaries, opened again: they've been built since."""
        return type(self)(self.path, self.morph_path)

    @property
    def available(self) -> bool:
        """Whether the dictionaries have been built."""
        return self.db is not None

    def core(self) -> set[str]:
        """Keys of the core vocabulary (Wilfred Major's list), which grades are measured against."""
        if self._core is None:
            self._core = grade.core_keys(self.db)
        return self._core

    def _rows(self, sql_where: str, word: str, extra: str = "", args=()):
        k = match_key(word)
        rows = self.db.execute(f"SELECT {sql_where} WHERE key=? {extra}", (k, *args)).fetchall()
        if not rows:
            rows = self.db.execute(f"SELECT {sql_where} WHERE bare=? {extra}", (bare(word), *args)).fetchall()
        return rows

    def short(self, lemma: str) -> str | None:
        """A short gloss ('say, speak') for flashcards and hover text."""
        if self.db is None:
            return None
        if lemma not in self._short:
            rows = self._rows("gloss, head FROM shortdefs", lemma, "ORDER BY rank")
            same = [r for r in rows if r[1][:1].istitle() == lemma[:1].istitle()]
            if not same and lemma[:1].istitle() and self.name_of(lemma):
                rows = []                       # (Μῆδος, a Mede: the short ones only have μῆδος, a counsel)
            self._short[lemma] = (same or rows)[0][0] if rows else None
        return self._short[lemma]

    def name_of(self, lemma: str) -> str:
        """The headword that differs from this one only by its capital, or is this one, with a capital: Μῆδος (a Mede) for
        μῆδος (a counsel). Or nothing."""
        if self.db is None:
            return ""
        if lemma not in self._names:
            heads = [h for table in ("shortdefs", "entries") for h, in self.db.execute(
                f"SELECT head FROM {table} WHERE key=?", (match_key(lemma),)) if h[:1].istitle()]
            self._names[lemma] = heads[0] if heads else ""
        return self._names[lemma]

    def is_headword(self, word: str) -> bool:
        """A main headword with a short definition of its own (exact spelling)."""
        return self.db is not None and self.db.execute(
            "SELECT 1 FROM shortdefs WHERE key=? LIMIT 1", (match_key(word),)).fetchone() is not None

    def known(self, lemma: str) -> bool:
        """Is this headword in Middle Liddell, LSJ or the short definitions?
        (True when there are no dictionaries to check against.)"""
        if self.db is None:
            return True
        hit = self._known.get(lemma)
        if hit is None:
            if self._keys is None:      # one pass over the key indexes beats a query per word
                keys = {r[0] for r in self.db.execute("SELECT key FROM shortdefs")}
                keys.update(r[0] for r in self.db.execute("SELECT key FROM entries"))
                self._keys = keys
            hit = self._known[lemma] = match_key(lemma) in self._keys
        return hit

    def _new_morph(self):
        return Morph(self.morph_path)

    @property
    def morph(self) -> Morph:
        """The table of word forms, opened when it's first needed, and looked for again if it wasn't built
        then."""
        if self._morph is None or (not self._morph.available and os.path.exists(self.morph_path)):
            self._morph = self._new_morph()
        return self._morph

    def candidates(self, form: str) -> list[tuple[str, str, str]]:
        """[(headword, part of speech, gloss)] that Morpheus says a form can come from."""
        out = []
        for lemma, pos in self.morph.headwords(form):
            out.append((lemma, pos, self.gloss(lemma) if self.db is not None else ""))
        out.sort(key=lambda c: (not self.known(c[0]), c[0][:1].isupper()))
        return out

    def entries(self, word: str, dict_name: str | None = None) -> list[dict]:
        """The entries for a word, in one dictionary or all of them, without their text (see runs). If none is
        spelled just so, those that differ only in accents."""
        if self.db is None:
            return []
        extra, args = ("AND dict=? ORDER BY hom, id", (dict_name,)) if dict_name else ("ORDER BY hom, id", ())
        cols = ["id", "dict", "head", "hom", "forms", "gloss"]
        its = [dict(zip(cols, r)) for r in self._rows(f"{', '.join(cols)} FROM entries", word, extra, args)]
        return sorted(its, key=lambda e: e["head"][:1].istitle() != word[:1].istitle())     # (Φοῖνιξ before φοῖνιξ, or after)

    def runs(self, entry_id: int) -> list[list[str]]:
        """An entry's text as [text, style] pairs, for drawing."""
        row = self.db.execute("SELECT runs FROM entries WHERE id=?", (entry_id,)).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else []

    def gloss(self, lemma: str) -> str:
        """Best one-line gloss: short definition, else Middle Liddell, else LSJ."""
        g = self.short(lemma)
        if g:
            return g
        its = self.entries(lemma)
        if lemma[:1].istitle() and self.name_of(lemma):     # (Ῥώμη, Rome, isn't ῥώμη, strength)
            its = [e for e in its if e["head"][:1].istitle()]
        for d in self.DICTS:
            for e in its:
                if e["dict"] == d and e["gloss"] and not e["gloss"].startswith("see "):
                    return e["gloss"]
        return next((e["gloss"] for e in its if e["gloss"]), "")

    def lsj_forms(self, lemma: str) -> tuple[list[str], str]:
        """(endings, article) from LSJ: (['οῦ'], 'ὁ') for ἀγρός, (['ή', 'όν'], '') for ἀγαθός.
        For Latin, from Lewis: (['rēgis'], 'm') for rēx."""
        for e in self.entries(lemma, self.FORMS_FROM):
            if e["forms"]:
                ends, _, art = e["forms"].partition("|")
                return [x.strip() for x in ends.split(",") if x.strip()], art.strip()
        return [], ""

    def search(self, text: str, limit: int = 30) -> list[str]:
        """Headwords starting with text (accents ignored)."""
        if self.db is None or not text.strip():
            return []
        b = bare(nfc(text.strip()))
        rows = self.db.execute("SELECT DISTINCT head FROM entries WHERE bare >= ? AND bare < ? "
                               "ORDER BY bare, head LIMIT ?", (b, b + "￿", limit)).fetchall()
        return [r[0] for r in rows]


class LatinDictionaries(Dictionaries):
    """Lewis, Lewis & Short, short definitions and Whitaker's word forms (latin.db)."""
    LANG = "la"
    FILE = "latin.db"
    DICTS = {"lewis": "Lewis", "ls": "Lewis & Short"}
    SMALL, BIG = "lewis", "ls"
    LOOKED_UP_IN = FORMS_FROM = "lewis"
    MORPH_NAME = "Whitaker's Words"
    FIRST_ID = LATIN_ID_BASE

    def __init__(self, path: str, morph_path: str | None = None):
        super().__init__(path, morph_path=path)         # the forms are in the same file

    def runs(self, entry_id):
        """An entry's text as [text, style] pairs. Lewis's Greek is in Beta Code in the dictionaries built before 2.0.0."""
        return [[lewis_greek(text) if style == "g" else text, style] for text, style in super().runs(entry_id)]

    def mend(self) -> int:
        """Put back the ȳ that a latin.db built before 2.0.0 leaves out of some sixty of Lewis's headwords, so that they can
        be found (aslum → asȳlum), and say how many. It's done once."""
        if self.db is None or not self.db.execute("SELECT 1 FROM entries WHERE key='pthia' AND dict='lewis'").fetchone():
            return 0
        lost = {nfc(w).replace("ȳ", ""): w for w in LOST_Y}
        n = 0
        with contextlib.closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            for entry, head, runs in db.execute(f"SELECT id, head, runs FROM entries WHERE dict='lewis' AND head IN "
                                                f"({','.join('?' * len(lost))})", list(lost)).fetchall():
                right = lost[head]
                its = [[re.sub(r"\w+", lambda m: lost.get(m[0], m[0]), t) if s == "h" else t, s]
                       for t, s in json.loads(zlib.decompress(runs))]
                db.execute("UPDATE entries SET head=?, key=?, bare=?, runs=? WHERE id=?", (
                    right, match_key(right), bare(right), zlib.compress(json.dumps(its, ensure_ascii=False).encode(), 6),
                    entry))
                db.execute("UPDATE shortdefs SET head=?, key=?, bare=? WHERE key=? AND src='Lewis'",
                           (right, match_key(right), bare(right), match_key(head)))
                n += 1
        return n

    def _new_morph(self):
        from scriptorium.lang.latin_morph import LatinMorph
        return LatinMorph(self.path)

    def card_front(self, lemma: str) -> str:
        """A Latin card's front: the dictionary form ('rēx, rēgis, m.', 'amō, -āre',
        'bonus, -a, -um'), from the core list, else from Lewis."""
        k = match_key(lemma)
        row = self.db.execute("SELECT card FROM core WHERE key=?", (k,)).fetchone() if self.db else None
        if row and row[0]:
            return tidy_card(row[0])
        ends, gen = self.lsj_forms(lemma)
        head = next((e["head"] for e in self.entries(lemma, self.SMALL) if match_key(e["head"]) == k), lemma)
        if not ends:
            return head
        out = f"{head}, {', '.join(ends)}"
        return f"{out}, {gen}." if gen in ("m", "f", "n") else out

    @property
    def morph(self):
        """Whitaker's word forms, which are in latin.db with the dictionaries. Opened when they're first
        needed."""
        if self._morph is None or (not self._morph.available and os.path.exists(self.path)):
            self._morph = self._new_morph()
        return self._morph


KINDS = {d.LANG: d for d in (Dictionaries, LatinDictionaries)}


class _Morphs:
    """Each word to its own language's table of forms: Greek ones to Morpheus, Latin ones to Whitaker's Words."""

    def __init__(self, lex: "Lexicon"):
        self.lex = lex

    @property
    def available(self) -> bool:
        return self.lex.grc.morph.available

    def analyses(self, form: str, loose: bool = False):
        return self.lex.of(form).morph.analyses(form, loose)

    def headwords(self, form: str, loose: bool = True):
        return self.lex.of(form).morph.headwords(form, loose)


class Lexicon:
    """The dictionaries of every language. Each call goes to the language of the
    word it's given (Greek letters: Middle Liddell and LSJ; Latin letters: Lewis
    and Lewis & Short); calls that name a dictionary go to that one's language."""

    def __init__(self, path: str):
        """path: lexicon.db, the Greek one. The others are looked for next to it."""
        self.path = path
        self.parts: dict[str, Dictionaries] = {
            lang: kind(os.path.join(os.path.dirname(path), kind.FILE)) for lang, kind in KINDS.items()}
        self._morphs = _Morphs(self)

    @cached_property
    def across(self) -> dict:
        """The dictionaries from one language to the other, by the language of their headwords (texts/across.py). They're not
        among the rest, which all say things in English."""
        from scriptorium.texts.across import SIDES, Across, AcrossDictionary
        file = Across()
        return {lang: AcrossDictionary(file, lang) for lang in SIDES}

    # which dictionaries -------------------------------------------------
    def part(self, lang: str) -> Dictionaries:
        """The dictionaries of a language, by its code. One there's no such code for gets the Greek ones."""
        return self.parts.get(lang, self.grc)

    def of(self, word: str) -> Dictionaries:
        """The dictionaries of the language a word is in, told by its letters."""
        return self.parts[lang_of(word or "")]

    def for_dict(self, dict_name: str) -> Dictionaries:
        """The language's dictionaries that a dictionary, such as "lsj", is one of."""
        return next((p for p in (*self.parts.values(), *self.across.values()) if dict_name in p.DICTS), self.grc)

    @property
    def names(self) -> dict[str, str]:
        """{short name: name} of every dictionary there is, with those from one language to the other."""
        return self.DICTS | {d: name for p in self.across.values() for d, name in p.DICTS.items()}

    @property
    def DICTS(self) -> dict[str, str]:
        """{short name: name} of every dictionary in every language."""
        return {d: name for p in self.parts.values() for d, name in p.DICTS.items()}

    def dicts(self, lang: str) -> dict[str, str]:
        """{short name: name} of one language's dictionaries."""
        return self.part(lang).DICTS

    @property
    def available(self) -> bool:
        """Whether the Greek dictionaries have been built. For another language, see available_for()."""
        return self.grc.available

    def available_for(self, lang: str) -> bool:
        """Whether a language's dictionaries have been built."""
        return self.part(lang).available

    @property
    def db(self):
        """The Greek dictionaries' database, or None. For another language, see part()."""
        return self.grc.db

    @property
    def grc(self) -> Dictionaries:
        """The Greek dictionaries."""
        return self.parts["grc"]

    @property
    def la(self) -> LatinDictionaries:
        """The Latin dictionaries."""
        return self.parts["la"]

    def reload(self, lang: str):
        """A language's dictionaries were just built: open them."""
        self.parts[lang] = self.part(lang).reopened()

    # words ------------------------------------------------------------------
    def core(self, lang: str = "grc") -> set[str]:
        """Keys of a language's core vocabulary, which grades are measured against."""
        return self.part(lang).core()

    def short(self, lemma: str) -> str | None:
        """A short gloss ('say, speak') for flashcards and hover text, or None."""
        return self.of(lemma).short(lemma)

    def name_of(self, lemma: str) -> str:
        """The headword that differs from this one by its capital at most, and has one; or nothing."""
        return self.of(lemma).name_of(lemma)

    def is_headword(self, word: str) -> bool:
        """Whether the word, spelled just so, is a main headword with a short definition of its own."""
        return self.of(word).is_headword(word)

    def known(self, lemma: str) -> bool:
        """Whether the word's language has this headword in any of its dictionaries. True when there are none
        to check against."""
        return self.of(lemma).known(lemma)

    @property
    def morph(self) -> _Morphs:
        """The tables of word forms, for a word in any language."""
        return self._morphs

    def candidates(self, form: str):
        """[(headword, part of speech, gloss)] that a form can come from."""
        return self.of(form).candidates(form)

    def entries(self, word: str, dict_name: str | None = None) -> list[dict]:
        """The entries for a word, in the dictionary named or in all those of its language, without their text
        (see runs)."""
        return (self.for_dict(dict_name) if dict_name else self.of(word)).entries(word, dict_name)

    def runs(self, entry_id: int) -> list[list[str]]:
        """An entry's text as [text, style] pairs. Its number says which language it's in, as each language's
        start from a number of their own."""
        return max((p for p in (*self.parts.values(), *self.across.values()) if p.FIRST_ID <= entry_id),
                   key=lambda p: p.FIRST_ID).runs(entry_id)

    def gloss(self, lemma: str) -> str:
        """The best one-line meaning there is for a headword."""
        return self.of(lemma).gloss(lemma)

    def lsj_forms(self, lemma: str):
        """A headword's endings, and its article or gender: (['οῦ'], 'ὁ') for ἀγρός, (['rēgis'], 'm') for rēx."""
        return self.of(lemma).lsj_forms(lemma)

    def search(self, text: str, limit: int = 30, lang: str | None = None) -> list[str]:
        """Headwords that start with this text, accents ignored, in the language named or else the one its
        letters are in."""
        return (self.part(lang) if lang else self.of(text)).search(text, limit)
