"""Saved quotes to put in a paper: as plain text, as a page Word opens, or as BibTeX, each quote with its place and each
text with the edition it's from (editions.py)."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable
from html import escape
from typing import NamedTuple

from scriptorium.lang.languages import LANGUAGES
from scriptorium.texts.editions import Printed, collection, only_edition, printed
from scriptorium.texts.quotes import Quote, Quotes
from scriptorium.texts.shelf import natural_key

Groups = list[tuple[str, list[Quote]]]          # [(a category's name, or "", its quotes)]


class Source(NamedTuple):
    """A text quoted from, and its edition: "" and None for one of your own, or when it isn't known."""
    urn: str
    author: str
    title: str
    edition: str
    book: Printed | None


def grouped(quotes: Quotes, shown: dict[str, Quote], top: str = "") -> Groups:
    """The quotes shown, in your order and by category ("Poetry › Homer"). `top` is a category, "cat:4", to have only
    what's in it and in those inside it."""
    layout, names = quotes.layout(), {f"cat:{c['id']}": c["name"] for c in quotes.categories()}
    out: Groups = []

    def walk(place: str, path: tuple[str, ...]):
        here = [shown[i] for i in layout.get(place, ()) if i in shown]
        if here:
            out.append((" › ".join(path), here))
        for i in layout.get(place, ()):
            if i.startswith("cat:"):
                walk(i, (*path, names[i]) if i in names else path)
    walk(top, (names[top],) if top in names else ())
    return out


def source(urn: str, work, edition: str) -> Source:
    """A text, by the names a work of the library or a quote has for it, and its edition."""
    return Source(urn, work["author"] or work["author_grc"], work["title"] or work["title_grc"], edition, printed(edition))


def sources(quotes: Iterable[Quote], edition_of: Callable[[str], str | None]) -> list[Source]:
    """The texts these quotes are from, by author. `edition_of(urn)` is the edition the library has of a text, or None
    when it hasn't got it any more."""
    out = {}
    for q in quotes:
        if q.urn not in out:
            edition = edition_of(q.urn)
            edition = only_edition(q.urn) if edition is None else edition
            out[q.urn] = source(q.urn, q.work, edition)
    return sorted(out.values(), key=lambda s: (natural_key(s.author), natural_key(s.title)))


def _and(names: tuple[str, ...]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"


def described(source: Source, italic: Callable[[str], str] = str, plain: Callable[[str], str] = str) -> str:
    """A text and its edition, for a list of works cited: "Plato, Apology. In Platonis Opera, vol. 1, edited by John
    Burnet. Oxford: Clarendon Press, 1905. Text from the Perseus Digital Library (urn:cts:…)." `italic` and `plain`
    put a title and the rest in a format."""
    book = source.book
    said = [", ".join(x for x in (plain(source.author), italic(source.title)) if x)]
    if book:
        volume = f"vol{'s' if '–' in book.volume else ''}. {book.volume}" if book.volume else ""
        editors = f"edited by {_and(book.editors)}" if book.editors else ""
        said.append("In " + ", ".join(x for x in (italic(book.title), plain(volume), plain(editors)) if x))
        said += [plain(book.series)] if book.series else []
        press = ": ".join(x for x in (book.place, book.publisher) if x)
        said.append(plain(", ".join(x for x in (press, book.year) if x)))
    if source.edition:
        said.append(plain(f"Text from the {collection(source.edition)} ({source.edition})"))
    return " ".join(s if s.endswith(".") else s + "." for s in said)


# ---------------------------------------------------------------- the formats
def as_text(groups: Groups, cited: list[Source]) -> str:
    """Plain text: each quote, its place under it, and at the end the editions."""
    parts = []
    for heading, quotes in groups:
        parts += [heading.upper()] if heading else []
        parts += [f"{q.text}\n({q.source} {q.cite}".rstrip() + ")" for q in quotes]
    parts += ["EDITIONS", *(described(s) for s in cited)] if cited else []
    return "\n\n".join(parts) + "\n"


STYLE = """body { font-family: "Times New Roman", serif; font-size: 12pt; line-height: 150%; }
body { max-width: 40em; margin: 2em auto; }
h1 { font-size: 14pt; margin: 18pt 0 6pt 0; }
blockquote { margin: 0 0 12pt 36pt; }
p.cited { margin: 0 0 6pt 36pt; text-indent: -36pt; }"""


def as_html(groups: Groups, cited: list[Source]) -> str:
    """A page to open in Word, or in a browser to copy from: each quote set in, with its place in brackets."""
    def italic(text: str) -> str:
        return f"<i>{escape(text)}</i>"
    out = []
    for heading, quotes in groups:
        out += [f"<h1>{escape(heading)}</h1>"] if heading else []
        for q in quotes:
            author, title = q.work["author"] or q.work["author_grc"], q.work["title"] or q.work["title_grc"]
            place = " ".join(x for x in (f"{escape(author)}," if author and title else escape(author),
                                         italic(title) if title else "", escape(q.cite)) if x)
            words = "<br>\n".join(escape(line) for line in q.text.split("\n"))
            code = LANGUAGES[q.lang].file_code
            out.append(f'<blockquote><span lang="{code}" style="mso-no-proof: yes">{words}</span>'
                       f'{"<br>" if q.verse else " "}\n({place})</blockquote>')
    if cited:
        out.append("<h1>Editions</h1>")
        for s in cited:
            out.append(f'<p class="cited">{described(s, italic, escape)}'
                       + (f' <a href="{escape(s.book.link)}">Scan</a>' if s.book and s.book.link else "") + "</p>")
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n<title>Quotes</title>\n"
            f"<style>\n{STYLE}\n</style>\n</head>\n<body>\n" + "\n".join(out) + "\n</body>\n</html>\n")


_TEX = {"\\": r"\textbackslash{}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", **{c: "\\" + c for c in "&%$#_{}"}}


def _tex(text: str) -> str:
    return "".join(_TEX.get(c, c) for c in text).replace("–", "--")


def _key(source: Source, taken: set[str]) -> str:
    """A name for an entry, "plato-apology", that no other has."""
    plain = unicodedata.normalize("NFKD", f"{source.author} {source.title}").encode("ascii", "ignore").decode().lower()
    base = "-".join(re.findall(r"[a-z0-9]+", plain)) or "text"
    key, n = base, 1
    while key in taken:
        n += 1
        key = f"{base}-{n}"
    taken.add(key)
    return key


def as_bibtex(groups: Groups, cited: list[Source]) -> str:
    """BibTeX, for LaTeX, Zotero and the like: an entry for each text, with its quotes as its notes (annote)."""
    taken: set[str] = set()
    out = []
    for s in cited:
        book, quoted = s.book, [q for _, quotes in groups for q in quotes if q.urn == s.urn]
        # (a second pair of braces: a name isn't to be split into first and last, nor a title put in small letters)
        fields = [("author", f"{{{_tex(s.author)}}}" if s.author else ""), ("title", f"{{{_tex(s.title)}}}")]
        if book:
            fields += [("booktitle", f"{{{_tex(book.title)}}}"), ("volume", _tex(book.volume)),
                       ("editor", _tex(" and ".join(book.editors))), ("series", _tex(book.series)),
                       ("address", _tex(book.place)), ("publisher", _tex(book.publisher)), ("year", _tex(book.year)),
                       ("url", book.link)]
        if s.edition:
            fields.append(("note", f"Text from the {collection(s.edition)}, {_tex(s.edition)}"))
        fields.append(("annote", "\n\n".join(f"{_tex(q.cite)}: {_tex(q.text)}" if q.cite else _tex(q.text) for q in quoted)))
        out.append(f"@{'incollection' if book else 'misc'}{{{_key(s, taken)},\n"
                   + ",\n".join(f"  {name} = {{{value}}}" for name, value in fields if value) + "\n}\n")
    return "\n".join(out)


# {what a file is called at the end: (what it's for, what makes it)}
FORMATS = {".html": ("For Word", as_html), ".txt": ("Plain text", as_text),
           ".bib": ("BibTeX, for LaTeX or Zotero", as_bibtex)}


def write(path: str, groups: Groups, cited: list[Source], ending: str) -> None:
    """Write a file in the format with this ending. (Plain text begins with a mark by which Word and Notepad know it's
    Unicode.)"""
    text, plain = FORMATS[ending][1](groups, cited), ending == ".txt"
    with open(path, "w", encoding="utf-8-sig" if plain else "utf-8", newline="\r\n" if plain else "\n") as f:
        f.write(text)
