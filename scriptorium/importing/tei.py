"""A TEI file to passages, (cite, kind, text) in reading order."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from html.entities import html5

from scriptorium.lang.greek import APOSTROPHES, ELISION, GREEK_LETTER, nfc
from scriptorium.lang.languages import word_re

TEI = "{http://www.tei-c.org/ns/1.0}"
# what read a work (works.parser): 2 keeps the sections that start inside a paragraph
# (Plato's 173b–d inside a speech that starts at 173a); before, only the first was kept.
# 3 keeps what stands beside a division (the speeches of a scene with a song in it) and around verse quoted in
# prose, and the numbers of sections that are marked inside a chapter (Sallust's 1.5) and of lines inside a section
# 4 reads an abbreviation and what it stands for (C., Gaium) once
PARSER = 4
SKIP = {"note", "bibl", "speaker", "head", "rdg", "sic", "orig", "del", "fw", "ref",
        "figure", "label"}
PARAGRAPHS = {"p", "ab", "quote", "q", "sp", "lg"}
OLD = b"<TEI.2"                 # how a file in the format before this one, TEI P4, starts (Bede, Sidonius)


def text_of(el, sections: bool = False) -> str:
    """Text of an element, leaving out notes, apparatus readings etc. (but keeping
    the text that follows them). sections: mark where each section milestone is
    ("\x00173b\x01"), for split_sections."""
    whole = el.find(f"{TEI}expan") if el.tag == f"{TEI}abbr" else None
    if whole is not None:
        return text_of(whole, sections)
    parts = [el.text or ""]
    for ch in el:
        tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
        if tag == "gap":
            parts.append(" … ")
        elif sections and tag == "milestone" and (ch.get("unit") or "").lower() == "section" and ch.get("n"):
            parts.append(f"\x00{ch.get('n').strip()}\x01")
        elif tag not in SKIP and not (tag == "abbr" and el.find(f"{TEI}expan") is not None):
            if tag == "l" and next((p for p in reversed(parts) if p), " ")[-1] not in " \t\n“‘«([":
                parts.append(" ")               # between the words of two lines of verse quoted in prose
            parts.append(text_of(ch, sections))
        parts.append(ch.tail or "")
    return "".join(parts)


SECTION_MARK = re.compile("\x00([^\x01]*)\x01")
STEPHANUS = re.compile(r"\d+[a-z]")       # a page and its part: 173a (Plato), 1094b (Aristotle)


def split_sections(s: str) -> tuple[str, list[tuple[int, str]]]:
    """Cleaned text with section marks in it (text_of(..., sections=True)) -> the text
    without them, and [(where the section's first word starts, its number)]: 0 for one
    that starts before the first word, the text's length for one after the last."""
    pieces, marks, i, size = [], [], 0, 0
    for m in SECTION_MARK.finditer(s):
        pieces.append(s[i:m.start()])
        size += len(pieces[-1])
        marks.append((size, m.group(1)))
        i = m.end()
    pieces.append(s[i:])
    joined = "".join(pieces)
    # where a mark stood between two spaces, one goes; none at the start or end
    keep, new_at = [], []
    for ch in joined:
        new_at.append(len(keep))
        if ch == " " and (not keep or keep[-1] == " "):
            continue
        keep.append(ch)
    new_at.append(len(keep))
    text = "".join(keep).rstrip(" ")
    out = []
    for at, n in marks:
        j = min(new_at[at], len(text))
        while j < len(text) and text[j] == " ":       # at the word after it
            j += 1
        out.append((j, n))
    return text, out


def clean(s: str) -> str:
    """Text with single spaces, letters and accents as one character (NFC), and the app's one apostrophe where
    a vowel is elided."""
    s = nfc(re.sub(r"\s+", " ", s)).strip()
    # one apostrophe for elision, same length so offsets stay valid
    return re.sub(rf"(?<=[{GREEK_LETTER}\u0300-\u036F])[{re.escape(APOSTROPHES)}]", ELISION, s)


def citation_units(root) -> list[str]:
    """What a file says its citations are made of, the largest first, in small letters: ["book", "chapter",
    "section"]. Not cards, which were how much of a text Perseus's old site showed at a time."""
    units = [r.get("unit").lower() for r in root.iter(f"{TEI}refState") if r.get("unit")]
    units = [u for u in units if u != "card"]
    return units or [c.get("n").lower() for c in root.iter(f"{TEI}cRefPattern") if c.get("n")][::-1]


def editions(root) -> list:
    """The parts of a file that are the text itself, not a commentary or a translation beside it."""
    body = root.find(f".//{TEI}body")
    if body is None:
        return []
    divs = body.findall(f"{TEI}div")
    if len(divs) == 1:
        return divs
    if any(d.get("type") == "edition" for d in divs):
        return [d for d in divs if d.get("type") in ("edition", "textpart")]        # (a file can close it too soon)
    return [body]


def without_names(xml: bytes) -> bytes:
    """An old file with the characters it has by name (&mdash;) put in: only its DTD, which isn't here, says what they
    are. The few that XML has itself stay."""
    def char(m):
        name = m.group(1)
        return m.group() if name in ("amp", "lt", "gt", "quot", "apos") else html5.get(name + ";", " ")
    return re.sub(r"&(\w+);", char, xml.decode("utf-8", "ignore")).encode("utf-8")


def as_new(root):
    """An old file's tree the way today's are: its elements in TEI's namespace; <div1 type="book"> and what's in it,
    <div2 type="letter">, as numbered parts; what its citations are made of where today's say it; and the summary at the
    top of a chapter as its heading. A part it calls something its citations don't know (a "letter" in a book of
    "poems") goes by what they call what's that deep."""
    states = [(el.get("unit") or el.get("type") or "").lower() for el in root.iter("state")]
    units = [u for u in states if u and " " not in u]           # (not its manuscript's "folio page")
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if re.fullmatch("div[1-7]", el.tag):
            kind, deep = (el.get("type") or "").lower(), int(el.tag[3:])
            el.set("subtype", kind if kind in units or deep > len(units) else units[deep - 1])
            el.set("type", "textpart")
            el.tag = "div"
        elif el.tag == "state":
            el.tag = "refState"
            el.set("unit", next((u for u in ((el.get("unit") or el.get("type") or "").lower(),) if u in units), "card"))
        elif el.tag == "argument":
            el.tag = "head"
        el.tag = TEI + el.tag
    for body in list(root.iter(f"{TEI}body")):                  # they stand straight in it, with no edition around them
        edition = ET.Element(f"{TEI}div", type="edition")
        edition.extend(body)
        body[:] = [edition]
    return root


def parse_partial(xml: bytes):
    """The root element of an XML file, even when only its beginning was
    downloaded: whatever was read before the cut is there."""
    try:
        return ET.fromstring(xml)
    except ET.ParseError:
        p = ET.XMLPullParser(events=("start",))
        try:
            p.feed(xml)
        except ET.ParseError:
            pass
        for _, el in p.read_events():
            return el
        raise


def parse_tei(xml: bytes, partial: bool = False, lang: str = "grc",
              sections: dict | None = None) -> list[tuple[str, str, str]]:
    """Return [(cite, kind, text)]: kind is 'p' (prose), 'l' (verse line),
    'sp' (speaker) or 'h' (heading). partial: xml is only the start of the file.
    lang: 'grc' or 'la', the language of the words that make a passage worth keeping.
    sections: if given, filled with {passage index: [(offset, section)]} for the
    sections that start inside a paragraph (its cite is the one it starts in)."""
    words = word_re(lang)
    old = OLD in xml[:5000]
    if old:
        xml = without_names(xml)
    root = parse_partial(xml) if partial else ET.fromstring(xml)
    if old:
        root = as_new(root)
    units = citation_units(root)
    line_unit = next((u for u in units if u in ("line", "verse", "l")), None)
    # a file can call its parts something else than it says it does (Persius's satires are "poems"), or say there are
    # only lines. If those are numbered from beginning to end, the parts with a number are a play's songs
    parts = {(d.get("subtype") or "").lower() for d in root.iter(f"{TEI}div") if d.get("type") == "textpart" and d.get("n")}
    numbers = [el.get("n") for el in root.iter(f"{TEI}l") if el.get("n")]
    to_the_end = units == [line_unit] and 2 * len(set(numbers)) > len(numbers)
    parts = set() if parts & set(units) or to_the_end else parts - {"card"}
    out: list[tuple[str, str, str]] = []
    last = [None, None]                 # the last section marked, and the cite of what it's in
    # below, `at` is where an element is: [(unit, number)] from the largest down, as [("book", "1"), ("chapter", "2")]

    def inside(at, el):
        """Where what's in an element is."""
        unit = (el.get("subtype" if el.get("type") == "textpart" else "type") or "").lower()
        return at + [(unit, el.get("n"))] if el.tag == f"{TEI}div" and (unit in units or unit in parts) and el.get("n") else at

    def has_parts(el):
        return any(c.tag == f"{TEI}div" for c in el)

    def numbered(el):
        """Whether any of its lines have a number."""
        return any(line.get("n") for line in el.iter(f"{TEI}l"))

    def around_lines(el):
        """Whether an element has words that aren't in a line of verse: "as Homer says", before what he says."""
        tag = el.tag.replace(TEI, "") if isinstance(el.tag, str) else None
        if tag is None or tag == "l" or tag in SKIP:
            return False
        return any(t and words.search(t) for t in (el.text, *(c.tail for c in el))) or any(map(around_lines, el))

    def in_lines(el):
        """Whether an element is verse, and not prose with some verse quoted in it: a verse of the Gospels is a
        paragraph, even if part of it is lines of a prophet, and one of the Psalms is nothing but lines."""
        if numbered(el) and (line_unit is not None or 2 * len(el.findall(f"{TEI}l")) > len(el)):
            return True
        return next(el.iter(f"{TEI}l"), None) is not None and not around_lines(el)

    def emit(cite, kind, text, marks=None):
        text = clean(text)
        if text and words.search(text):
            if marks and sections is not None:
                sections[len(out)] = marks
            out.append((".".join(cite), kind, text))

    def name(el, kind):
        """A heading, or who's speaking."""
        text = clean("".join(el.itertext()))
        if text:
            out.append(("", kind, text))

    def line(el, at, own):
        """A line of verse. own: the lines here have numbers. One without is cited by what it's in if they all are, or
        if that's the smallest part there is (a fragment)."""
        cite = [n for _, n in at]
        if own and el.get("n"):
            cite.append(el.get("n"))
        elif own and not (at and units[-1] == at[-1][0]):
            cite = []
        emit(cite, "l", text_of(el))

    def milestone(el, at):
        """A section that's marked between paragraphs: the next one starts it."""
        if (el.get("unit") or "").lower() == "section" and el.get("n"):
            last[:] = el.get("n").strip(), [n for _, n in at]

    def walk_lines(el, at, own):
        for ch in el:
            tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
            if tag == "speaker":
                t = clean(text_of(ch) or "".join(ch.itertext()))
                if t:
                    out.append(("", "sp", t))
            elif tag == "l":
                line(ch, at, own)
            elif tag and tag not in SKIP and ch.find(f".//{TEI}l") is not None:
                if tag not in ("sp", "lg", "div") and around_lines(ch):
                    prose_para(ch, at)
                else:
                    walk_lines(ch, inside(at, ch), own)
            elif tag in ("p", "ab"):
                emit([n for _, n in at], "p", text_of(ch))

    def walk(el, at):
        own = numbered(el)
        for ch in el:
            tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
            if tag == "head":
                name(ch, "h")
            elif tag == "div":
                (walk if has_parts(ch) else leaf)(ch, inside(at, ch))
            elif tag == "milestone":
                milestone(ch, at)
            # what stands beside the divisions: the speeches of a scene that has a song in it, a book's prologue
            elif tag == "l":
                line(ch, at, own)
            elif tag == "sp" or tag in PARAGRAPHS and in_lines(ch):
                walk_lines(ch, at, own)
            elif tag in PARAGRAPHS or tag == "list":
                prose_para(ch, at)

    def leaf(ch, at):
        """A division with the text itself in it (lines or paragraphs)."""
        for h in ch.findall(f"{TEI}head"):
            name(h, "h")
        if in_lines(ch):
            walk_lines(ch, at, numbered(ch))
            return
        tags = [p.tag.replace(TEI, "") if isinstance(p.tag, str) else "" for p in ch]
        paras = [p for p, tag in zip(ch, tags) if tag in PARAGRAPHS]
        if len(paras) < 2 and "l" not in tags and all(p.find(f".//{TEI}label") is None for p in paras):
            prose_para(ch, at)
            return
        for p, tag in zip(ch, tags):
            if tag in PARAGRAPHS or tag == "list":
                prose_para(p, at)
            elif tag == "l":                            # verse that's quoted between paragraphs
                line(p, at, False)
            elif tag == "milestone":
                milestone(p, at)

    def prose_para(p, at):
        """A prose paragraph. Dialogue speakers ('<label>ΣΩ.</label>') become an 'sp' item before it. Its sections
        can be marked by milestones: its cite is the one it starts in (one before its first word, else the last one
        before it); the ones after that are kept with where they start (sections)."""
        label = p.find(f".//{TEI}label")
        if label is not None:
            name(label, "sp")
        text, found = split_sections(clean(text_of(p, sections=True)))
        at_start = [n for where, n in found if where == 0]
        marks = [(where, n) for where, n in found if 0 < where < len(text)]
        cite = [n for _, n in at]
        goes_on = last[1] == cite                       # with what the last paragraph is in
        sec = at_start[-1] if at_start else last[0]
        its = [n for _, n in found] or [sec] * goes_on
        if its and at and at[-1][0] != "section" and all(n.isdigit() for n in its):
            # its sections are numbers, marked in something larger: section 5 of chapter 1 is 1.5
            if not at_start and not goes_on:            # the chapter starts without a mark: before its first one
                sec = str(max(int(its[0]) - 1, 0))
            whole = cite + [sec]
        elif sec and cite and not sec.isdigit() and (
                sec.startswith(cite[-1])                # a page's part is in place of the page: 17a
                # its page (Apology 18) starts inside it: it begins in the last one (17d)
                or STEPHANUS.fullmatch(sec) and any(n.startswith(cite[-1]) for _, n in marks)):
            whole = cite[:-1] + [sec]
        else:
            whole = cite
        if found:
            last[:] = found[-1][1], cite
        emit(whole, "p", text, marks)

    for edition in editions(root):
        (walk if has_parts(edition) else leaf)(edition, [])     # (lines or paragraphs can stand straight in it)
    return out
