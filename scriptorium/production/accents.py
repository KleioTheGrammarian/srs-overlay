"""Greek accents: telling them apart, and filling them in where they were left out."""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import Counter

from scriptorium.lang.greek import ACCENTS, ACUTE, APOSTROPHES, CIRCUMFLEX, GRAVE, ROUGH, SMOOTH, WORD_RE, nfc
from scriptorium.lang.languages import bare, match_key
from scriptorium.lang.lemmafix import Morph
from scriptorium.production.model import Choice
from scriptorium.production.words import ARTICLE, ENCLITIC, ENCLITIC_BARE, MISSING_FORMS, NO_ACCENT, PERSONAL


def letters(word: str) -> str:
    """A word without its accents, breathings kept: ἄνθρωπος → ἀνθρωπος."""
    d = unicodedata.normalize("NFD", word)
    return nfc("".join(ch for ch in d if ch not in ACCENTS))


def marks(word: str) -> list[tuple[int, str]]:
    """[(which syllable from the end, the accent)] of a Greek word."""
    d = unicodedata.normalize("NFD", word.lower().rstrip(APOSTROPHES))
    out, n = [], len(VOWELS.findall(d))
    for k, m in enumerate(VOWELS.finditer(d)):
        for ch in m.group():
            if ch in ACCENTS:
                out.append((n - k, ch))
    return out


_M = "̀-ͯ"
_DI = "̈"                  # a vowel with a diaeresis starts a syllable of its own
VOWELS = re.compile(rf"(?:(?:[αεου]ι|[αεοη]υ)(?![{_M}]*{_DI})|[αεηιουω])[{_M}]*")


def with_acute(word: str) -> str:
    """A final grave written as the acute it stands for: τὸν → τόν."""
    return nfc(unicodedata.normalize("NFD", word).replace(GRAVE, ACUTE))


def with_grave(word: str) -> str:
    """A final acute as it's written before another word: τόν → τὸν."""
    m = marks(word)
    if len(m) != 1 or m[0] != (1, ACUTE):
        return word
    return nfc(unicodedata.normalize("NFD", word).replace(ACUTE, GRAVE))


class Accents:
    """Fills in the accents and breathings of words typed without them. The commonest
    spelling is right for about nine words in ten, so the others are offered too."""

    def __init__(self, morph: Morph, library: sqlite3.Connection | None = None, table=()):
        self.morph, self.library = morph, library
        self._freq: dict[str, int] = {}
        self._seen: dict[str, list[str]] = {}       # words of real texts, which Morpheus may not have (Ξενοφῶν)
        for k in table:
            self._seen.setdefault(bare(k), []).append(k)

    def needs(self, word: str, plain: bool = False) -> bool:
        """Is a word missing its accent? (ὁ, ἐν, οὐ and the enclitics have none to miss;
        plain: the text has hardly any accents, so του is most likely τοῦ.)"""
        if word[-1:] in APOSTROPHES or any(ch in ACCENTS for ch in unicodedata.normalize("NFD", word)):
            return False
        return nfc(word.lower()) not in NO_ACCENT and (plain or nfc(word.lower()) not in _ENCLITIC_PLAIN)

    def spellings(self, word: str) -> list[str]:
        """Every way to accent a word, the commonest first, as it was typed otherwise."""
        db = self.morph.db
        if db is None:
            return []
        b = bare(word)
        found = {k for (k,) in db.execute("SELECT DISTINCT key FROM forms WHERE bare=?", (b,))}
        found |= {k for k in list(ARTICLE) + list(PERSONAL) + list(MISSING_FORMS) if bare(k) == b}
        found |= {nfc(w) for w in NO_ACCENT | _ENCLITIC_PLAIN if bare(w) == b}
        found |= {k for k in self._seen.get(b, ()) if marks(k)}
        found = {k for k in found if not re.search(r"[-\d]", k) and k[-1:] not in APOSTROPHES
                 and not any(unicodedata.combining(ch) for ch in k)}
        if any(ch in (SMOOTH, ROUGH, "ͅ") for ch in unicodedata.normalize("NFD", word)):
            same = {k for k in found if letters(k) == match_key(word)}      # it has its breathing
            found = same or found
        count = self.frequencies(found)
        out = sorted(found, key=lambda k: (-count.get(k, 0), k))
        top = count.get(out[0], 0) if out else 0
        if top:                         # a spelling in one text in a thousand is most likely a slip itself
            out = [k for k in out if count.get(k, 0) * 500 >= top or count.get(k, 0) >= 20] + \
                [k for k in out if not count.get(k)][:3 if top < 20 else 0]
        return [nfc(k[:1].upper() + k[1:]) if word[:1].isupper() else k for k in out[:8]]

    def frequencies(self, forms) -> dict[str, int]:
        """How often each spelling is in the treebanks and in your own texts."""
        want = [k for k in forms if k not in self._freq]
        if want and self.library is not None:
            got = Counter()
            for k in range(0, len(want), 400):
                part = want[k:k + 400]
                ask = ",".join("?" * len(part))
                for sql in (f"SELECT form_key, freq FROM lookup WHERE form_key IN ({ask})",
                            f"SELECT form_key, SUM(count) FROM work_forms WHERE form_key IN ({ask}) GROUP BY form_key"):
                    try:
                        for key, n in self.library.execute(sql, part):
                            got[key] += n or 0
                    except sqlite3.Error:
                        pass
            for k in want:
                self._freq[k] = got[k]
        return {k: self._freq.get(k, 0) for k in forms}

    def fill(self, text: str) -> tuple[str, list[Choice]]:
        """The text with its missing accents filled in, and what each filled-in word could
        be instead."""
        out, choices, last = [], [], 0
        words = list(WORD_RE.finditer(text))
        picked = []
        without = [m for m in words if self.needs(m.group())]
        plain = len(without) * 2 >= len(words)
        for m in words:
            opts = self.spellings(m.group()) if self.needs(m.group(), plain) else []
            picked.append((m, opts))
        size = 0
        for n, (m, opts) in enumerate(picked):
            between = text[last:m.start()]
            out.append(between)
            size += len(between)
            form = opts[0] if opts else m.group()
            if opts:
                after = words[n + 1] if n + 1 < len(words) else None
                alone = after is None or text[m.end():after.start()].strip()
                follows = "" if alone else (picked[n + 1][1] or [after.group()])[0]
                form = place(form, follows)
                opts = list(dict.fromkeys([form] + [place(o, follows) for o in opts[1:]]))
                if form != m.group() or len(opts) > 1:
                    choices.append(Choice(size, size + len(form), form, opts))
            out.append(form)
            size += len(form)
            last = m.end()
        out.append(text[last:])
        return "".join(out), choices


_ENCLITIC_PLAIN = {nfc(w) for w in "τις τι του τῳ που ποτε πω πως πῃ ποι ποθεν τε γε τοι περ νυν μου μοι με σου σοι σε "
                   "ἑ εἰμι ἐστι ἐστιν ἐσμεν ἐστε εἰσι εἰσιν φημι φησι φησιν φαμεν φατε φασι φασιν".split()}


def place(word: str, after: str) -> str:
    """A word's accent as it's written before another: a grave for a final acute, and a
    second accent before an enclitic (ἄνθρωπός τις)."""
    if not after:
        return word
    if bare(after) in ENCLITIC_BARE and match_key(after) in ENCLITIC and not marks(after):
        m = marks(word)
        if len(m) == 1 and (m[0] == (3, ACUTE) or m[0] == (2, CIRCUMFLEX)):
            d = unicodedata.normalize("NFD", word)
            last = list(VOWELS.finditer(d.lower()))[-1]
            at = last.end() - (1 if d[last.end() - 1:last.end()] == "ͅ" else 0)
            return nfc(d[:at] + ACUTE + d[at:])
        return word
    if match_key(word) in (match_key("τίς"), match_key("τί")):
        return word
    return with_grave(word)
