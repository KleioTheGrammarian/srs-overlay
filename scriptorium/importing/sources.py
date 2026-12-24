"""Where texts come from: Perseus and First1KGreek on GitHub (or a local clone), and the catalog of all they have."""
from __future__ import annotations

import glob
import json
import os
import re
import time
import urllib.error
import xml.etree.ElementTree as ET

from scriptorium.importing import vulgate
from scriptorium.importing.download import fetch, log
from scriptorium.importing.names import KNOWN_TITLES, LATIN_AUTHORS, tei_title, work_metadata
from scriptorium.importing.writer import LibraryWriter
from scriptorium.lang.languages import LANGUAGES, LANG_NAMES, lang_of_urn

SOURCES = {
    "greekLit": "https://raw.githubusercontent.com/PerseusDL/canonical-greekLit/master/data",
    "first1k": "https://raw.githubusercontent.com/OpenGreekAndLatin/First1KGreek/master/data",
    "latinLit": "https://raw.githubusercontent.com/PerseusDL/canonical-latinLit/master/data",
}
TREES = {
    "greekLit": "https://api.github.com/repos/PerseusDL/canonical-greekLit/git/trees/master?recursive=1",
    "first1k": "https://api.github.com/repos/OpenGreekAndLatin/First1KGreek/git/trees/master?recursive=1",
    "latinLit": "https://api.github.com/repos/PerseusDL/canonical-latinLit/git/trees/master?recursive=1",
}
SAMPLE_BYTES = 120_000          # how much of each text in the catalog is read to give it a level (levels.py)
SOURCE_LANG = {"greekLit": "grc", "first1k": "grc", "latinLit": "la"}
REPOSITORIES = {"greekLit": "canonical-greekLit", "first1k": "First1KGreek", "latinLit": "canonical-latinLit"}
STARTER = [
    "urn:cts:greekLit:tlg0032.tlg006",   # Xenophon, Anabasis
    "urn:cts:greekLit:tlg0059.tlg001",   # Plato, Euthyphro
    "urn:cts:greekLit:tlg0059.tlg002",   # Plato, Apology
    "urn:cts:greekLit:tlg0059.tlg003",   # Plato, Crito
    "urn:cts:greekLit:tlg0540.tlg001",   # Lysias 1, On the Murder of Eratosthenes
    "urn:cts:greekLit:tlg0031.tlg004",   # Gospel of John
    "urn:cts:greekLit:tlg0012.tlg001",   # Homer, Iliad
    "urn:cts:greekLit:tlg0016.tlg001",   # Herodotus, Histories
    "urn:cts:greekLit:tlg0011.tlg002",   # Sophocles, Antigone
    "urn:cts:greekLit:tlg0006.tlg003",   # Euripides, Medea
]
LATIN_STARTER = [
    "urn:cts:latinLit:phi0448.phi001",   # Caesar, Gallic War
    "urn:cts:latinLit:phi0474.phi013",   # Cicero, Against Catiline
    "urn:cts:latinLit:phi0472.phi001",   # Catullus
    "urn:cts:latinLit:phi0690.phi003",   # Vergil, Aeneid
    "urn:cts:latinLit:phi0959.phi006",   # Ovid, Metamorphoses
    "urn:cts:latinLit:phi0631.phi001",   # Sallust, Catiline
    "urn:cts:latinLit:phi0588.abo023",   # Nepos, Hannibal
    "urn:cts:latinLit:phi1318.phi001",   # Pliny the Younger, Letters
    "urn:cts:latinLit:phi0893.phi001",   # Horace, Odes
    "urn:cts:latinLit:phi0975.phi001",   # Phaedrus, Fables
]
STARTERS = {"grc": STARTER, "la": LATIN_STARTER}


class GreekListing:
    """What to make of what the repositories say of a Greek work. Their catalogue files have its title; its author's
    Greek name comes from elsewhere (names.ensure_names, by the number of the author)."""
    title_in_text = False               # is a missing title worth looking for in the text's own header?

    def edition(self, files: list[tuple[str, int]]) -> tuple[str, int]:
        """The file to take of a work's (name, size), in order: the last, which is the newest edition."""
        return files[-1]

    def author(self, meta: dict, group: str, names: dict[str, str]) -> None:
        """Fill in the author's names as far as the catalogue file didn't say. names: Greek names by group."""
        meta["author_grc"] = names.get(group, "")


class LatinListing(GreekListing):
    """The same for a Latin work. The names of authors are in a table here (names.LATIN_AUTHORS)."""
    title_in_text = True

    def edition(self, files):
        """Several files are other editions of it (Livy's four): the fullest."""
        return max(files, key=lambda e: e[1])

    def author(self, meta, group, names):
        """The author's English and Latin names."""
        english, latin = LATIN_AUTHORS.get(group, ("", ""))
        meta["author"] = meta["author"] or english
        meta["author_grc"] = meta.get("author_grc") or latin


LISTINGS = {"grc": GreekListing(), "la": LatinListing()}


def from_github(urn: str, catalog: dict | None = None):
    """Download one work from the repositories, as (metadata, edition, source, XML). The catalog, if it has
    the work, says where it is; otherwise each repository of its language is tried. Raises LookupError if
    none has it."""
    if urn in vulgate.books():                   # (that one isn't on GitHub)
        c = next(r for r in vulgate.rows() if r["urn"] == urn)
        return {k: c[k] for k in ("title", "author", "title_grc", "author_grc")}, f"{urn}.ebible-lat1", vulgate.SOURCE, \
            vulgate.fetch_book(urn)
    m = re.match(rf"urn:cts:({'|'.join(l.namespace for l in LANGUAGES.values())}):(\w+)\.(\w+)", urn)
    if not m:
        raise ValueError(f"not a work URN: {urn}")
    _, group, work = m.groups()
    lang = lang_of_urn(urn)
    if catalog and urn in catalog:               # the catalog already knows where it is
        c = catalog[urn]
        base = SOURCES[c["source"]]
        meta = {"title": c["title"], "author": c["author"], "title_grc": c.get("title_grc") or "",
                "author_grc": c.get("author_grc") or ""}
        edition = f"{urn}.{c['edition'].split('.')[-1]}"
        return meta, edition, c["source"], fetch(f"{base}/{group}/{work}/{c['edition']}.xml")
    unreachable = None
    for source, base in SOURCES.items():
        if SOURCE_LANG[source] != lang:
            continue
        try:
            cts_work = fetch(f"{base}/{group}/{work}/__cts__.xml")
        except urllib.error.HTTPError:          # not in this repository
            continue
        except Exception as e:  # noqa: BLE001  couldn't reach it (no internet?): say so, not "not found"
            unreachable = e
            continue
        try:
            cts_group = fetch(f"{base}/{group}/__cts__.xml")
        except Exception:  # noqa: BLE001
            cts_group = None
        meta = work_metadata(cts_work, cts_group, lang)
        if not meta["editions"]:
            continue
        edition = meta["editions"][-1]
        fname = edition.split(":")[-1] + ".xml"
        xml = fetch(f"{base}/{group}/{work}/{fname}")
        if LISTINGS[lang].title_in_text and not meta["title_grc"]:
            meta["title_grc"] = meta["title"] = meta["title"] or tei_title(xml)
        return meta, edition, source, xml
    if unreachable is not None:
        raise unreachable
    raise LookupError(f"{urn}: not found in " + " or ".join(
        REPOSITORIES[source] for source, its in SOURCE_LANG.items() if its == lang))


def from_repo(repo: str):
    """Every work in a local clone of one of the repositories, as (urn, metadata, edition, source, XML), each
    in its last edition. Which repository it is is told by the folder's name."""
    low = repo.lower()
    source = next((s for s in list(SOURCES)[1:] if s.lower() in low), "greekLit")
    lang = SOURCE_LANG[source]
    for work_cts in sorted(glob.glob(os.path.join(repo, "data", "*", "*", "__cts__.xml"))):
        wdir = os.path.dirname(work_cts)
        group_cts = os.path.join(os.path.dirname(wdir), "__cts__.xml")
        with open(work_cts, "rb") as f:
            cw = f.read()
        cg = None
        if os.path.exists(group_cts):
            with open(group_cts, "rb") as f:
                cg = f.read()
        meta = work_metadata(cw, cg, lang)
        for edition in meta["editions"][-1:]:
            path = os.path.join(wdir, edition.split(":")[-1] + ".xml")
            if os.path.exists(path):
                with open(path, "rb") as f:
                    urn = edition.rsplit(".", 1)[0]
                    yield urn, meta, edition, source, f.read()


def build_catalog(lib: "LibraryWriter"):
    """List every work in the repositories (every Greek one in canonical-greekLit
    and First1KGreek, every Latin one in canonical-latinLit), with its author,
    title and size, so the app can offer them for import."""
    from concurrent.futures import ThreadPoolExecutor
    rows: dict[str, tuple] = {}
    names = lib.names()
    graded = {(u, e): g for u, e, g in lib.db.execute("SELECT urn, edition, grade_info FROM catalog")}
    for source, tree_url in TREES.items():
        base = SOURCES[source]
        lang = SOURCE_LANG[source]
        listing = LISTINGS[lang]
        tree = json.loads(fetch(tree_url))["tree"]
        works: dict[tuple[str, str], list[tuple[str, int]]] = {}
        for x in tree:
            m = re.match(rf"data/([^/]+)/([^/]+)/([^/]+-{LANGUAGES[lang].file_code}\d*)\.xml$", x["path"])
            if m:
                works.setdefault((m.group(1), m.group(2)), []).append((m.group(3), x.get("size", 0)))
        log(f"{source}: {len(works)} {LANG_NAMES[lang]} works; reading their titles…")

        def get(url):
            try:
                return fetch(url)
            except Exception:  # noqa: BLE001
                return None

        def get_part(url):
            try:
                return fetch(url, 8000)
            except Exception:  # noqa: BLE001
                return None

        groups = sorted({g for g, _ in works})
        with ThreadPoolExecutor(16) as ex:
            group_cts = dict(zip(groups, ex.map(lambda g: get(f"{base}/{g}/__cts__.xml"), groups)))
            keys = sorted(works)
            work_cts = list(ex.map(lambda k: get(f"{base}/{k[0]}/{k[1]}/__cts__.xml"), keys))
        untitled = []
        for (group, work), cw in zip(keys, work_cts):
            edition, size = listing.edition(sorted(works[(group, work)]))
            urn = f"urn:cts:{LANGUAGES[lang].namespace}:{group}.{work}"
            meta = {"title": "", "author": "", "title_grc": "", "author_grc": ""}
            if cw:
                try:
                    meta = work_metadata(cw, group_cts.get(group), lang)
                except ET.ParseError:
                    pass
            listing.author(meta, group, names)
            if listing.title_in_text and not meta["title"]:
                untitled.append((urn, group, work, edition))
            if urn in rows and rows[urn][3] == "greekLit":
                continue                       # Perseus first when both have it
            rows[urn] = (urn, meta["author"] or group, meta["title"] or work, source, edition, size,
                         meta["author_grc"], KNOWN_TITLES.get(urn) or meta["title_grc"],
                         graded.get((urn, edition)))       # same file as before: same level
        if untitled:                           # no title in the catalogue file: read the text's header
            with ThreadPoolExecutor(8) as ex:
                heads = list(ex.map(lambda u: get_part(f"{base}/{u[1]}/{u[2]}/{u[3]}.xml"), untitled))
            for (urn, *_), head in zip(untitled, heads):
                t = tei_title(head) if head else ""
                if t:
                    r = list(rows[urn])
                    r[2], r[7] = t, t
                    rows[urn] = tuple(r)
    if "latinLit" in TREES:                    # the Latin Bible, which is in none of them
        rows |= {r["urn"]: tuple(r[k] for k in ("urn", "author", "title", "source", "edition", "size", "author_grc",
                                                "title_grc",
                                                "grade_info")) for r in vulgate.rows()}
    lib.db.execute("DELETE FROM catalog")
    lib.db.executemany("INSERT INTO catalog (urn, author, title, source, edition, size, author_grc, "
                       "title_grc, grade_info) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", list(rows.values()))
    lib.db.execute("INSERT OR REPLACE INTO meta VALUES ('catalog', ?)", (str(time.time()),))
    lib.db.commit()
    log(f"Catalog: {len(rows)} works.")


def list_vulgate(lib: "LibraryWriter") -> None:
    """Put the books of the Latin Bible in the catalog, if there is one: a catalog downloaded before 2.0.0 hasn't got them."""
    if not lib.db.execute("SELECT 1 FROM catalog LIMIT 1").fetchone():
        return
    lib.db.executemany("INSERT OR IGNORE INTO catalog (urn, author, title, source, edition, size, author_grc, title_grc, grade_info) "
                       "VALUES (:urn, :author, :title, :source, :edition, :size, :author_grc, :title_grc, :grade_info)",
                       vulgate.rows())
    lib.db.commit()


def file_of(source: str, urn: str, edition: str, first: int | None = None) -> bytes:
    """A catalogued text's file, or its first `first` bytes."""
    if source == vulgate.SOURCE:
        return vulgate.fetch_book(urn)[:first]
    group, work = urn.split(":")[-1].split(".")[:2]
    return fetch(f"{SOURCES[source]}/{group}/{work}/{edition}.xml", first)


def load_catalog(lib: "LibraryWriter") -> dict:
    """{urn: what's known about it} for every work the repositories have, from library.db's catalog."""
    cols = ["urn", "author", "title", "source", "edition", "size", "author_grc", "title_grc"]
    return {r[0]: dict(zip(cols, r)) for r in lib.db.execute(f"SELECT {', '.join(cols)} FROM catalog")}


SOURCE_NAMES = {"greekLit": "Perseus", "first1k": "First1KGreek", "latinLit": "Perseus (Latin)", vulgate.SOURCE: "eBible.org",
                "own": "Your own text"}
