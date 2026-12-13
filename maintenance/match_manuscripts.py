"""Match the contents lists harvest_manuscripts.py gathered to the works in the catalog,
and add the matches to resources/manuscripts/manuscripts.json. Run through harvest_manuscripts.py:

  python -m maintenance.harvest_manuscripts match OUT LIBRARY_DB
  python -m maintenance.harvest_manuscripts add OUT

A heading ("2r-6v Phalaris (Lucianus, 120-c. 180). Greco", "1r-138v Plato: Leges") is
split into its author and title. The author is matched to the catalog's (by its English
and Greek names and, from Wikidata, its Latin ones), then the title to that author's works
(by their English, Latin and Greek titles, and Wikidata's Latin ones). A match is taken
when the title agrees closely and no other work of the author comes near; a close call is
left in matches.txt to look over; maintenance/harvest_decisions.py answers those seen so far, and
OUT/decisions.json can say yes or no to any of them
("urn|manuscript|first page": true, false, the URN of the work it is instead, or how much of
it is there: full, partial or fragments).
"""
from __future__ import annotations

import difflib
import html
import json
import os
import re
import sqlite3
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from functools import lru_cache

from scriptorium import paths

LIST = os.path.join(paths.RESOURCES, "manuscripts", "manuscripts.json")
UA = "Scriptorium (manuscript list helper)"
SPARQL = "https://query.wikidata.org/sparql"
WORDS_PER_BYTE = 1 / 16         # (as the importer reckons a catalog text's length)
WORDS_PER_PAGE = 400            # about what a page of a Greek or Latin manuscript holds
TAKE, NEAR, MARGIN = 0.9, 0.78, 0.06
ALONE = 0.8                     # enough for an author's only work in the catalog, if the words agree
PER_TEXT = 8                    # manuscripts added for one text, at most
LIBRARIES = {"vatican": "Vatican City, Biblioteca Apostolica Vaticana"}

# ---------------------------------------------------------------- spelling, any alphabet

GREEK = {"α": "a", "β": "b", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "e", "θ": "th", "ι": "i", "κ": "c",
         "λ": "l", "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t",
         "υ": "y", "φ": "ph", "χ": "ch", "ψ": "ps", "ω": "o", "ϊ": "i", "ϋ": "y"}
NUMERALS = {"α": 1, "β": 2, "γ": 3, "δ": 4, "ε": 5, "ϛ": 6, "ζ": 7, "η": 8, "θ": 9, "ι": 10}
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
            "eighth": 8, "ninth": 9, "tenth": 10, "primus": 1, "secundus": 2, "tertius": 3}
ROMAN = re.compile(r"^(?=[ivxlc]+$)c{0,3}(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")


def roman(s: str) -> int | None:
    if not s or not ROMAN.match(s):
        return None
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
    n = 0
    for a, b in zip(s, s[1:] + " "):
        n += -vals[a] if b != " " and vals[a] < vals.get(b, 0) else vals[a]
    return n


@lru_cache(maxsize=None)
def latin_letters(s: str) -> str:
    """Greek written in Latin letters, roughly as Latin spells Greek names; accents gone."""
    out = []
    for w in re.split(r"(\s+)", s):
        d = unicodedata.normalize("NFD", w.lower())
        rough = "̔" in d[:3]
        d = "".join(c for c in d if not unicodedata.combining(c))
        if any("Ͱ" <= c <= "Ͽ" for c in d):
            if len(d) > 4:                                    # -ος, -ον as Latin writes them
                d = re.sub(r"ος$", "us", re.sub(r"ον$", "um", d))
            d = (d.replace("ου", "u").replace("αι", "ae").replace("οι", "oe").replace("ει", "i")
                 .replace("αυ", "au").replace("ευ", "eu").replace("γγ", "ng").replace("γκ", "nc"))
            d = "".join(GREEK.get(c, c) for c in d)
            if rough:
                d = "h" + d
        out.append(d)
    return "".join(out)


@lru_cache(maxsize=None)
def norm(s: str) -> str:
    """For comparing names and titles across Latin, English and transliterated Greek."""
    s = latin_letters(s or "")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    for a, b in (("j", "i"), ("v", "u"), ("y", "i"), ("k", "c"), ("ph", "f"), ("th", "t"), ("ch", "c"),
                 ("rh", "r"), ("ae", "e"), ("oe", "e"), ("ou", "u"), ("ei", "i"), ("ll", "l"), ("ss", "s"),
                 ("mm", "m"), ("pp", "p"), ("tt", "t"), ("cc", "c")):
        s = s.replace(a, b)
    return " ".join(s.split())


STOP = {"de", "in", "et", "the", "of", "a", "an", "uel", "siue", "seu", "sive", "vel", "liber", "libri", "lib",
        "opus", "opera", "s", "santo", "sanctus", "card", "papa", "imperator", "episcopus", "patriarcha",
        "pseudo", "dubia", "spuria", "ps"}
AUTHOR_STOP = {"magnus", "minor", "maior", "iunior", "senior", "the", "great", "saint", "bishop", "emperor"}
SAME_WORD = {"to": "ad", "against": "in", "contra": "in", "adversus": "in", "for": "pro", "on": "de",
             "about": "de", "concerning": "de", "and": "et", "or": "uel", "with": "cum"}
ENDINGS = ("ibus", "orum", "arum", "um", "us", "is", "es", "em", "am", "as", "os", "on", "a", "e", "i", "o")


def stem(t: str) -> str:
    """A word without its Latin (or Greek, or English) ending: "Agoratum", "Agoratus" → "agorat"."""
    if len(t) >= 5 and not t.isdigit():
        for e in ENDINGS:
            if t.endswith(e) and len(t) - len(e) >= 4:
                return t[:-len(e)]
    return t


@lru_cache(maxsize=None)
def tokens(s: str) -> tuple[str, ...]:
    """A title's words as compared: Latin and English small words alike, endings gone."""
    words = (SAME_WORD.get(t, t) for t in norm(s).split())
    return tuple(stem(t) for t in words if t not in STOP and len(t) > 1)


@lru_cache(maxsize=None)
def name_tokens(s: str) -> tuple[str, ...]:
    """A name's words as compared (endings kept: "Aristo" isn't "Aristea")."""
    return tuple(t for t in norm(s).split() if t not in STOP and t not in AUTHOR_STOP and len(t) >= 3)


@lru_cache(maxsize=None)
def numbers(s: str) -> frozenset[int]:
    """The numbers in a title: 2, II, β΄, Second."""
    out = set()
    for t in re.findall(r"[0-9]+|[α-ω][΄ʹ']|[a-z]+", unicodedata.normalize("NFC", s.lower())):
        if t.isdigit():
            out.add(int(t))
        elif t[-1] in "΄ʹ'" and t[0] in NUMERALS:
            out.add(NUMERALS[t[0]])
        elif t in ORDINALS:
            out.add(ORDINALS[t])
        elif re.fullmatch(r"x{0,3}(ix|iv|v?i{0,3})", t):
            out.add(roman(t))
    return frozenset(out)


NUMBER_WORD = re.compile(r"(?<![\w΄])(?:\d+|[α-ω][΄ʹ']|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|"
                         r"tenth|primus|secundus|tertius|x{0,3}(?:ix|iv|v?i{1,3}|v)|x{1,3})(?![\w΄])", re.I)


@lru_cache(maxsize=None)
def without_numbers(s: str) -> str:
    """A title without its numbers, which are compared apart: "Olynthiaca II" → "Olynthiaca"."""
    t = " ".join(NUMBER_WORD.sub(" ", s).split())
    return t or s


def similar(a: str, b: str) -> float:
    """How alike two titles are, 0–1, by letters and by their words."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    whole = ratio(na, nb)
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return whole

    def near(x, ys):
        return max(ratio(x, y) for y in ys)
    words = min(sum(near(x, tb) for x in ta) / len(ta), sum(near(y, ta) for y in tb) / len(tb))
    return max(whole, words)


@lru_cache(maxsize=2_000_000)
def ratio(a: str, b: str) -> float:
    return 1.0 if a == b else difflib.SequenceMatcher(None, a, b).ratio()


def close(a: str, b: str, least: float = 0.93) -> bool:
    """Two names spelled nearly alike (a quick test, for pairing Wikidata's names with the catalog's)."""
    if numbers(a) != numbers(b):                    # "Against Alcibiades 2" isn't another name of 1
        return False
    na, nb = norm(a), norm(b)
    if na == nb:
        return True
    sm = difflib.SequenceMatcher(None, na, nb)
    return sm.real_quick_ratio() >= least and sm.quick_ratio() >= least and sm.ratio() >= least


# ---------------------------------------------------------------- headings

_END = r"(?=[\s,+;</\-]|$)"
FOLIO = rf"(?:[IVXLC]+[rv]{{1,2}}[ab]?|\d+[a-d]?(?:[rv]{{1,2}}[ab]?)?){_END}"      # 12, 12r, 12rv, 12ra, IIv
SIDE = rf"(?:[rv]{{1,2}}[ab]?|[ab]){_END}"                                          # the "v" of 12r-v, "vb" of 79rb/vb
PART = rf"{FOLIO}(?:\s*/\s*(?:{FOLIO}|{SIDE}))?"
FOLIO_RANGE = rf"{PART}(?:\s*-\s*(?:{PART}|{SIDE}(?:\s*/\s*(?:{FOLIO}|{SIDE}))?))?"
FOLIOS = re.compile(rf"^\s*{FOLIO_RANGE}(?:\s*[,+;]\s*{FOLIO_RANGE})*\s*(?:<[^>]*>\s*)?")
LANGS = r"(?:Greco|Latino|Greco e latino|Latino e greco|Italiano|Volgare)"
SPURIOUS = re.compile(r"\b(Opere spurie e dubbie|spuria|dubia|pseudo|Ps\.-)", re.I)
DATE = (r"(?:sec\.\s*[IVXLC]+(?:\s*-\s*[IVXLC]+)?(?:\s*(?:in|ex|med)\.?)?(?:\s*a\.\s*C\.)?"
        r"|(?:f\.\s*)?(?:c\.\s*)?\d+(?:/\d+)?(?:\s*a\.\s*C\.)?(?:\s*-\s*(?:c\.\s*)?\d+(?:\s*a\.\s*C\.)?)?)")
NOT_A_WORK = re.compile(r"^(Legatura|Pinax|Πίναξ|Index|Subscriptio|Notae?\b|Fogli? di guardia|Tavol|Carta|"
                        r"Contropiatto|Piatto|Dorso|Taglio|Scala|Sigill|Fragmenta varia|Vat\.|Pal\.|Urb\.|"
                        r"Barb\.|Ott\.|Reg\.|Borg\.|Chig\.|Einband|Register|Teil\b|Vorsatz|Spiegel|Nachsatz|"
                        r"Rezept|Federprobe|Besitzvermerk|Inhaltsverzeichnis|Inhaltsvermerk|Signatur|"
                        r"Altersangabe|Fuggersignatur|Exlibris|Stempel)", re.I)
BOOK = re.compile(r"^(?:Lib|Liber|Libri|Libb|Pars|Cap|Capp|Sectio)\.?\s*[IVXLC\d]+(?:\s*-\s*[IVXLC\d]+)?\.?$", re.I)
QUALIFIER = re.compile(r"^(fragment|excerpt|exc\.|inc\.|des\.|mutil|acephal|cum |sine |partim|selecti|"
                       r"Prolegomena|Argumentum|Hypothesis|Scholia|Commentar|Lib\.|Libri|Liber|"
                       r"Ende|Anfang|Schluss|Auszug|Auszüge|Nachtrag|mit |ohne |unvollständig|lat\.|griech\.)", re.I)
ANONYMOUS = re.compile(r"^(anonym|incert|ignot|varii)", re.I)


def clean(label: str) -> str:
    """A heading without its folios, language and dates: "2r-6v Phalaris (Lucianus, …). Greco" → "Phalaris (…)"."""
    s = html.unescape(label).replace("\xa0", " ")
    s = re.sub(r"^\s*<[^>]*>\s*", "", s)                          # "<III.1> 54r-73v …": a part of the book
    s = FOLIOS.sub("", s, count=1).strip()
    s = re.sub(r"^<[^>]*>\s*|^\(\d+\)\s*", "", s)
    s = re.sub(rf"\.?\s*{LANGS}\.?$", "", s).strip()
    s = re.sub(r";\s*sec\.\s.*$|;\s*\d{3,4}.*$", "", s, flags=re.I).strip()
    return s.strip(" .")


def author_part(s: str) -> str:
    """ "Iohannes Chrysostomus, santo" → "Iohannes Chrysostomus"; "Ps.-Aristoteles" → "Aristoteles"."""
    s = re.split(r",|\.\s*Opere spurie", s)[0]
    return re.sub(r"^Ps\.?-\s*", "", s).strip(" .")


def readings(label: str) -> list[tuple[str | None, str, bool]]:
    """The ways a heading may name its author and title, likeliest first: (author or None, title, spurious?).
    A heading that isn't a work ("Legatura") or is a book of the work above it ("Lib. II") has none."""
    s = clean(label)
    if not s or NOT_A_WORK.match(s) or BOOK.match(s) or len(s) > 250:
        return []
    spurious = bool(SPURIOUS.search(s))
    out = []
    m = re.match(r"^(.*?)\s*\(([^()]*(?:\([^()]*\)[^()]*)?)\)$", s)                  # Title (Author, dates)
    if m and m.group(1) and re.match(r"[A-Z]", m.group(2)) and not QUALIFIER.match(m.group(2)):
        out.append((author_part(m.group(2)), m.group(1).strip(" ,."), spurious))
    m = re.match(r"^([^:]{2,90}?)\s*:\s*(.+)$", s)                                   # Author[, …]: Title
    if m and len(author_part(m.group(1)).split()) <= 5:
        out.append((author_part(m.group(1)), m.group(2).strip(" ,."), spurious))
    m = re.match(rf"^([^,:]{{2,60}}),([^:]*?{DATE})(?:\.\s*Opere spurie e dubbie)?\s*[,.]?\s+([^,:][^:]*)$", s)
    if m:                                                                            # Author, dates, Title
        out.append((author_part(m.group(1)), m.group(3).strip(" ,."), spurious))
    m = re.match(r"^([A-Z][\w'.-]*(?:\s+[A-Za-z][\w'.-]*){0,3}),\s+([A-Z\u0370-\u03ff\u1f00-\u1fff].+)$", s)
    if m:                                                                            # Author, Title
        out.append((author_part(m.group(1)), m.group(2).strip(" ,."), spurious))
    out.append((None, s, spurious))                                                  # a title alone
    return [x for x in out if x[1] and not (x[0] and ANONYMOUS.match(x[0]))]


def named_author(label: str) -> str | None:
    """The author a heading surely names ("Plato: Leges", "Euclides, sec. III a.C., Data"), if any:
    when that author isn't in the catalog, the heading isn't the work of the author above it."""
    s = clean(label)
    m = re.match(r"^([^:]{2,90}?)\s*:\s*(.+)$", s)
    if m and len(author_part(m.group(1)).split()) <= 5:
        return author_part(m.group(1))
    m = re.match(rf"^.*?\(([^()]*?),[^()]*?{DATE}[^()]*\)$", s) or re.match(rf"^([^,:()]{{2,60}}),([^:]*?{DATE})", s)
    return author_part(m.group(1)) if m else None


def split_heading(label: str) -> tuple[str, str, bool] | None:
    """The likeliest (author, title, spurious?) of a heading that names its author, else None."""
    return next(((a, t, sp) for a, t, sp in readings(label) if a), None)


def title_forms(title: str) -> list[str]:
    """A heading's title and its alternatives (X sive Y), without what qualifies it."""
    t = re.sub(r"\((?:fragment|excerpt|exc\.|inc\.|mutil|acephal|cum |sine |e |ex |partim|selecti)[^)]*\)", "",
               title, flags=re.I)
    t = re.sub(r"\s*\[[^\]]*\]", "", t)
    t = re.sub(r"\s*\((?:or|orat|ep|epist|hom|nr|no|frg|fr)\.?\s*[\d, -]+\)", "", t, flags=re.I)  # "(or. 13)"
    parts = re.split(r"\s+(?:sive|seu|vel|siue|uel|o)\s+|\s*;\s*|\s+=\s+", t)
    out = [t.strip(" .,")] + [p.strip(" .,") for p in parts if p.strip(" .,")]
    whole = re.split(r",?\s+\b(?:Lib|Liber|Libri|Libb|Decas|Pars|Cap|Capp|Hom|Or|Epist|Ep)\b\.?\s*[IVXLC\d]|"
                     r",?\s+(?:cum|with|mit)\s", t, maxsplit=1)[0]
    out += [whole.strip(" .,")] if whole.strip(" .,") else []
    bare = re.sub(r"\s*\([^()]*\)\s*$", "", t).strip(" .,")      # "De Odoribus (usque ad cap. 20)"
    out += [bare] if bare else []
    return list(dict.fromkeys(x for x in out if x))


def covers_of(label: str, title: str, pages: int, words: int) -> str:
    low = label.lower()
    if re.search(r"fragment|frammen|fragm\.", low):
        return "fragments"
    if (re.search(r"excerpt|exc\.|mutil|acephal|acefal|incomplet|lacun|partim|selecti|estratt|\binc\.|\bdes\.|"
                  r"fehlt|fehlen|auszug|auszüge|unvollständig|lücke|bruchstück|usque ad|\binde ab?\b", low)
            or re.search(r"\b(lib|libri|liber|libb|decas|pars)\.?\s*[IVXLC0-9]", title, re.I)):
        return "partial"
    expected = words / WORDS_PER_PAGE if words else 0
    if expected and pages and pages < 0.2 * expected:
        return "partial"                        # far too few pages for all of it
    if PASSAGE.search(title) and not (expected and pages >= 0.6 * expected):
        return "partial"                        # "Bellum civile III 1,1-IV 3,15": from here to there
    return "full"


PASSAGE = re.compile(r"\d+,\d+\s*[-–]|\s\d+\s*[-–]\s*\d+\s*$|\b[IVXLC]+\s+\d+,\d+")


# ---------------------------------------------------------------- dates and shelfmarks

def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def date_of(text: str) -> tuple[str, float]:
    """A manuscript's date as the list writes it, and a year to sort by."""
    t = (text or "").strip()
    two = re.search(r"\b(\d{1,2})\.\s*[/–-]\s*(\d{1,2})\.\s*Jh", t)                 # "10./11. Jh.", "14.–15. Jh."
    if two and not re.match(r"^\s*(?:um\s*)?(1[0-6]\d\d|[5-9]\d\d)\b", t):
        a, b = int(two.group(1)), int(two.group(2))
        return f"{ordinal(a)}–{ordinal(b)} century", float((a - 1) * 100 + 90)
    g = re.search(r"(?:(\d)\.\s*(Hälfte|Viertel|Drittel)\s*|(Anfang|Ende|Mitte)\s*)?(\d{1,2})\.\s*Jh", t)
    if g and not re.match(r"^\s*(?:um\s*)?(1[0-6]\d\d|[5-9]\d\d)\b", t):          # German: "1. Hälfte 9. Jh."
        c = int(g.group(4))
        n, part, word = g.group(1), g.group(2), g.group(3)
        when, year = "", (c - 1) * 100 + 40
        if part == "Hälfte":
            when, year = ("first half of the ", (c - 1) * 100 + 25) if n == "1" else ("second half of the ", (c - 1) * 100 + 75)
        elif part:
            k = {"Viertel": 4, "Drittel": 3}[part]
            when = "early " if n == "1" else "late " if int(n) == k else "mid-"
            year = (c - 1) * 100 + round((int(n) - 0.5) * 100 / k)
        elif word:
            when = {"Anfang": "early ", "Ende": "late ", "Mitte": "mid-"}[word]
            year = (c - 1) * 100 + {"early ": 10, "late ": 85, "mid-": 50}[when]
        return f"{when}{ordinal(c)} century", float(year)
    m = re.search(r"\b(ca\.\s*|um\s*|circa\s*)?(1[0-6]\d\d|[5-9]\d\d)\s*[-–/]\s*(1[0-6]\d\d|[5-9]\d\d)\b", t, re.I)
    if m and not re.search(r"sec\.", t[:m.start()], re.I):                 # "ca. 870-890", "1450–1460"
        return f"{'about ' if m.group(1) else ''}{m.group(2)}–{m.group(3)}", float(m.group(2))
    m = re.search(r"\b(ca\.\s*|circa\s*)(1[0-6]\d\d|[5-9]\d\d)\b", t, re.I)
    if m and not re.search(r"sec\.", t[:m.start()], re.I):
        return f"about {m.group(2)}", float(m.group(2))
    m = re.search(r"\b(1[0-6]\d\d|[5-9]\d\d)\b", t)
    if m and not re.search(r"sec\.", t[:m.start()], re.I):
        return m.group(1), float(m.group(1))
    m = re.search(r"sec\.\s*([IVXLC]+)(?:\s*-\s*([IVXLC]+))?\s*(in\.|ex\.|med\.|1/2|2/2|ex|in|med)?", t, re.I)
    if not m:
        return "", 9999.0
    a = roman(m.group(1).lower())
    b = roman(m.group(2).lower()) if m.group(2) else None
    if not a:
        return "", 9999.0
    when = {"in.": "early ", "in": "early ", "ex.": "late ", "ex": "late ", "med.": "mid-", "med": "mid-",
            "1/2": "first half of the ", "2/2": "second half of the "}.get(m.group(3) or "", "")
    shown = (f"{ordinal(a)}–{ordinal(b)} century" if b and b != a else f"{when}{ordinal(a)} century")
    year = (a - 1) * 100 + {"early ": 10, "late ": 85, "mid-": 50}.get(when, 40)
    return shown, float(year)


def short_shelfmark(ms_id: str) -> str:
    m = re.match(r"^([A-Za-z]+)\.([a-z]+)\.(.+)$", ms_id)
    s = f"{m.group(1)}. {m.group(2)}. {m.group(3)}" if m else ms_id.replace(".", ". ", 1)
    return s.replace(".pt.", ", pt. ")


# ---------------------------------------------------------------- the catalog and Wikidata

def read_catalog(db_path: str) -> dict[str, dict]:
    uri = "file:" + urllib.request.pathname2url(os.path.abspath(db_path)) + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    try:
        rows = db.execute("SELECT urn, author, title, author_grc, title_grc, source, size FROM catalog").fetchall()
    finally:
        db.close()
    return {u: {"urn": u, "author": a or "", "title": t or "", "author_grc": ag or "", "title_grc": tg or "",
                "source": src, "words": int((size or 0) * WORDS_PER_BYTE)}
            for u, a, t, ag, tg, src, size in rows}


def group_of(urn: str) -> str:
    return urn.split(":")[-1].split(".")[0]


def sparql(query: str, tries: int = 5) -> list[dict]:
    """Wikidata's answer. When it's limiting how often it's asked, it's asked again later."""
    data = urllib.parse.urlencode({"query": query, "format": "json"}).encode()
    for attempt in range(tries):
        req = urllib.request.Request(SPARQL, data=data, headers={
            "User-Agent": UA, "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503, 504) or attempt == tries - 1:
                raise
            wait = e.headers.get("Retry-After", "")
            wait = min(int(wait), 600) if wait.isdigit() else 70
            print(f"  (Wikidata: waiting {wait} s)", flush=True)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def wikidata(groups: list[str], out: str) -> dict:
    """Authors' and works' names in Latin (and English, Greek, Italian), by catalog author."""
    path = os.path.join(out, "wikidata.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    ids = {g: ("P3576", g[3:]) if g.startswith("tlg") else ("P6941", str(int(g[3:])))
           for g in groups if re.match(r"^(tlg|phi)\d{4}$", g)}
    names: dict = {"authors": defaultdict(list), "works": defaultdict(lambda: defaultdict(list))}
    langs = '"la","en","grc","el","it"'
    for prop in ("P3576", "P6941"):
        mine = [(g, v) for g, (p, v) in ids.items() if p == prop]
        back = {v: g for g, v in mine}
        for i in range(0, len(mine), 500):                 # few queries: Wikidata may allow one a minute
            values = " ".join(f'"{v}"' for _, v in mine[i:i + 500])
            for b in sparql(f"""SELECT ?aid ?l WHERE {{ VALUES ?aid {{ {values} }} ?a wdt:{prop} ?aid .
                {{ ?a rdfs:label ?l }} UNION {{ ?a skos:altLabel ?l }} FILTER(lang(?l) IN ({langs})) }}"""):
                names["authors"][back[b["aid"]["value"]]].append(b["l"]["value"])
            time.sleep(65)
            for b in sparql(f"""SELECT ?aid ?w ?l WHERE {{ VALUES ?aid {{ {values} }} ?a wdt:{prop} ?aid .
                ?w wdt:P50 ?a . {{ ?w rdfs:label ?l }} UNION {{ ?w skos:altLabel ?l }}
                FILTER(lang(?l) IN ({langs})) }}"""):
                names["works"][back[b["aid"]["value"]]][b["w"]["value"]].append(b["l"]["value"])
            time.sleep(65)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(names, f, ensure_ascii=False)
    return json.loads(json.dumps(names))


class Catalog:
    """The catalog's works by author, with every name we know for each."""

    def __init__(self, works: dict[str, dict], wd: dict):
        self.works = works
        self.by_group: dict[str, list[dict]] = defaultdict(list)
        for w in works.values():
            self.by_group[group_of(w["urn"])].append(w)
        self.author_names: dict[str, set[str]] = {}
        for g, ws in self.by_group.items():
            forms = {ws[0]["author"], latin_letters(ws[0]["author_grc"])} | set(wd["authors"].get(g, []))
            self.author_names[g] = {f for f in forms if f}
        for g, ws in self.by_group.items():                        # works' other names, from Wikidata
            for wlabels in (wd["works"].get(g) or {}).values():
                for w in ws:
                    if any(close(w["title"], x) for x in wlabels if x):
                        w.setdefault("also", set()).update(wlabels)
                        break
        self.author_tokens = {g: {t for n in names for t in name_tokens(n)} for g, names in self.author_names.items()}
        self.answers: dict = {}

    def authors_for(self, name: str) -> list[str]:
        """The catalog's authors a heading's author could be: every one of its words matches."""
        want = list(name_tokens(name))
        if not want:
            return []
        exact = [g for g, have in self.author_tokens.items() if all(t in have for t in want)]
        if exact:
            return exact
        return [g for g, have in self.author_tokens.items()
                if all(any(len(t) > 4 and t[:3] == h[:3] and difflib.SequenceMatcher(None, t, h).ratio() >= 0.88
                           for h in have) for t in want)]

    def title_forms(self, w: dict) -> list[str]:
        """A work's titles, one of each spelling (as compared)."""
        if "forms" not in w:
            seen, w["forms"] = set(), []
            for x in [w["title"], latin_letters(w["title_grc"]), *sorted(w.get("also", ()))]:
                k = norm(without_numbers(x)) if x else ""
                if k and (k, numbers(x)) not in seen:
                    seen.add((k, numbers(x)))
                    w["forms"].append(x)
        return w["forms"]


def without_author(title: str, names: set[str]) -> str:
    """ "Aristotelis Analytica priora" → "Analytica priora": the author's own name out of a title."""
    kept = [x for x in title.split() if not (len(norm(x)) >= 5 and any(
        norm(x)[:4] == h[:4] and difflib.SequenceMatcher(None, norm(x), h).ratio() >= 0.8 for h in names))]
    return " ".join(kept) if kept else title


def agree(a: str, b: str) -> bool:
    """Every word of the shorter title is (nearly) in the other: "Analytica posteriora" isn't "Analytica priora"."""
    ta, tb = tokens(without_numbers(a)), tokens(without_numbers(b))
    if not ta or not tb:
        return True
    short, other = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return all(any(x == y or difflib.SequenceMatcher(None, x, y).ratio() >= 0.85 for y in other) for x in short)


def best_work(cat: Catalog, groups: list[str], title: str) -> tuple[dict | None, float, float, bool, list[dict]]:
    """The author's work the title names, how sure (0–1), the next best's score, and whether
    their words agree."""
    key = (tuple(sorted(groups)), title)
    if key not in cat.answers:
        cat.answers[key] = _best_work(cat, groups, title)
    return cat.answers[key]


def _best_work(cat: Catalog, groups: list[str], title: str) -> tuple[dict | None, float, float, bool, list[dict]]:
    scored = []
    names = set().union(*(cat.author_tokens.get(g, set()) for g in groups))
    mine = title_forms(title)
    mine += [x for x in (without_author(t, names) for t in mine) if x not in mine]
    if not mine:                                # nothing left of the heading but what qualifies it
        return None, 0.0, 0.0, False, []
    want_n = numbers(title)
    for g in groups:
        for w in cat.by_group[g]:
            forms = cat.title_forms(w)
            if not forms:                       # a catalog entry without a title
                continue
            s, pair = max(((similar(without_numbers(a), without_numbers(b)), (a, b)) for a in mine for b in forms),
                          key=lambda x: x[0])
            have_n = own_numbers(w, forms)
            if want_n and have_n and not (want_n & have_n):
                s -= 0.3                        # Olynthiac 1 isn't Olynthiac 2
            exact = any(numbers(a) == numbers(b) and norm(without_numbers(a)) == norm(without_numbers(b))
                        for a in mine for b in forms)
            scored.append((s, exact, g, w, pair))
    if not scored:
        return None, 0.0, 0.0, False, []
    scored.sort(key=lambda x: (-x[0], not x[1]))
    best, exact, g, w, pair = scored[0]
    twins = [x for s, _, h, x, _ in scored[1:]                 # the same work twice in the catalog
             if s == best and h == g and norm(x["title"]) == norm(w["title"]) and x["urn"] != w["urn"]]
    rivals = [s * (0.9 if exact and not e else 1)         # "Nicocles" is Nicocles, before "A Nicocles"
              for s, e, _, x, _ in scored[1:] if x["urn"] != w["urn"] and x not in twins]
    return w, best, max(rivals, default=0.0), agree(*pair), twins


ABBREVIATION = re.compile(r"^[A-Z][a-z]{1,8}\.(?:\s+[A-Z][a-z]*\.)*\s*\d*$")


def own_numbers(w: dict, forms: list[str]) -> frozenset[int]:
    """A work's numbers: its catalog title's, or else its other titles' (not "Dem. 4", the speech's number)."""
    return numbers(w["title"]) or frozenset().union(*(numbers(f) for f in forms if not ABBREVIATION.match(f)))


# ---------------------------------------------------------------- matching

def harvested(out: str):
    for name in sorted(os.listdir(out)):
        if name.endswith(".jsonl"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("contents") and not r.get("error"):
                        yield r


COVERS = ("full", "partial", "fragments")
try:                                            # answers to close calls (maintenance/harvest_decisions.py)
    from maintenance.harvest_decisions import RULES as _RULES
except ImportError:
    _RULES = []
RULES = [(re.compile(w), re.compile(h), answer) for w, h, answer in _RULES]


def ruled(work: str, label: str):
    """What the first rule that fits says about this heading being this work, or None."""
    return next((answer for w, h, answer in RULES if w.search(work) and h.search(label)), None)


TRANSLATED = re.compile(r"\b(trans?latio|traslatio|translat|interprete|übersetz|versio latina|latine versa|"
                        r"lat\. Übers|in latinum|e graeco|ex graeco|vertente|volgarizzamento|traduzione)", re.I)


def in_its_language(label: str, urn: str, fond: str = "") -> bool:
    """False for a translation: the heading says the text is in another language than the work's, or
    that it's translated, or it's a Greek work in a Latin collection (Pal. lat.) or the other way round."""
    lang = {"greekLit": "Greco", "latinLit": "Latino"}.get(urn.split(":")[2])
    m = re.search(rf"(?:[.,]\s*|\s)({LANGS})\.?\s*$", clean_tail(label))
    if m and " e " not in m.group(1):
        return lang == m.group(1)
    if TRANSLATED.search(label):
        return False
    held = "Greco" if re.search(r"\bgr\b|graec", fond, re.I) else "Latino" if re.search(r"\blat\b", fond, re.I) else None
    return not (lang and held and held != lang)


def clean_tail(label: str) -> str:
    return " ".join(html.unescape(label).replace("\xa0", " ").split())


def match(out: str, db_path: str) -> int:
    works = read_catalog(db_path)
    wd = wikidata(sorted({group_of(u) for u in works}), out)
    cat = Catalog(works, wd)
    decisions = {}
    if os.path.exists(os.path.join(out, "decisions.json")):
        with open(os.path.join(out, "decisions.json"), encoding="utf-8") as f:
            decisions = json.load(f)
    found, unmatched_authors = [], defaultdict(int)
    for r in harvested(out):
        date, year = date_of(r["meta"].get("Date") or r["meta"].get("Data") or "")
        above: list[tuple[int, list[str]]] = []          # (depth, the authors) of the headings above
        for c in r["contents"]:
            depth = c.get("depth", 1)
            while above and above[-1][0] >= depth:
                above.pop()
            inherited = above[-1][1] if above else []
            sure = named_author(c["label"])
            if sure and not cat.authors_for(sure):
                inherited = []                  # someone not in the catalog, not the author above
            mine: list[str] = []
            missed: list[str] = []
            best = None
            for author, title, spurious in readings(c["label"].split(";")[0] if depth == 0 else c["label"]):
                groups = cat.authors_for(author) if author else inherited
                if author and not groups:
                    missed.append(author)
                    continue
                if author:
                    mine = groups
                if not groups or c.get("first") is None or depth == 0:
                    continue
                w, score, second, agrees, twins = best_work(cat, groups, title)
                if w is not None and (best is None or score > best[1]):
                    best = (w, score, second, title, agrees, twins)
            above.append((depth, mine or inherited))
            if missed and not mine:
                unmatched_authors[missed[0]] += 1
            if best is None or best[1] < NEAR:
                continue
            first, score, second, title, agrees, twins = best
            if not in_its_language(c["label"], first["urn"], f'{r.get("fond", "")} {r["id"]}'.replace(".", " ")):
                continue                        # "Homerus: Ilias. Latino": a translation
            for w in [first] + twins:
                key = f"{w['urn']}|{r['id']}|{c['from']}"
                alone = second == 0.0 and score >= ALONE         # the author's only work in the catalog
                label = html.unescape(c["label"]).replace("\xa0", " ")
                decided = decisions[key] if key in decisions else ruled(f"{w['author']}, {w['title']}", label)
                status = ("yes" if decided else "no") if decided is not None else (
                    "auto" if agrees and (alone or (score >= TAKE and score - second >= MARGIN)) else "review")
                if isinstance(decided, str) and decided.startswith("urn:"):
                    w = works[decided]            # yes, but it's that work
                pages = c["last"] - c["first"] + 1
                covers = covers_of(c["label"], title, pages, w["words"])
                if covers == "full" and len(numbers(title)) == 1 and not any(numbers(f) for f in cat.title_forms(w)):
                    covers = "partial"            # "Epigramma 3" of the Epigrams, "Homilia 36" of the Homilies
                if decided in COVERS:
                    covers = decided              # yes, and it covers this much
                found.append({"key": key, "urn": w["urn"], "work": f"{w['author']}, {w['title']}",
                              "library": r["library"], "id": r["id"], "manifest": r["manifest"],
                              "name": r.get("name") or short_shelfmark(r["id"]),
                              "described_by": r.get("described_by", ""),
                              "holder": r.get("holder") or LIBRARIES.get(r["library"], ""),
                              "label": label, "from": c["from"], "to": c["to"],
                              "pages": pages, "covers": covers,
                              "date": date, "year": year, "microfilm": r.get("microfilm", False),
                              "score": round(score, 3), "second": round(second, 3), "status": status})
    with open(os.path.join(out, "matches.json"), "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False, indent=0)
    with open(os.path.join(out, "matches.txt"), "w", encoding="utf-8") as f:
        for status in ("review", "auto", "yes", "no"):
            rows = [x for x in found if x["status"] == status]
            f.write(f"== {status}: {len(rows)}\n")
            for x in sorted(rows, key=lambda x: (x["work"], x["year"])):
                f.write(f"{x['score']:.2f}/{x['second']:.2f}  {x['work']}  <=  {x['id']}: {x['label'][:150]}"
                        f"  [{x['covers']}]  {x['key']}\n")
        f.write("\n== authors not in the catalog (headings)\n")
        for a, n in sorted(unmatched_authors.items(), key=lambda x: -x[1])[:300]:
            f.write(f"{n:5}  {a}\n")
    took = [x for x in found if x["status"] in ("auto", "yes")]
    print(f"{len(found)} headings matched: {len(took)} taken ({len({x['urn'] for x in took})} texts), "
          f"{sum(x['status'] == 'review' for x in found)} to look over; see {os.path.join(out, 'matches.txt')}")
    return 0


# ---------------------------------------------------------------- into the list

def manuscript_entry(x: dict) -> dict:
    short = x.get("name") or short_shelfmark(x["id"])
    holder = x.get("holder") or LIBRARIES[x["library"]]
    a, b = x["from"], x["to"]
    if a.startswith("#") and b.startswith("#"):
        note = f"Pictures {a[1:]}–{b[1:]}" if a != b else f"Picture {a[1:]}"
    elif a.startswith("#") or b.startswith("#"):
        a, b = (f"picture {y[1:]}" if y.startswith("#") else y for y in (a, b))
        note = f"From {a} to {b}"
    elif all(re.fullmatch(r"(?:\d+|[IVXLC]+)[a-d]?[rv]?", y) for y in (a, b)):
        note = f"Ff. {a}–{b}" if a != b else f"F. {a}"
    else:
        note = f"Pages {a}–{b}" if a != b else f"Page {a}"
    whose = f"{x['described_by']}'s" if x.get("described_by") else "the library's"
    note += f' ({whose} contents list: "{clean(x["label"])}").'
    if x["microfilm"]:
        note += " Photographed from microfilm, in black and white."
    e = {"name": short, "shelfmark": f"{holder}, {short}", "date": x["date"],
         "manifest": x["manifest"], "covers": x["covers"], "range": [x["from"], x["to"]],
         "to_check": ["covers"], "note": note}
    if not x["date"]:
        e["to_check"].append("date")
    return e


def ms_lines(m: dict) -> str:
    """A manuscript as the list writes one: its keys in order, wrapped at about 115 characters."""
    keys = list(m)
    lines, line = [], "    {"
    for i, k in enumerate(keys):
        piece = f"{json.dumps(k)}: {json.dumps(m[k], ensure_ascii=False)}" + (", " if i < len(keys) - 1 else "}")
        if len(line) + len(piece) > 115 and line.strip() != "{":
            lines.append(line.rstrip())
            line = "     "
        line += piece
    lines.append(line)
    return "\n".join(lines)


def text_block(t: dict) -> str:
    head = (f'  {{"urn": {json.dumps(t["urn"])}, "title": {json.dumps(t["title"], ensure_ascii=False)}, '
            f'"checked": {json.dumps(t["checked"])},')
    if not t["manuscripts"]:
        return head + '\n   "manuscripts": []}'
    return head + '\n   "manuscripts": [\n' + ",\n".join(ms_lines(m) for m in t["manuscripts"]) + "]}"


def merged(original: str, added: dict[str, list[dict]], new: list[dict]) -> str:
    """The list's text with manuscripts added to texts it has and new texts at the end; what was
    there before is kept as it was written."""
    head, rest = original.split('"texts": [\n', 1)
    body, tail = rest.rsplit("\n ]\n}", 1)
    blocks = re.split(r",\n\n(?=  \{\"urn\")", body) if body.strip() else []
    out = []
    for block in blocks:
        more = added.get(json.loads(block)["urn"])
        if more:
            lines = ",\n".join(ms_lines(m) for m in more)
            if block.endswith('"manuscripts": []}'):
                block = block[:-3] + "[\n" + lines + "]}"
            elif block.endswith("}]}"):
                block = block[:-2] + ",\n" + lines + "]}"
            else:
                raise SystemExit(f"can't add to the list's entry for {json.loads(block)['urn']}: it isn't laid out as usual")
        out.append(block)
    out += [text_block(t) for t in new]
    return head + '"texts": [\n' + ",\n\n".join(out) + "\n ]\n}" + tail


def add(out: str, list_path: str = LIST) -> int:
    with open(os.path.join(out, "matches.json"), encoding="utf-8") as f:
        found = [x for x in json.load(f) if x["status"] in ("auto", "yes")]
    with open(list_path, encoding="utf-8") as f:
        original = f.read()
    data = json.loads(original)
    texts = {t["urn"]: t for t in data["texts"]}
    rank = {"full": 0, "partial": 1, "fragments": 2}
    by_text = defaultdict(list)
    for x in found:
        by_text[x["urn"]].append(x)
    added: dict[str, list[dict]] = defaultdict(list)
    new: list[dict] = []
    for urn, xs in sorted(by_text.items()):
        t = texts.get(urn)
        if t is None:
            t = texts[urn] = {"urn": urn, "title": xs[0]["work"], "checked": time.strftime("%Y-%m"),
                              "manuscripts": []}
            data["texts"].append(t)
            new.append(t)
        have = {m["manifest"] for m in t["manuscripts"]} | {m["name"] for m in t["manuscripts"]}
        room = PER_TEXT - sum(1 for m in t["manuscripts"] if "contents list:" in m.get("note", ""))
        xs.sort(key=lambda x: (x["microfilm"], rank[x["covers"]], x["year"], -x["pages"]))
        for x in xs:
            if room <= 0:
                break
            e = manuscript_entry(x)
            if x["manifest"] in have or e["name"] in have:     # the same book, from another library too
                continue
            have |= {x["manifest"], e["name"]}
            t["manuscripts"].append(e)
            if t not in new:
                added[urn].append(e)
            room -= 1
    text = merged(original, added, new)
    if json.loads(text) != data:
        raise SystemExit("the list didn't come out as meant: nothing changed")
    with open(list_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    count = sum(len(v) for v in added.values()) + sum(len(t["manuscripts"]) for t in new)
    print(f"added {count} manuscripts: {len(new)} texts new to the list, {len(data['texts'])} in it now")
    return 0
