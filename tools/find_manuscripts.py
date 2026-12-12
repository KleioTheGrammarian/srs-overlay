"""Helps fill in manuscripts/manuscripts.json, the list of digitized manuscripts of
the library's texts and where each text sits in them (manuscripts/README.md has
the list's format).

  python tools/find_manuscripts.py URN [URN ...]   manuscripts Wikidata knows of for these
                                                   texts, and where to look for more
  python tools/find_manuscripts.py --starter       the same for the starter texts
  python tools/find_manuscripts.py --search TEXT   digitized manuscripts matching a shelfmark or
                                                   words, from Biblissima's IIIF search, with their
                                                   manifests (e.g. --search "Plut.32.9")
  python tools/find_manuscripts.py --manifest URL  what a IIIF manifest holds: its title, pages,
                                                   licence, credit line and table of contents
  python tools/find_manuscripts.py --pages URL [FIRST [LAST]]
                                                   its pages, numbered, with their labels (to find
                                                   where a work starts and ends)
  python tools/find_manuscripts.py --check [FILE] [--online]
                                                   check the list: its format and what is still to
                                                   be checked; with --online, also that every
                                                   manifest loads and has the pages the list names
                                                   (and the marks files theirs)
  python tools/find_manuscripts.py --make-marks hmt|ntvmr
                                                   make a marks file (manuscripts/marks) from a
                                                   project that placed a text page by page: the
                                                   Homer Multitext (the Iliad in the Venetus A) or
                                                   the NT.VMR (John in Codex Vaticanus)
  python tools/find_manuscripts.py --my-marks [LIBRARY_DB]
                                                   your own marks (made in the manuscript window,
                                                   kept in library.db, read here without changing
                                                   it), named the list's way, to add to its "marks"

It uses only the standard library and saves nothing but the marks files. Wikidata's query service is
shared and sometimes rate-limited: the suggestions come from one query, retried
after the wait it asks for.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from iiif import Manifest, licence_name, plain  # noqa: E402  (the app's own reading of manifests)
LIST = os.path.join(ROOT, "manuscripts", "manuscripts.json")
MARKS_DIR = os.path.join(ROOT, "manuscripts", "marks")
UA = "Scriptorium (manuscript list helper)"
SPARQL = "https://query.wikidata.org/sparql"
COVERS = ("full", "partial", "fragments")           # how much of the text a manuscript holds
RANK = {"fragments": 1, "partial": 2, "full": 3}
TO_CHECK = {"shelfmark", "siglum", "date", "manifest", "covers", "range", "marks"}
URN = re.compile(r"urn:cts:(greekLit|latinLit):[a-z]+\d{4}[a-z]?\.[0-9A-Za-z]+")  # tlg0093.ogl001, tlg0593.1st1K001


# ---------------------------------------------------------------- fetching

def get(url: str, accept: str = "application/json", tries: int = 4) -> bytes:
    """A URL's body. A busy server (429 or 503) is asked again after the wait it names."""
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == tries - 1:
                raise
            wait = e.headers.get("Retry-After", "")
            wait = min(int(wait), 300) if wait.isdigit() else 65
            print(f"  (the server is busy: trying again in {wait} s)", file=sys.stderr, flush=True)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def get_json(url: str):
    return json.loads(get(url, "application/ld+json, application/json"))


# ---------------------------------------------------------------- IIIF manifests

def load_manifest(url: str) -> Manifest:
    return Manifest(get_json(url), url)


def show_manifest(url: str):
    m = load_manifest(url)
    print(m.label or "(no title)")
    print(f"  IIIF version {m.version}, {len(m.pages)} pages: {m.pages[0].label if m.pages else '–'} … "
          f"{m.pages[-1].label if m.pages else '–'}")
    print(f"  licence: {m.rights or 'not stated'}")
    print(f"  credit:  {m.credit or 'not stated'}")
    for label, value in m.metadata:
        if label and value:
            print(f"  {label}: {value[:300]}")
    toc = m.contents()
    if toc:
        print("  contents:")
        for depth, label, i in toc:
            where = f"page {i + 1} ({m.pages[i].label})" if i is not None else "?"
            print(f"    {'  ' * depth}{label[:100]}  →  {where}")


def show_pages(url: str, first: int = 1, last: int | None = None):
    m = load_manifest(url)
    last = last or len(m.pages)
    for i in range(max(first, 1) - 1, min(last, len(m.pages))):
        print(f"{i + 1:5}  {m.pages[i].label}")


# ---------------------------------------------------------------- the list

def coverage(text: dict) -> str:
    """What the importer's Manuscript column shows: the best any of the text's
    manuscripts holds ("full", "partial", "fragments"), or "none" when someone
    checked and found none digitized."""
    best = max((m.get("covers") for m in text.get("manuscripts") or []), key=lambda c: RANK.get(c, 0),
               default=None)
    return best if best in RANK else "none"


def load_list(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def marks_files() -> dict[tuple[str, str], dict]:
    """The marks files: {(urn, manifest): its contents}."""
    out = {}
    try:
        names = sorted(n for n in os.listdir(MARKS_DIR) if n.endswith(".json"))
    except OSError:
        return out
    for name in names:
        try:
            with open(os.path.join(MARKS_DIR, name), encoding="utf-8") as f:
                d = json.load(f)
            out[(d.get("urn"), d.get("manifest"))] = d
        except (OSError, ValueError, AttributeError):
            pass
    return out


def marks_pages() -> dict[tuple[str, str], list]:
    """The page orders in the marks files: {(urn, manifest): pages}."""
    return {k: d["pages"] for k, d in marks_files().items() if isinstance(d, dict) and d.get("pages")}


def check(path: str, online: bool) -> int:
    data = load_list(path)
    orders = marks_pages()
    loaded: dict = {}                       # manifests fetched, by address
    problems: list[str] = []
    todo: list[str] = []
    texts = data.get("texts")
    if data.get("version") != 1 or not isinstance(texts, list):
        print(f"{path}: needs \"version\": 1 and a \"texts\" list")
        return 1
    seen: set[str] = set()
    counts: dict[str, int] = {}
    for t in texts:
        urn = t.get("urn", "")
        name = f"{urn} ({t.get('title', '?')})"
        if not URN.fullmatch(urn):
            problems.append(f"{name}: not a text URN like urn:cts:greekLit:tlg0059.tlg001")
        if urn in seen:
            problems.append(f"{name}: listed twice")
        seen.add(urn)
        if not re.fullmatch(r"\d{4}-\d{2}", str(t.get("checked", ""))):
            problems.append(f"{name}: \"checked\" should be the year and month it was looked into, like 2026-12")
        mss = t.get("manuscripts")
        if not isinstance(mss, list):
            problems.append(f"{name}: \"manuscripts\" should be a list (empty when none are digitized)")
            continue
        counts[coverage(t)] = counts.get(coverage(t), 0) + 1
        for m in mss:
            where = f"{name}, {m.get('shelfmark') or m.get('name') or '?'}"
            for field in ("name", "shelfmark", "manifest", "covers"):
                if not m.get(field):
                    problems.append(f"{where}: no \"{field}\"")
            if m.get("covers") and m["covers"] not in COVERS:
                problems.append(f"{where}: \"covers\" is one of {', '.join(COVERS)}")
            if m.get("manifest") and not str(m["manifest"]).startswith("https://"):
                problems.append(f"{where}: the manifest should be an https:// address")
            rng = m.get("range")
            if rng is not None and not (isinstance(rng, list) and len(rng) == 2 and all(isinstance(x, str) for x in rng)):
                problems.append(f"{where}: \"range\" is [first page, last page]")
            marks = m.get("marks") or []
            if not (isinstance(marks, list) and all(isinstance(x, list) and len(x) == 2 for x in marks)):
                problems.append(f"{where}: \"marks\" is a list of [page, section] pairs")
                marks = []
            unknown = set(m.get("to_check") or []) - TO_CHECK
            if unknown:
                problems.append(f"{where}: \"to_check\" can name {', '.join(sorted(TO_CHECK))}")
            if m.get("to_check"):
                todo.append(f"{where}: check {', '.join(m['to_check'])}")
            if online and m.get("manifest"):
                fetched = m["manifest"] not in loaded
                try:
                    if fetched:                     # once each: many texts can share a book
                        loaded[m["manifest"]] = get_json(m["manifest"])
                    man = Manifest(loaded[m["manifest"]], m["manifest"])
                except Exception as e:  # noqa: BLE001
                    problems.append(f"{where}: the manifest didn't load ({e})")
                    loaded[m["manifest"]] = None
                    continue
                if (urn, m["manifest"]) in orders:       # in the book's order, as the window shows it
                    man.arrange(orders[(urn, m["manifest"])])
                before = len(problems)
                for page in list(rng or []) + [p for p, _ in marks]:
                    i, why = man.find(page)
                    if i is None:
                        problems.append(f"{where}: {why}")
                if rng and all(man.find(p)[0] is not None for p in rng) and man.find(rng[0])[0] > man.find(rng[1])[0]:
                    problems.append(f"{where}: the range ends before it starts")
                ok = "ok " if len(problems) == before else "BAD"
                print(f"  {ok} {where}: {len(man.pages)} pages, licence {man.rights or 'not stated'}", flush=True)
                if fetched:
                    time.sleep(1)                   # one library at a time, gently
    check_marks(texts, online, problems)
    shown = {"full": "Full", "partial": "Partial", "fragments": "Fragments", "none": "None"}
    print(f"{len(texts)} texts: " + ", ".join(f"{shown[k]} {counts[k]}" for k in shown if k in counts))
    if todo:
        print(f"\nStill to check ({len(todo)}):")
        for line in todo:
            print("  " + line)
    if problems:
        print(f"\nProblems ({len(problems)}):")
        for line in problems:
            print("  " + line)
    return 1 if problems else 0


# ---------------------------------------------------------------- marks files

HMT_RELEASE = "https://raw.githubusercontent.com/homermultitext/hmt-archive/master/releases-cex/hmt-current.cex"
HMT_MANIFEST = "https://raw.githubusercontent.com/homermultitext/hmt-archive/master/iiif/vaimg.2017a.json"
NTVMR_PAGES = "https://ntvmr.uni-muenster.de/community/vmr/api/metadata/liste/search/?docID={doc}&detail=page"
NTVMR_TERMS = "https://ntvmr.uni-muenster.de/license-agreement"
VATICANUS = "https://digi.vatlib.it/iiif/MSS_Vat.gr.1209/manifest.json"


def hmt_marks(cex: str, codex: str = "msA", work: str = "tlg0012.tlg001"):
    """From a Homer Multitext release (CEX): its name and licence line, the codex's pages in
    order [(page, image)], and the first line of the work on each page that has one
    [(page, "book.line")]. Lines with letters in their numbers (plus-verses) are skipped."""
    page_pre, text_pre = f"urn:cite2:hmt:{codex}.v1:", f"urn:cts:greekLit:{work}.{codex}:"
    release = licence = ""
    pages: list[tuple[int, str, str]] = []
    first: dict[str, tuple[int, int]] = {}
    for line in cex.splitlines():
        if line.startswith("name|") and not release:
            release = line[5:]
        elif line.startswith("license|") and not licence:
            licence = line[8:]
        f = line.split("|")
        if len(f) >= 5 and f[1].startswith(page_pre) and re.fullmatch(r"-?\d+", f[0]):
            pages.append((int(f[0]), f[1][len(page_pre):], f[4].rsplit(":", 1)[-1]))
        elif len(f) == 3 and f[0].startswith(text_pre) and f[2].startswith(page_pre):
            ref = f[0][len(text_pre):]
            if re.fullmatch(r"\d+\.\d+", ref):
                k = tuple(int(x) for x in ref.split("."))
                page = f[2][len(page_pre):]
                if page not in first or k < first[page]:
                    first[page] = k
    pages.sort()
    order = [(page, image) for _, page, image in pages]
    return release, licence, order, [(page, "%d.%d" % first[page]) for page, _ in order if page in first]


def ntvmr_marks(xml: bytes, book: str = "John") -> list[tuple[str, str]]:
    """From the NT.VMR's page list of a manuscript (its "liste" with detail=page): each page
    where a verse of the book begins, with the first verse that begins there, as
    "chapter.verse". A page that opens in the middle of a verse begun on the page before
    gets the next one; a page where none begins gets none."""
    seg = re.compile(rf"{re.escape(book)} (\d+):(\d+)(?:-(?:(\d+):)?(\d+))?")
    root = ET.fromstring(xml)
    pages = sorted((p for p in root.iter("page") if p.get("folio")), key=lambda p: p.get("sortOrder") or "")
    out, prev_end = [], None
    for p in pages:
        found = [m for m in (seg.fullmatch(x.strip()) for x in
                             (p.get("indexContent") or p.get("biblicalContent") or "").split(";")) if m]
        if not found:
            prev_end = None
            continue
        spans = [((int(m[1]), int(m[2])), (int(m[3] or m[1]), int(m[4] or m[2]))) for m in found]
        start = spans[0][0]
        if start == prev_end:                       # carried over: the next one is the first to begin here
            if spans[0][1] > start:
                start = (start[0], start[1] + 1)
            elif len(spans) > 1:
                start = spans[1][0]
            else:
                start = None
        if start is not None:
            out.append((p.get("folio"), "%d.%d" % start))
        prev_end = spans[-1][1]
    return out


def write_marks(name: str, head: dict, pages: list, marks: list) -> str:
    """manuscripts/marks/NAME: the head's fields, then a page or mark a line."""
    os.makedirs(MARKS_DIR, exist_ok=True)
    path = os.path.join(MARKS_DIR, name)
    lines = ["{" + ",\n ".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in head.items())]
    for key, rows in (("pages", pages), ("marks", marks)):
        if rows:
            lines.append(f' "{key}": [\n  ' + ",\n  ".join(json.dumps(list(r), ensure_ascii=False) for r in rows) + "]")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(",\n".join(lines) + "}\n")
    return path


def make_marks(which: str) -> int:
    today = time.strftime("%Y-%m-%d")
    if which == "hmt":
        print("The Homer Multitext's current release (about 25 MB)…", flush=True)
        release, lic, order, marks = hmt_marks(get(HMT_RELEASE, "text/plain").decode("utf-8"))
        print("Its photographs of the Venetus A…", flush=True)
        man = load_manifest(HMT_MANIFEST)
        by_image = {p.id.rsplit("/", 1)[-1]: p.id for p in man.pages}
        pages = [(by_image[image], page) for page, image in order if image in by_image]
        missing = [page for page, image in order if image not in by_image]
        url = re.search(r"<(https?://[^>]+)>", lic)
        head = {"version": 1, "urn": "urn:cts:greekLit:tlg0012.tlg001", "manifest": HMT_MANIFEST,
                "source": "The Homer Multitext project", "url": "https://www.homermultitext.org/",
                "licence": licence_name(url[1]) if url else lic,
                "made": f"{today}, from {release or 'its current release'} ({HMT_RELEASE}): each "
                        "page's first line of the Iliad, and the pages in the book's order",
                "complete": True}
        path = write_marks("hmt-venetus-a.json", head, pages, marks)
        print(f"{path}: {len(pages)} pages in order, {len(marks)} marks"
              + (f"; {len(missing)} pages have no photograph in the manifest: {', '.join(missing[:8])}"
                 if missing else ""))
        return 0
    if which == "ntvmr":
        print("The NT.VMR's page list of Codex Vaticanus (GA 03)…", flush=True)
        marks = ntvmr_marks(get(NTVMR_PAGES.format(doc=20003), "text/xml"))
        man = load_manifest(VATICANUS)
        unknown = [page for page, _ in marks if man.find(page)[0] is None]
        head = {"version": 1, "urn": "urn:cts:greekLit:tlg0031.tlg004", "manifest": VATICANUS,
                "source": "The New Testament Virtual Manuscript Room (INTF, Münster)",
                "url": "https://ntvmr.uni-muenster.de/", "licence": "CC BY",
                "made": f"{today}, from the NT.VMR's index of the verses on each page of GA 03 "
                        f"({NTVMR_PAGES.format(doc=20003)}; terms: {NTVMR_TERMS})",
                "complete": True}
        path = write_marks("ntvmr-vaticanus-john.json", head, [], marks)
        print(f"{path}: {len(marks)} marks" + (f"; pages the Vatican's manifest doesn't name: {unknown}"
                                                if unknown else ""))
        return 0
    print("--make-marks takes hmt or ntvmr")
    return 2


def check_marks(texts: list, online: bool, problems: list[str]):
    """The marks files: their format, that the list has their manuscript, and (online) that
    their pages are in its manifest, with the marks in page order."""
    try:
        names = sorted(n for n in os.listdir(MARKS_DIR) if n.endswith(".json"))
    except OSError:
        return
    listed = {(t.get("urn"), m.get("manifest")) for t in texts for m in t.get("manuscripts") or []}
    for name in names:
        where = f"marks/{name}"
        try:
            with open(os.path.join(MARKS_DIR, name), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError) as e:
            problems.append(f"{where}: can't be read ({e})")
            continue
        if d.get("version") != 1:
            problems.append(f"{where}: needs \"version\": 1")
        for field in ("urn", "manifest", "source", "licence", "marks"):
            if not d.get(field):
                problems.append(f"{where}: no \"{field}\"")
        rows = [("pages", x) for x in d.get("pages") or []] + [("marks", x) for x in d.get("marks") or []]
        if any(not (isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)) for _, x in rows):
            problems.append(f"{where}: \"pages\" and \"marks\" are lists of [page, name] and [page, section]")
            continue
        if (d.get("urn"), d.get("manifest")) not in listed:
            problems.append(f"{where}: the list has no manuscript of {d.get('urn')} with this manifest")
        print(f"  {where}: {len(d.get('marks') or [])} marks, {len(d.get('pages') or [])} pages in order", flush=True)
        if online and d.get("manifest"):
            try:
                man = load_manifest(d["manifest"])
            except Exception as e:  # noqa: BLE001
                problems.append(f"{where}: the manifest didn't load ({e})")
                continue
            if d.get("pages") and not man.arrange(d["pages"]):
                problems.append(f"{where}: most of its pages aren't in the manifest any more")
            at = []
            for page, sec in d["marks"]:
                i = man.index_of(page) if page.startswith(("http://", "https://")) else man.find(page)[0]
                if i is None:
                    problems.append(f"{where}: {man.find(page)[1]}")
                at.append(i)
            known = [i for i in at if i is not None]
            if any(b <= a for a, b in zip(known, known[1:])):
                problems.append(f"{where}: its marks aren't in the manifest's page order")
            time.sleep(1)


# ---------------------------------------------------------------- your marks, for the list

def data_library() -> str:
    """The app's library.db, found as the app finds its data folder (but creating nothing)."""
    env = os.environ.get("SCRIPTORIUM_DATA") or os.environ.get("SRS_OVERLAY_DATA")
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    for d in ([env] if env else []) + [os.path.join(ROOT, "data"), os.path.join(appdata, "Scriptorium")]:
        path = os.path.join(d, "library.db")
        if os.path.exists(path):
            return path
    return ""


def read_my_marks(path: str) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """{(urn, manifest): [(canvas id, section)]}, read-only."""
    uri = "file:" + urllib.request.pathname2url(os.path.abspath(path)) + "?mode=ro"
    out: dict[tuple[str, str], list[tuple[str, str]]] = {}
    try:
        db = sqlite3.connect(uri, uri=True)
        try:
            rows = db.execute("SELECT urn, manifest, page, section FROM manuscript_marks ORDER BY ts").fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return out
    for urn, manifest, page, section in rows:
        out.setdefault((urn, manifest), []).append((page, section))
    return out


def name_marks(man: Manifest, rows) -> list[list[str]]:
    """Marks [(canvas id, section)] the list's way, in page order: [page, section], the page
    by its label when no other page has it, else by its canvas id."""
    named = []
    for canvas, section in rows:
        i = man.index_of(canvas)
        if i is None:
            named.append((len(man.pages), canvas, section))     # not in the manifest now: by its id, last
            continue
        label = man.pages[i].label
        named.append((i, label if label and man.find(label)[0] == i else canvas, section))
    return [[name, section] for _, name, section in sorted(named)]


def my_marks(path: str) -> int:
    path = path or data_library()
    if not path or not os.path.exists(path):
        print("No library.db found: give its path (it's in the data folder: Settings → Open data folder).")
        return 1
    marks = read_my_marks(path)
    if not marks:
        print(f"{path}: no marks of yours yet.")
        return 0
    data, files = load_list(LIST), marks_files()
    for (urn, manifest), rows in sorted(marks.items()):
        entry = next((m for t in data["texts"] if t.get("urn") == urn for m in t.get("manuscripts") or []
                      if m.get("manifest") == manifest), None)
        print(f"\n{urn}, {entry['name'] if entry else 'a manuscript the list no longer has'}\n  {manifest}")
        try:
            man = load_manifest(manifest)
        except Exception as e:  # noqa: BLE001
            print(f"  its manifest didn't load ({e}): {len(rows)} marks, by canvas id:")
            print("  " + json.dumps([list(r) for r in rows], ensure_ascii=False))
            continue
        f = files.get((urn, manifest)) or {}
        if f.get("pages"):
            man.arrange(f["pages"])
        have = [list(x) for x in list((entry or {}).get("marks") or []) + list(f.get("marks") or [])]
        new = [x for x in name_marks(man, rows) if x not in have]
        print(f"  {len(rows)} marks, {len(rows) - len(new)} of them in the list or its marks file already."
              + (" To add to its \"marks\":\n  " + json.dumps(new, ensure_ascii=False) if new else ""))
        time.sleep(1)
    return 0


# ---------------------------------------------------------------- suggestions

def starter_urns() -> list[str]:
    """The starter texts, read from build_library.py (not imported: it needs the app)."""
    with open(os.path.join(ROOT, "tools", "build_library.py"), encoding="utf-8") as f:
        src = f.read()
    urns: list[str] = []
    for name in ("STARTER", "LATIN_STARTER"):
        block = re.search(rf"^{name} = \[(.*?)^\]", src, re.S | re.M)
        if block:
            urns += re.findall(r'"(urn:cts:[^"]+)"', block.group(1))
    return urns


QUERY = """
SELECT ?aid ?work ?workLabel ?phiwork ?pinakes ?ms ?msLabel ?manifest ?diktyon WHERE {
  { VALUES ?aid { %s } ?author wdt:P3576 ?aid . }
  UNION
  { VALUES ?aid { %s } ?author wdt:P6941 ?aid . }
  ?work wdt:P50 ?author .
  ?ms wdt:P1574 ?work .
  OPTIONAL { ?work wdt:P8311 ?phiwork }
  OPTIONAL { ?work wdt:P12200 ?pinakes }
  OPTIONAL { ?ms wdt:P6108 ?manifest }
  OPTIONAL { ?ms wdt:P12042 ?diktyon }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,la,fr,de,it,el,grc". }
}"""


def suggest(urns: list[str]):
    greek = sorted({m.group(1) for u in urns if (m := re.search(r"greekLit:tlg(\d{4})", u))})
    latin = sorted({str(int(m.group(1))) for u in urns if (m := re.search(r"latinLit:phi(\d{4})", u))})
    q = QUERY % (" ".join(f'"{i}"' for i in greek) or '"-"', " ".join(f'"{i}"' for i in latin) or '"-"')
    rows = json.loads(get(SPARQL + "?" + urllib.parse.urlencode({"query": q, "format": "json"}),
                          "application/sparql-results+json"))["results"]["bindings"]
    v = lambda b, k: b.get(k, {}).get("value", "")  # noqa: E731
    by_author: dict[str, dict[str, dict]] = {}
    for b in rows:
        works = by_author.setdefault(v(b, "aid"), {})
        w = works.setdefault(v(b, "work"), {"label": v(b, "workLabel"), "phi": v(b, "phiwork"),
                                            "pinakes": v(b, "pinakes"), "mss": {}})
        ms = w["mss"].setdefault(v(b, "ms"), {"label": v(b, "msLabel"), "manifest": set(), "diktyon": set()})
        if v(b, "manifest"):
            ms["manifest"].add(v(b, "manifest"))
        if v(b, "diktyon"):
            ms["diktyon"].add(v(b, "diktyon"))
    groups: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for urn in urns:
        m = re.search(r"(greekLit|latinLit):(?:tlg|phi)(\d{4})\.(?:tlg|phi)(\d{3})", urn)
        if not m:
            print(f"\n{urn}\n  (Wikidata is only searched for tlg and phi texts)")
            continue
        lang, aid, wid = m.groups()
        groups.setdefault((lang, aid), []).append((urn, wid))
    for (lang, aid), texts in groups.items():
        print("\n" + "\n".join(urn for urn, _ in texts))
        key = str(int(aid)) if lang == "latinLit" else aid   # Wikidata writes them "690", "690/3"
        works = by_author.get(key, {})
        if lang == "latinLit":                       # PHI work numbers pick the works out
            wanted = {f"{key}/{int(wid)}" for _, wid in texts}
            exact = {k: w for k, w in works.items() if w["phi"] in wanted}
            works = exact or works
        if not works:
            print("  Wikidata links no manuscripts to this author's works.")
        elif lang == "greekLit":
            print("  (Wikidata has no TLG work numbers: these are all the author's works it links manuscripts to)")
        for wurl, w in sorted(works.items(), key=lambda kv: kv[1]["label"]):
            pin = f"  (Pinakes: https://pinakes.irht.cnrs.fr/notices/oeuvre/{w['pinakes']}/)" if w["pinakes"] else ""
            print(f"  {w['label']}  {wurl}{pin}")
            for murl, ms in sorted(w["mss"].items(), key=lambda kv: kv[1]["label"]):
                extra = "".join(f"\n      manifest: {x}" for x in sorted(ms["manifest"]))
                extra += "".join(f"\n      Diktyon {x}: https://pinakes.irht.cnrs.fr/notices/cote/{x}/"
                                 for x in sorted(ms["diktyon"]))
                print(f"    - {ms['label']}  {murl}{extra}")
        print("  Look further: " + ("Pinakes (https://pinakes.irht.cnrs.fr), " if lang == "greekLit" else
                                    "the edition's list of manuscripts (conspectus siglorum), ")
              + "Biblissima's IIIF search (https://iiif.biblissima.fr/collections/)")


SEARCH = "https://iiif.biblissima.fr/collections/search"


def search(text: str):
    """Biblissima's IIIF search (first page): each result's name and manifest."""
    page = get(SEARCH + "?" + urllib.parse.urlencode({"q": text}), "text/html").decode("utf-8", "replace")
    found = re.search(r"<title>(.*?)</title>", page, re.S)
    print(plain(found.group(1)) if found else "Biblissima's search")
    seen = set()
    for m in re.finditer(r'class="iiif-logo" href="(https://[^"?]+)', page):
        url = m.group(1)
        if url in seen:
            continue
        seen.add(url)
        heads = re.findall(r"<h5[^>]*>(.*?)</h5>", page[max(0, m.start() - 3000):m.start()], re.S)
        print(f"  {plain(heads[-1]) if heads else '?'}\n      {url}")
    print(f"\nAll results: {SEARCH}?{urllib.parse.urlencode({'q': text})}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("urns", nargs="*", help="text URNs to suggest manuscripts for")
    p.add_argument("--starter", action="store_true", help="suggest manuscripts for the starter texts")
    p.add_argument("--search", metavar="TEXT", help="find digitized manuscripts (Biblissima)")
    p.add_argument("--manifest", metavar="URL", help="describe a IIIF manifest")
    p.add_argument("--pages", nargs="+", metavar="ARG", help="URL [FIRST [LAST]]: list a manifest's pages")
    p.add_argument("--check", nargs="?", const=LIST, metavar="FILE", help="check the list (default: the shipped one)")
    p.add_argument("--online", action="store_true", help="with --check: load every manifest too")
    p.add_argument("--make-marks", choices=("hmt", "ntvmr"), help="make a marks file from a project's data")
    p.add_argument("--my-marks", nargs="?", const="", metavar="LIBRARY_DB",
                   help="your marks, to add to the list (default: the app's library.db)")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.search:
        search(a.search)
    elif a.manifest:
        show_manifest(a.manifest)
    elif a.pages:
        nums = [int(x) for x in a.pages[1:3]]
        show_pages(a.pages[0], *nums)
    elif a.check:
        return check(a.check, a.online)
    elif a.make_marks:
        return make_marks(a.make_marks)
    elif a.my_marks is not None:
        return my_marks(a.my_marks)
    elif a.starter or a.urns:
        suggest(starter_urns() if a.starter else a.urns)
    else:
        p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
