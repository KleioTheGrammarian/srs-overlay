"""«τις» (someone) or «τίς» (who?): two words with the same letters, told apart by their accents.

The lemmatizer mixes them up, partly because the treebanks it learnt from call the first of them «τὶς», which looks
like the second once a grave counts as an acute. The accents settle nearly all of them:

- no accent, a grave (τὶς, τινὰ) or one on the last of two syllables (τινός, τινῶν): someone;
- an acute on the first of two syllables (τίνος): who?;
- τίς and τί: who?, unless an enclitic follows, as «τις» takes an accent from one (ἐάν τίς ἐστιν). Then the word
  before says: it would have taken an accent itself from «τις» (εἴ τίς ἐστιν, ἄνθρωπός τίς ἐστιν), and hasn't before
  «τίς» (εἰπὲ τίς ἐστιν). When that doesn't settle it either, nor does this.
"""
from __future__ import annotations

import re
import unicodedata

from scriptorium.lang.greek import ACCENTS, ACUTE, APOSTROPHES, CIRCUMFLEX, GRAVE, WORD_RE, bare, match_key, nfc

SOMEONE, WHO = "τις", "τίς"             # the two headwords
FORMS = {"τισ", "τι", "τινοσ", "τινι", "τινα", "τινεσ", "τινων", "τισι", "τισιν", "τινασ", "τινε", "τινοιν"}
# the words that lean on the one before them, as they're written when they do: without an accent
ENCLITIC = {match_key(w) for w in (
    "τις τι τινος τινι τινα τινες τινων τισι τισιν τινας του τῳ που ποτε πω πως πῃ πη ποι ποθεν ποθι τε γε τοι περ νυν "
    "νυ κε κεν ῥα θην μου μοι με σου σοι σε οὑ ἑο εὑ οἱ ἑ μιν νιν σφι σφιν σφισι σφισιν σφε σφεας σφεων εἰμι ἐστι "
    "ἐστιν ἐσμεν ἐστε εἰσι εἰσιν φημι φησι φησιν φαμεν φατε φασι φασιν ποτ’ τ’ γ’ κ’ ῥ’ μ’ σ’ ἐστ’ εἰσ’ τιν’ σφ’ "
    "φημ’ φασ’").split()}
# words without an accent of their own, which take one before an enclitic: εἴ τις
LEANING = {bare(w) for w in "ὁ ἡ οἱ αἱ ἐν εἰς ἐς ἐκ ἐξ εἰ ὡς οὐ οὐκ οὐχ".split()}
STRESSED = {match_key(w) for w in "εἴ οὔ οὔκ οὔχ".split()}      # ...and are nothing else when they have it
STOP = re.compile(r"[.;·!?:,\u037e\u0387()\[\]—–\"“”«»]")
NEAR = 60                       # how many letters round the word are looked at: more than any one word


def _accents(word: str) -> list[tuple[int, str]]:
    """[(syllable counted from the end, accent)]: ἄνθρωπός is [(3, acute), (1, acute)]."""
    vowels, found = [], []
    for ch in unicodedata.normalize("NFD", word.lower()):
        if ch in "αεηιουω":
            joined = vowels and vowels[-1][-1:] + ch in ("αι", "ει", "οι", "υι", "αυ", "ευ", "ου", "ηυ", "ωυ") \
                and vowels[-1][0] == "+"
            if joined:
                vowels[-1] = "." + vowels[-1][1:] + ch
            else:
                vowels.append("+" + ch)
        elif ch in ACCENTS:
            found.append((len(vowels), ch))
        elif ch == "\u0308" and vowels and vowels[-1][0] == ".":       # a diaeresis: two syllables after all
            vowels[-1:] = ["+" + vowels[-1][1:-1], "+" + vowels[-1][-1]]
        elif vowels and ch.isalpha():
            vowels[-1] = "." + vowels[-1][1:]
    n = len(vowels)
    return [(n - at + 1, a) for at, a in found]


def headword(text: str, start: int, end: int) -> str | None:
    """Which of the two the form at text[start:end] belongs to, SOMEONE or WHO, as far as the accents say; None if it
    isn't a form of theirs, or they don't."""
    form = text[start:end]
    elided = form[-1:] in APOSTROPHES
    letters = bare(form)
    if letters not in FORMS and not (elided and letters == "τιν"):
        return None
    marks = [ch for ch in unicodedata.normalize("NFD", form) if ch in ACCENTS]
    if not marks or GRAVE in marks:
        return SOMEONE
    if letters not in ("τισ", "τι"):
        first = _accents(form)[0][0] == (1 if elided else 2)
        return WHO if first and marks[0] == ACUTE else None if first else SOMEONE
    if marks[0] == CIRCUMFLEX or elided:        # (τῖς isn't Greek; τί’ isn't theirs)
        return None
    if form[0].isupper():                       # it starts a sentence, or what someone says
        return WHO
    after = WORD_RE.search(text, end, end + NEAR)
    if after is None or STOP.search(text, end, after.start()) or match_key(after.group()) not in ENCLITIC:
        return WHO                              # nothing for «τις» to have got its accent from
    before = None
    for before in WORD_RE.finditer(text, max(0, start - NEAR), start):
        pass
    if before is None or STOP.search(text, before.end(), start):
        return WHO                              # «τις» can't come first
    word = before.group()
    if word[-1:] in APOSTROPHES:
        return None
    if bare(word) == "μη" and GRAVE in unicodedata.normalize("NFD", word):       # μὴ τί οἱ: printed so for μή τί οἱ
        return None
    marks = _accents(word)
    if not marks:
        return WHO if bare(word) in LEANING else None
    if match_key(word) in STRESSED or len(marks) > 1:
        return SOMEONE
    at, accent = marks[0]
    if at == 1:                                 # σοφὸς τίς ἐστιν, σοφός τίς ἐστιν
        return {GRAVE: WHO, ACUTE: SOMEONE}.get(accent)
    if at == 3 or (at == 2 and accent == CIRCUMFLEX):       # ἄνθρωπος, δῶρον: would have a second accent
        return WHO
    return None


def settled(text: str, start: int, end: int, lemma: str) -> str | None:
    """The headword for the form at text[start:end], where the lemmatizer says `lemma`: SOMEONE, WHO, or None to keep
    what it says. A form that can only be someone is, whatever it says; one with the accents of who? may be another
    word (τίσιν, vengeance), so then it has to have said one of the two."""
    said = headword(text, start, end)
    mine = bare(lemma) in ("τισ", "τι")
    if said == WHO and not mine:
        return None
    if said is None and mine and GRAVE in unicodedata.normalize("NFD", lemma):
        return SOMEONE                          # its own name for it: τὶς
    return said


def settle(toks: list[tuple], text: str) -> list[tuple]:
    """A piece of text's words, [(start, end, form, headword, part of speech, features)], each with the right one of
    the two headwords."""
    out = []
    for tok in toks:
        start, end, form, lemma, pos, feats = tok
        now = settled(text, start, end, lemma) if bare(form)[:2] == "τι" else None
        if now is None or nfc(lemma) == now and not (now == SOMEONE and "PronType=Int" in feats):
            out.append(tok)
            continue
        said = [f for f in feats.split("|") if f]
        if bare(lemma) not in ("τισ", "τι"):    # taken for another word: what it is as this one
            pos, said = "PRON", [f for f in said if f.startswith(("Case=", "Number="))]
        elif now == SOMEONE:
            said = [f for f in said if f != "PronType=Int"]
        out.append((start, end, form, now, pos, "|".join(said)))
    return out
