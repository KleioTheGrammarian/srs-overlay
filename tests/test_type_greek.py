"""Greek typed on an English keyboard, a key at a time (lang/type_greek.py)."""
import os
import sys
import unicodedata
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.lang.greek import beta_to_unicode
from scriptorium.lang.type_greek import MARKS, typed

KEYS = {**{beta_to_unicode(k): k for k in "abgdezhqiklmncoprtufxyw"}, "σ": "s", "ς": "s"}
SIGNS = {v: k for k, v in MARKS.items()}


def type_out(keys: str) -> str:
    """What comes of typing these keys one after another."""
    text = ""
    for k in keys:
        got = typed(text, k)
        text = text + k if got is None else text[:len(text) - got[0]] + got[1]
    return text


def keys_for(text: str) -> str:
    """The keys that should give a Greek text."""
    out = ""
    for c in text:
        d = unicodedata.normalize("NFD", c)
        base = d[0].lower()
        out += (KEYS[base].upper() if d[0].isupper() else KEYS[base]) if base in KEYS else {"·": ":", "’": "'"}.get(c, c)
        out += "".join(SIGNS[m] for m in d[1:])
    return out


class TypeGreekTest(unittest.TestCase):
    def test_verse(self):
        for text in ("μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,", "ἄνδρα μοι ἔννεπε, Μοῦσα· εἷς δέ",
                     "τῷ ῥήτορι, αὐτός, υἱός, εὖ, ηὗρον, ᾧ ᾄδω", "σοφὸς σῶς", "Ὅμηρος, Ῥόδος, ἐὰν ᾖ, προΐαψεν ἀϋτή"):
            with self.subTest(text):
                self.assertEqual(type_out(keys_for(text)), text)

    def test_signs_are_still_signs(self):
        for keys, want in (("(lo/gos)", "(λόγος)"), ("(a)", "(ἀ"), ("(a))", "(ἀ)"), ("lo/gos/", "λόγος/"), ("e=", "ε="),
                           ("a||", "ᾳ|"), ("1/2 (3)", "1/2 (3)"), ("**mh=nis**", "**μῆνις**"), ("a/=", "ᾶ"), ("qea)", "θεα)"),
                           ("# a", "# α"), ("- s", "- σ"), ("j", "j"), ("a)(", "ἁ")):
            with self.subTest(keys):
                self.assertEqual(type_out(keys), want)

    def test_nothing_else(self):
        for key in ("", "ab", "é", "α", "1", " ", "\r", "?"):
            self.assertIsNone(typed("α", key))


if __name__ == "__main__":
    unittest.main()
