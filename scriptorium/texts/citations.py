"""The passages the grammars quote: what a citation like "X. A. 1.2.16" or "(B. G. 5.46)"
names, and where the words quoted before it are in the text.

A section's blocks are read as they are shown (grammar/books.py), so nothing has to be built
again: find(book, blocks) gives its citations with the words quoted before each one, and
Text.locate finds those words near the place cited. Abbreviations are printed in several
ways and editions number differently, so what is read here is only trusted once the words
themselves are found there.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import cached_property

from scriptorium.lang.languages import LANGUAGES, bare, word_re

LANG = {l.grammar: l.code for l in LANGUAGES.values()}          # the language of the texts each grammar quotes

# ------------------------------------------------------------------ abbreviations
# printed -> work. {} takes the first number as the speech's; a dict names it.

_ISOCRATES = {1: 7, 2: 13, 3: 14, 4: 11, 5: 20, 6: 16, 7: 18, 8: 17, 9: 15, 10: 9, 11: 10, 12: 21, 13: 8, 14: 12,
              15: 19, 16: 4, 17: 5, 18: 2, 19: 6, 20: 3, 21: 1}


def _works(author: str, group: str, names: str) -> dict[str, str]:
    """'A.=006 C.=007' for an author's works, each printed after the author's own letter."""
    out = {}
    for item in names.split("; "):
        name, _, n = item.partition("=")
        out[f"{author} {name}".strip()] = f"{group}.{n}"
    return out


SMYTH = {
    **_works("X.", "tlg0032", "A.=tlg006; C.=tlg007; H.=tlg001; M.=tlg002; O.=tlg003; S.=tlg004; Ap.=tlg005; "
             "Hi.=tlg008; Ages.=tlg009; Ag.=tlg009; R. L.=tlg010; Vect.=tlg011; Hipp.=tlg012; Eq.=tlg013; Ven.=tlg014"),
    "T.": "tlg0003.tlg001", "Hdt.": "tlg0016.tlg001",
    **_works("P.", "tlg0059", "A.=tlg002; Cr.=tlg003; Euth.=tlg001; Eu.=tlg021; Ph.=tlg004; Phae.=tlg012; "
             "Crat.=tlg005; Th.=tlg006; Soph.=tlg007; Pol.=tlg008; Par.=tlg009; Phil.=tlg010; S.=tlg011; Alc.=tlg013; "
             "Charm.=tlg018; Lach.=tlg019; Lys.=tlg020; Pr.=tlg022; G.=tlg023; Men.=tlg024; Hipp. M.=tlg025; "
             "Menex.=tlg028; R.=tlg030; Tim.=tlg031; Criti.=tlg032; L.=tlg034"),
    **_works("S.", "tlg0011", "Tr.=tlg001; Ant.=tlg002; Aj.=tlg003; O. T.=tlg004; El.=tlg005; Ph.=tlg006; O. C.=tlg007"),
    **_works("E.", "tlg0006", "Alc.=tlg002; Med.=tlg003; Hipp.=tlg005; And.=tlg006; Hec.=tlg007; Supp.=tlg008; "
             "H. F.=tlg009; Ion=tlg010; Tro.=tlg011; El.=tlg012; I. T.=tlg013; Hel.=tlg014; Phoen.=tlg015; Or.=tlg016; "
             "Bacch.=tlg017; I. A.=tlg018"),
    **_works("A.", "tlg0085", "Supp.=tlg001; Pers.=tlg002; Pr.=tlg003; Sept.=tlg004; Ag.=tlg005; Ch.=tlg006; Eum.=tlg007"),
    **_works("Ar.", "tlg0019", "Ach.=tlg001; Eq.=tlg002; Nub.=tlg003; Vesp.=tlg004; P.=tlg005; Av.=tlg006; Lys.=tlg007; "
             "Thesm.=tlg008; Ran.=tlg009; Eccl.=tlg010; Plut.=tlg011"),
    "D.": "tlg0014.tlg{:03d}", "L.": "tlg0540.tlg{:03d}", "Is.": "tlg0017.tlg{:03d}", "And.": "tlg0027.tlg{:03d}",
    "Ant.": "tlg0028.tlg{:03d}", "Aes.": "tlg0026.tlg{:03d}", "I.": _ISOCRATES,
    "Hes. W. D.": "tlg0020.tlg002", "Hes. Op.": "tlg0020.tlg002", "Hes. Th.": "tlg0020.tlg001",
}
_HOMER = "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
# a book of the Iliad is a capital Greek letter, one of the Odyssey a small one; some of
# the capitals were typed as the Latin letter that looks like them
_BOOK = {c: ("tlg001", i + 1) for i, c in enumerate(_HOMER)}
_BOOK |= {c.lower(): ("tlg002", i + 1) for i, c in enumerate(_HOMER)}
_BOOK |= {a: _BOOK[b] for a, b in zip("ABEZHIKMNOPTYX", "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ")}

_CICERO = ("Verr.=phi005; Phil.=phi035; Rosc. Am.=phi002; Rosc. Com.=phi003; Fin.=phi048; Off.=phi055; Mil.=phi031; "
           "De Or.=phi037; N. D.=phi050; Div.=phi053; Brut.=phi039; Or.=phi040; Manil.=phi009; Clu.=phi010; "
           "Arch.=phi016; Acad.=phi046; Quinct.=phi001; Sest.=phi022; Flacc.=phi017; Deiot.=phi034; Marc.=phi032; "
           "Lig.=phi033; Par.=phi047; Inv.=phi036; Mur.=phi014; Sull.=phi015; Caec.=phi008; Caecil.=phi004; "
           "Cael.=phi024; Balb.=phi026; Dom.=phi020; Har. Resp.=phi021; Font.=phi007; Leg. Agr.=phi011; "
           "Pison.=phi027; Planc.=phi028; Prov. Cons.=phi025; Rab. Post.=phi030; Rab.=phi012; Scaur.=phi029; "
           "Tull.=phi006; Vat.=phi023; Top.=phi042; Fat.=phi054; Cat. M.=phi051; Lael.=phi052; Tusc.=phi049; "
           "Fam.=phi056; Att.=phi057; Q. Fr.=phi058; Cat.=phi013")
AG = {
    "B. G.": "phi0448.phi001", "B. C.": "phi0448.phi002",
    "Aen.": "phi0690.phi003", "Ecl.": "phi0690.phi001", "Georg.": "phi0690.phi002",
    "Liv.": "phi0914.phi001", "Iug.": "phi0631.phi002",
    **_works("", "phi0474", _CICERO),
    **_works("Hor.", "phi0893", "Od.=phi001; Epod.=phi003; S.=phi004; Ep.=phi005; A. P.=phi006"),
    **_works("Ov.", "phi0959", "M.=phi006; H.=phi002; A. A.=phi004; Trist.=phi008"),
    "Plin. Ep.": "phi1318.phi001", "Plin. H. N.": "phi0978.phi001", "Q. C.": "phi0860.phi001",
    **_works("Tac.", "phi1351", "Ann.=phi005; H.=phi004; Agr.=phi001"),
    **_works("Nep.", "phi0588", "Hann.=abo023; Paus.=abo004; Alc.=abo007; Timoth.=abo013; Dat.=abo014; Epam.=abo015; "
             "Ages.=abo017; Eum.=abo018; Att.=abo025"),
    "Catul.": "phi0472.phi001", "Catull.": "phi0472.phi001", "Lucr.": "phi0550.phi001", "Prop.": "phi0620.phi001",
    "Pers.": "phi0969.phi001", "Iuv.": "phi1276.phi001", "Mart.": "phi1294.phi002",
    **_works("Ter.", "phi0134", "And.=phi001; Haut.=phi002; Eun.=phi003; Ph.=phi004; Hec.=phi005; Ad.=phi006"),
    **_works("Pl.", "phi0119", "Amph.=phi001; Asin.=phi002; Aul.=phi003; Bac.=phi004; Bacch.=phi004; Capt.=phi005; "
             "Cist.=phi007; Curc.=phi008; Epid.=phi009; Men.=phi010; Merc.=phi011; Mil.=phi012; Most.=phi013; "
             "Per.=phi014; Poen.=phi015; Ps.=phi016; Pseud.=phi016; Rud.=phi017; Stich.=phi018; Trin.=phi019; "
             "Truc.=phi020"),
    **_works("Suet.", "phi1348", "Iul.=abo011; Aug.=abo012; Dom.=abo022"),
}
# names that are another work's with a chapter alone: "Cat. 5" is Sallust's Catiline, "Cat. 1.5" a speech of Cicero's
_WITHOUT_BOOK = {"ag": {"Cat.": "phi0631.phi001"}}

_LOC = r"(\d+(?:\s?\.\s?\d+)*(?:\s?[a-e](?![a-z]))?)"
_OTHER = re.compile(r"(?<![\w.])(?:[A-Z][a-z]*\.\s?)+(?=\d)")         # some other author's
_CONTINUED = re.compile(r"[\s,;(]*" + _LOC + r"[\s,;)]*")
_HOMERIC = re.compile(r"(?<![\w.])([Α-Ωα-ρσ-ωABEZHIKMNOPTYX])\s?(\d{1,3})(?![\d.]\d|\w)")
_IDEM = re.compile(r"(?<!\w)id\.\s?" + _LOC)


def _pattern(table: dict) -> re.Pattern:
    names = sorted(table, key=len, reverse=True)
    body = "|".join(re.escape(n).replace(r"\ ", r"\s?") for n in names)
    return re.compile(rf"(?<![\w.])({body})\s*{_LOC}")


TABLES = {"smyth": SMYTH, "ag": AG}
_PATTERNS = {b: _pattern(t) for b, t in TABLES.items()}
_SQUEEZED = {b: {re.sub(r"\s", "", k): v for k, v in t.items()} for b, t in TABLES.items()}
QUOTED = {"smyth": ("g", "gb"), "ag": ("la", "lab")}          # the styles quotations are in


@dataclass
class Cite:
    """One citation in a section, and what was quoted just before it."""
    urn: str                    # the work
    loc: str                    # "1.2.16", "28a", "21.109"
    block: int                  # the block it's in
    start: int                  # where it's printed, in the letters of that block
    end: int
    quote: list = field(default_factory=list)       # [[words], ...]: what was quoted, nearest first
    ord: int = 0                # the section (set by whoever asked)


def _texts_of(book: str) -> str:
    """How the names of the texts a grammar quotes begin: urn:cts:greekLit:"""
    return f"urn:cts:{LANGUAGES[LANG[book]].namespace}:"


def _urn(book: str, name: str, loc: str) -> tuple[str, str] | None:
    """(work, place in it) for a printed name and number."""
    loc = re.sub(r"\s", "", loc)
    base = _texts_of(book)
    if "." not in loc and name in _WITHOUT_BOOK.get(book, ()):
        return base + _WITHOUT_BOOK[book][name], loc
    work = _SQUEEZED[book].get(re.sub(r"\s", "", name))
    if work is None:
        return None
    if isinstance(work, dict) or "{" in work:
        speech, dot, rest = loc.partition(".")
        if not dot:
            return None
        n = int(re.match(r"\d+", speech).group())
        if isinstance(work, dict):
            return (base + f"tlg0010.tlg{work[n]:03d}", rest) if n in work else None
        return base + work.format(n), rest
    return base + work, loc


def words(text: str, lang: str) -> list[tuple[str, int, int]]:
    """[(bare word, start, end)] of a text, without the ν or ς a Greek word may have or not
    (ἐστίν, οὕτως): a quotation often has the other."""
    maybe = _MOVABLE.get(lang)
    return [(maybe.sub("", bare(m.group())) if maybe else bare(m.group()), m.start(), m.end())
            for m in word_re(lang).finditer(text)]


_MOVABLE = {"grc": re.compile(r"(?<=\w\w[ιε])ν$|(?<=^ουτω)σ$")}      # letters a (bare) word may end in or not


def printed(runs, cite: Cite, lang: str) -> tuple[int, int]:
    """Where what a citation quotes starts in its paragraph, and where the citation ends."""
    if cite.quote:
        before = words("".join(r[0] for r in runs)[:cite.start], lang)
        at = len(before)
        for q in reversed(cite.quote[0]):
            at = next((k for k in range(at - 1, -1, -1) if before[k][0] == q), None)
            if at is None:
                break
        else:
            return before[at][1], cite.end
    return cite.start, cite.end


def _quotes(runs, styles, stop: int, upto: int, lang: str) -> list[list[str]]:
    """What's in the language being taught between two places in a paragraph: the nearest
    stretch before upto first, then that joined with the ones before it."""
    chunks, cur, at = [], [], 0
    for run in runs:
        text, style = run[0], run[1]
        a, b = max(at, stop), min(at + len(text), upto)
        at += len(text)
        if a >= b:
            continue
        piece = text[a - (at - len(text)):b - (at - len(text))]
        if style in styles and piece.strip() != "id":
            cur.append(piece)
        elif re.search(r"[^\W\d_]", piece) and cur:
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    lists = [[w for w, _, _ in words(c, lang)] for c in chunks]
    lists = [x for x in lists if x]
    out, joined = [], []
    for x in lists[:-4:-1]:
        joined = x + joined
        out.append(joined)
        if len(joined) > len(x) > 2:        # a stretch on its own, when what's after it isn't from there
            out.append(x)
    return out


def find(book: str, blocks: list) -> list[Cite]:
    """Every citation in a section that names a work this module knows."""
    lang = LANG[book]
    rx, styles = _PATTERNS[book], QUOTED[book]
    out: list[Cite] = []
    last: str | None = None             # the name the citation before this one had
    for bi, (kind, runs) in enumerate(blocks):
        if kind != "p":
            continue
        text = "".join(r[0] for r in runs)
        if not re.search(r"\d", text):
            continue
        hits: list[tuple[int, int, str, str, str]] = []           # start, end, kind, name, loc
        taken = []
        for m in rx.finditer(text):
            hits.append((m.start(), m.end(), "named", m.group(1), m.group(2)))
            taken.append((m.start(), m.end()))

        def free(a, b):
            return all(b <= s or a >= e for s, e in taken)

        for m in _OTHER.finditer(text):
            if free(m.start(), m.end()):
                hits.append((m.start(), m.start(), "other", "", ""))
        if book == "smyth":
            for m in _HOMERIC.finditer(text):
                if free(m.start(), m.end()) and _style_at(runs, m.start()) in ("c", "", "g"):
                    hits.append((m.start(), m.end(), "homer", m.group(1), m.group(2)))
                    taken.append((m.start(), m.end()))
            at = 0
            for run in runs:
                m = _CONTINUED.fullmatch(run[0]) if run[1] == "c" else None
                if m and "." in m.group(1) and free(at + m.start(1), at + m.end(1)):
                    hits.append((at + m.start(1), at + m.end(1), "same", "", m.group(1)))
                at += len(run[0])
        else:
            for m in _IDEM.finditer(text):
                if free(m.start(), m.end()):
                    hits.append((m.start(), m.end(), "same", "", m.group(1)))
        hits.sort()
        stop = 0
        for a, b, how, name, loc in hits:
            found = None
            if how == "other":
                last = None
                continue
            if how == "homer":
                work, n = _BOOK[name]
                found, last = (_texts_of(book) + "tlg0012." + work, f"{n}.{loc}"), None
            elif how == "named":
                found, last = _urn(book, name, loc), name
            elif last:
                found = _urn(book, last, loc)
            if found:
                out.append(Cite(found[0], found[1], bi, a, b, _quotes(runs, styles, stop, a, lang)))
                stop = b
    return out


def _style_at(runs, pos: int) -> str:
    at = 0
    for run in runs:
        at += len(run[0])
        if pos < at:
            return run[1]
    return ""


def linked(runs: list, cites: list[tuple[int, int, object]]) -> list:
    """A paragraph's runs with each (start, end, target) cut out as ['text', 'x', target, style]."""
    out, at = [], 0
    for run in runs:
        text, pos = run[0], 0
        for a, b, target in cites:
            s, e = max(a - at, pos), min(b - at, len(text))
            if s >= e:
                continue
            if s > pos:
                out.append([text[pos:s]] + list(run[1:]))
            out.append([text[s:e], "x", target, run[1]])
            pos = e
        if pos < len(text):
            out.append([text[pos:]] + list(run[1:]))
        at += len(text)
    return out


# ------------------------------------------------------------------ finding the words

def _num(n: str) -> tuple[int, str] | None:
    m = re.fullmatch(r"(\d+)([a-e]?)", n)
    return (int(m.group(1)), m.group(2)) if m else None


class Text:
    """One of your texts, for finding what's quoted from it."""

    NEAR = 400          # words looked through either side of a place given only roughly

    def __init__(self, lang: str, passages: list, sections: dict | None = None):
        self.lang, self.passages = lang, passages
        self.verse = sum(p[2] == "l" for p in passages) > len(passages) / 2
        self.w: list[str] = []                  # every word of it, and
        self.at: list[tuple[int, int, int]] = []        # its (passage, start, end)
        self.first: list[int] = []              # passage -> its first word
        self.cites: dict[str, list[int]] = defaultdict(list)
        self.levels = 1
        seqs = {}
        for i, (seq, cite, kind, text, _) in enumerate(passages):
            self.first.append(len(self.w))
            seqs[seq] = i
            if kind not in ("p", "l"):
                continue
            for w, s, e in words(text, lang):
                self.w.append(w)
                self.at.append((i, s, e))
            parts = cite.split(".")
            self.levels = max(self.levels, len(parts))
            for k in range(1, len(parts) + 1):          # "1.2.16" is in "1.2" too
                self.cites[".".join(parts[:k])].append(i)
        self.first.append(len(self.w))
        self.marks: dict[str, tuple[int, int]] = {}             # "17b" -> (passage, offset)
        for seq, found in (sections or {}).items():
            for at, n in found:
                if seq in seqs:
                    parts = passages[seqs[seq]][1].split(".")
                    self.marks.setdefault(".".join(parts[:-1] + [n]), (seqs[seq], at))

        # every place with a number, in order within its book: for a number the text hasn't
        # got (a line the editors moved, a Stephanus page it doesn't mark)
        self.known: dict[str, list[tuple[tuple[int, str], str]]] = defaultdict(list)
        for loc in {p[1] for p in passages if p[2] in ("p", "l")} | set(self.marks):
            book, _, n = loc.rpartition(".")
            if _num(n):
                self.known[book].append((_num(n), loc))
        # numbers that run on through the books are often cited without one: the Republic's 1.343a is "343a", and a
        # line of a comedy, 2.3.384, is "384"
        every = [place for found in self.known.values() for place in found]
        if "" not in self.known and len({n for n, _ in every}) > 0.98 * len(every):
            self.known[""] = every
        for found in self.known.values():
            found.sort()

    @cached_property
    def _without_start(self) -> dict[tuple[int, str], str | None]:
        """{(how many parts are left out, what's left): the place's whole number}, for places cited without what
        their numbers start with: Cicero's 5.27 is 2.5.27 of the speeches against Verres. None if several could be
        meant."""
        out: dict[tuple[int, str], str | None] = {}
        for loc in [*self.cites, *(loc for loc in self.marks if loc not in self.cites)]:
            parts = loc.split(".")
            for k in range(1, len(parts)):
                key = k, ".".join(parts[k:])
                out[key] = None if key in out else loc
        return out

    def _in_full(self, loc: str) -> str:
        """A citation's number as this text has it: with the start of it, if that was left out, or else the last
        number before it."""
        if loc in self.marks or loc in self.cites:
            return loc
        book, _, n = loc.rpartition(".")
        if book:
            for k in range(1, self.levels):
                if (k, loc) in self._without_start:
                    return self._without_start[k, loc] or loc
        found, num = self.known.get(book), _num(n)
        if not found or not num:
            return loc
        k = bisect_right(found, (num, "~"))
        if not num[1] and k < len(found) and found[k][0][0] == num[0]:          # 343, where it starts: at 343a
            return found[k][1]
        return found[k - 1][1] if k else loc

    def _word_at(self, i: int, offset: int = 0) -> int:
        j = self.first[i]
        while j < self.first[i + 1] and self.at[j][1] < offset:
            j += 1
        return j

    def region(self, loc: str) -> tuple[int, int] | None:
        """The words (first, after the last) at a place, as far as the text's numbers tell."""
        loc = self._in_full(loc)
        while loc:
            if loc in self.marks and loc not in self.cites:
                i, offset = self.marks[loc]
                later = [at for k, at in self.marks.values() if k == i and at > offset]
                return (self._word_at(i, offset),
                        self._word_at(i, min(later)) if later else self.first[i + 1])
            if loc in self.cites:
                ids = self.cites[loc]
                return self.first[ids[0]], self.first[ids[-1] + 1]
            loc = loc.rpartition(".")[0]
        return None

    def place(self, loc: str) -> tuple[int, int] | None:
        """Where a citation's place starts: (passage, letter)."""
        r = self.region(loc)
        if r is None or r[0] >= len(self.at):
            return None
        return self.at[r[0]][:2]

    def locate(self, cite: Cite) -> tuple[int, int, int, int] | None:
        """Where what's quoted is: (passage, start, passage, end), or None if the words
        aren't there. A quotation can leave words out or change one or two."""
        r = self.region(cite.loc)
        if r is None:
            return None
        pad = 30 if self.verse else 90
        lo, hi = max(0, r[0] - pad), min(len(self.w), r[1] + pad)
        for q in cite.quote:
            if len(q) == 1:
                at = [j for j in range(*r) if self.w[j] == q[0]]
                if len(q[0]) >= 4 and len(at) == 1:
                    return self._span(at[0], at[0])
                continue
            n = len(q)
            exact = next((j for j in range(*r) if self.w[j:j + n] == q), None)
            hit = (exact, exact + n - 1) if exact is not None else self._align(q, lo, hi)
            if hit:
                return self._span(*hit)
        return None

    def _align(self, q: list[str], lo: int, hi: int) -> tuple[int, int] | None:
        seg = self.w[lo:hi]
        m = SequenceMatcher(None, q, seg, autojunk=False)
        blocks = [b for b in m.get_matching_blocks() if b.size]
        if not blocks:
            return None
        big = max(blocks, key=lambda b: (b.size, sum(len(x) for x in q[b.a:b.a + b.size])))
        reach = len(q) + 12
        near = [b for b in blocks if abs(b.b - big.b) <= reach]
        n = sum(b.size for b in near)
        if n < 2 or n / len(q) < 0.6 or max(len(q[b.a + k]) for b in near for k in range(b.size)) < 4:
            return None
        if len(q) == 2 and near[-1].b + near[-1].size - near[0].b > 8:
            return None
        start = big.b                       # words before the main stretch: the nearest they can be
        for b in reversed([b for b in near if b.b < big.b]):
            words = q[b.a:b.a + b.size]
            start = next(j for j in range(start - b.size, b.b - 1, -1) if seg[j:j + b.size] == words)
        return lo + start, lo + near[-1].b + near[-1].size - 1

    def _span(self, a: int, b: int) -> tuple[int, int, int, int]:
        (i, s, _), (j, _, e) = self.at[a], self.at[b]
        return i, s, j, e

    def index_of(self, pidx: int, start: int) -> int:
        """The number of the word at a place (the one it starts in, or the next)."""
        return bisect_right(self.at, (pidx, start, 1 << 30)) - 1
