"""A TEI file to passages, (cite, kind, text) in reading order."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from scriptorium.lang.greek import APOSTROPHES, ELISION, GREEK_LETTER, nfc
from scriptorium.lang.languages import word_re

TEI = "{http://www.tei-c.org/ns/1.0}"
# what read a work (works.parser): 2 keeps the sections that start inside a paragraph
# (Plato's 173b–d inside a speech that starts at 173a); before, only the first was kept
PARSER = 2
SKIP = {"note", "bibl", "speaker", "head", "rdg", "sic", "orig", "del", "fw", "ref",
        "figure", "label"}


def text_of(el, sections: bool = False) -> str:
    """Text of an element, leaving out notes, apparatus readings etc. (but keeping
    the text that follows them). sections: mark where each section milestone is
    ("\x00173b\x01"), for split_sections."""
    parts = [el.text or ""]
    for ch in el:
        tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
        if tag == "gap":
            parts.append(" … ")
        elif sections and tag == "milestone" and (ch.get("unit") or "").lower() == "section" and ch.get("n"):
            parts.append(f"\x00{ch.get('n').strip()}\x01")
        elif tag not in SKIP:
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
    "section"]."""
    units = [r.get("unit") for r in root.iter(f"{TEI}refState") if r.get("unit")]
    if not units:
        pats = [c.get("n") for c in root.iter(f"{TEI}cRefPattern") if c.get("n")]
        units = list(reversed(pats))
    return [u.lower() for u in units]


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
    root = parse_partial(xml) if partial else ET.fromstring(xml)
    units = citation_units(root)
    line_unit = next((u for u in units if u in ("line", "verse", "l")), None)
    body = root.find(f".//{TEI}body")
    edition = body.find(f"{TEI}div") if body is not None else None
    if edition is None:
        return []
    out: list[tuple[str, str, str]] = []

    def is_cite_div(el):
        return (el.tag == f"{TEI}div" and el.get("type") == "textpart"
                and (el.get("subtype") or "").lower() in units and el.get("n"))

    def has_textpart(el):
        return any(c.tag == f"{TEI}div" and c.get("type") == "textpart" for c in el)

    def emit(cite, kind, text, inside=None):
        text = clean(text)
        if text and words.search(text):
            if inside and sections is not None:
                sections[len(out)] = inside
            out.append((cite, kind, text))

    def walk_lines(el, cite):
        for ch in el:
            tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
            if tag == "speaker":
                t = clean(text_of(ch) or "".join(ch.itertext()))
                if t:
                    out.append(("", "sp", t))
            elif tag == "l":
                n = ch.get("n")
                emit(".".join(cite + [n]) if n else "", "l", text_of(ch))
            elif tag in ("sp", "lg", "div", "q", "quote", "said", "p") and ch.find(f".//{TEI}l") is not None:
                walk_lines(ch, cite + ([ch.get("n")] if is_cite_div(ch) else []))
            elif tag in ("p", "ab"):
                emit(".".join(cite), "p", text_of(ch))

    def walk(el, cite):
        for ch in el:
            if not isinstance(ch.tag, str):
                continue
            if ch.tag == f"{TEI}head":
                t = clean("".join(ch.itertext()))
                if t:
                    out.append(("", "h", t))
                continue
            if ch.tag != f"{TEI}div":
                continue
            c = cite + [ch.get("n")] if is_cite_div(ch) else cite
            if has_textpart(ch):
                walk(ch, c)
            else:
                leaf(ch, c)

    def leaf(ch, c):
        """A division with the text itself in it (lines or paragraphs)."""
        if (line_unit or ch.find(f".//{TEI}p") is None) and ch.find(f".//{TEI}l") is not None:
            for h in ch.findall(f"{TEI}head"):
                t = clean("".join(h.itertext()))
                if t:
                    out.append(("", "h", t))
            walk_lines(ch, c)
        else:
            paras = [p for p in ch if isinstance(p.tag, str)
                     and p.tag.replace(TEI, "") in ("p", "ab", "quote", "q", "sp", "lg")]
            for h in ch.findall(f"{TEI}head"):
                t = clean("".join(h.itertext()))
                if t:
                    out.append(("", "h", t))
            if len(paras) > 1 or any(p.find(f".//{TEI}label") is not None for p in paras):
                for p in paras:
                    prose_para(p, c)
            else:
                prose_para(ch, c)

    last_section = [None]

    def prose_para(p, cite):
        """A prose paragraph. Dialogue speakers ('<label>ΣΩ.</label>') become an
        'sp' item before it. Stephanus-style section milestones ('2a'): its cite is the
        section it starts in (one before its first word, else the last one before it);
        the ones after that are kept with where they start (sections)."""
        label = p.find(f".//{TEI}label")
        if label is not None:
            name = clean("".join(label.itertext()))
            if name:
                out.append(("", "sp", name))
        text, found = split_sections(clean(text_of(p, sections=True)))
        at_start = [n for at, n in found if at == 0]
        sec = at_start[-1] if at_start else last_section[0]
        if found:
            last_section[0] = found[-1][1]
        inside = [(at, n) for at, n in found if 0 < at < len(text)]
        c = list(cite)
        if sec and c and sec.startswith(c[-1]) and sec != c[-1]:
            c[-1] = sec
        elif sec and c and STEPHANUS.fullmatch(sec) and any(n.startswith(c[-1]) for _, n in inside):
            c[-1] = sec         # its page (Apology 18) starts inside it: it begins in the last one (17d)
        emit(".".join(c), "p", text, inside)

    if has_textpart(edition):
        walk(edition, [])
    else:                           # lines or paragraphs straight in the edition (no book, chapter…)
        leaf(edition, [])
    return out
