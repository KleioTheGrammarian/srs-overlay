"""Make tests/data/forms.json: the rows of the big tables of forms and dictionaries that a few dozen words need, so that the
tests can check their paradigms without the 200 MB of dictionaries.

    py maintenance/make_test_forms.py "<the folder with lexicon.db, morph.db and latin.db>"

It only reads that folder. Add a word to GREEK or LATIN below, run it again, and the tests can use the word.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scriptorium.lang.languages import match_key  # noqa: E402

OUT = os.path.join(ROOT, "tests", "data", "forms.json")
GREEK = """λόγος χώρα τιμή θάλασσα πολίτης δῶρον πόλις βασιλεύς γένος πρᾶγμα φύλαξ ἀνήρ ναῦς ὁδός σκότος τάφος τριήρης νοῦς
ἐλπίς δαίς ὑπόμνημα νεότης μυριάς ἄνθρωπος Ἀγαμέμνων πόλεμος
ἀγαθός δίκαιος ὅσος ὅμοιος πατρῷος ἑός ἀθάνατος σεμνός ἀληθής μέγας ἡδύς πᾶς πέμπτος πρότερος
ὁ οὗτος τίς τις ὅστις ἐγώ ἐμαυτοῦ τηλικοῦτος ὅδε τρεῖς δύο εἷς
λύω τιμάω ποιέω φαίνω λείπω ἀκούω δίδωμι ἵστημι ἀφίημι ἀνέχω εἰμί φημί οἶδα γίγνομαι ἀφικνέομαι τλάω ἔρχομαι""".split()
LATIN = """stella servus puer bellum fīlius deus rēx urbs mare vīs domus manus cornu diēs sinus mīlle parēns solum sōlum errō
bonus miser ācer levis vetus praesēns tōtus duo trēs dexter vānus
ego hic is īdem quī quis aliquis
amō moneō regō capiō audiō hortor sum possum eō exeō ferō volō fīō trādō edō ēdō coepī meminī caveō moveō incidō incīdō
sonō appellō absum licet servō""".split()


def opened(folder: str, name: str) -> sqlite3.Connection:
    """One of the tables, to read only."""
    return sqlite3.connect(f"file:{os.path.join(folder, name)}?mode=ro", uri=True)


def starts(db: sqlite3.Connection, keys: set[str], books: tuple[str, ...]) -> list:
    """[dictionary, headword, the runs of text its entry starts with] for each word."""
    found = []
    for k in sorted(keys):
        for book, head, runs in db.execute("SELECT dict, head, runs FROM entries WHERE key=? ORDER BY id", (k,)):
            if book in books:
                found.append([book, head, [[text[:60], style] for text, style, *_ in json.loads(zlib.decompress(runs))[:14]]])
    return found


def lines(rows) -> str:
    """A list or a dictionary as JSON, a row to a line."""
    def short(x) -> str:
        return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    if isinstance(rows, dict):
        return "{\n" + ",\n".join(f"{short(k)}: {short(v)}" for k, v in sorted(rows.items())) + "}"
    return "[\n" + ",\n".join(map(short, rows)) + "]"


def main():
    """Read the words' rows and write them."""
    folder = sys.argv[1]
    morph, lexicon, latin = (opened(folder, name) for name in ("morph.db", "lexicon.db", "latin.db"))
    greek: dict[str, dict[str, str]] = {}
    for word in GREEK:
        for lemma in {word} | {x for (x,) in morph.execute("SELECT lemma FROM forms WHERE key=? AND tag LIKE 'n-s%n-'",
                                                           (match_key(word),))}:                # νοῦς is under νόος
            for key, tag in morph.execute("SELECT key, tag FROM forms WHERE lemma=? ORDER BY tag, key", (lemma,)):
                forms = greek.setdefault(lemma, {})
                forms[tag] = f"{forms.get(tag, '')} {key}".strip()
    keys = {match_key(w) for w in LATIN}
    entries = [r for r in latin.execute("SELECT id, lemma, pos, which, var, info, freq, '' FROM wh_entries ORDER BY id")
               if match_key(r[1]) in keys]
    ids = {r[0] for r in entries}
    data = {
        "greek": greek,
        "lsj": starts(lexicon, {match_key(w) for w in GREEK}, ("lsj",)),
        "infl": latin.execute("SELECT pos, which, var, feats, stem, ending, freq FROM wh_infl").fetchall(),
        "entries": entries,
        "stems": [r for r in latin.execute("SELECT stem, n, entry FROM wh_stems") if r[2] in ids],
        "core": [r for r in latin.execute("SELECT key, head, rank, gloss, pos, card FROM core") if r[0] in keys],
        "latin": starts(latin, keys, ("lewis", "ls")),
    }
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("{\n" + ",\n".join(f'"{name}": {lines(rows)}' for name, rows in data.items()) + "\n}\n")
    print(f"{OUT}: {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    main()
