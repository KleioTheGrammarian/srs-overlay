"""Import Greek and Latin texts into the reading library.

Greek texts come from Perseus canonical-greekLit or OpenGreekAndLatin
First1KGreek, Latin texts from Perseus canonical-latinLit (all the same TEI/CTS
format). Every word is lemmatized (mapped to its dictionary headword) and
stored in library.db, which the app reads.

    python -m scriptorium.tools.build_library --starter                 the 10 Greek starter works
    python -m scriptorium.tools.build_library --starter la              the 10 Latin ones (or --starter-latin)
    python -m scriptorium.tools.build_library --works urn:cts:greekLit:tlg0032.tlg006 urn:cts:latinLit:phi0448.phi001 ...
    python -m scriptorium.tools.build_library --repo C:/path/to/canonical-greekLit   every work in a local clone
    python -m scriptorium.tools.build_library --catalog                 list every work in the three repositories
    python -m scriptorium.tools.build_library --works-file urns.txt     import the works listed in a file
    python -m scriptorium.tools.build_library --grade-catalog           give every work in the catalog a level
    python -m scriptorium.tools.build_library --own texts.json          import texts of your own (the app writes the file)

Lemmatizer for Greek: OdyCy (spaCy model grc_odycy_joint_sm) if it can be
imported, which reads words in their sentence; otherwise a frequency lookup
table from the same project (context-free, less accurate). Run this file with
the Python that has OdyCy installed to use it. For Latin: Whitaker's Words with
the dictionaries and core vocabulary in latin.db (latin_morph.py; build it
first with tools/build_latin.py), and LatinCy, which reads words in their
sentence, if it's installed (tools/install_latincy.py).

Every headword is then checked against the dictionaries (lexicon.db) and the
ones that aren't there are repaired with Morpheus (see lemmafix.py): elided
words, names, forms the lemmatizer copied unchanged. The Morpheus table is
downloaded once (12 MB) and kept as morph.db next to library.db.

Greek names: authors from Wikidata (by TLG number), titles from the
repositories' own catalogue files and the texts' headers.

Levels (grade.py): imported works are graded from their own words; works in the
catalog from the first 120 KB of each file (a few thousand words), lemmatized
with the lookup table. Grading the whole catalog downloads about 140 MB; works
already graded are skipped, so it can be stopped and run again.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import time

from scriptorium import paths
from scriptorium.importing.download import log
from scriptorium.importing.importers import IMPORTERS, Importer
from scriptorium.importing.levels import grade_catalog, grade_work
from scriptorium.importing.plain import read_plain
from scriptorium.importing.sources import STARTERS, build_catalog, from_github, from_repo, list_vulgate, load_catalog
from scriptorium.importing.tei import parse_tei
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang import grade
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES, lang_of_urn, word_re
from scriptorium.texts import own


def main():
    """Do what the command line asks: list the repositories' works, give them levels, import texts."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starter", action="append", nargs="?", const="grc", default=[], choices=list(STARTERS),
                    help="import the 10 starter works of a language: Greek, if none is named")
    ap.add_argument("--starter-latin", action="append_const", dest="starter", const="la",
                    help="the same as --starter la")
    ap.add_argument("--works", nargs="*", default=[], help="work URNs to download and import")
    ap.add_argument("--works-file", help="file with one work URN per line")
    ap.add_argument("--own", metavar="FILE", help="import texts of your own: the app writes them down in this file")
    ap.add_argument("--catalog", action="store_true", help="list every work in the three repositories")
    ap.add_argument("--grade-catalog", action="store_true", help="give every work in the catalog a level, "
                                                                "if it has none or an older version's")
    ap.add_argument("--regrade", action="store_true", help="with --grade-catalog: grade the others again too")
    ap.add_argument("--repo", help="local clone of canonical-greekLit, First1KGreek or canonical-latinLit")
    ap.add_argument("--engine", default="auto", choices=["auto", "odycy", "lookup"])
    ap.add_argument("--latincy", metavar="PYTHON", help="the Python LatinCy is installed in, to read Latin with it "
                                                        "(default: the one install_latincy.py made, if it's there)")
    ap.add_argument("--db", help="library database (default: the app's data folder)")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--langs", default=",".join(LANGUAGES),
                    help="with --grade-catalog: the languages to grade, comma-separated (all of them)")
    args = ap.parse_args()

    data = paths.data_dir()
    lib = LibraryWriter(args.db or os.path.join(data, "library.db"))
    importers = {lang: make(lib, data, args) for lang, make in IMPORTERS.items()}
    if args.catalog:
        build_catalog(lib)
    list_vulgate(lib)
    if args.grade_catalog:
        langs = {x.strip() for x in args.langs.split(",")}
        grade_catalog(lib, {lang: i for lang, i in importers.items() if lang in langs}, redo=args.regrade)
    if (args.catalog or args.grade_catalog) and not (args.starter or args.works or args.works_file or args.repo
                                                      or args.own):
        return
    urns = [urn for lang in STARTERS if lang in args.starter for urn in STARTERS[lang]] + args.works
    if args.works_file:
        with open(args.works_file, encoding="utf-8") as f:
            urns += [line.strip() for line in f if line.strip().startswith("urn:")]

    def wanted(urn: str) -> bool:
        """Is it still to import? With --skip-existing, not what's been read as well as it would be now."""
        row = lib.db.execute("SELECT engine FROM works WHERE urn=?", (urn,)).fetchone() if args.skip_existing else None
        return row is None or not importers[lang_of_urn(urn)].read_already(row[0])

    catalog = load_catalog(lib)

    def keep(urn: str, text: tuple | own.OwnText | None = None):
        """Import one text, from GitHub if it isn't given. One that fails is passed over, unless the
        library can't be written."""
        importer = importers[lang_of_urn(urn)]
        try:
            if isinstance(text, own.OwnText):
                import_own(importer, text)
            else:
                import_text(importer, urn, *(text or from_github(urn, catalog)))
        except sqlite3.Error as e:
            cant_save(lib, urn, e)
        except Exception as e:  # noqa: BLE001
            log(f"  {urn}: failed: {e}")

    for n, urn in enumerate(urns, 1):
        if wanted(urn):
            log(f"[{n}/{len(urns)}] Fetching {urn}…")
            keep(urn)
    if args.own:
        with open(args.own, encoding="utf-8") as f:
            mine = own.load(f.read())
        for text in mine:
            log(f"Reading {text.title}…")
            keep(text.urn, text)
    for urn, *text in from_repo(args.repo) if args.repo else []:
        if wanted(urn):
            keep(urn, text)
    for i in importers.values():
        i.close()
    log("Done.")


def import_text(importer: Importer, urn: str, meta: dict, edition: str, source: str, xml: bytes) -> None:
    """Read a text's XML and put it in the library."""
    t0 = time.time()
    marks: dict[int, list[tuple[int, str]]] = {}
    passages = parse_tei(xml, lang=importer.lang, sections=marks)
    if not passages:
        log(f"  {urn}: no {LANG_NAMES[importer.lang]} text found, skipped")
        return
    meta = dict(meta)
    importer.name(meta, urn, xml)
    save(importer, urn, meta, edition, source, passages, marks, t0)


def import_own(importer: Importer, text: own.OwnText) -> None:
    """Read a text of your own and put it in the library."""
    t0 = time.time()
    passages, marks, _ = read_plain(text.text, importer.lang, text.verse)
    if not passages:
        log(f"  {text.title}: no {LANG_NAMES[importer.lang]} text found, skipped")
        return
    save(importer, text.urn, {"author": text.author, "title": text.title}, "", own.SOURCE, passages, marks, t0)


def save(importer: Importer, urn: str, meta: dict, edition: str, source: str, passages: list, marks: dict,
         t0: float) -> None:
    """Find the headwords of a text's words, give it a level and put it in the library. t0: when it was begun."""
    lang, engine = importer.lang, importer.engine
    toks = importer.lemmatize(passages)
    if importer.core:
        meta["grade_info"] = grade.dump(grade_work(passages, toks, importer.core, lang))
    n = importer.lib.save_work(urn, meta, edition, source, passages, toks, engine.name, marks)
    words = word_re(lang)
    unrec = sum(1 for (_, kind, _), pt in zip(passages, toks) if kind not in ("sp", "h")
                for t in pt if words.fullmatch(t[2]) and t[4] not in ("PROPN", "PUNCT", "SYM")
                and (t[4] == "X" or not importer.known(t[3])))
    note = f", {unrec:,} not in the dictionaries" if importer.ready else ""
    log(f"  {', '.join(filter(None, (meta['author'], meta['title'])))}: {n:,} words{note}, {len(passages):,} passages "
        f"({time.time() - t0:.0f}s)")


def cant_save(lib: "LibraryWriter", urn: str, e: Exception):
    """The library database can't be written (busy for half a minute, or damaged):
    every text after this one would be lost the same way, so stop and say so."""
    try:
        lib.db.rollback()
    except sqlite3.Error:
        pass
    raise SystemExit(f"Stopped: {urn} couldn't be saved to the library ({e}). "
                     "The texts before it are saved; import the rest again.")


if __name__ == "__main__":
    main()
