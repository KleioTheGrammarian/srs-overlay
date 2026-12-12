"""Fill in the manuscript list (manuscripts/manuscripts.json) from libraries' own contents
lists: many manifests list the works a manuscript holds, each with its pages.

  python tools/harvest_manuscripts.py vatican OUT [COLLECTION ...]
        every manuscript the Vatican Library has put online in these collections (default:
        its Greek ones; "latin" for its Latin ones), from its list at digi.vatlib.it/mss: each
        one's manifest, read for its date, shelfmark and contents, one line a manuscript in
        OUT/vatican.jsonl. One request a second; run it again to go on where it stopped.
  python tools/harvest_manuscripts.py heidelberg OUT
        the same for the Greek manuscripts of the Bibliotheca Palatina kept in Heidelberg, from
        Heidelberg University Library's search index: OUT/heidelberg.jsonl. (It shows those kept
        in Rome too, but serves no manifest for them: they're the Vatican's Pal. gr.)
  python tools/harvest_manuscripts.py palatina OUT
        Heidelberg's contents lists of the Greek Palatine manuscripts kept in Rome, placed on the
        Vatican's manifests of them (after "vatican OUT Pal.gr"): Heidelberg photographed them,
        and its page n is the Vatican's picture n when the Vatican's has just one picture more
        (its colour chart, at the end). Reads each of those manifests again for its pages'
        labels (kept in OUT/names). OUT/palatina.jsonl
  python tools/harvest_manuscripts.py match OUT LIBRARY_DB
        match the contents to the works in the catalog (LIBRARY_DB's, read without changing
        it): OUT/matches.json, and OUT/matches.txt to look over
  python tools/harvest_manuscripts.py add OUT
        add the matches to manuscripts.json (what's there by hand stays first)

What's downloaded goes in OUT only. It tells libraries only "Scriptorium (manuscript list helper)".
"""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from iiif import Manifest  # noqa: E402

UA = "Scriptorium (manuscript list helper)"
VATICAN = "https://digi.vatlib.it"
GREEK = ["Vat.gr", "Pal.gr", "Urb.gr", "Barb.gr", "Ott.gr", "Reg.gr", "Reg.gr.Pio.II", "Borg.gr", "Chig"]
LATIN = ["Pal.lat", "Urb.lat", "Reg.lat", "Ott.lat", "Barb.lat", "Ross", "Vat.lat"]
PAUSE = 1.0                     # seconds from one request's start to the next: one at a time, gently
HEIDELBERG = "https://digi.ub.uni-heidelberg.de"
HEIDELBERG_INDEX = HEIDELBERG + "/Suchindex/cgi-bin/graphq.cgi"
PALATINI_GRAECI = (r"dos_of:/\/digi\.ub\.uni-heidelberg\.de\/collection\/sammlung(34|64)/ AND "
                   r"sort_shelflocator_digi_ub_uni_heidelberg_de_pal_gr_s:pal\ gr\ *")
HOLDERS = {"Vatikan": "Vatican City, Biblioteca Apostolica Vaticana", "Heidelberg": "Heidelberg, Universitätsbibliothek"}


_last_start = [0.0]


def pace():
    """Wait until PAUSE has passed since the last request began: never more than one a second."""
    wait = _last_start[0] + PAUSE - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_start[0] = time.monotonic()


def fetch(url: str, tries: int = 4) -> bytes:
    """A URL's body, asked for compressed. A busy server (429, 503) is asked again later."""
    for attempt in range(tries):
        pace()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip",
                                                   "Accept": "application/ld+json, application/json, text/html"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
                return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                raise
            wait = e.headers.get("Retry-After", "")
            wait = min(int(wait), 300) if wait.isdigit() else 60 * (attempt + 1)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries - 1:
                raise
            wait = 60 * (attempt + 1)
        print(f"  (trying again in {wait} s)", file=sys.stderr, flush=True)
        time.sleep(wait)
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------- reading a manifest

def page_names(man: Manifest) -> list[str]:
    """Each page as the list names it: its label, or #n when no label (or another page's) fits."""
    count = Counter(p.label for p in man.pages)
    return [p.label if p.label and count[p.label] == 1 else f"#{i + 1}" for i, p in enumerate(man.pages)]


FOLIOS = re.compile(r"^\s*(\d+)([rv])?(?:\s*-\s*(\d+)?([rv])?)?(?=[\s,;.])")


def folio_pages(label: str, at: dict[str, int]) -> tuple[int | None, int | None]:
    """The first and last page a heading's folios name ("6v-7v", "10r-v"), by the pages' labels."""
    m = FOLIOS.match(label)
    if not m:
        return None, None
    a = m.group(1) + (m.group(2) or "")
    b = (m.group(3) or m.group(1)) + (m.group(4) or "") if (m.group(3) or m.group(4)) else a
    first, last = at.get(a), at.get(b)
    if first is None and not m.group(2):
        first = at.get(a + "r")
    if last is None and not (m.group(4) or m.group(2)):
        last = at.get(b + "v", at.get(b + "r"))
    if first is None:
        return None, None
    return first, (last if last is not None and last >= first else first)


def summary(data: dict, url: str) -> dict:
    """What the matching needs from a manifest: the book, and its contents with their pages."""
    man = Manifest(data, url)
    names = page_names(man)
    at = {n: i for i, n in enumerate(names) if not n.startswith("#")}
    meta = {k.strip().rstrip(":"): v for k, v in man.metadata if k and v}
    parent = {}
    for r in man.ranges:
        for c in r.get("ranges") or []:
            parent[c if isinstance(c, str) else c.get("@id", c.get("id", ""))] = r.get("@id", r.get("id"))
    depth = {}
    contents = []
    for r in man.ranges:
        rid = r.get("@id", r.get("id", ""))
        up = r.get("within") or parent.get(rid)
        depth[rid] = depth.get(up, -1) + 1 if up else 0
        label = r.get("label")
        if isinstance(label, dict):                   # version 3: {"lang": [..]}
            label = next((v[0] for v in label.values() if v), "")
        canvases = [c if isinstance(c, str) else c.get("@id", c.get("id", "")) for c in r.get("canvases") or []]
        pages = [man.index_of(c) for c in canvases]
        pages = [i for i in pages if i is not None]
        first = pages[0] if pages else None
        last = (pages[-1] if pages[-1] >= first else max(pages)) if pages else None
        if first is None:                             # no pages given: the ones its folios name
            first, last = folio_pages(str(label or ""), at)
        contents.append({"label": str(label or "").strip(), "depth": depth[rid], "first": first, "last": last,
                         "from": names[first] if first is not None else "",
                         "to": names[last] if last is not None else ""})
    return {"manifest": url, "title": man.label, "pages": len(man.pages), "credit": man.credit,
            "rights": man.rights, "meta": meta, "contents": contents}


# ---------------------------------------------------------------- the Vatican

def vatican_list(fond: str, out: str) -> list[tuple[str, str, bool]]:
    """A collection's digitized manuscripts: (shelfmark id, the library's id for it, from microfilm?).
    The page is kept in OUT."""
    path = os.path.join(out, "lists", f"vatican-{fond}.html")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(fetch(f"{VATICAN}/mss/{fond}"))
    with open(path, encoding="utf-8", errors="replace") as f:
        page = f.read()
    found = re.findall(r'<a (class="low-quality" )?href="/mss/edition/([A-Za-z0-9_.-]+)"[^>]*>([^<]+)</a>', page)
    return list(dict.fromkeys((name.strip(), path, bool(lq)) for lq, path, name in found))


def harvest_vatican(out: str, fonds: list[str]):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "vatican.jsonl")
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not d.get("error") or d.get("gone"):
                    done.add(d["id"])
    for fond in fonds:
        ids = vatican_list(fond, out)
        todo = [x for x in ids if x[0] not in done]
        print(f"{fond}: {len(ids)} online, {len(todo)} still to read", flush=True)
        for n, (ms, lib_id, microfilm) in enumerate(todo, 1):
            url = f"{VATICAN}/iiif/{lib_id}/manifest.json"
            rec = {"id": ms, "library": "vatican", "fond": fond, "microfilm": microfilm}
            try:
                rec.update(summary(json.loads(fetch(url)), url))
            except urllib.error.HTTPError as e:
                rec.update(error=f"HTTP {e.code}", gone=e.code in (403, 404, 410))
                e.close()
            except Exception as e:  # noqa: BLE001  (noted, and the next one goes on)
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if n % 50 == 0 or n == len(todo):
                print(f"  {fond}: {n}/{len(todo)}", flush=True)


def done_ids(path: str) -> set[str]:
    """The manuscripts already read into a .jsonl (or gone from the library)."""
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not d.get("error") or d.get("gone"):
                    done.add(d["id"])
    return done


def heidelberg_list(out: str) -> list[dict]:
    """The Greek Palatine manuscripts in Heidelberg's index: {"path", "name", "holder", "date"}.
    The index's answer is kept in OUT."""
    path = os.path.join(out, "lists", "heidelberg-palatini-graeci.json")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        query = urllib.parse.urlencode({"ui_lang": "en_US", "q": PALATINI_GRAECI, "rows": "1000",
                                        "sort": "sort_shelflocator_digi_ub_uni_heidelberg_de_pal_gr_s asc"})
        with open(path, "wb") as f:
            f.write(fetch(f"{HEIDELBERG_INDEX}?{query}"))
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    found = []
    for d in data.get("_hl_meta", {}).get("response", {}).get("docs", []):
        if d.get("class_s") != "meta" or d.get("level_i") != 0 or "/diglit/" not in d.get("id", ""):
            continue
        place = " ".join(d.get("meta_physicallocation_txt") or [])
        holder = next((v for k, v in HOLDERS.items() if k in place), place)
        name = (d.get("meta_shelflocator_txt") or [""])[0]
        ident = d["id"].rsplit("/", 1)[1]
        if not name:                                   # bav_pal_gr_421ga → Pal. gr. 421
            m = re.match(r"bav_pal_gr_(\d+)", ident)
            name = f"Pal. gr. {m.group(1)}" if m else ident
        found.append({"path": ident, "name": name, "holder": holder,
                      "date": (d.get("meta_date_txt") or [""])[0]})
    return sorted(found, key=lambda x: x["path"])


def harvest_heidelberg(out: str):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "heidelberg.jsonl")
    done = done_ids(path)
    books = heidelberg_list(out)
    books = [b for b in books if b["path"].startswith("cpgraec")]      # kept in Heidelberg
    todo = [b for b in books if b["path"] not in done]
    print(f"Heidelberg, Palatini graeci: {len(books)} online, {len(todo)} still to read", flush=True)
    for n, b in enumerate(todo, 1):
        url = f"{HEIDELBERG}/diglit/iiif/{b['path']}/manifest.json"
        rec = {"id": b["path"], "library": "heidelberg", "name": b["name"], "holder": b["holder"], "microfilm": False}
        try:
            rec.update(summary(json.loads(fetch(url)), url))
            if b["date"]:
                rec["meta"]["Date"] = b["date"]
        except urllib.error.HTTPError as e:
            rec.update(error=f"HTTP {e.code}", gone=e.code in (403, 404, 410))
            e.close()
        except Exception as e:  # noqa: BLE001  (noted, and the next one goes on)
            rec["error"] = f"{type(e).__name__}: {e}"[:300]
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if n % 50 == 0 or n == len(todo):
            print(f"  {n}/{len(todo)}", flush=True)


def heidelberg_contents(out: str) -> list[dict]:
    """Every contents entry of the Greek Palatini in Heidelberg's index (a thousand a request; kept in OUT)."""
    path = os.path.join(out, "lists", "heidelberg-palatini-graeci-contents.json")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        found, start, total = [], 0, None
        while total is None or start < total:
            query = urllib.parse.urlencode({"q": 'meta_footer_s:"Palatina - BAV (Pal.gr.)" AND level_i:[1 TO 20]',
                                            "rows": "1000", "start": str(start), "sort": "id asc"})
            data = json.loads(fetch(f"{HEIDELBERG_INDEX}?{query}"))
            total = data["response"]["numFound"]
            docs = data.get("_hl_meta", {}).get("response", {}).get("docs", [])
            found += [d for d in docs if d.get("class_s") == "meta" and (d.get("level_i") or 0) >= 1]
            if not data["response"]["docs"]:
                break
            start += len(data["response"]["docs"])
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"numFound": total, "docs": found}, f, ensure_ascii=False)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return list({d["id"]: d for d in data["docs"] if "firstpage_i" in d}.values())


def vatican_page_names(rec: dict, names_dir: str) -> list[str] | None:
    """A Vatican manifest's page names (page_names), read once and kept in names_dir."""
    path = os.path.join(names_dir, re.sub(r"[^\w.-]", "_", rec["id"]) + ".json")
    if not os.path.exists(path):
        try:
            names = page_names(Manifest(json.loads(fetch(rec["manifest"])), rec["manifest"]))
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"  {rec['id']}: {e}", flush=True)
            return None
        with open(path, "w", encoding="utf-8") as f:
            json.dump(names, f)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def palatina(out: str) -> int:
    """Heidelberg's contents of the Pal. gr. in Rome, on the Vatican's manifests: OUT/palatina.jsonl."""
    vatican = {}
    with open(os.path.join(out, "vatican.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("fond") == "Pal.gr" and r.get("pages") and not r.get("error"):
                vatican[r["id"]] = r
    with open(os.path.join(out, "lists", "heidelberg-palatini-graeci.json"), encoding="utf-8") as f:
        index = json.load(f)
    books = {}                                    # Heidelberg's id → its book: pages, title, date
    for d in index.get("_hl_meta", {}).get("response", {}).get("docs", []):
        if d.get("class_s") == "meta" and d.get("level_i") == 0 and re.search(r"/bav_pal_gr_\d+$", d.get("id", "")):
            books[d["id"]] = d
    entries = {}
    names_dir = os.path.join(out, "names")
    os.makedirs(names_dir, exist_ok=True)
    for e in heidelberg_contents(out):
        for parent in e.get("parent_ids") or []:
            entries.setdefault(parent, []).append(e)
    written = placed = 0
    with open(os.path.join(out, "palatina.jsonl"), "w", encoding="utf-8") as f:
        for hid, book in sorted(books.items()):
            n = re.search(r"bav_pal_gr_(\d+)$", hid).group(1)
            r = vatican.get(f"Pal.gr.{n}")
            last = book.get("lastpage_i")
            if not r or not last or r["pages"] != last + 1 or not entries.get(hid):
                continue                          # not the same photographs, as far as can be told
            names = vatican_page_names(r, names_dir)
            if names is None or len(names) != r["pages"]:
                names = [f"#{i + 1}" for i in range(r["pages"])]
            contents = [{"label": (book.get("meta_title_txt") or [""])[0], "depth": 0,
                         "first": None, "last": None, "from": "", "to": ""}]
            for e in sorted(entries[hid], key=lambda e: (e["firstpage_i"], e["lastpage_i"])):
                a, b = e["firstpage_i"] - 1, e["lastpage_i"] - 1
                if 0 <= a <= b < last:
                    contents.append({"label": (e.get("meta_title_txt") or [""])[0], "depth": e.get("level_i", 1),
                                     "first": a, "last": b, "from": names[a], "to": names[b]})
            rec = {"id": r["id"], "library": "vatican", "fond": "Pal.gr", "microfilm": False,
                   "manifest": r["manifest"], "pages": r["pages"], "name": f"Pal. gr. {n}",
                   "holder": HOLDERS["Vatikan"], "described_by": "Heidelberg University Library",
                   "meta": {"Date": (book.get("meta_date_txt") or [r.get("meta", {}).get("Date", "")])[0]},
                   "contents": contents}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            written += 1
            placed += len(contents) - 1
    print(f"{written} of {len(books)} Greek Palatini placed on the Vatican's manifests, {placed} contents entries")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "vatican":
        fonds = argv[2:] or GREEK
        fonds = [f for x in fonds for f in ({"greek": GREEK, "latin": LATIN}.get(x) or [x])]
        harvest_vatican(argv[1], fonds)
        return 0
    if len(argv) == 2 and argv[0] == "heidelberg":
        harvest_heidelberg(argv[1])
        return 0
    if len(argv) == 2 and argv[0] == "palatina":
        return palatina(argv[1])
    if len(argv) == 3 and argv[0] == "match":
        import match_manuscripts
        return match_manuscripts.match(argv[1], argv[2])
    if len(argv) == 2 and argv[0] == "add":
        import match_manuscripts
        return match_manuscripts.add(argv[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
