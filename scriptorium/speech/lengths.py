"""Whether each α, ι and υ of a Greek word is long or short.

The spelling doesn't show it, and a voice has to know: φῐ́λος has a short ι, νῑ́κη a long one. Spelling and accent
settle about three words in five. For the rest, in this order, until one of them knows:

  by heart      the commonest words (known_lengths.py)
  the accent    δῶρα has a short α, χώρα a long one (lang/meter.py)
  the ending    from the word's parse: the -ας of ἐλπίδας is short, that of ἡμέρας long (endings.py)
  a dictionary  LSJ and Middle Liddell mark the vowels of about a third of their headwords
  its family    other words that start the same way, when those are known (φιλοσοφέω, from φῐλόσοφος)
  its stem      what headwords that end like it have: -ικός, -ίτης, -ύνω
  a guess       short, as most are

Each answer says which of these it came from, so that the doubtful ones can be shown and put right. Against the metre
of plays it had never been tried on, it was right about 97 times in 100.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect
from collections import Counter
from functools import lru_cache
from typing import Iterator, NamedTuple

from scriptorium.lang.greek import ACUTE, BREVE, MACRON, fix_elision, match_key, tokenize
from scriptorium.lang.lemmafix import MORPH_POS, feats_dict, feats_string, morph_feats
from scriptorium.lang.meter import LONG, SHORT, accent_hints, letters_of, nuclei_of
from scriptorium.speech import known_lengths
from scriptorium.speech.endings import NOMINAL, SUPERLATIVE, by_ending, by_verb_stem
from scriptorium.speech.sounds import GUESS, Length, is_crasis
from scriptorium.speech.spelling import accent_of, active, carried, marks_of, plain_letters, shared
from scriptorium.texts.dictionaries import Dictionaries

HEART, ACCENT, ENDING, DICTIONARY, FAMILY, STEM = "by heart", "accent", "ending", "dictionary", "family", "stem"
DOUBTFUL = {STEM, GUESS}                # worth checking
NOTE = re.compile(r"\[([^\]\[]{1,60})\]")       # LSJ's notes on a headword's vowels: [ῐ], [ῐδ, πᾰ]
NOTE_WITHIN = 70                        # letters of an entry: one further on is about some other form


def _both_spellings(words: str) -> list[str]:
    """The words of a list, and those with ττ again with σσ, or the other way round."""
    return [x for w in words.split() for x in {w, w.replace("ττ", "σσ"), w.replace("σσ", "ττ")}]


# known_lengths.py, ready to look things up in
FORMS = {match_key(w): marks_of(w) for w in _both_spellings(known_lengths.FORMS)}
UNACCENTED = {plain_letters(w): marks_of(w) for w in known_lengths.FORMS.split()}       # τινα, after ἄνθρωπόν
HEADWORDS = {match_key(w): marks_of(w) for w in _both_spellings(known_lengths.HEADWORDS)}
BY_LETTERS = {plain_letters(w): marks_of(w) for w in _both_spellings(known_lengths.HEADWORDS)}
IN_ORDER = sorted(BY_LETTERS)
OTHER_STEMS = {plain_letters(head): sorted(((plain_letters(s), marks_of(s)) for s in stems.split()),
                                           key=lambda s: -len(s[0]))
               for head, stems in known_lengths.OTHER_STEMS.items()}
PREFIXES = [{plain_letters(p): marks_of(p) for p in spellings} for spellings in known_lengths.PREFIXES]
STEMS = sorted(((plain_letters(end), plain_letters(mark), *marks_of(mark).values())
                for end, mark in known_lengths.STEMS), key=lambda s: -len(s[0]))


class Part(NamedTuple):
    """A word, or what's left of one without its preposition: the θύω of ἀποθύω."""
    start: int              # which letter of the form it starts at
    head: str               # its headword's letters
    prefix: dict[int, str]  # the lengths of the preposition's vowels


class _Open:
    """A word being worked out: its letters, the vowels still open, and how the others were settled."""

    def __init__(self, form: str):
        self.letters, self.plain = letters_of(form), plain_letters(form)
        self.vowels = nuclei_of(self.letters)
        self.unsettled = [n for n in self.vowels if n.nature == "?"]
        self.why: dict[int, str] = {}

    def settle(self, found: dict[int, str], how: str, start: int = 0):
        """Take in what one way says, for the vowels still open. found: {which letter, counted from start: length}."""
        for n in self.unsettled:
            if n.nature == "?" and n.first - start in found:
                n.nature, self.why[n.first] = found[n.first - start], how

    def settle_by_accent(self):
        """Settle what the accent shows, now that more of the other vowels are known."""
        accent_hints(self.vowels, self.letters)
        for n in self.unsettled:
            if n.nature != "?":
                self.why.setdefault(n.first, ACCENT)

    def answer(self) -> tuple[tuple[int, Length], ...]:
        """((where in the word, Length), …), whatever is still open being short."""
        return tuple((n.start, Length(n.nature == LONG, self.why.get(n.first, GUESS))) for n in self.unsettled)


class VowelLengths:
    """Finds the lengths, in the Greek dictionaries given."""

    def __init__(self, dictionaries: Dictionaries):
        self.lex = dictionaries
        self._words: dict[tuple, tuple] = {}
        # asked over and over, and slow to find out
        self._is_word = lru_cache(maxsize=20000)(self._is_word)
        self._headword = lru_cache(maxsize=20000)(self._headword)
        self._relatives = lru_cache(maxsize=20000)(self._relatives)

    def of_text(self, text: str, parses: dict[int, tuple[str, str, str]] | None = None) -> dict[int, Length]:
        """{where the vowel is in the text: its Length}, for every α, ι and υ of it that the spelling leaves open.
        parses: {where a word starts: (headword, part of speech, features)}, for a text that has been read; a word
        without one is looked up in Morpheus."""
        out = {}
        for start, _, word in tokenize(text):
            for at, length in self.of_word(word, *(parses or {}).get(start, ())):
                out[start + at] = length
        return out

    def of_word(self, form: str, lemma: str = "", pos: str = "", feats: str = "") -> tuple[tuple[int, Length], ...]:
        """((where in the word, Length), …) for one word."""
        ask = (form, lemma, pos, feats)
        if ask not in self._words:
            word = _Open(form)
            if word.unsettled:
                self._work_out(word, *ask)
            self._words[ask] = word.answer()
        return self._words[ask]

    def _work_out(self, word: _Open, form: str, lemma: str, pos: str, feats: str):
        """Try each way of finding out, the surest first."""
        plain = word.plain
        word.settle(FORMS.get(match_key(fix_elision(form)), {}), HEART)
        if not accent_of(form):
            word.settle(UNACCENTED.get(plain, {}), HEART)
        word.settle({n.first: LONG for n in word.unsettled if is_crasis(word.letters, word.letters, n)}, ACCENT)
        word.settle_by_accent()

        readings = self._readings(form, lemma, pos, feats)
        lem, pos, d = readings[0]
        head = plain_letters(lem)
        whole, parts = Part(0, head, {}), list(self._without_prefix(plain, head))
        for start, root, _ in parts or [whole]:
            word.settle(by_verb_stem(plain[start:], root, pos, d, form), STEM, start)
        word.settle(carried(plain, head, HEADWORDS.get(match_key(lem), {})), HEART)
        for start, root, _ in [*parts, whole]:
            word.settle(_other_stem(plain[start:], root), HEART, start)
        for start, root, _ in parts:
            known = BY_LETTERS.get(root) or BY_LETTERS.get(active(root), {})
            word.settle(carried(plain[start:], root, known), HEART, start)

        self._settle_ending(word, form, readings, bool(lemma and feats))
        for _, _, prefix in parts:
            word.settle(prefix, HEART)
        for stem, marks in self._headword(lem):
            word.settle(carried(plain, stem, marks), DICTIONARY)
        for start, root, _ in parts:
            for stem, marks in self._headword(root):
                word.settle(carried(plain[start:], stem, marks), DICTIONARY, start)
        word.settle(_by_start(plain), STEM)
        word.settle_by_accent()

        for start, root, _ in [whole, *parts]:
            rest = plain[start:]
            for relative in (_known_relative(root), _known_relative(rest)):
                word.settle(carried(rest, *relative), FAMILY, start)
            word.settle(self._from_family(root, rest), FAMILY, start)
        for start, root, _ in [whole, *parts]:
            word.settle(carried(plain[start:], root, _by_stem(root)), STEM, start)
        if m := SUPERLATIVE.search(plain):              # μέγῐστος, ὀρθότᾰτ’, even if the parse doesn't say so
            word.settle({m.start() + (plain[m.start()] == "τ"): SHORT}, STEM)
        word.settle_by_accent()

    def _settle_ending(self, word: _Open, form: str, readings: list[tuple[str, str, dict]], parsed: bool):
        """What the ending says, with the word's own parse, then with every other that Morpheus has for it."""
        plain, (lem, pos, d) = word.plain, readings[0]
        past = d.get("Mood") == "Ind" and d.get("Tense") == "Past"
        if word.letters[-1].elided and plain.endswith("ασ") and pos not in NOMINAL and not past:
            word.settle({len(plain) - 2: LONG}, ENDING)             # λῡ́σᾱσ’, λελύκᾱσ’
        if plain.endswith("ασ") and plain == plain_letters(lem) and pos in NOMINAL and accent_of(form) == (1, ACUTE):
            word.settle({len(plain) - 2: SHORT}, ENDING)            # φῠγᾰ́ς, -ᾰ́δος (ῐ̔μᾱ́ς, -ᾰ́ντος is known by heart)
        stays = plain_letters(lem).endswith("οσ") and accent_of(lem)[:1] == (3,) and accent_of(form) == (2, ACUTE)
        if stays and not word.letters[-1].elided and (m := re.search("α[νσ]?$", plain)):
            word.settle({m.start(): LONG}, ACCENT)                  # σοφωτέρᾱ: were it short, σοφώτερα
        word.settle(_agreed([by_ending(plain, plain_letters(l), p, f) for l, p, f in readings]), ENDING)
        if parsed:
            finite = d.get("VerbForm") == "Fin"
            word.settle(_agreed([by_ending(plain, plain_letters(l), p, f) for l, p, f in self._readings(form)
                                 if not (finite and f.get("Case"))]), ENDING)

    def _readings(self, form: str, lemma: str = "", pos: str = "", feats: str = "") -> list[tuple[str, str, dict]]:
        """What the word can be: [(headword, part of speech, features)], the reader's own parse if there is one."""
        if lemma and feats:
            return [(lemma, pos, feats_dict(feats))]
        out = []
        for lem, tag in self.lex.morph.analyses(form):
            if not lemma or lem == lemma:
                out.append((lem, MORPH_POS.get(tag[:1], ""), feats_dict(feats_string(morph_feats(tag)))))
        out.sort(key=lambda r: not self.lex.is_headword(r[0]) if self.lex.available else False)
        return out or [(lemma or form, pos, {})]

    def _without_prefix(self, plain: str, head: str) -> Iterator[Part]:
        """For a word made with a preposition, when the rest is a word of its own: that word, starting after each
        spelling of the preposition the form can begin with."""
        for spellings in PREFIXES:
            for p in spellings:
                root = head.removeprefix(p)
                if root != head and len(root) > 2 and _can_meet(p, root) and self._is_word(root):
                    for q in (p, *(q for q in spellings if q != p)):        # κατέχω, but κατασχεῖν
                        if plain.startswith(q):
                            yield Part(len(q), root, spellings[q])
                    return

    # ------------------------------------------------------------ the dictionaries
    def _is_word(self, plain: str) -> bool:
        return plain in BY_LETTERS or active(plain) in BY_LETTERS or self.lex.available and self.lex.db.execute(
            "SELECT 1 FROM entries WHERE bare=? AND dict='ml' LIMIT 1", (plain,)).fetchone() is not None

    def _headword(self, lemma: str) -> list[tuple[str, dict[int, str]]]:
        """[(a headword's letters, {which of them: its length})], as LSJ and Middle Liddell mark it, and the same for
        its genitive when that's marked too (κῆρυξ, -ῡκος)."""
        out: dict[int, str] = {}
        genitives = []
        for dic in ("lsj", "ml") if self.lex.available else ():
            for e in self.lex.entries(lemma, dic):
                if lemma in (plain_letters(e["head"]), e["head"]) or match_key(e["head"]) == match_key(lemma):
                    out = {**self._entry(e["id"], e["head"], e["forms"]), **out}
                    genitives += _genitive(plain_letters(e["head"]), e["forms"] or "")
        return [(plain_letters(lemma), out), *genitives]

    def _entry(self, entry_id: int, head: str, forms: str | None) -> dict[int, str]:
        """The lengths one entry gives its headword: by the word's accent (θῦμα, so θῡμάτων), by marks on it
        (πολῑ́τ-ης; Middle Liddell's πολί_της), or by a note after it ([ῐδ, πᾰ])."""
        runs, plain, letters = self.lex.runs(entry_id), plain_letters(head), letters_of(head)
        vowels = nuclei_of(letters)
        unclear = {n.first for n in vowels if n.nature == "?"}
        single = [n for n in vowels if letters[n.first].base in "αιυ" and n.first == n.last]
        accent_hints(vowels, letters)
        out = {n.first: n.nature for n in single if n.nature != "?" and len(vowels) > 1}
        spelled = [t for t, style in runs[:3] if style == "h"][:1] + [(forms or "").split(",")[0].split("|")[0]]
        for w in spelled:
            w = unicodedata.normalize("NFD", re.sub(r"[-.\s]", "", w)).replace("_", MACRON).replace("^", BREVE)
            if plain_letters(w) == plain:
                out = {**marks_of(w), **out}
        note = NOTE.search("".join(t for t, _ in runs)[:len(head) + NOTE_WITHIN])
        for part in re.split(r"[,;:]", note[1] if note else ""):
            piece, marks = plain_letters(part), marks_of(part)
            if not marks or len(piece) > 6 or any(unicodedata.name(c, "").startswith("LATIN") for c in part):
                continue
            places = [m.start() for m in re.finditer(f"(?={piece})", plain)]
            if len(places) > 1 and len(piece) == 1:     # the one that isn't known already
                places = [p for p in places if p in unclear and p not in out][:1]
            if len(places) == 1:
                out = {**{places[0] + k: v for k, v in marks.items()}, **out}
        return out

    def _from_family(self, head: str, plain: str) -> dict[int, str]:
        """What the dictionaries mark in other words that start as this one does, as far as the letter after the
        vowel, when they agree."""
        out = {}
        for k, ch in enumerate(head[:-1]):
            if ch in "αιυ" and k and plain[:k + 2] == head[:k + 2]:
                votes = self._relatives(head[:k + 2], k)
                if votes and votes[0][1] >= 2 and votes[0][1] >= 0.85 * sum(n for _, n in votes):
                    out[k] = votes[0][0]
        return out

    def _relatives(self, start: str, k: int) -> list[tuple[str, int]]:
        """[(a length, how many headwords that start so have it at letter k)], the commonest first."""
        if not self.lex.available or len(start) < 3:
            return []
        rows = self.lex.db.execute("SELECT id, head, forms FROM entries WHERE bare >= ? AND bare < ? AND dict='lsj' "
                                   "LIMIT 60", (start, start + "￿")).fetchall()
        votes = Counter(self._entry(*r).get(k) for r in rows)
        votes.pop(None, None)
        return votes.most_common()


def _can_meet(prefix: str, root: str) -> bool:
    """Whether a preposition is spelled so before a word: ἐν and σύν are ἐλ- and συλ- only before λ."""
    before = {"λ": "λ", "μ": "πβφμψ", "ρ": "ρ", "γ": "κγχξβδλμνπτφθσ"}.get(prefix[-1])
    return before is None or prefix == "υπερ" or root[0] in before


def _genitive(head: str, forms: str) -> list[tuple[str, dict[int, str]]]:
    """The genitive a dictionary gives beside a noun, spelled out, if its vowel is marked: κῆρυξ, "ῡκος"."""
    end = forms.split("|")[0].split(",")[0].strip()
    marks, letters = marks_of(end), plain_letters(end)
    stem = head.rstrip("βγδζθκλμνξπρστφχψ")[:-1]
    if not marks or not letters.endswith("οσ") or letters[0] not in "αιυ" or not stem:
        return []
    return [(stem + letters, {len(stem) + k: v for k, v in marks.items()})]


def _agreed(answers: list[dict[int, str]]) -> dict[int, str]:
    """What every reading of a word that says anything about a vowel says alike."""
    out: dict[int, set] = {}
    for a in answers:
        for k, v in a.items():
            out.setdefault(k, set()).add(v)
    return {k: v.pop() for k, v in out.items() if len(v) == 1}


def _other_stem(plain: str, head: str) -> dict[int, str]:
    """The lengths known_lengths.OTHER_STEMS gives a form that has one of them: λᾰβ- in ἔλαβον. The longest one
    counts, as near the front as it's found, after an augment or a doubled consonant at most."""
    for stem, marks in OTHER_STEMS.get(head) or OTHER_STEMS.get(active(head), []):
        at = plain.find(stem)
        if at == 0 or 0 < at <= 3 and "ε" in plain[:at]:
            return {k + at: v for k, v in marks.items()}
    return {}


def _known_relative(word: str) -> tuple[str, dict[int, str]]:
    """The headword by heart that starts most like a word, as (the letters they share, its marks): φιλοσοφέω has
    φῐλόσοφος. They must share four letters."""
    at = bisect(IN_ORDER, word)
    best = max(IN_ORDER[max(at - 1, 0):at + 1], key=lambda w: shared(w, word))
    same = shared(best, word)
    return (best[:same], {k: v for k, v in BY_LETTERS[best].items() if k + 1 < same}) if same >= 4 else ("", {})


def _by_start(plain: str) -> dict[int, str]:
    """The lengths of σύν, or of a preposition of two syllables, that a word starts with, whatever comes after it."""
    if re.match("[σξ]υ(ν|μ[βμπφψ]|γ[γκξχ]|λλ|ρρ|σσ)", plain) and len(plain) > 4:
        return {1: SHORT}                                           # συλλήβδην
    for spellings in PREFIXES:
        for p, marks in spellings.items():
            if len(p) > 2 and p[-1] in "αι" and plain.startswith(p) and len(plain) > len(p) + 2:
                return marks
    return {}


def _by_stem(head: str) -> dict[int, str]:
    """The length known_lengths.STEMS gives a headword's last syllables: the longest ending it has there."""
    for end, letter, length in STEMS:
        if head.endswith(end) and len(head) > len(end):
            return {len(head) - len(end) + end.index(letter): length}
    return {}
