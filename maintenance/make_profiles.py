"""Makes resources/profiles/greek.db and latin.db: which words every text of the catalog has, and how often, so that
the app can tell how much of a text you'd know before you download it (texts/profiles.py; resources/profiles/README.md).

    python -m maintenance.make_profiles read FOLDER [FOLDER…] --to SAMPLES.db [--part 1/4] [--whole]
    python -m maintenance.make_profiles write SAMPLES.db [SAMPLES.db…]

FOLDER has the collections' files, named after the texts (tlg0012.tlg001.xml); the first 120 KB of each are enough. `read`
imports a sample of each into a library of its own, as the app would import the text: run it with the Python that has OdyCy,
and with LatinCy installed. The dictionaries, and the names if there's a library.db, are those of the data folder
(SCRIPTORIUM_DATA). It goes on where it stopped. With --part, several can run at once, each with a library of its own; it
takes about an hour of one processor for every 1,000 texts, and 1.5 GB of memory. --whole imports all of each text, to compare with. `write` puts
them all in the list."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import xml.etree.ElementTree as ET

from scriptorium import paths
from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab
from scriptorium.importing.download import log
from scriptorium.importing.importers import IMPORTERS
from scriptorium.importing.levels import grade_work
from scriptorium.importing.tei import parse_tei
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import grade
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of_urn, word_re
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.profiles import FOLDER, SAMPLE, Listed, write

BLOCK = 400             # they're taken from all over it, so many together, if all of it is there
NAMESPACES = {"tlg": "greekLit", "phi": "latinLit", "stoa": "latinLit"}


def urn_of(name: str, catalog: dict[str, str]) -> str | None:
    """The urn of the text that a file is named after: the catalog's (some of First1KGreek's have numbers like a Latin
    text's), or else by its number."""
    if name in catalog:
        return catalog[name]
    kind = next((n for n in NAMESPACES if name.startswith(n)), None)
    return f"urn:cts:{NAMESPACES[kind]}:{name}" if kind else None


def sample(passages: list[tuple], words, most: int = SAMPLE) -> tuple[list[tuple], int]:
    """At most so many words of a text, from the whole of it, and how many it has."""
    sizes = [0 if kind in ("sp", "h") else len(words.findall(text)) for _, kind, text in passages]
    total = sum(sizes)
    if total <= most:
        return passages, total
    blocks, size = [[]], 0
    for p, n in zip(passages, sizes):
        if size >= BLOCK:
            blocks.append([])
            size = 0
        blocks[-1].append(p)
        size += n
    step = total / most
    keep = {int(k * step) for k in range(int(len(blocks) / step) + 1)}
    return [p for k, block in enumerate(blocks) if k in keep for p in block], total


def read(folders: list[str], to: str, part: str, whole: bool, only: set[str]):
    """Import a sample of every text in the folders, or of every nth one."""
    k, n = map(int, part.split("/"))
    files = sorted({os.path.splitext(f)[0]: os.path.join(d, f) for d in folders for f in os.listdir(d)
                    if f.endswith(".xml") and (not only or os.path.splitext(f)[0] in only)}.items())
    lib = LibraryWriter(to)
    names = os.path.join(paths.data_dir(), "library.db")
    if os.path.exists(names) and not lib.names():
        with sqlite3.connect(f"file:{names.replace(os.sep, '/')}?mode=ro", uri=True) as db:
            lib.db.executemany("INSERT INTO names VALUES (?, ?)", db.execute("SELECT id, grc FROM names").fetchall())
        lib.db.commit()
    catalog = {u.split(":")[-1]: u for u in _names()} if os.path.exists(names) else {}
    args = argparse.Namespace(engine="auto", latincy=None, catalog=False)
    importers, done, t = {}, {u for u, in lib.db.execute("SELECT urn FROM works")}, time.time()
    for i, (name, path) in enumerate(files[k - 1::n], 1):
        urn = urn_of(name, catalog)
        if urn is None or urn in done:
            continue
        lang = next(code for code, its in LANGUAGES.items() if its.namespace == urn.split(":")[2])
        if lang not in importers:
            importers[lang] = IMPORTERS[lang](lib, paths.data_dir(), args)
        importer = importers[lang]
        with open(path, "rb") as f:
            xml = f.read()
        cut = b"</TEI" not in xml[-200:]
        try:
            passages = parse_tei(xml, partial=cut, lang=lang)
        except ET.ParseError as e:
            log(f"  {name}: {e}")
            continue
        some, total = (passages, sum(len(word_re(lang).findall(p[2])) for p in passages)) if whole else sample(
            passages, word_re(lang))
        toks = importer.lemmatize(some)
        info = grade.dump(grade_work(some, toks, importer.core, lang))
        # how many words there are in all: if it's only the start of it, by the size of the file
        lib.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (f"size:{urn}", json.dumps(
            {"words": total, "read": len(xml), "cut": cut})))
        lib.save_work(urn, {"author": "", "title": name, "grade_info": info}, "", "", some, toks, importer.engine.name)
        if i % 20 == 0:
            log(f"{i} of {len(files[k - 1::n])} ({time.time() - t:.0f}s)")
    for importer in importers.values():
        importer.close()
    log(f"Done ({time.time() - t:.0f}s).")


def _names() -> dict[str, tuple]:
    """{urn: its author and title in English and in its own language, and the collection it's in}, by the catalog."""
    path = os.path.join(paths.data_dir(), "library.db")
    with sqlite3.connect(f"file:{path.replace(os.sep, '/')}?mode=ro", uri=True) as db:
        greek = dict(db.execute("SELECT id, grc FROM names"))
        return {urn: (author or "", title or "", author_grc or greek.get(urn.split(":")[-1].split(".")[0], ""), title_grc or "",
                      source, size or 0) for urn, author, title, author_grc, title_grc, source, size in db.execute(
                "SELECT urn, author, title, author_grc, title_grc, source, size FROM catalog")}


def make(libraries: list[str], folder: str) -> dict[str, int]:
    """Write the lists of every language from what `read` made, and return how many texts each has. The words are counted
    by the app itself (core/vocab.py), as somebody without any cards."""
    names, texts = _names(), {}
    for path in libraries:
        vocab = Vocab(Store(":memory:"), Library(path), Lexicon(os.path.join(paths.data_dir(), "lexicon.db")))
        for w in vocab.library.works():
            urn = w["urn"]
            words = dict(vocab.coverage(urn).counts)
            if urn not in names or not words:
                continue
            row, = vocab.library.q("SELECT value FROM meta WHERE key = ?", (f"size:{urn}",)).fetchone()
            its, (*named, size) = json.loads(row), names[urn]
            whole = its["words"] * max(1, size / its["read"]) if its["cut"] else its["words"]
            texts.setdefault(lang_of_urn(urn), {})[urn] = Listed(
                urn, *named, int(whole), sum(words.values()), w["grade_info"]), words
    for lang, its in texts.items():
        write(os.path.join(folder, f"{LANG_NAMES[lang].lower()}.db"), list(its.values()))
    return {lang: len(its) for lang, its in texts.items()}


def main():
    """Read the command line, and do it."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_subparsers(dest="what", required=True)
    r = what.add_parser("read")
    r.add_argument("folders", nargs="+")
    r.add_argument("--to", required=True)
    r.add_argument("--part", default="1/1")
    r.add_argument("--whole", action="store_true")
    r.add_argument("--only", help="a file with the texts to read, one a line")
    w = what.add_parser("write")
    w.add_argument("libraries", nargs="+")
    w.add_argument("--to", default=FOLDER, help="where to (the program's own folder, if it doesn't say)")
    args = ap.parse_args()
    if args.what == "read":
        only = set(open(args.only, encoding="utf-8").read().split()) if args.only else set()
        read(args.folders, args.to, args.part, args.whole, only)
    else:
        for lang, n in make(args.libraries, args.to).items():
            print(f"{LANG_NAMES[lang]}: {n:,} texts")


if __name__ == "__main__":
    sys.exit(main())
