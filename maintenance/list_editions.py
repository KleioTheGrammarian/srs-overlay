"""Make resources/editions/printed.tsv: the printed book each text of the collections was made from, by the header of
its file. Saved quotes are exported with it (texts/editions.py).

    python maintenance/list_editions.py <folder of the collections' XML files> [<another>…]

Only the headers are read, so the first part of each file is enough. What's in the list already stays, unless a file
says something else.

    python maintenance/list_editions.py --others <library.db> [<folder of the collections' lists of files>]

makes resources/editions/others.tsv instead: the collections' other editions of each text, besides the one in the library's
catalog, for comparing two (texts/other_editions.py). The lists of files are asked of GitHub, unless they're in a folder,
as <repository>.json."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Iterator

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scriptorium.importing.download import fetch                                # noqa: E402
from scriptorium.importing.sources import REPOSITORIES, SOURCE_LANG, TREES      # noqa: E402
from scriptorium.lang.languages import LANGUAGES                                # noqa: E402
from scriptorium.texts import editions, other_editions                          # noqa: E402
from scriptorium.texts.editions import Printed                                  # noqa: E402

_HEADER = re.compile(r"<teiHeader.*?</teiHeader>", re.S)
_EDITION = re.compile(r"urn:cts:(?:greekLit|latinLit):([\w-]+\.[\w-]+\.[\w-]+)")
_SOURCE = re.compile(r"<sourceDesc.*?</sourceDesc>", re.S)
_OCT = re.compile("scriptorum classicorum|oxford classical texts", re.I)
# a header's slips, and one name for each thing
AS = {"Oxonii": "Oxford", "Lipsiae": "Leipzig", "Oxford, UK": "Oxford", "Paris, France": "Paris",
      "Cambridge, Mass.": "Cambridge, MA", "Cambridge, Massachusetts, USA": "Cambridge, MA", "Clarendon": "Clarendon Press",
      "e Typographeo Clarendoniano": "Clarendon Press", "William Heinemann, Ltd.": "William Heinemann Ltd.",
      "London: William Heinemann": "William Heinemann", "University Press": "Cambridge University Press",
      "Lost information": "", "B.G. Teubner": "Teubner", "B. G. Teubner": "Teubner",
      "Harper and Brothers, Franklin Square": "Harper and Brothers", "Henry Barclay Swete D.D": "Henry Barclay Swete",
      "Grēgorios N.Vernardakēs": "Grēgorios N. Vernardakēs", "Gregorius N. Bernardakis": "Grēgorios N. Vernardakēs",
      "Leopold Cohn Paul Wendland": "Leopold Cohn; Paul Wendland", "Carolus Müller Karl Müller": "Karl Müller",
      "Carolus Müllerus Karl Müller": "Karl Müller", "Louise Claude Purser": "Louis Claude Purser",
      "Maximilianus Bonnet": "Maximilian Bonnet", "Syndenham Society": "Sydenham Society", "FRAGMENTA": "Fragmenta",
      "C. Iuli Commentarii Rerum in Gallia Gestarum VII A. Hirti Commentarius VII":
          "C. Iuli Caesaris Commentarii Rerum in Gallia Gestarum VII, A. Hirti Commentarius VIII",
      "London, UK": "London", "Cambridge, UK": "Cambridge", "Jurievi": "Jurjev", "Tevbneri": "Teubner",
      "Typis et Impensis G. Reimeri": "Reimer", "Reimeri": "Reimer", "J.P. Migne": "J. P. Migne", "Petri Hanstein": "P. Hanstein",
      "Oxford at the Clarendon Press": "Clarendon Press", "Berolini": "Berlin", "Bonnae": "Bonn", "Lepizig": "Leipzig", "Cantabrigiæ": "Cambridge",
      "E Typographeo Clarendoniano": "Oxford", "Cambridge, Massachusetts": "Cambridge, MA",
      "In Aedibus B.G. Teubneri": "Teubner", "B.G. Teubneri": "Teubner", "G. Reimer": "Reimer",
      "Typ. et impensis G. Reimeri": "Reimer", "Typis Academicis, G. Reimer": "Reimer", "A.F. Didot": "A. F. Didot",
      "William Heinemann Ltd": "William Heinemann Ltd.", "Les Belles Lettres": "Belles Lettres",
      'Société d\'Édition "Les Belles Lettres"': "Belles Lettres",
      **dict.fromkeys(("J. C. Hinrichs'Sche Buchhandlung", "J.C.Hinrichs'sche Buchhandlung", "J.C. Hinrich'sche Buchhandlung",
                       "J.C.Hinrichs'Sche Buchhandlung", "J. C. Hinrichs'sche Bechhandlung", "J. C. Hinrich'sche Buchhandlung"),
                      "J. C. Hinrichs'sche Buchhandlung"),
      ">Erich Klostermann": "Erich Klostermann", "Adolfus Busse Adolf Busse": "Adolf Busse", "Adolfus Busse": "Adolf Busse",
      "Karl Müller Karl Müller": "Karl Müller", "Richardus Foerster Richard Foerster": "Richard Foerster",
      "Richard Schneider Gustav Uhlig": "Richard Schneider; Gustav Uhlig", "Frederick Hultsch": "Friedrich Hultsch",
      "I. L. Heiberg H. Menge": "Johan Ludvig Heiberg; Heinrich Menge", "Gustav Helybut": "Gustav Heylbut",
      "Heinrich Schenkle": "Heinrich Schenkl", "Maximillian Wallies": "Maximilian Wallies", "George Helmreich": "Georg Helmreich",
      "Maximilianus Wallies": "Maximilian Wallies", "Max Wellman": "Max Wellmann", "Henricus Menge": "Heinrich Menge",
      "Charles Daremburg": "Charles Daremberg", "Ernst Maas": "Ernst Maass", "Augustus Lentz": "August Lentz",
      "Hermannus Schrader": "Hermann Schrader", "Hermenegildus Pistelli": "Ermenegildo Pistelli",
      "Nicolaus Festa": "Nicola Festa", "Guilelmus Kroll": "Wilhelm Kroll", "Werner Guilelmus Jaeger": "Werner Jaeger"}
PLACES = {"Leipzig", "Cambridge"}
# editors that no header names, by the book's title and volume
EDITORS = {("Lives of Eminent Philosophers", ""): "R. D. Hicks", ("Claudian", "2"): "Maurice Platnauer",
           ("The Attic Nights of Aulus Gellius", ""): "John C. Rolfe", ("Ammianus Marcellinus", "1–3"): "John C. Rolfe",
           ("The New Testament in the original Greek", ""): "Brooke Foss Westcott; Fenton John Anthony Hort",
           ("Aeschylus", "2"): "Herbert Weir Smyth", ("Xenophontis opera omnia", "1"): "Edgar Carew Marchant"}


def _said(el) -> str:
    return unicodedata.normalize("NFC", " ".join("".join(el.itertext()).split())) if el is not None else ""


def _put_right(text: str) -> str:
    return AS.get(text, text)


def read(xml: str) -> tuple[str, Printed] | None:
    """(the edition's name, the book it's from), from a file or its beginning. None if it doesn't say."""
    source, body = _SOURCE.search(xml), xml.find("<text")
    name = _EDITION.search(xml, max(0, body))
    if source is None or name is None:
        return None
    try:
        root = ET.fromstring(re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)\w+;", " ", source.group()))
    except ET.ParseError:
        return None
    books = [b for b in root.iter("biblStruct") if b.find("monogr") is not None] or list(root.iter("bibl"))
    if not books:
        return None
    book, volumes = books[0] if books[0].tag == "bibl" else books[0].find("monogr"), []
    for b in books:                                 # one work in several volumes of the same edition
        if _said(next(b.iter("title"), None)) == _said(book.find("title")):
            volumes += [_said(v) for v in b.iter("biblScope") if v.get("unit") in ("volume", "vol")]
    titles = [t for t in book.findall("title") if t.get("type") != "sub" and _said(t)]
    editors = [re.sub(r"[,;.\s]+$", "", _said(e)) for e in book.findall("editor") if e.get("role") != "translator"]
    imprint = book if book.tag == "bibl" else book.find("imprint")
    if imprint is None or not titles or not _said(imprint.find("publisher")):
        return None
    dates = [d for d in imprint.findall("date") if re.search(r"\d{4}", _said(d))]
    dates.sort(key=lambda d: d.get("type") == "reprint")
    links = [r for r in books[0].iter("ref") if (r.get("target") or "").startswith("http")]
    links.sort(key=lambda r: r.get("type") == "login_restricted")
    series = next((_said(s) for s in books[0].iter("series") if _said(s)), "")
    where, who = (_put_right(_said(imprint.find(tag)).split(";")[0].strip(" :,")) for tag in ("pubPlace", "publisher"))
    if who in PLACES and where not in PLACES:               # (the wrong way round)
        where, who = who, where
    if where == "Clarendon Press" or not where and "London" in _said(imprint.find("publisher")):
        where = "Oxford" if where else "London"
    return name.group(1), Printed(
        _put_right(_said(titles[0]).lstrip(">")), "–".join(dict.fromkeys(v.replace("-", "–") for v in volumes[:1] + volumes[-1:])),
        tuple(dict.fromkeys(e for said in editors for e in _put_right(said).split("; ") if e)),
        where, "Clarendon Press" if who == "Oxford" else who,
        re.search(r"\d{4}(?:\s*[-–]\s*\d{2,4})?", _said(dates[0])).group().replace("-", "–") if dates else "",
        "Oxford Classical Texts" if _OCT.search(series) else series,
        re.sub(r"^https?(?=https?:)", "", links[0].get("target").strip()) if links else "")


def files(folders: list[str]) -> Iterator[str]:
    """Every XML file in these folders and those inside them."""
    for folder in folders:
        for where, _, names in os.walk(folder):
            yield from (os.path.join(where, n) for n in sorted(names) if n.endswith(".xml"))


def main(folders: list[str]) -> None:
    """Read them all and write the list."""
    have, silent = dict(editions.the_list()), []
    for path in files(folders):
        with open(path, encoding="utf-8", errors="replace") as f:
            found = read(f.read(400_000))
        if found:
            have[found[0]] = found[1]
        else:
            silent.append(os.path.basename(path))
    have = {name: book for name, book in have.items() if book.publisher}
    named = {}                                      # some headers leave the editor out: another volume's text has it
    for book in have.values():
        if book.editors:
            named.setdefault((book.title, book.volume), set()).add(book.editors)
    for name, book in have.items():
        said = named.get((book.title, book.volume), set())
        if not book.editors:
            editors = next(iter(said)) if len(said) == 1 else tuple(
                e for e in EDITORS.get((book.title, book.volume), "").split("; ") if e)
            have[name] = book._replace(editors=editors)
    os.makedirs(os.path.dirname(editions.PATH), exist_ok=True)
    with open(editions.PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("# made by maintenance/list_editions.py: " + ", ".join(("edition", *Printed._fields)) + "\n")
        for name, book in sorted(have.items()):
            f.write("\t".join((name, *("; ".join(v) if isinstance(v, tuple) else v for v in book))) + "\n")
    print(f"{len(have)} editions; {len(silent)} files don't say: {', '.join(silent[:40])}")


LEAST = 3000            # bytes: a file smaller than this has no text to speak of


def others(library: str, folder: str = "", path: str = other_editions.PATH):
    """List the other editions of the texts in a library's catalog, by the collections' lists of their files."""
    db = sqlite3.connect(f"file:{library}?mode=ro", uri=True)
    chosen = dict(db.execute("SELECT urn, edition FROM catalog"))
    db.close()
    rows = []
    for source, url in TREES.items():
        if folder:
            with open(os.path.join(folder, REPOSITORIES[source] + ".json"), encoding="utf-8") as f:
                files_ = json.load(f)["tree"]
        else:
            files_ = json.loads(fetch(url))["tree"]
        lang = LANGUAGES[SOURCE_LANG[source]]
        for x in files_:
            m = re.match(rf"data/([^/]+)/([^/]+)/([^/]+-{lang.file_code}\d*)\.xml$", x["path"])
            urn = m and f"urn:cts:{'latinLit' if source == 'latinLit' else 'greekLit'}:{m[1]}.{m[2]}"
            if m and chosen.get(urn, m[3]) != m[3] and x.get("size", 0) > LEAST:
                rows.append((m[3], source, str(x["size"])))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# the collections' other editions of a text, besides the one in the catalog, by "
                "maintenance/list_editions.py --others: edition, collection, bytes\n")
        f.writelines("\t".join(r) + "\n" for r in sorted(rows))
    print(f"{len(rows)} other editions")


if __name__ == "__main__":
    others(*sys.argv[2:4]) if sys.argv[1:2] == ["--others"] else main(sys.argv[1:])
