"""A reading sheet: part of a text as a page to print from the browser, with room to write between the lines, and below each
part of it the words you don't know, numbered as they are in the text."""
from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape

SPACES = {"close": ("Close", 1.7), "wide": ("Wide", 2.7), "wider": ("Very wide", 3.6)}      # {key: (its name, how high)}
LINES = 10                  # lines of verse, or words of prose, that have a list of their own below them
WORDS = 70
MOST = 1.35                 # a part can be this much longer than that, sooner than leave a bit over
SENTENCE_END = re.compile(r"[.;·!?][”’»)\]]*\s+")


@dataclass
class Row:
    """A line of verse ("l"), a paragraph or a section of one ("p"), a heading ("h") or a speaker's name ("sp")."""
    kind: str
    place: str                          # its number, or ""
    parts: list[tuple[str, int]]        # the text in pieces, each with the number in the list of the word it ends with,
    #                                     or 0 if that's not in it

    def size(self) -> float:
        """How much of a part it takes up."""
        if self.kind == "l":
            return 1 / LINES
        return sum(len(text.split()) for text, _ in self.parts) / WORDS if self.kind == "p" else 0.0


@dataclass
class Sheet:
    """What goes on it."""
    lang: str
    title: str
    place: str
    rows: list[Row]
    words: list[tuple[str, str]]        # (the word as a dictionary has it, what it means), from number 1
    source: str = ""                    # where the text is from
    space: str = "wide"
    at_end: bool = False                # one list after the text, instead of one below each part of it


def shorter(row: Row) -> list[Row]:
    """A long paragraph as several, each of whole sentences. Only the first has its number."""
    if row.kind != "p" or row.size() <= MOST:
        return [row]
    out, here = [], Row("p", row.place, [])
    for text, n in row.parts:
        at = 0
        for m in SENTENCE_END.finditer(text):
            here.parts.append((text[at:m.end()].rstrip(), 0))
            at = m.end()
            if here.size() >= 0.7:
                out.append(here)
                here = Row("p", "", [])
            else:
                here.parts.append((" ", 0))
        here.parts.append((text[at:], n))
    return [*out, here] if here.size() else out


def blocks(rows: list[Row]) -> list[list[Row]]:
    """The rows in parts that fit on a page with their words: ten lines of verse, or some seventy words of prose. A
    heading or a speaker's name goes with what follows it."""
    rows = [r for row in rows for r in shorter(row)]
    out: list[list[Row]] = [[]]
    size = 0.0
    for row in rows:
        its = row.size()
        if size > 0.999 or size and size + its > MOST:
            over = []                               # (what stands over this row comes along)
            while out[-1] and out[-1][-1].kind in ("h", "sp"):
                over.insert(0, out[-1].pop())
            out.append(over)
            size = 0.0
        out[-1].append(row)
        size += its
    return [b for b in out if b]


def numbered(rows: list[Row]) -> list[str]:
    """The number each row shows: a paragraph's own, and of the lines of verse every fifth, and the first. (All of them,
    where a number has lines of its own, as in the Psalms.)"""
    lines = [r for r in rows if r.kind == "l"]
    shared = sum(a.place == b.place != "" for a, b in zip(lines, lines[1:]))
    every, out, before = 5 * shared > len(lines), [], None
    for row in rows:
        n = row.place
        if row.kind == "l":
            shows = n != before and (before is None or every or n.isdigit() and int(n) % 5 == 0)
            before = n
            n = n if shows else ""
        out.append(n)
    return out


STYLE = """:root { color-scheme: light; }
body { font-family: "Gentium Plus", "Palatino Linotype", Palatino, "Times New Roman", serif; color: #111; background: #fff;
  max-width: 44em; margin: 1.5em auto; padding: 0 1em; font-size: 14pt; }
h1 { font-size: 1.25em; margin: 0; }
.place { color: #444; margin: 0 0 1em 0; }
.part { break-inside: avoid; margin-bottom: 1.4em; }
.text { line-height: %s; }
.text p { margin: 0; }
.text h2 { font-size: 1em; text-align: center; margin: 0.4em 0; }
.sp { font-weight: bold; }
.l { display: flex; align-items: baseline; }
.n { flex: none; box-sizing: border-box; width: 3.6em; padding-right: 1em; text-align: right; color: #555;
  font-size: 0.72em; }
.c { padding-right: 0.6em; color: #555; font-size: 0.72em; }
sup { color: #555; font: 0.55em "Segoe UI", Arial, sans-serif; line-height: 0; }
ol { columns: 2; column-gap: 2em; margin: 0.5em 0 0 0; border-top: 1px solid #999; padding: 0.5em 0 0 2.4em;
  font-size: 0.75em; line-height: 1.35; }
li { break-inside: avoid; margin-bottom: 0.15em; }
li b { margin-right: 0.5em; }
.from { margin-top: 2em; color: #555; font-size: 0.6em; }
.bar { margin-bottom: 1.5em; background: #eee; padding: 0.7em 1em; font: 11pt "Segoe UI", Arial, sans-serif; }
.bar button { margin-right: 0.8em; padding: 0.2em 1.2em; font: inherit; }
@media print { .bar { display: none; } body { max-width: none; margin: 0; padding: 0; } }
@page { margin: 16mm 18mm; }"""


def _list(sheet: Sheet, its: list[int]) -> str:
    """The list of the words with these numbers."""
    if not its:
        return ""
    out = []
    for n in its:
        head, means = sheet.words[n - 1]
        out.append(f'<li value="{n}"><b lang="{sheet.lang}">{escape(head)}</b>{" " + escape(means) if means else ""}</li>')
    return "<ol>\n" + "\n".join(out) + "\n</ol>\n"


def _row(row: Row, number: str) -> str:
    text = "".join(escape(piece) + (f"<sup>{n}</sup>" if n else "") for piece, n in row.parts)
    if row.kind == "l":
        return f'<div class="l"><span class="n">{escape(number)}</span><span>{text}</span></div>'
    if row.kind == "h":
        return f"<h2>{text}</h2>"
    if row.kind == "sp":
        return f'<div class="sp">{text}</div>'
    return "<p>" + (f'<span class="c">{escape(number)}</span>' if number else "") + text + "</p>"


def as_html(sheet: Sheet) -> str:
    """The whole page. A word is listed where it first comes; it has the same number wherever it comes again. The bar at the
    top, with a button to print it, isn't printed."""
    parts = [sheet.rows] if sheet.at_end else blocks(sheet.rows)
    numbers = iter(numbered([row for part in parts for row in part]))
    out, listed = [], set()
    for part in parts:
        text = "\n".join(_row(row, next(numbers)) for row in part)
        new = sorted({n for row in part for _, n in row.parts if n} - listed)
        listed.update(new)
        out.append(f'<div class="{"whole" if sheet.at_end else "part"}">\n<div class="text" lang="{sheet.lang}">\n'
                   f"{text}\n</div>\n{_list(sheet, new)}</div>")
    if sheet.source:
        out.append(f'<p class="from">{escape(sheet.source)}</p>')
    name = " ".join(x for x in (sheet.title, sheet.place) if x)
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{escape(name)}</title>\n'
            f"<style>\n{STYLE % SPACES.get(sheet.space, SPACES['wide'])[1]}\n</style>\n</head>\n<body>\n"
            '<div class="bar"><button onclick="print()">Print</button>This bar isn\'t printed.</div>\n'
            f'<h1 lang="{sheet.lang}">{escape(sheet.title)}</h1>\n<p class="place">{escape(sheet.place)}</p>\n'
            + "\n".join(out) + "\n</body>\n</html>\n")
