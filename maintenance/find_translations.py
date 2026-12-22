"""Makes resources/translations/translations.json, the list of the library's texts that have an English translation
(resources/translations/README.md has its format), from what the collections have.

  python -m maintenance.find_translations FOLDER [--library LIBRARY_DB] [--report FILE.tsv] [--write]

FOLDER is where the files are kept: about 400 MB, downloaded the first time (some ten minutes). The library.db (the
app's own, if none is given) is only read, for its catalog.

Every translation is lined up with its original, as the app does it (texts/translations.py), and is only listed if
that comes out right. Whether it does is judged by the names in it: Ariovistus is in what goes with chapter 1.31 of the
Gallic War, and not in what goes with another. One whose chapters don't match can still be listed for its books. The
report has the figures for each. "poor" is how much of it has fewer than a quarter of the names it should: read some of that
beside the original. Some poets just use other names (the Fables, by Smart), but if it's the numbers that are different, that
goes in translation_numbers.py."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import statistics
import sys
import time
import unicodedata
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

from maintenance.translation_numbers import LEAVE_OUT, numbers_of
from scriptorium import paths
from scriptorium.importing.sources import REPOSITORIES, SOURCES, TREES
from scriptorium.importing.tei import parse_tei
from scriptorium.importing.translation_tei import parse_translation
from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts.numbering import Numbering
from scriptorium.texts.translations import LIST, OWN_LINE, Lined

NAMESPACE = {"greekLit": "greekLit", "first1k": "greekLit", "latinLit": "latinLit"}
GREEK = dict(zip("αβγδεζηθικλμνξοπρσςτυφχψω", ("a", "b", "g", "d", "e", "z", "e", "t", "i", "c", "l", "m", "n", "x", "o", "p", "r",
                                             "s", "s", "t", "u", "f", "c", "ps", "o")))
SAME = [("ch", "c"), ("k", "c"), ("ph", "f"), ("th", "t"), ("rh", "r"), ("j", "i"), ("y", "u"), ("v", "u"), ("w", "u"), ("ae", "e"),
        ("ai", "e"), ("oe", "e"), ("oi", "e"), ("ei", "i"), ("ou", "u")]
SHIFTS = (-3, -2, -1, 1, 2, 3)
BETTER = 1.25           # how many times more names have to be in the right passage than in one just before or after it
ENOUGH = 6              # and how many more, for that to say anything
FEW = 0.2               # if fewer of its names than this are in the right passage, it has to be twice as many


def _get(url: str, path: str):
    """Download a file, unless it's there. Tried three times."""
    if os.path.exists(path):
        return
    for wait in (1, 4, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "scriptorium-library/1.0"}), timeout=60) as r:
                data = r.read()
            with open(path + ".part", "wb") as f:
                f.write(data)
            os.replace(path + ".part", path)
            return
        except OSError:
            if not wait:
                raise
            time.sleep(wait)


def there_are(folder: str) -> dict[str, list[tuple[str, str]]]:
    """The English files the collections have: {urn: [(source, file name)]}"""
    out: dict[str, list] = {}
    for source, url in TREES.items():
        path = os.path.join(folder, REPOSITORIES[source] + ".json")
        _get(url, path)
        with open(path, encoding="utf-8") as f:
            for x in json.load(f)["tree"]:
                m = re.fullmatch(r"data/(\w+)/(\w+)/(\1\.\2\.[\w-]+-eng\w*)\.xml", x["path"])
                if m:
                    out.setdefault(f"urn:cts:{NAMESPACE[source]}:{m[1]}.{m[2]}", []).append((source, m[3]))
    return out


WORDS = re.compile(r"[^\W\d_]{4,}")


def names(text: str, common: set[str]) -> set[str]:
    """The names in some Greek, Latin or English, as the first letters of what's the same in all three. common: the words
    that are elsewhere without a capital."""
    out = set()
    for w in WORDS.findall(unicodedata.normalize("NFC", text)):
        if not w[0].isupper() or w.lower() in common:
            continue
        bare = "".join(c for c in unicodedata.normalize("NFD", w) if not unicodedata.combining(c)).lower()
        if "α" <= bare[0] <= "ω":
            bare = ("h" if "\u0314" in unicodedata.normalize("NFD", w[:2]) else "") + bare
            bare = bare.replace("αι", "e").replace("οι", "e").replace("ει", "i").replace("ου", "u").replace("γγ", "νγ")
            bare = "".join(GREEK.get(c, c) for c in bare)
        for a, b in SAME:
            bare = bare.replace(a, b)
        out.add(re.sub(r"(.)\1", r"\1", bare)[:4])
    return out


def judge(numbering: Numbering, passages: list, translation, levels: int, numbers: dict) -> dict:
    """How well a translation lines up with a text."""
    lined = Lined(numbering, translation, levels, numbers)
    n, places = len(numbering.places), lined.places
    out = {"places": n, "marked": len(places), "names": 0, "right": 0, "beside": 0, "off": 0.0, "poor": 0.0}
    if not places:
        return out
    small, english = ({w for t in texts for w in WORDS.findall(unicodedata.normalize("NFC", t)) if w.islower()}
                      for texts in ((p[3] for p in passages), (b.text for b in translation.blocks)))
    here, there, lengths = [], [], []
    for i, k in enumerate(places):
        m = lined.at(k)
        a, b = numbering.places[k], numbering.places[m.last + 1] if m.last + 1 < n else None
        its = [p[3] for p in passages[a.passage:b.passage + 1 if b else None]]
        if b:
            its[-1] = its[-1][:b.at]
        its[0] = its[0][a.at:]
        (x, p), (y, q) = m.start, m.end
        eng = [t.text for t in translation.blocks[x:y + 1]]
        eng[-1] = eng[-1][:q]
        eng[0] = eng[0][p:]
        here.append(names(" ".join(its), small))
        there.append(names(" ".join(eng), english))
        lengths.append(math.log((sum(map(len, eng)) + 20) / (sum(map(len, its)) + 20)))
    out["names"] = sum(map(len, here))
    out["right"] = sum(len(a & b) for a, b in zip(here, there))
    if len(here) > 3:
        out["beside"] = max(sum(len(its & there[i + d]) for i, its in enumerate(here) if 0 <= i + d < len(there)) for d in SHIFTS)
    parts, so_far, found = [], 0, 0                     # a stretch at a time, of twenty names
    for its, eng in zip(here, there):
        so_far, found = so_far + len(its), found + len(its & eng)
        if so_far >= 20:
            parts.append(found / so_far < 0.25)
            so_far = found = 0
    out["poor"] = round(sum(parts) / len(parts), 2) if parts else 0.0
    middle = statistics.median(lengths)
    out["off"] = round(sum(abs(x - middle) > math.log(3) for x in lengths) / len(lengths), 3)
    return out


def good(j: dict) -> bool:
    """Whether a translation lines up well enough to be listed."""
    if j["places"] == 1:                        # all of it goes with all of it (the Hippocratic Oath)
        return True
    if not j["marked"]:
        return False
    if j["marked"] <= 3 or j["names"] < 6 * ENOUGH:         # too few to tell by: by how long the passages are, then
        return j["off"] <= 0.15
    times = BETTER if j["right"] >= FEW * j["names"] else 2
    return j["right"] >= times * j["beside"] and j["right"] - j["beside"] >= ENOUGH


def look_into(job: tuple) -> list[dict]:
    """All the translations of one text."""
    urn, folder, files = job
    base = {"urn": urn}
    try:
        with open(os.path.join(folder, "originals", urn.split(":")[-1] + ".xml"), "rb") as f:
            sections: dict = {}
            text = parse_tei(f.read(), lang=lang_of_urn(urn), sections=sections)
        passages = [(i, *p) for i, p in enumerate(text)]
        numbering = Numbering(passages, sections)
    except Exception as e:  # noqa: BLE001  (the app can't import it either)
        return [{**base, "file": f, "error": f"original: {e}"} for _, f in files]
    out = []
    for source, name in files:
        row = {**base, "source": source, "file": name, "levels": 0}
        try:
            with open(os.path.join(folder, "translations", name + ".xml"), "rb") as f:
                translation = parse_translation(f.read())
            row.update(translation.about, numbers=numbers_of(name, numbering, translation))
            j = judge(numbering, passages, translation, 0, row["numbers"])
            deep = max((len(m.path) for m in translation.marks if m.path[-1][0] != OWN_LINE), default=0)
            for levels in range(deep - 1, 0, -1):
                if good(j):
                    break
                fewer = judge(numbering, passages, translation, levels, row["numbers"])
                if good(fewer) and fewer["marked"] > 1:
                    j, row["levels"] = fewer, levels
            row.update(j, listed=good(j) and name not in LEAVE_OUT)
        except Exception as e:  # noqa: BLE001
            row["error"] = f"{type(e).__name__}: {e}"
        out.append(row)
    return out


def main():
    """The command line."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder")
    p.add_argument("--library")
    p.add_argument("--report")
    p.add_argument("--write", action="store_true", help="write the list; without it, only say what would be in it")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    for d in ("", "originals", "translations"):
        os.makedirs(os.path.join(a.folder, d), exist_ok=True)
    db = sqlite3.connect(f"file:{a.library or os.path.join(paths.data_dir(), 'library.db')}?mode=ro", uri=True)
    catalog = {urn: (source, edition) for urn, source, edition in db.execute("SELECT urn, source, edition FROM catalog")}
    db.close()
    english = {urn: files for urn, files in there_are(a.folder).items() if urn in catalog}

    def url(source: str, name: str) -> str:
        group, work = name.split(".")[:2]
        return f"{SOURCES[source]}/{group}/{work}/{name}.xml"

    wanted = [(url(*catalog[u]), os.path.join(a.folder, "originals", u.split(":")[-1] + ".xml")) for u in english]
    wanted += [(url(s, f), os.path.join(a.folder, "translations", f + ".xml")) for files in english.values() for s, f in files]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda x: _get(*x), wanted))
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        rows = [r for its in pool.map(look_into, [(u, a.folder, f) for u, f in sorted(english.items())], chunksize=4) for r in its]

    if a.report:
        keys = ["urn", "file", "title", "translator", "year", "licence", "listed", "levels", "places", "marked", "names", "right",
                "beside", "off", "poor", "error"]
        with open(a.report, "w", encoding="utf-8", newline="") as f:
            f.write("\t".join(keys) + "\n")
            f.writelines("\t".join(str(r.get(k, "")) for k in keys) + "\n" for r in rows)
    texts: dict[str, list] = {}
    rows = sorted((r for r in rows if r.get("listed")), key=_best_first)
    for r in rows:
        who = r["translator"]
        if "Rainbow Missions" in who:           # the World English Bible, which for the Old Testament isn't from the Greek
            who = "World English Bible" + ", from the Hebrew" * (":tlg0527." in r["urn"])
        entry = [r["source"], r["file"], who, r["year"]]
        texts.setdefault(r["urn"], []).append(entry + ([r["levels"], r["numbers"]] if r["numbers"] else
                                                       [r["levels"]] if r["levels"] else []))
    print(f"{len(english)} texts have an English translation; {len(texts)} of them, with {len(rows)} translations, line up.")
    if a.write:
        os.makedirs(os.path.dirname(LIST), exist_ok=True)
        with open(LIST, "w", encoding="utf-8", newline="\n") as f:
            f.write('{\n"texts": {\n')
            f.write(",\n".join(f"{json.dumps(u)}: {json.dumps(its, ensure_ascii=False)}" for u, its in texts.items()))
            f.write("\n}\n}\n")
        print(f"Written to {LIST}")


def _best_first(r: dict) -> tuple:
    """How a text's translations are put in order: the one that's divided most finely first. Of two as fine, the one with
    the lower -eng number: that's the closer one (Murray's Iliad before Butler's, the Loeb Plutarch before Goodwin's)."""
    number = re.search(r"-eng(\d*)", r["file"])
    return (r["urn"], r["levels"] > 0, -round(math.log2(max(r["marked"], 1) / r["places"]) * 2),
            int(number[1] or 0) if number else 0, r["file"])


if __name__ == "__main__":
    main()
