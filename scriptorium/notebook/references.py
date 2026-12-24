"""Places in texts and sections of the grammars, as you'd write them in a note: Il. 1.1, Verg. Aen. 4.1-5, Pl. Ap. 17a,
Smyth 1882. References(works).find(text) says where they are in it and what each leads to.

The abbreviations are the usual ones (the Oxford Classical Dictionary's, and Liddell and Scott's where those are used
too), always with the author where the work alone could be somebody else's. A text in your library can also be called by
its title, as the Library page has it: Gallic War 1.1. The grammars have their own ways of citing (texts/citations.py).
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

from scriptorium.notebook.markdown import Link
from scriptorium.texts.citations import ISOCRATES

# author's group: how the author is cited | works, each "number names". A name with ! needs no author; with !! it doesn't
# either, but needs two numbers (John 3.16), as it means other things too ("Gen. 3 sg.", "Mark 3")
_GREEK = """
tlg0012: Hom., Homer | 001 !Il., !Iliad; 002 !Od., !Odyssey
tlg0013: Hom. Hymn, Hom. Hymns, h. Hom. |
tlg0020: Hes., Hesiod | 001 Theog., Th., !Theogony; 002 Op., WD, W. D., !Works and Days; 003 Sc., Scut.
tlg0001: Ap. Rhod., A. R., Apollonius Rhodius | 001 Argon., Arg., !Ap. Rhod., !Apollonius Rhodius
tlg0033: Pind., Pindar | 001 Ol., O.; 002 Pyth., P.; 003 Nem., N.; 004 Isthm., I.
tlg0005: Theoc., Theocritus | 001 Id., Idylls; 002 Epigr.
tlg0085: Aesch., A., Aeschylus | 001 Supp.; 002 Pers.; 003 PV, Prom.; 004 Sept.; 005 Ag.; 006 Cho., Choe., Ch.; 007 Eum.
tlg0011: Soph., S., Sophocles | 001 Trach., Tr.; 002 Ant.; 003 Aj.; 004 OT, O. T.; 005 El.; 006 Phil., Ph.; \
007 OC, O. C.
tlg0006: Eur., E., Euripides | 001 Cyc.; 002 Alc.; 003 Med.; 004 Heracl., Heraclid.; 005 Hipp.; 006 Andr.; 007 Hec.; \
008 Supp.; 009 HF, H. F.; 010 Ion; 011 Tro.; 012 El.; 013 IT, I. T.; 014 Hel.; 015 Phoen.; 016 Or.; 017 Bacch., Ba.; \
018 IA, I. A.; 019 Rhes.
tlg0019: Ar., Aristoph., Aristophanes | 001 Ach.; 002 Eq.; 003 Nub.; 004 Vesp.; 005 Pax; 006 Av.; 007 Lys.; \
008 Thesm.; 009 Ran.; 010 Eccl.; 011 Plut.
tlg0016: | 001 !Hdt., !Herodotus
tlg0003: | 001 !Thuc., !!Th., !Thucydides
tlg0032: Xen., X., Xenophon | 001 Hell., HG; 002 Mem.; 003 Oec.; 004 Symp., Smp.; 005 Ap.; 006 An., Anab.; 007 Cyr.; \
008 Hier.; 009 Ages.; 010 Lac.; 011 Vect.; 012 Eq. mag.; 013 Eq.; 014 Cyn.
tlg0059: Pl., Plat., Plato | 001 Euthphr.; 002 Ap., Apol.; 003 Cri.; 004 Phd.; 005 Crat., Cra.; 006 Tht., Theaet.; \
007 Soph.; 008 Plt.; 009 Parm., Prm.; 010 Phlb.; 011 Symp., Smp.; 012 Phdr.; 013 Alc. 1; 014 Alc. 2; \
018 Charm., Chrm.; 019 Lach., La.; 020 Lys., Ly.; 021 Euthyd., Euthd.; 022 Prt., Prot.; 023 Grg., Gorg.; \
024 Meno, Men.; 025 Hp. mai.; 026 Hp. mi.; 027 Ion; 028 Menex., Mx.; 029 Clit.; 030 Resp., Rep., R.; 031 Tim., Ti.; \
032 Criti.; 033 Min.; 034 Leg., Lg.; 035 Epin.; 036 Ep.
tlg0086: Arist., Aristotle | 002 De an., de An.; 003 Ath. pol., Ath.; 006 Cat.; 009 Eth. Eud., EE; \
010 Eth. Nic., EN, NE; 025 Metaph.; 031 Ph., Phys.; 034 Poet., Po.; 035 Pol.; 038 Rh., Rhet.; 044 Top.
tlg0014: Dem., D., Demosthenes | * *
tlg0540: Lys., Lysias | * *
tlg0010: Isoc., Isocrates | * *
tlg0543: | 001 !Polyb., !Plb., !Polybius
tlg0099: | 001 !Strab., !!Str., !Strabo
tlg0525: | 001 !!Paus., !Pausanias
tlg0004: | 001 !Diog. Laert., !D. L.
tlg0060: | 001 !Diod. Sic., !D. S.
tlg0557: Epict., Arr. Epict. | 001 Disc., Diss.; 002 Ench.
tlg0562: | 001 !M. Aur., !Marcus Aurelius
tlg0074: Arr., Arrian | 001 Anab., An.; 002 Ind.
tlg0526: Joseph., Josephus, J. | 001 AJ, Ant.; 002 Vit.; 003 Ap.; 004 BJ
tlg0031: | 001 !Matt., !!Matthew, !!Mt.; 002 !!Mark, !!Mk.; 003 !!Luke, !Lk.; 004 !!John, !Jn.; 005 !!Acts; \
006 !Rom., !!Romans; 007 !1 Cor., !1 Corinthians; 008 !2 Cor., !2 Corinthians; 009 !Gal., !!Galatians; \
010 !Eph., !!Ephesians; 011 !!Philippians; 012 !!Colossians; 013 !1 Thess.; 014 !2 Thess.; 015 !1 Tim.; 016 !2 Tim.; \
017 !!Titus; 019 !Heb., !!Hebrews; 020 !!James; 021 !1 Pet.; 022 !2 Pet.; 023 !1 John; 027 !!Rev., !!Revelation
tlg0527: LXX | 001 !!Gen., !!Genesis; 002 !Exod., !!Exodus; 003 !Lev.; 004 !!Numbers; 005 !Deut.; 010 !!Ruth; \
027 Ps., Pss.; 029 !Prov.; 032 !!Job; 033 Wis.; 034 Sir.; 041 !!Jonah; 048 !Isa., !!Isaiah; 049 !Jer.; 053 !Ezek.
"""
_LATIN = """
phi0690: Verg., Virg., V., Vergil, Virgil | 001 !Ecl., !Eclogues; 002 G., !Georg., !Georgics; 003 !Aen., !Aeneid, A.
phi0448: Caes., Caesar | 001 !BG, !B. G., !BGall., !B Gall., BGall., !Gallic War; \
002 !BC, !B. C., !BCiv., !B Civ., !!Civil War
phi0472: | 001 !Catull., !Cat. c., !Catullus
phi0550: | 001 !Lucr., !Lucretius
phi0893: Hor., Horace | 001 Carm., Od., Odes; 002 Carm. saec., Saec.; 003 Epod.; 004 Sat., S.; 005 Epist., Ep.; \
006 Ars P., AP, Ars
phi0959: Ov., Ovid | 001 Am.; 002 Her.; 003 Medic.; 004 Ars am., Ars; 005 Rem. am., Rem.; 006 !Met., !Metamorphoses; \
007 !!Fast., !Fasti, F.; 008 Tr., !Trist., !Tristia; 009 Pont.; 010 Ib.
phi0660: | 001 !!Tib., !Tibullus
phi0620: | 001 !!Prop., !Propertius
phi0914: | 001 !Liv., !Livy
phi0631: Sall., Sallust | 001 Cat.; 002 !Iug., !Jug.; 003 Hist.
phi0474: Cic., Cicero | 001 Quinct.; 002 Rosc. Am., S. Rosc.; 003 Q Rosc., Rosc. com.; 004 Div. Caec.; 005 !Verr.; \
007 Font.; 008 Caecin.; 009 Leg. Man., Manil.; 010 Clu.; 011 Leg. agr.; 012 Rab. perd.; 013 Cat.; 014 Mur.; \
015 Sull.; 016 !Arch.; 017 Flac.; 018 Red. pop.; 019 Red. sen.; 020 Dom.; 021 Har. resp.; 022 !Sest.; 023 Vat.; \
024 !Cael.; 025 Prov. cons.; 026 Balb.; 027 Pis.; 028 Planc.; 029 Scaur.; 030 Rab. Post.; 031 !Mil.; 032 Marcell.; \
033 Lig.; 034 Deiot.; 035 Phil.; 036 Inv. rhet., Inv.; 037 !De or., !De orat.; 038 Part. or.; 039 Brut.; 040 Orat.; \
042 Top.; 043 Rep.; 045 Acad.; 046 Luc.; 047 Parad.; 048 Fin.; 049 !Tusc.; 050 Nat. D., N. D.; 051 Sen.; 052 Amic.; \
053 Div.; 054 Fat.; 055 Off.; 056 Fam.; 057 Att.; 058 Q Fr.; 059 Ad Brut.; 072 Tim.
phi0119: Plaut., Pl., Plautus | 001 Amph.; 002 Asin.; 003 Aul.; 004 Bacch.; 005 Capt.; 006 Cas.; 007 Cist.; \
008 Curc.; 009 Epid.; 010 Men.; 011 Merc.; 012 Mil.; 013 Mostell., Most.; 014 Pers.; 015 Poen.; 016 Pseud.; \
017 Rud.; 018 Stich.; 019 Trin.; 020 Truc.
phi0134: Ter., Terence | 001 An., And.; 002 Haut.; 003 Eun.; 004 Phorm.; 005 Hec.; 006 Ad.
phi1351: Tac., Tacitus | 001 Agr.; 002 !Germ.; 003 Dial.; 004 Hist.; 005 !Ann., !Annals
phi0978: Plin., Pliny | 001 HN, NH
phi1318: Plin., Pliny | 001 Ep.
phi1017: Sen., Seneca | 001 Her. F.; 002 Tro.; 003 Phoen.; 004 Med.; 005 Phaed.; 006 Oed.; 007 Ag.; 008 Thy.; \
011 Apocol.; 013 Ben.; 014 Clem.; 015 Ep.
phi1002: | 001 !!Quint., !Quint. Inst., !Quintilian
phi0917: | 001 !!Luc., !Lucan
phi1020: Stat., Statius | 001 Theb.; 002 Silv.; 003 Achil.
phi1276: | 001 !Juv., !Iuv., !Juvenal
phi1294: | 002 !!Mart., !Martial
phi0969: | 001 !!Pers., !Persius
phi0972: | 001 !Petron., !Petronius
phi0975: | 001 !Phaedr., !Phaedrus
phi1212: Apul., Apuleius | 001 Apol.; 002 Met.; 003 Flor.
phi1254: | 001 !Gell., !Gell. NA, !Aulus Gellius
phi1056: | 001 !Vitr., !Vitruvius
phi0860: | 001 !!Curt., !Curtius Rufus
stoa0121: | 001 !Eutr., !Eutropius
"""
_PLACE = r"\d+(?:[.:]\d+)*(?:[a-f]\d*)?"
_LOC = rf"(?:[IVXLCivxlc]+(?:[.,:]\s?|\s))?{_PLACE}"
_AFTER = r"(?![\w])"
SECTIONS = re.compile(
    r"\b(?:(?P<smyth>Smyth)|(?P<ag>A(?:llen)?\s?(?:&|and)\s?G(?:reenough)?|AG))\.?,?\s?(?:§+\s?|sect(?:ion|\.)\s)?"
    r"(?P<n>\d{1,4})(?!\d|\.\d)")
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def _roman(text: str) -> int:
    its = [_ROMAN[c] for c in text.lower()]
    return sum(-n if n < after else n for n, after in zip(its, its[1:] + [0]))


def place(text: str) -> str:
    """A place as the texts number it: "1:16" and "I 16" are 1.16."""
    m = re.match(r"([IVXLCivxlc]+)[.,:\s]\s*(?=\d)", text)
    if m:
        text = f"{_roman(m[1])}.{text[m.end():]}"
    return text.replace(":", ".")


def span(first: str, last: str) -> str:
    """Two ends of a passage as one place: 1.1 and 5 are 1.1-1.5."""
    if not last:
        return first
    if re.fullmatch(r"[a-f]\d*", last):                 # 17a-b
        last = re.match(r"[\d.]*", first)[0] + last
    a, b = first.split("."), last.split(".")
    return f"{first}-{'.'.join(a[:len(a) - len(b)] + b)}"


def _table() -> dict[str, tuple[str, bool]]:
    """{a name as it's written: (what it's the name of, does it need two numbers?)}. A group ends with a dot, as
    "tlg0014.", where the first number is a speech's."""
    out: dict[str, tuple[str, bool]] = {}
    for names, space in ((_GREEK, "greekLit"), (_LATIN, "latinLit")):
        for line in names.strip().replace("\\\n", "").split("\n"):
            group, _, rest = line.partition(":")
            authors, _, works = rest.partition("|")
            authors = [a.strip() for a in authors.split(",") if a.strip()]
            for work in filter(None, (w.strip() for w in works.split(";"))):
                n, _, called = work.partition(" ")
                if n == "*":
                    out |= {a: (f"urn:cts:{space}:{group}.", False) for a in authors}
                    continue
                urn = f"urn:cts:{space}:{group}.{group[:-4]}{n}"
                if group.startswith("stoa"):            # (Perseus has Eutropius, stoa0121, among the Greek)
                    urn = urn.replace(space, "greekLit")
                for name in filter(None, (c.strip() for c in called.split(","))):
                    alone = name.lstrip("!")
                    if name != alone:
                        out.setdefault(alone, (urn, name.startswith("!!")))
                    for a in authors:
                        out.setdefault(f"{a} {alone}", (urn, False))
    for n in range(1, 34):
        for a in ("Hom. Hymn", "Hymn. Hom."):
            out[f"{a} {n}"] = (f"urn:cts:greekLit:tlg0013.tlg{n:03d}", False)
    return out


TABLE = _table()


def _name_pattern(name: str) -> str:
    """A name as a pattern: a dot after three letters or more can be left out, and so can the space after a dot. A
    comma may stand between its words (Xen., An.)."""
    out = ""
    for word in name.split(" "):
        if out:
            out += r",?\s?" if out.endswith(".") or out.endswith(".?") else r",?\s"
        out += re.escape(word)
        if len(word) > 3 and word.endswith("."):
            out += "?"
    return out


class References:
    """Finds the places and sections that a text mentions. `works` are the library's: (urn, author, title) of each."""

    def __init__(self, works: Iterable[tuple[str, str, str]] = ()):
        self.table = dict(TABLE)
        works = [w for w in works if w[2]]
        titles = Counter(t.casefold() for _, _, t in works)
        for urn, author, title in works:
            if re.search(r"\d", title):                 # (its number would be taken for the place)
                continue
            if author:
                self.table.setdefault(f"{author} {title}", (urn, False))
            if len(title) >= 4 and titles[title.casefold()] == 1:
                self.table.setdefault(title, (urn, False))
        self._by = {re.sub(r"[\s.,]", "", name): its for name, its in reversed(self.table.items())}
        names = sorted(self.table, key=len, reverse=True)
        self.pattern = re.compile(
            rf"(?<![\w.])(?P<name>{'|'.join(map(_name_pattern, names))})(?:(?<!\d),?\s?|[.,:\s]\s?)(?P<loc>{_LOC})"
            rf"(?:\s?[-–]\s?(?P<to>{_PLACE}|[a-f]\d*))?{_AFTER}")

    def find(self, text: str) -> list[tuple[int, int, Link]]:
        """[(where it starts, where it ends, its Link)] of every place and section a text mentions, in order."""
        out = []
        if not re.search(r"\d", text):
            return out
        for m in self.pattern.finditer(text):
            urn, two = self._by[re.sub(r"[\s.,]", "", m["name"])]
            loc = place(m["loc"])
            if two and "." not in loc:
                continue
            if urn.endswith("."):                       # an orator's: the first number is the speech's
                n, _, loc = loc.partition(".")
                if not loc or not n.isdigit():
                    continue
                n = ISOCRATES.get(int(n), 0) if "tlg0010" in urn else int(n)
                if not n:
                    continue
                urn = f"{urn}tlg{n:03d}"
            out.append((m.start(), m.end(), Link("text", urn, span(loc, place(m["to"] or "")))))
        for m in SECTIONS.finditer(text):
            if all(m.end() <= a or m.start() >= b for a, b, _ in out):
                out.append((m.start(), m.end(), Link("section", "smyth" if m["smyth"] else "ag", m["n"])))
        return sorted(out, key=lambda x: x[0])
