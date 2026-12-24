"""The Latin Bible: the Clementine Vulgate, which eBible.org has as one file, a verse to a line. Its books are texts like the
rest here: they're in the catalog, and importing one downloads the file (5 MB, once, kept with the other sources).

The list of them (resources/editions/vulgate.tsv) says which Greek text each book has beside it in the Bible's Greek: the
New Testament and the Septuagint number their verses the same way, all but in a few books of the Old Testament."""
from __future__ import annotations

import io
import os
import re
import zipfile
from functools import lru_cache
from typing import NamedTuple
from xml.sax.saxutils import escape

from scriptorium import paths
from scriptorium.importing.download import fetch_to

SOURCE = "vulgate"                                      # what works.source and catalog.source say of them
GROUP = "vulgate"
URL = "https://ebible.org/Scriptures/latVUC_vpl.zip"
FILE = "latVUC_vpl.zip"
VERSES = "latVUC_vpl.txt"                               # in it
LIST = os.path.join(paths.RESOURCES, "editions", "vulgate.tsv")
AUTHOR, AUTHOR_LA = "Vulgate", "Biblia Vulgata"
LINE = re.compile(r"(\w{3}) (\d+):(\d+)\s*(.*)")
BYTES_A_WORD = 16                                       # the catalog has a text's size, not its words: about so many each


class Book(NamedTuple):
    """A book of the Vulgate. code: eBible's name for it. greek: the Greek text it goes with, by its urn's last part, or
    "". by: "grc" if it was put into Latin from the Greek (the rest are from the Hebrew, as the Greek itself is).
    level: grade.dump()'s of the whole book."""
    code: str
    title: str
    latin: str
    greek: str
    by: str
    words: int
    level: str

    @property
    def urn(self) -> str:
        """The name it goes by here: urn:cts:latinLit:vulgate.mat."""
        return f"urn:cts:latinLit:{GROUP}.{self.code.lower()}"

    @property
    def edition(self) -> str:
        """The file it would be, if each book had one."""
        return f"{GROUP}.{self.code.lower()}.ebible-lat1"


@lru_cache(maxsize=1)
def books() -> dict[str, Book]:
    """{urn: book} of the Vulgate, in its order."""
    out = {}
    try:
        with open(LIST, encoding="utf-8") as f:
            for row in f:
                cells = row.rstrip("\n").split("\t")
                if not row.startswith("#") and len(cells) == 7:
                    book = Book(*cells[:5], int(cells[5] or 0), cells[6])
                    out[book.urn] = book
    except OSError:
        pass
    return out


def beside(urn: str) -> str:
    """The Greek text that a book of the Vulgate goes with, or the book that a Greek one does, by urn, or ""."""
    if urn in books():
        greek = books()[urn].greek
        return f"urn:cts:greekLit:{greek}" if greek else ""
    return next((b.urn for b in books().values() if b.greek and urn == f"urn:cts:greekLit:{b.greek}"), "")


def greek_cite(code: str, cite: str) -> str:
    """Where a verse of a book of the Vulgate is in its Greek text. Ezra and Nehemiah are one book there."""
    chapter, _, verse = cite.partition(".")
    return f"{int(chapter) + 10}.{verse}" if code == "NEH" else cite


def rows() -> list[dict]:
    """What the catalog has of each, as sources.build_catalog() makes it."""
    return [{"urn": b.urn, "author": AUTHOR, "title": b.title, "source": SOURCE, "edition": b.edition,
             "size": b.words * BYTES_A_WORD, "author_grc": AUTHOR_LA, "title_grc": b.latin, "grade_info": b.level or None}
            for b in books().values()]


def verses(data: bytes) -> dict[str, list[tuple[str, str, str]]]:
    """{eBible's name of a book: its (chapter, verse, text)} from the downloaded file. The square brackets round what's
    in verse are left out."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        text = z.read(VERSES).decode("utf-8-sig")
    out: dict[str, list] = {}
    for line in text.splitlines():
        if m := LINE.match(line):
            its = re.sub(r"\s+", " ", re.sub(r"[\[\]]", "", m[4])).strip()
            if its:
                out.setdefault(m[1], []).append((m[2], m[3], re.sub(r" (?=[!?;:,.])", "", its)))
    return out


def tei(book: Book, its: list[tuple[str, str, str]]) -> bytes:
    """A book as the collections would have it, so that it's read like any other text."""
    out, chapter = [], None
    for c, v, text in its:
        if c != chapter:
            out += ["</div>"] * (chapter is not None) + [f'<div type="textpart" subtype="chapter" n="{c}">']
            chapter = c
        out.append(f'<div type="textpart" subtype="verse" n="{v}"><p>{escape(text)}</p></div>')
    out += ["</div>"] * (chapter is not None)
    return ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt>'
            f"<title>{escape(book.latin)}</title></titleStmt></fileDesc><encodingDesc><refsDecl>"
            '<refState unit="chapter"/><refState unit="verse"/></refsDecl></encodingDesc></teiHeader><text>'
            f'<body><div type="edition" n="{book.urn}" xml:lang="lat">' + "\n".join(out)
            + "</div></body></text></TEI>").encode()


def fetch_book(urn: str) -> bytes:
    """A book's text, out of the file, which is downloaded the first time."""
    path = os.path.join(paths.sources_dir(), "latin", FILE)
    fetch_to(URL, path, "the Latin Bible from eBible.org (5 MB)")
    with open(path, "rb") as f:
        its = verses(f.read())
    book = books()[urn]
    return tei(book, its[book.code])
