"""An English translation's TEI file as the translation window shows it: blocks of text, and the marks in it that say which
part of the original they're at (texts/translations.py lines the two up)."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET

from scriptorium.importing.download import fetch
from scriptorium.importing.sources import REPOSITORIES, SOURCES
from scriptorium.importing.tei import OLD, TEI, as_new, editions, without_names
from scriptorium.texts.translations import OWN_LINE, Block, Listed, Mark, Translation

SKIP = {"note", "bibl", "rdg", "sic", "orig", "del", "fw", "ref", "figure", "gloss"}
# what starts a paragraph of its own
BLOCKS = {"p", "ab", "l", "lg", "sp", "speaker", "head", "list", "item", "table", "row", "stage", "argument", "epigraph",
          "salute", "signed", "trailer", "opener", "closer", "castList", "castItem", "floatingText", "body", "div"}
# parts whose numbers aren't the text's own: a play's songs are counted from one again and again
NOT_CITED = re.compile("strophe|epode|mesode|choral|episode|anapest|lyric|prologue|parodos|exodos|stasimon|agon|syst|"
                       "pnigos|epirrheme|keleusmos|keleusmenos|paraba|kommation|edition|translation|textpart|commentary|preface|"
                       "introduction|argument|speech_part|scene|act$|part$")
# some files have no space where a section or a paragraph starts: "safe.When" (a page can start within a word)
_RUN_ON, _STOPPED = re.compile(r"""\w[.,;:?!)”’"']*$"""), re.compile(r"""\w[.,;:?!)”’"']+$""")
MILESTONES = {"book", "chapter", "section", "verse", "card", "line", "poem", "letter"}


class _Reader:
    """Goes through the file from its start to its end: `blocks` and `marks` so far."""

    def __init__(self, root):
        # Cicero's letters say which collection each is in ("text=F:book=5:letter=7"), and some of another's are among them
        texts = [m[1] for el in root.iter() if (m := re.match(r"text=([^:]+)", el.get("n") or ""))]
        self.collection = max(set(texts), key=texts.count) if texts else ""
        self.blocks: list[list] = []            # [kind, text]
        self.marks: list[tuple] = []            # (path, block, letter)
        self.open = False                       # whether what comes next goes on with the last block

    def number(self, el) -> str:
        """A part's number: 5.7 for "text=F:book=5:letter=7". "?" for a letter of another collection's."""
        n = (el.get("n") or "").strip()
        if "=" not in n:
            return n
        if self.collection and not n.startswith(f"text={self.collection}:"):
            return "?"
        return ".".join(re.findall(r"(?:book|letter|section)=([^:=]+)", n))

    def text(self, s: str | None, kind: str):
        """Some words, in the block that's open or in a new one of this kind."""
        if not s:
            return
        s = re.sub(r"\s+", " ", s)
        if not self.open:
            if not s.strip():
                return
            self.blocks.append([kind, ""])
            self.open = True
        so_far = self.blocks[-1][1]
        self.blocks[-1][1] = so_far + (s.lstrip() if not so_far or so_far[-1] == " " else s)

    def mark(self, path: tuple):
        """The part of the original with this number starts here."""
        if any(n == "?" for _, n in path):
            return                                      # (it's another work's)
        self.marks.append((path, len(self.blocks) - 1, len(self.blocks[-1][1])) if self.open
                          else (path, len(self.blocks), 0))

    def walk(self, el, at: tuple, kind: str):
        """An element: its own words, and what's in it. at: the numbered parts it's in, [(unit, number)] from the largest
        down. kind: what a block of its words is."""
        self.text(el.text, kind)
        units = [(ch.get("subtype") or ch.get("type") or "").lower() for ch in el]
        books = [self.number(ch) for ch, unit in zip(el, units) if unit == "book"]
        usual = next((unit for unit in units if unit in MILESTONES), "")
        last = ""
        for ch in el:
            tag = ch.tag.replace(TEI, "") if isinstance(ch.tag, str) else ""
            n = self.number(ch)
            if tag == "div" and n in books:
                if n.isdigit() and last.isdigit() and int(n) < int(last) and str(int(last) + 1) not in books:
                    n = str(int(last) + 1)              # misnumbered: the third is "1" again (De Officiis)
                last = n
            unit = ((ch.get("subtype") or ch.get("type") or "") if tag == "div" else ch.get("unit") or "").lower()
            if unit == "textpart":
                unit = usual                            # one that doesn't say what it is, among poems: a poem (Catullus 67)
            if tag == "milestone":
                if unit in MILESTONES and n:
                    self.mark((*at, (unit, n)))
                if self.open and re.match(r"[\w“‘]", ch.tail or "") and (
                        _STOPPED if unit not in MILESTONES else _RUN_ON).search(self.blocks[-1][1]):
                    self.text(" ", kind)
            elif tag == "gap":
                self.text(" … ", kind)
            elif tag == "lb":
                self.text(" ", kind)
            elif tag in BLOCKS:
                self.open = False
                its = {"l": "l", "lg": "l", "speaker": "sp", "head": "h", "div": "p"}.get(tag, "p" if kind == "l" else kind)
                inside = at
                if tag == "div" and n and unit and not NOT_CITED.search(unit) and not n.startswith("urn:"):
                    inside = (*at, (unit, n))
                    self.mark(inside)
                elif tag == "l" and n:
                    self.mark((*at, (OWN_LINE, n)))
                self.walk(ch, inside, its)
                self.open = False
            elif tag and tag not in SKIP and not (tag == "reg" and el.tag == f"{TEI}name"):     # (where on the map a place is)
                self.walk(ch, at, kind)
                if tag in ("label", "cell"):
                    self.text(" ", kind)
            self.text(ch.tail, kind)


def _tidy(s: str) -> str:
    """Without the brackets a left out reference was in, or a space before a comma."""
    return re.sub(r" +([,.;:?!])", r"\1", re.sub(r" *[(\[]\s*[)\]]", "", s))


def _words(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def _name(s: str) -> str:
    """Somebody's name as it's said: "H.T. Riley" for "Riley, H.T., Esq., B.A."; "" for "unknown"."""
    s = re.sub(r",?\s*\b(?:Ph\.? ?D|M\.? ?D|M\.? ?A|A\.? ?M|B\.? ?A|D\.? ?D|LL\.? ?D|F\.? ?R\.? ?S|Esq)\b\.?", "", s).strip(" ,;>")
    if s.lower() in ("unknown", "anonymous", "various", "various hands"):
        return ""
    if s.count(",") == 1 and not re.search(r"\b(Inc|Jr|Sr)\b", s):
        s = " ".join(x.strip() for x in reversed(s.split(",")))
    return s


def about(root) -> dict:
    """What a file says of itself: {title, translator, year, publisher, licence}, each "" if it doesn't say."""
    head = root.find(f"{TEI}teiHeader")
    if head is None:
        return dict.fromkeys(("title", "translator", "year", "publisher", "licence"), "")
    source, statement = head.find(f".//{TEI}sourceDesc"), head.find(f".//{TEI}titleStmt")
    source, statement = (ET.Element("none") if x is None else x for x in (source, statement))

    def called(of, tags, role) -> list[str]:
        found = [_name(_words(el)) for tag in tags for el in of.iter(TEI + tag) if (el.get("role") or "").lower() in role]
        return list(dict.fromkeys(filter(None, found)))

    people = ("editor", "persName", "author", "name")
    # some files only call the translator an editor
    names = (called(statement, people, ("translator",)) or called(source, people, ("translator",))
             or called(statement, ("editor",), ("", "editor")) or called(source, ("editor",), ("", "editor")))
    dates = [_words(d) for d in source.iter(f"{TEI}date")]
    year = next((m.group() for d in dates if (m := re.search(r"1[4-9]\d\d(?:\s*[-–]\s*(?:1[4-9])?\d\d)?|20\d\d", d))), "")
    licence = head.find(f".//{TEI}licence")
    return {"title": _words(head.find(f".//{TEI}title")), "translator": " and ".join(names), "year": year.replace("-", "–"),
            "publisher": _words(source.find(f".//{TEI}publisher")),
            "licence": (licence.get("target") or "") if licence is not None else ""}


def parse_translation(xml: bytes) -> Translation:
    """A translation, from its file."""
    old = OLD in xml[:5000]
    try:
        root = ET.fromstring(without_names(xml) if old else xml)
    except ET.ParseError:                       # (a character by its name, as in the old ones: &eacute;)
        root = ET.fromstring(without_names(xml))
    if old:
        root = as_new(root)
    r = _Reader(root)
    for part in editions(root):
        r.open = False
        n = r.number(part)
        unit = (part.get("subtype") or part.get("type") or "").lower()
        at = ()
        if part.tag == f"{TEI}div" and n and not n.startswith("urn:") and unit and not NOT_CITED.search(unit):
            at = ((unit, n),)
            r.mark(at)
        r.walk(part, at, "p")
    blocks, marks = [Block(kind, _tidy(text).rstrip()) for kind, text in r.blocks], []
    for path, b, at in r.marks:
        if b < len(blocks):
            text = blocks[b].text
            at = min(len(_tidy(r.blocks[b][1][:at])), len(text))
            while at < len(text) and text[at] == " ":
                at += 1                                 # at the word after it
            if at and at == len(text):                  # it stands at the end of a paragraph: the next one starts it
                b, at = b + 1, 0
        if b < len(blocks):
            marks.append(Mark(path, b, at))
    return Translation(blocks, marks, about(root))


# ---------------------------------------------------------------- the files
def _in_collection(entry: Listed) -> str:
    group, work = entry.file.split(".")[:2]
    return f"{group}/{work}/{entry.file}.xml"


def page(entry: Listed) -> str:
    """The web page of a translation's file, in its collection."""
    owner = "OpenGreekAndLatin" if entry.source == "first1k" else "PerseusDL"
    return f"https://github.com/{owner}/{REPOSITORIES[entry.source]}/blob/master/data/{_in_collection(entry)}"


def kept(entry: Listed, folder: str) -> bool:
    """Whether a translation has been downloaded."""
    return os.path.exists(os.path.join(folder, entry.file + ".xml"))


def get(entry: Listed, folder: str) -> Translation:
    """A translation, from the folder they're kept in; it's downloaded to it first if it isn't there, or if the copy that
    is can't be read."""
    path = os.path.join(folder, entry.file + ".xml")
    if kept(entry, folder):
        try:
            with open(path, "rb") as f:
                return parse_translation(f.read())
        except (OSError, ET.ParseError):
            pass
    xml = fetch(f"{SOURCES[entry.source]}/{_in_collection(entry)}")
    translation = parse_translation(xml)            # (before it's kept: only what can be read is)
    os.makedirs(folder, exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(xml)
    os.replace(path + ".part", path)
    return translation
