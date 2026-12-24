"""The forms of a Greek and a Latin word side by side: which table of the one goes with which of the other, and the
endings that are one and the same in both. λόγος and dominus, λύω and amō."""
from __future__ import annotations

from typing import NamedTuple

from scriptorium.forms.model import Paradigm, Table

# words whose forms are worth putting side by side, to begin with: (the Greek, the Latin)
SUGGESTED = (("λόγος", "dominus"), ("χώρα", "terra"), ("δῶρον", "dōnum"), ("φύλαξ", "rēx"), ("πατήρ", "pater"),
             ("γένος", "genus"),
             ("πόλις", "cīvis"), ("ἀγαθός", "bonus"), ("ἡδύς", "suāvis"), ("οὗτος", "hic"), ("τίς", "quis"),
             ("ὅς", "quī"), ("ἐγώ", "ego"),
             ("λύω", "amō"), ("ἄγω", "agō"), ("φέρω", "ferō"), ("εἰμί", "sum"), ("ἕπομαι", "sequor"))
# a verb's tables that go together: (what they're called here, the Greek, the Latin, how the two compare). Titles as Paradigm.tables() has them
ACTIVE = (
    ("Present", "Present indicative active", "Present indicative active", ""),
    ("Imperfect", "Imperfect indicative active", "Imperfect indicative active",
     "Greek puts an ε- in front and Latin a -bā- behind."),
    ("Future", "Future indicative active", "Future indicative active",
     "The Greek one is made with -σ-, the Latin one with -b- or a long ē."),
    ("Aorist and perfect", "Aorist indicative active", "Perfect indicative active",
     "What happened, and that's all: Latin's perfect does the work of the aorist. dīxī, with its s, is an old aorist."),
    ("Perfect", "Perfect indicative active", "Perfect indicative active", "What has happened, and is so now."),
    ("Pluperfect", "Pluperfect indicative active", "Pluperfect indicative active", ""),
    ("Present subjunctive", "Present subjunctive active", "Present subjunctive active", "A long vowel is its mark in both."),
    ("Optative and imperfect subjunctive", "Present optative active", "Imperfect subjunctive active",
     "Where Greek has the optative after a past verb, Latin has the imperfect subjunctive. siem, the old form of sim, is "
     "Latin's own optative: εἴην."),
    ("Imperative", "Present imperative active", "Present imperative active", "λέγε and age: the bare stem."))
PASSIVE = (
    ("Present", "Present indicative middle/passive", "Present indicative passive", ""),
    ("Imperfect", "Imperfect indicative middle/passive", "Imperfect indicative passive", ""),
    ("Future", "Future indicative passive", "Future indicative passive", ""),
    ("Aorist and perfect", "Aorist indicative passive", "Perfect indicative passive",
     "Latin says it in two words, with the participle: amātus sum."),
    ("Perfect", "Perfect indicative middle/passive", "Perfect indicative passive", ""),
    ("Present subjunctive", "Present subjunctive middle/passive", "Present subjunctive passive", ""),
    ("Optative and imperfect subjunctive", "Present optative middle/passive", "Imperfect subjunctive passive", ""))
OTHERS = (
    ("Infinitives", "Present and perfect infinitives", "Infinitives", ""),
    ("Present participle", "Present participle active, singular", "Present participle active, singular",
     "λύοντ- and amant-: the same -nt- in both."),
    ("Perfect participle", "Perfect participle middle/passive, singular", "Perfect participle passive, singular", ""))


class Beside(NamedTuple):
    """Two tables that go together, either of which can be missing. same: the forms whose endings are one and the same in
    both, by their tags, first the Greek word's and then the Latin one's; why: what's to be said of those."""
    name: str
    greek: Table | None
    latin: Table | None
    note: str
    same: tuple[set[str], set[str]] = (set(), set())
    why: str = ""


def _by_title(p: Paradigm) -> dict[str, Table]:
    out = {}
    for t in p.tables():
        out[t.title] = t
        out.setdefault(t.title.replace(", singular", " active, singular"), t)       # (a deponent's haven't got a voice)
        for voice in (" active", " passive", " middle/passive"):
            out.setdefault(t.title + voice, t)
    return out


def beside(greek: Paradigm, latin: Paradigm) -> list[Beside]:
    """The tables of two words that go together."""
    g, l = _by_title(greek), _by_title(latin)
    if (greek.pos == "v") != (latin.pos == "v"):
        return []
    if greek.pos == "v":
        out, used = [], set()
        only = "active" not in " ".join(t.title for t in latin.tables()[:2])           # a deponent: it has one voice
        for voice, plan in (("active", ACTIVE), ("passive", PASSIVE), ("", OTHERS)):
            for name, a, b, note in plan:
                x, y = g.get(a), l.get(b)
                if x is None and y is None or (id(x), id(y)) in used or only and voice == "active" and x is None:
                    continue
                used.add((id(x), id(y)))
                same, why = _verb_endings(greek, x, y)
                title = f"{name}, {voice}" if voice and not only else name
                out.append(Beside(title, x, y, note, same, why))
        return out
    out = []
    for a in greek.tables():
        b = l.get(a.title)
        same, why = _case_endings(greek, latin)
        out.append(Beside(a.title, a, b, "", same, why))
    seen = {t.name for t in out}
    return out + [Beside(t.title, None, t, "") for t in latin.tables() if t.title not in seen]


def _has(p: Paradigm, tags: set[str], *ends: str) -> set[str]:
    """Those of a word's forms that end in one of these."""
    return {t for t in tags if any(f.endswith(ends) for f in p.forms.get(t, ()))}


def _plain(p: Paradigm, third: bool) -> dict[str, set[str]]:
    """{a case and a number, "ns" for the nominative singular: the tags of it}, of what goes like the third declension, or like
    the first and second."""
    out: dict[str, set[str]] = {}
    for tag in p.forms:
        if len(tag) == 9 and tag[8] != ("s" if third else "c") and not (third and "1st" in p.kind and tag[6] == "f"):
            out.setdefault(tag[7] + tag[2], set()).add(tag)
    return out


# declension by declension: (the case and number, the Greek endings, the Latin one that's the same), and what's behind them
FIRST_SECOND = (("ns", ("ος", "ός"), "us"), ("ns", ("ον", "όν"), "um"), ("as", ("ον", "όν"), "um"),
                ("as", ("αν", "ᾱν", "άν", "ην", "ήν"), "am"), ("ds", ("ῳ", "ῷ"), "ō"), ("ap", ("ους", "ούς"), "ōs"),
                ("np", ("οι", "οί"), "ī"), ("vs", ("ε", "έ"), "e"))
THIRD = (("gs", ("ος", "ός", "ους", "έως", "εως"), "is"), ("as", ("α", "ά"), "em"), ("np", ("ες", "ές", "εις", "εῖς"), "ēs"),
         ("ap", ("ας", "άς", "εις", "εῖς"), "ēs"), ("gp", ("ων", "ῶν"), "um"))
WHY = ("Latin's old endings were -os and -om, so -ος is -us and -ον is -um, and its -oi became -ī. The dative was -ōi in both: "
       "Greek kept its ι, under the ω, and Latin dropped it.",
       "The accusative was one sound in both, an m that made a syllable: Greek has it as -α, Latin as -em. The genitive -ος is "
       "Latin's older -es, now -is.")


NONE = (set(), set())


def _case_endings(greek: Paradigm, latin: Paradigm) -> tuple[tuple[set[str], set[str]], str]:
    third = "3rd" in greek.kind and "3rd" in latin.kind
    g, l = _plain(greek, third), _plain(latin, third)
    if not third and any("3rd" in p.kind for p in (greek, latin)) or greek.pos == "p" or latin.pos == "p":
        return NONE, ""
    mine, its = set(), set()
    for case, a, b in THIRD if third else FIRST_SECOND:
        x, y = _has(greek, g.get(case, set()), *a), _has(latin, l.get(case, set()), b)
        if x and y:
            mine |= x
            its |= y
    return ((mine, its), WHY[third]) if mine else (NONE, "")


def _verb_endings(p: Paradigm, a: Table | None, b: Table | None) -> tuple[tuple[set[str], set[str]], str]:
    if a is None or b is None or a.title != "Present indicative active" or b.title != a.title:
        return NONE, ""
    tags = {t for t in a.tags() if t in b.tags()}
    if any(f.endswith("μι") or f.endswith("μί") for f in p.forms.get("v1spia---", ())):
        return (tags, tags), "-μι and the -m of sum; -τι and -t; -μεν and -mus; -τε and -tis."
    tags = {t for t in tags if t[1:3] in ("1s", "1p", "2p", "3p")}
    return (tags, tags), (
        "-ω and -ō; -μεν and -mus; -τε and -tis; and -ουσι, which was -οντι and still is in Doric, beside -unt. A Greek verb "
        "in -μι shows the rest: ἐσ-τί, es-t.")
