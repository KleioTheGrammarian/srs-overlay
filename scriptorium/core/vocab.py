"""Which dictionary word each card teaches, how well you know each word, and
how much of a text's vocabulary that covers.

Cards in Latin letters are Latin cards: the word is the Latin headword on the
front (or on the back, when the front is English). One about something else, in
English, may have a word that is Latin too (radius, virus): it counts only if the
card, or the deck it's in, looks like Latin.

A card that's turned off, or in a deck that is, and that you've never studied
doesn't count. Its words are ones you don't know, and nothing brings them up.

A *word* here is one of:
  'L:λύω'          a headword: every form of λύω counts as this word
  'F:εἰμί|εστι'    a form counted on its own (ἐστί, ἐστίν), so knowing εἰμί
                   doesn't mean you know ἐστί, and the other way round

Forms counted on their own: a few defaults (ἐστί(ν), εἰσί(ν), ἦν), any card
whose front is an irregular form (ἐστί, ἦλθον: little of the headword left
in it), and whatever you switch in the reader.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from scriptorium.core.look import pick, setting
from scriptorium.lang import latin
from scriptorium.lang.greek import GREEK_LETTER, headword_from_card
from scriptorium.lang.languages import LANGUAGES, bare, lang_of, lang_of_urn, match_key
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import NOT_WORDS, Library
from scriptorium.texts.other_headwords import taught_too, the_list
from scriptorium.texts.parsed import Fixes, Parsed
from scriptorium.texts.principal_parts import principal_parts

WORDS_VERSION = "5"     # bump when card_word or about_latin changes, so the cards' words are worked out again
LEVEL_NAMES = ["Not in your cards", "New / learning", "Young", "Growing", "Known"]
LEVEL_HINTS = ["", "new, or being learned", "next review under a week away",
               "1-3 weeks", "3 weeks or more"]
# the usual colours, for the dark theme and the light one (tests/test_look.py holds both to being readable and
# told apart, by those too who can't tell red from green); None: plain text
LEVEL_COLORS = [pick("#A792FF", "#6D4AE0"), pick("#EE7D45", "#8F2A00"), pick("#EFC94C", "#7C6900"),
                pick("#5FD0C5", "#00737E"), None]
# and by the case a word is in, when the reader colours by that
CASE_COLORS = {"Nom": pick("#5BA7F7", "#1565C0"), "Gen": pick("#F08A4B", "#B04A0C"),
               "Dat": pick("#7BC96F", "#2E7A32"), "Acc": pick("#E8627A", "#C02048"),
               "Voc": pick("#B58CFF", "#7B3FD6"), "Abl": pick("#3FC1B0", "#00766A"),
               "Loc": pick("#E6C84F", "#806300")}
# and by part of speech (parses.WORD_CLASSES): the names a shade of the nouns' blue, the pronouns between the two
# and violet, the article grey (a Greek page has one word in eight that's an article)
POS_COLORS = {"NOUN": pick("#5BA7F7", "#1565C0"), "PROPN": pick("#9CCBFF", "#0C3C78"),
              "PRON": pick("#8E9BFF", "#4A4FD0"), "ADJ": pick("#7BC96F", "#2E7A32"),
              "DET": pick("#9AA3B5", "#646C7C"), "NUM": pick("#3FC1B0", "#00766A"),
              "VERB": pick("#E8627A", "#C02048"), "ADV": pick("#F08A4B", "#B04A0C"),
              "ADP": pick("#E6C84F", "#806300"), "CONJ": pick("#B58CFF", "#8338C8"),
              "PART": pick("#E58FD0", "#AC2F8C"), "INTJ": pick("#C9A27E", "#7A5230")}
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")


def level_colors(store) -> list[str | None]:
    """The colours words are shown in, by level: yours (Settings → Reader colours,
    a JSON list with "" for the usual one) or the usual ones. None: plain text."""
    try:
        mine = json.loads(store.setting(setting("level_colors")) or "[]")
    except ValueError:
        mine = []
    mine = mine if isinstance(mine, list) else []
    return [c if i < len(mine) and isinstance(c := mine[i], str) and HEX_COLOR.fullmatch(c) else usual
            for i, usual in enumerate(LEVEL_COLORS)]


def _chosen(store, name: str, usual: dict[str, str]) -> dict[str, str]:
    """The colours of your own in a setting (this theme's: look.setting) that keeps them as JSON
    ({"Gen": "#F08A4B"}), of the things `usual` has a colour for."""
    try:
        mine = json.loads(store.setting(setting(name)) or "{}")
    except ValueError:
        mine = {}
    mine = mine if isinstance(mine, dict) else {}
    return {c: mine[c] for c in usual if isinstance(mine.get(c), str) and HEX_COLOR.fullmatch(mine[c])}


def my_case_colors(store) -> dict[str, str]:
    """The cases you chose a colour of your own for (Settings → Case colours): {"Gen": "#F08A4B"}."""
    return _chosen(store, "case_colors", CASE_COLORS)


def case_colors(store) -> dict[str, str]:
    """The colours words are shown in, by case: yours, or the usual ones."""
    return CASE_COLORS | my_case_colors(store)


def my_pos_colors(store) -> dict[str, str]:
    """The parts of speech you chose a colour of your own for (Settings → Part-of-speech colours): {"VERB":
    "#E8627A"}."""
    return _chosen(store, "pos_colors", POS_COLORS)


def pos_colors(store) -> dict[str, str]:
    """The colours words are shown in, by part of speech: yours, or the usual ones."""
    return POS_COLORS | my_pos_colors(store)


CLAUSE_VERB = pick("#FFB86B", "#A14A00")      # a clause's verb, where a sentence is taken apart
KNOWN_FROM = 2      # levels counted as "known" in the library percentages
TARGETS = (90, 95, 98)      # how much of a text the pre-read window offers to have in your cards, in %

DEFAULT_SPLITS = {(match_key("εἰμί"), f) for f in ("εστι", "εισι", "ην")}
# Preverbs (accents and breathings off): πάρεστι is compared with πάρειμι
# without the παρ-, so it splits off just like ἐστί from εἰμί.
PREVERBS = sorted(["αμφι", "αμφ", "αντι", "αντ", "ανα", "αν", "απο", "απ", "αφ", "δια", "δι", "εισ",
                   "εκ", "εξ", "εν", "εμ", "εγ", "επι", "επ", "εφ", "κατα", "κατ", "καθ", "μετα", "μετ",
                   "μεθ", "παρα", "παρ", "περι", "προσ", "προ", "συν", "συμ", "συλ", "συγ", "συσ", "υπερ",
                   "υπο", "υπ", "υφ"], key=len, reverse=True)
ARTICLE = {"Masc": "ὁ", "Fem": "ἡ", "Neut": "τό"}
_GREEK = re.compile(f"[{GREEK_LETTER}]")
_ONE_GREEK_WORD = re.compile(f"[{GREEK_LETTER}\u0300-\u036f]+")


def lemma_unit(key: str) -> str:
    """The name of a word that's a whole headword, from the headword's key (see the top of this file)."""
    return "L:" + key


def form_unit(key: str, form_bare: str) -> str:
    """The name of a word that's one form counted on its own, from its headword's key and the form as
    norm_form() has it."""
    return f"F:{key}|{form_bare}"


def parse_unit(unit: str) -> tuple[str, str | None]:
    """'L:λύω' -> ('λύω', None);  'F:εἰμί|εστι' -> ('εἰμί', 'εστι')"""
    if unit.startswith("F:"):
        k, _, f = unit[2:].partition("|")
        return k, f
    return unit[2:], None


def norm_form(form: str) -> str:
    """Bare form with movable ν dropped, so ἐστί and ἐστίν are one word."""
    b = bare(form)
    if len(b) >= 4 and b[-2:] in ("ιν", "εν"):
        return b[:-1]
    return b


def strip_preverb(form_bare: str, lemma_bare: str) -> tuple[str, str]:
    """A form and its headword without the preverb they share, if enough is left of both: (παρεστι, παρειμι)
    becomes (εστι, ειμι)."""
    for pv in PREVERBS:
        if (form_bare.startswith(pv) and lemma_bare.startswith(pv)
                and len(form_bare) - len(pv) >= 2 and len(lemma_bare) - len(pv) >= 3):
            return form_bare[len(pv):], lemma_bare[len(pv):]
    return form_bare, lemma_bare


def spelling_variant(a: str, b: str) -> bool:
    """Nearly the same letters (νουσ / νοοσ): at most a third of them differ."""
    a, b = strip_preverb(a, b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= len(b) / 3


def should_split(form_bare: str, lemma_bare: str) -> bool:
    """True when a form keeps too little of its headword to be recognised from
    it: ἐστί/εἰμί, πάρεστι/πάρειμι, ἦλθον/ἔρχομαι split; λέγει/λέγω doesn't."""
    form_bare, lemma_bare = strip_preverb(form_bare, lemma_bare)
    # undo an augment before comparing: ἔλυσε → λυσε, ἠσθένει → ἀσθενει
    tries = [form_bare]
    if form_bare[:1] == "ε" and lemma_bare[:1] != "ε":
        tries.append(form_bare[1:])
    if form_bare[:1] in "ηω" and lemma_bare[:1] in "αεοι":
        tries.append(lemma_bare[0] + form_bare[1:])
    n = 0
    for f in tries:
        k = 0
        for a, b in zip(f, lemma_bare):
            if a != b:
                break
            k += 1
        n = max(n, k)
    return n < min(len(lemma_bare) - 1, max(3, int(0.6 * len(lemma_bare))))


SMALL_DECK = 4          # with fewer cards than this in Latin letters, a deck doesn't say whether they're about Latin
_MARKED = re.compile("[\u0304\u0306]")                                 # a macron or a breve
_ENDINGS = re.compile(r"[\s,]-\w|\b[mfnc]\.(?:$|[\s,;/])|\b(?:adj|adv|conj|prep|indecl)\b")
_NO_MEANING = frozenset("the and for with that this from not which who one any all into also very being its his her out".split())


def latin_looks(side: str) -> bool:
    """Whether a card's side has a Latin word the way dictionaries write it: puella, -ae, f.; amō, amāre."""
    first = side.strip().split("\n")[0]
    if _MARKED.search(unicodedata.normalize("NFD", first)) or _ENDINGS.search(first):
        return True
    words = first.replace(",", " ").split()
    return len(words) > 1 and latin.genitive_of(words[0], words[1])


def _meanings(text: str) -> set[str]:
    """The words of an English meaning that say something, for whether two have any in common."""
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall("[a-z]{3,}", text.lower())} - _NO_MEANING


def card_level(state: str, interval: float) -> int:
    """How well a card says you know its word, 1 to 4. 1 is new or being learned; then it goes by the gap between
    reviews: under a week, under three weeks, longer. How often you've forgotten it doesn't count: the gap has been
    through that already, and a word you now remember for months is one you know."""
    if state != "review":
        return 1
    if interval < 7:
        return 2
    if interval < 21:
        return 3
    return 4


@dataclass
class Coverage:
    """How much of a text's vocabulary your cards cover. The lists by level run from 0 (no card) to 4 (known
    well)."""
    unique: int = 0                       # different words (names etc. left out)
    tokens: int = 0                       # running words
    unique_by_level: list = field(default_factory=lambda: [0] * 5)
    tokens_by_level: list = field(default_factory=lambda: [0] * 5)
    counts: Counter = field(default_factory=Counter)        # word -> occurrences
    sample: dict = field(default_factory=dict)              # word -> (lemma, most common form key, pos)
    unrec: Counter = field(default_factory=Counter)         # headword no dictionary has -> occurrences
    unrec_sample: dict = field(default_factory=dict)        # that headword -> a form of it

    def pct(self, lo: int = KNOWN_FROM, tokens: bool = False) -> float:
        """The percentage of the text's different words that are at level `lo` or above. With tokens, of its
        running words."""
        by, total = (self.tokens_by_level, self.tokens) if tokens else (self.unique_by_level, self.unique)
        return 100.0 * sum(by[lo:]) / total if total else 0.0


@dataclass
class ToLearn:
    """The words of a text, a part of it or a page that you have no card for, and how much of it learning them
    adds. Every running word counts, repeats too, but not names, or words no dictionary has."""
    lang: str
    words: list[tuple[str, int]]            # (word, how often it comes), in the order they're offered
    sample: dict                            # word -> what card_text() makes a card of: (lemma, pos, form, …)
    have: int                               # how many running words are in your cards already
    total: int                              # out of how many

    def pct(self, chosen=()) -> float:
        """How much of it is in your cards, in %, once there are cards for these too (places in `words`)."""
        return 100 * (self.have + sum(self.words[i][1] for i in chosen)) / self.total if self.total else 100.0

    def enough(self, pct: int) -> int:
        """How many words from the top it takes to have `pct` % of it in your cards; 0 when it's there already."""
        have = self.have
        for n, (_, times) in enumerate(self.words):
            if have * 100 >= pct * self.total:
                return n
            have += times
        return len(self.words)


class Vocab:
    """Puts cards and texts together: which word each card teaches, how well you know each word, and what that
    makes of each text. Call refresh() before reading from it."""

    def __init__(self, store, library: Library, lexicon: Lexicon):
        self.store, self.library, self.lexicon = store, library, lexicon
        self._stamp = None
        self.splits: set[tuple[str, str]] = set()
        self.levels: dict[str, int] = {}
        self.cards: dict[str, list[int]] = {}       # word -> the cards that count for it, its own first
        self.units: dict[int, str] = {}       # card id -> the word it teaches, as the reader counts it
        self.asleep: dict[str, list[int]] = {}      # words whose only cards are turned off and were never studied -> them
        self.along: set[str] = set()                # words with no card of their own, which another's counts for
        self.fixes: dict[tuple[str, str], tuple[str, str]] = {}
        self.fixes_here: dict[tuple[str, int, int], tuple[str, str, str, str]] = {}
        self.fixed = Fixes()                    # these two, and your parse fixes too
        self._parsed: dict[str, tuple] = {}
        self._cov: dict[str, Coverage] = {}
        # each text's word counts, which don't depend on your cards: kept while the
        # library, the form rules and your headword fixes stay the same
        self._base: dict[str, Coverage] = {}
        self._words_sig = None

    # ------------------------------------------------------------ cards
    def card_word(self, front: str, back: str = "") -> str:
        """The word a card teaches, or '' for a phrase or a card that is neither
        Greek nor Latin. A card with a side that's only a picture (a cutout from a
        manuscript) teaches how something is written, not a word."""
        if not front.strip() or not back.strip():
            return ""
        return self.CARD_WORD[lang_of(f"{front} {back}")](self, front, back)

    def greek_card_word(self, front: str, back: str) -> str:
        """The Greek word a card teaches: the headword on its front, or on its back when the front is English."""
        head, _ = headword_from_card(front)
        if head is None and not _GREEK.search(front):
            head, _ = headword_from_card(back)        # a reversed card: English on the front
        if head is None:
            return ""
        hk = match_key(head)
        if hk in self.library.lemma_keys() or hk in the_list().same:            # (δέδοικα, which the texts call δείδω)
            return lemma_unit(hk)
        found = self.library.lookup(head)
        if found and match_key(found[0]) != hk:
            lk = match_key(found[0])
            fb = norm_form(head)
            if (lk, fb) in DEFAULT_SPLITS:
                return form_unit(lk, fb)
            if self.lexicon.is_headword(head) and spelling_variant(bare(head), bare(lk)):
                return lemma_unit(lk)          # another spelling of the headword (νοῦς / νόος)
            if should_split(bare(head), bare(lk)):
                return form_unit(lk, fb)
            return lemma_unit(lk)
        return lemma_unit(hk)

    def latin_card_word(self, front: str, back: str) -> str:
        """The Latin word a card teaches: the headword on its front, or on its back
        when the front is English ('king' / 'rēx, rēgis, m.')."""
        part = getattr(self.lexicon, "la", None)
        if part is None or not part.available:
            return ""
        for side in (front, back):
            head, _ = latin.headword_from_card(side)
            if not head:
                continue
            if side is back and "?" in front and not latin_looks(back):
                return ""                                   # What is the capital of France? / Paris
            hk = match_key(head)
            if part.is_headword(head) or hk in self.library.lemma_keys():
                return lemma_unit(hk)
            heads = [h for h, _ in part.morph.headwords(head)]
            if heads:
                lk = match_key(heads[0])
                if lk != hk and should_split(bare(head), bare(lk)):
                    return form_unit(lk, norm_form(head))       # tulit on its own, not ferō
                return lemma_unit(lk)
        return ""

    CARD_WORD = {"grc": greek_card_word, "la": latin_card_word}         # by the language a card is about

    def about_latin(self, front: str, back: str, word: str) -> bool:
        """Whether a card in Latin letters with a Latin headword (`word`) on it says itself that it's about Latin: the word
        is written as in a dictionary, or the other side has the meaning a dictionary gives."""
        side, other = front, back
        if match_key(latin.headword_from_card(front)[0] or "") != parse_unit(word)[0]:
            side, other = (back, front) if latin.headword_from_card(back)[0] else (front, back)
        if latin_looks(side):
            return True
        head = latin.headword_from_card(side)[0]
        gloss = self.lexicon.gloss(head) if head else ""
        return bool(_meanings(gloss) & _meanings(other))

    def _work_out(self, rows) -> dict[int, str]:
        """The words these cards teach, {card id: word}: of `rows` (Store.word_rows), those that haven't been worked out. A
        card that could be in English counts if most of its deck is about Latin, or there's hardly anything else in it."""
        out, unsure = {}, []
        for r in rows:
            if r["word"] is None:
                w = self.card_word(r["front"], r["back"]) if r["kind"] == "word" else ""    # (a form isn't a word known)
                out[r["id"]] = w
                if w and LANGUAGES[lang_of(parse_unit(w)[0])].any_letters and not self.about_latin(r["front"], r["back"], w):
                    unsure.append(r)
        if unsure:
            decks: dict[str, list[bool]] = {}
            for r in rows:
                if r["kind"] == "word" and LANGUAGES[lang_of(f"{r['front']} {r['back']}")].any_letters:
                    decks.setdefault(r["deck"], []).append(bool(out.get(r["id"], r["word"])))
            for r in unsure:
                its = decks[r["deck"]]
                if len(its) >= SMALL_DECK and 2 * sum(its) < len(its):
                    out[r["id"]] = ""
        return out

    def refresh(self, force: bool = False):
        """Work everything out again from the cards, if the cards or the library have changed since last time.
        Each text's own word counts are kept as long as they still hold, as they take longest."""
        stamp = (self.store.version, self.library.stamp)
        if stamp == self._stamp and not force:
            return
        self._stamp = stamp
        eng = self.library.engine()
        if self.store.setting("words_version") != WORDS_VERSION:
            self.store.q("UPDATE cards SET word = NULL")       # Latin cards count now: work them out again
            self.store.set_setting("words_version", WORDS_VERSION)
            self._stamp = (self.store.version, self.library.stamp)
        if self.library.available and self.store.setting("words_engine") != eng:
            # a different lemmatizer may name headwords differently: work them out again
            self.store.q("UPDATE cards SET word = NULL")
            self.store.set_setting("words_engine", eng)
            self._stamp = (self.store.version, self.library.stamp)
        rows = self.store.word_rows()
        found = self._work_out(rows)
        words = {r["id"]: found.get(r["id"], r["word"]) for r in rows}
        if found and self.library.available:      # remember, once there's a library to check against
            self.store.set_words([(w, i) for i, w in found.items()])

        splits = set(DEFAULT_SPLITS)
        splits |= {parse_unit(w) for w in words.values() if w.startswith("F:")}
        for (k, f), on in self.store.form_rules().items():
            (splits.add if on else splits.discard)((k, f))
        self.splits = splits

        self.fixes, self.fixes_here = {}, {}
        for r in self.store.lemma_fixes():
            if r["urn"]:
                self.fixes_here[(r["urn"], r["seq"], r["start"])] = (r["lemma"], r["pos"], r["form_key"],
                                                                     r["orig_key"])
            else:
                self.fixes[(r["form_key"], r["orig_key"])] = (r["lemma"], r["pos"])
        parses, parses_here = {}, {}
        for r in self.store.parse_fixes():
            if r["urn"]:
                parses_here[(r["urn"], r["seq"], r["start"])] = (r["pos"], r["feats"], r["lemma_key"])
            else:
                parses[(r["form_key"], r["lemma_key"], *r["was"].split(" ", 1))] = (r["pos"], r["feats"])
        fixed = Fixes(self.fixes, self.fixes_here, parses, parses_here)
        if fixed != self.fixed:
            self.fixed = fixed

        self.levels, self.cards, self.units = {}, {}, {}
        paused, asleep, others = self.store.paused(), {}, []
        for r in rows:
            w = words[r["id"]]
            if not w:
                continue
            k, f = parse_unit(w)
            u = self.unit_for(k, f) if f else w
            sleeps = r["state"] == "new" and (bool(r["off"]) or r["deck"] in paused)
            lvl = 0 if sleeps else card_level(r["state"], r["interval"])
            self._counts_for(u, r["id"], lvl, asleep)
            self.units[r["id"]] = u
            if not f:
                others += [(lemma_unit(o), r["id"], lvl) for o in taught_too(k, r["front"], r["back"])]
        for other in others:                    # (after the words' own cards, which come first)
            self._counts_for(*other, asleep)
        self.asleep = {u: ids for u, ids in asleep.items() if u not in self.levels}
        self.along = {u for u, _, _ in others} - set(self.units.values())
        self._cov = {}
        sig = (self.library.stamp, frozenset(splits), frozenset(self.fixes.items()),
               frozenset(self.fixes_here.items()))
        if sig != self._words_sig:
            self._words_sig, self._base = sig, {}

    def _counts_for(self, unit: str, card_id: int, level: int, asleep: dict[str, list[int]]):
        """This card is one for this word. Level 0: it's turned off and was never studied, so it's only noted down."""
        self.cards.setdefault(unit, []).append(card_id)
        if level:
            self.levels[unit] = max(self.levels.get(unit, 0), level)
        else:
            asleep.setdefault(unit, []).append(card_id)

    # ------------------------------------------------------------ words
    def words_known(self, lang: str) -> int:
        """How many words of a language you know, by your cards: ā, ab, abs is one."""
        self.refresh()
        return sum(level >= KNOWN_FROM and u not in self.along and lang_of(u[2:]) == lang for u, level in self.levels.items())

    def parsed(self, lang: str) -> Parsed:
        """What every word of a language's texts is, as the reader shows it (texts/parsed.py). Kept until the library or
        your fixes change."""
        self.refresh()
        stamp, got = self._parsed.get(lang, (None, None))
        morph = self.lexicon.part(lang).morph               # (another one, once the dictionaries are set up)
        if got is None or stamp != self.library.stamp or got.fixes is not self.fixed or got.morph is not morph:
            got = Parsed(lang, self.library.lemmas(), self.library.morphs(), morph, self.fixed)
            self._parsed[lang] = self.library.stamp, got
        return got

    def resolve(self, lemma: str, lemma_key: str, pos: str, form_key: str, urn: str | None = None,
                seq: int | None = None, start: int | None = None) -> tuple[str, str, str, str]:
        """The headword a word counts as, after the fixes you made in the reader:
        (lemma, key, pos, how) with how '' (the lemmatizer's), 'here' or 'everywhere'."""
        if urn is not None:
            f = self.fixes_here.get((urn, seq, start))
            if f:
                return f[0], match_key(f[0]), f[1], "here"
        f = self.fixes.get((form_key, lemma_key))
        if f:
            return f[0], match_key(f[0]), f[1], "everywhere"
        if pos == "PROPN" and lemma[:1].islower():      # (a library has one headword for Μῆδος, a Mede, and μῆδος, a counsel)
            lemma = self.lexicon.name_of(lemma) or lemma
        return lemma, lemma_key, pos, ""

    def kind(self, lemma: str, pos: str, chosen: bool = False) -> str:
        """'word' (counted), 'name', 'unrec' (no dictionary has the headword) or 'skip'. `chosen`: you gave it this
        headword yourself."""
        if pos in NOT_WORDS:
            return "skip"
        if pos == "PROPN":
            return "name"
        if pos == "NOUN" and not chosen and lemma[:1].istitle() and LANGUAGES[lang_of(lemma)].capital_is_name:
            # OdyCy takes many names for nouns, but Greek texts write them with a capital, and so their headwords
            # have one (texts/mend.capitals): Hector isn't ἕκτωρ, holding fast. LatinCy gives regina one too.
            return "name"
        if pos == "X" or not lemma or not self.lexicon.known(lemma):
            # a capitalised headword no dictionary has is almost always a name
            # (texts imported before the repair step stored those as X)
            return "name" if lemma[:1].isupper() else "unrec"
        return "word"

    def unit_for(self, lemma_key: str, form: str) -> str:
        """The word a form in a text counts as: its headword, or itself if it's counted on its own."""
        fb = norm_form(form)
        if (lemma_key, fb) in self.splits:
            return form_unit(lemma_key, fb)
        return lemma_unit(lemma_key)

    def level(self, unit: str) -> int:
        """How well you know a word, 1 to 4, or 0 if no card teaches it."""
        return self.levels.get(unit, 0)

    def unit_of(self, card_id: int) -> str:
        """The word a card teaches, as the reader counts it ('L:…' or 'F:…'), or '' for a
        phrase or a card that is neither Greek nor Latin."""
        self.refresh()
        return self.units.get(card_id, "")

    def is_split(self, lemma_key: str, form: str) -> bool:
        """Whether this form of this headword is counted as a word of its own."""
        return (lemma_key, norm_form(form)) in self.splits

    def set_split(self, lemma_key: str, form: str, on: bool):
        """Count a form as a word of its own, or with its headword again. It's only saved when it differs from
        what the app would do anyway."""
        fb = norm_form(form)
        default = (lemma_key, fb) in DEFAULT_SPLITS or any(
            parse_unit(w) == (lemma_key, fb) for w in self._card_words())
        self.store.set_form_rule(lemma_key, fb, None if on == default else on)
        self.refresh(force=True)

    def already(self, front: str, back: str):
        """The card you have that a new one with these sides would be a second of: one with the same front, or for the same
        word, asked for the same way round. None if there's none."""
        self.refresh()
        row = self.store.q("SELECT id FROM cards WHERE front = ? AND kind = 'word' LIMIT 1", (front.strip(),)).fetchone()
        if row:
            return self.store.get(row[0])
        word = self.card_word(front, back)
        key, form = parse_unit(word)
        if not word or LANGUAGES[lang_of(key)].any_letters and not self.about_latin(front, back, word):
            return None
        unit = self.unit_for(key, form) if form else word
        for i in self.cards.get(unit, ()):
            card = self.store.get(i) if self.units.get(i) == unit else None
            # (one that asks what the word means, and one that asks for the word, are two cards)
            if card is not None and (self.card_word(front, front) == word) == (self.card_word(card.front, card.front) == word):
                return card
        return None

    def sleeping(self, unit: str):
        """The card for a word that's turned off and was never studied, if that's all there is for it; or None."""
        its = self.asleep.get(unit)
        return self.store.get(its[0]) if its else None

    def offered(self, words: list[tuple[str, int]]) -> list[tuple[str, int]]:
        """Words to make cards of, (word, how often it comes), with those that one sleeping card is for put together: ἐγώ's
        is for ἡμεῖς too."""
        out: list[tuple[str, int]] = []
        at: dict[int, int] = {}
        for unit, times in words:
            card = self.asleep.get(unit, (None,))[0]
            if card in at:
                out[at[card]] = out[at[card]][0], out[at[card]][1] + times
                continue
            if card is not None:
                at[card] = len(out)
            out.append((unit, times))
        return out

    def learn(self, unit: str, deck: str, front: str = "", back: str = "", now: float | None = None,
              commit: bool = True) -> int:
        """Make a card for a word, in this deck, or have the one that's asleep: a card that's turned off and was never
        studied goes to the deck and is turned on, so that the word doesn't end up on two. The sides are for a new card;
        given for one that's asleep, they take the place of its own. Returns the card's id."""
        card = self.sleeping(unit)
        if card is None:
            return self.store.add(front, back, deck, now=now, commit=commit, word=unit)
        self.store.wake(card.id, front or card.front, back or card.back, deck, commit)
        return card.id

    def _card_words(self):
        return [r["word"] for r in self.store.word_rows() if r["word"]]

    # ------------------------------------------------------------ texts
    def counted(self, urn: str) -> bool:
        """Are this text's words counted already, so coverage() is quick?"""
        self.refresh()
        return urn in self._cov or urn in self._base

    def coverage(self, urn: str) -> Coverage:
        """How much of a text's vocabulary your cards cover, by level."""
        self.refresh()
        if urn in self._cov:
            return self._cov[urn]
        base = self._base.get(urn)
        if base is None:
            base = self._base[urn] = self._count_words(urn, self.library.work_forms(urn))
        cov = self._cov[urn] = self._with_levels(base)
        return cov

    def part_coverage(self, urn: str, part: str) -> Coverage:
        """coverage(), for one part of a text (Library.parts). It isn't kept."""
        self.refresh()
        rows, seqs = self.library.part_forms(urn, part)
        return self._with_levels(self._count_words(urn, rows, seqs))

    def to_learn(self, urn: str, part: str | None = None) -> ToLearn:
        """The words of a text, or of a part of it, that aren't in your cards, the commonest first."""
        cov = self.part_coverage(urn, part) if part else self.coverage(urn)
        sample = {u: (lemma, pos, form) for u, (lemma, form, pos) in cov.sample.items()}
        words = sorted(self.offered(self.unknown(cov, limit=None)), key=lambda w: -w[1])
        return ToLearn(lang_of_urn(urn), words, sample, sum(cov.tokens_by_level[1:]), cov.tokens)

    def _with_levels(self, base: Coverage) -> Coverage:
        """A text's words, counted, with how well you know them."""
        cov = Coverage(unique=base.unique, tokens=base.tokens, counts=base.counts, sample=base.sample,
                       unrec=base.unrec, unrec_sample=base.unrec_sample)
        for u, n in cov.counts.items():
            lvl = self.level(u)
            cov.unique_by_level[lvl] += 1
            cov.tokens_by_level[lvl] += n
        return cov

    def _count_words(self, urn: str, rows, seqs: set[int] | None = None) -> Coverage:
        """The words of a text (the slow part, without levels), from how often each of its forms comes: `rows`, as
        Library.work_forms() has them. With `seqs`, they're only those passages' words."""
        lemmas = self.library.lemmas()
        cov = Coverage()
        forms: dict[str, Counter] = {}

        def count(lemma, lk, pos, how, fk, n):
            kind = self.kind(lemma, pos, bool(how))
            if kind == "unrec":
                k = lk or fk
                cov.unrec[k] += n
                cov.unrec_sample.setdefault(k, (lemma, fk))
                return
            if kind != "word" or not lk:
                return
            u = self.unit_for(lk, fk)
            cov.counts[u] += n
            forms.setdefault(u, Counter())[fk] += n
            if u not in cov.sample:
                cov.sample[u] = (lemma, fk, pos)

        for lid, fk, pos, n in rows:
            lemma, lk, _ = lemmas.get(lid, ("", "", ""))
            count(*self.resolve(lemma, lk, pos, fk), fk, n)
        # single words you fixed: take them off what they were, put them on what they are
        for (u, seq, _start), (lemma, pos, fk, ok) in self.fixes_here.items():
            if u != urn or (seqs is not None and seq not in seqs):
                continue
            was = next(((lemmas[lid][0], lemmas[lid][1], p) for lid, f, p, _ in rows
                        if f == fk and lid in lemmas and lemmas[lid][1] == ok), None)
            if was is None:
                continue
            count(*self.resolve(was[0], was[1], was[2], fk), fk, -1)
            count(lemma, match_key(lemma), pos, "here", fk, 1)
        for c in (cov.counts, cov.unrec):
            for k in [k for k, n in c.items() if n <= 0]:
                del c[k]
        for u in cov.counts:
            lemma, _, pos = cov.sample[u]
            cov.sample[u] = (lemma, forms[u].most_common(1)[0][0], pos)
        cov.unique = len(cov.counts)
        cov.tokens = sum(cov.counts.values())
        return cov

    def unknown(self, cov: Coverage, below: int = 1, limit: int | None = 200) -> list[tuple[str, int]]:
        """Most frequent words at a level below `below` (default: not in your cards), or all with no limit."""
        out = [(u, n) for u, n in cov.counts.most_common() if self.level(u) < below]
        return out[:limit]

    # ------------------------------------------------------------ making cards
    def offer_text(self, unit: str, lemma: str, pos: str, form: str = "", feats: str = "") -> tuple[str, str]:
        """(front, back) of the card that learn() would come to: the sleeping one's own, or a new one's."""
        card = self.sleeping(unit)
        return (card.front, card.back) if card is not None else self.card_text(unit, lemma, pos, form, feats)

    def card_text(self, unit: str, lemma: str, pos: str, form: str = "", feats: str = "",
                  gender: str = "") -> tuple[str, str]:
        """(front, back) for a new card: the dictionary form on the front, a short
        gloss on the back. Forms counted on their own get the form on the front."""
        lex = self.lexicon
        ready = lex.available_for(lang_of(lemma)) if hasattr(lex, "available_for") else lex.available
        gloss = lex.gloss(lemma) if ready else ""
        k, f = parse_unit(unit)
        if f:
            return form, f"form of {lemma}" + (f": {gloss}" if gloss else "")
        front = dictionary_form(lemma, pos, feats, gender, lex)
        return front, gloss


def dictionary_form(lemma: str, pos: str, feats: str = "", gender: str = "",
                    lexicon: Lexicon | None = None) -> str:
    """'ὁ ἀγρός', 'ἀγαθός, -ή, -όν', 'λύω, λύσω, ἔλυσα, …', 'rēx, rēgis, m.', or just the headword."""
    return DICTIONARY_FORM[lang_of(lemma)](lemma, pos, feats, gender, lexicon)


def _latin_form(lemma: str, pos: str, feats: str, gender: str, lexicon: Lexicon | None) -> str:
    part = getattr(lexicon, "la", None) if lexicon is not None else None
    return part.card_front(lemma) if part is not None and part.available else lemma


def with_parts(front: str, back: str) -> tuple[str, str] | None:
    """A card's two sides with the principal parts of the Greek verb it's about, if one side is that verb and nothing
    else; otherwise None."""
    for k, side in enumerate((front, back)):
        word = side.strip()
        parts = principal_parts(word) if _ONE_GREEK_WORD.fullmatch(word) else ""
        if parts and parts != word:
            return (parts, back) if k == 0 else (front, parts)
    return None


def _greek_form(lemma: str, pos: str, feats: str, gender: str, lexicon: Lexicon | None) -> str:
    if pos in ("VERB", "AUX"):
        return principal_parts(lemma) or lemma
    ends, art = lexicon.lsj_forms(lemma) if lexicon and lexicon.available else ([], "")
    if pos in ("NOUN",):
        g = gender or dict(p.split("=", 1) for p in feats.split("|") if "=" in p).get("Gender", "")
        art = ARTICLE.get(g.split(",")[0], "") or (art if art in ("ὁ", "ἡ", "τό") else "")
        return f"{art} {lemma}" if art else lemma
    if pos == "ADJ" and len(ends) >= 2:
        return f"{lemma}, -{ends[0]}, -{ends[1]}"
    if pos == "ADJ" and len(ends) == 1:
        return f"{lemma}, -{ends[0]}"
    return lemma


DICTIONARY_FORM = {"grc": _greek_form, "la": _latin_form}
