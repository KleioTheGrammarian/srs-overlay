"""Who or what a name in a text is: Ἀγαμέμνων → "Agamemnon, king of Mycenae, leader of the Greeks at Troy".

Two lists written for Scriptorium come first (resources/names; the README there has their format), as the dictionaries
have few names, and give some of those only what the name means ("the very steadfast"). For a name that isn't in them,
what a dictionary's entry says it is."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import NamedTuple

from scriptorium import paths
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, bare, lang_of, match_key

FOLDER = os.path.join(paths.RESOURCES, "names")
LONGEST = 130                           # letters: more of a dictionary's entry than that is no short answer


class Line(NamedTuple):
    """A line of a list: who it is, and the texts it's about (tlg0012, or tlg0032.tlg006), none for all of them."""
    who: str
    texts: tuple[str, ...]


class List(NamedTuple):
    """A list of names, to look one up in: {its key: its lines}, {its spelling without marks: its lines}, and {how
    it can look in another case: the spellings, without marks, it could be from}."""
    exact: dict[str, list[Line]]
    plain: dict[str, list[Line]]
    cases: dict[str, set[str]]


def read_list(path: str) -> list[tuple[list[str], Line]]:
    """[(the spellings of a name, its line)] of a file, in its order."""
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for row in f:
            parts = [p.strip() for p in row.split("|")]
            if len(parts) in (2, 3) and parts[0] and not parts[0].startswith("#"):
                texts = tuple(parts[1].split()) if len(parts) == 3 else ()
                out.append(([n.strip() for n in parts[0].split(",") if n.strip()], Line(parts[-1], texts)))
    return out


@lru_cache(maxsize=None)
def the_list(lang: str) -> List:
    """A language's list, read when one of its names is first asked for."""
    path = os.path.join(FOLDER, LANG_NAMES[lang].lower() + ".txt")
    out = List({}, {}, {})
    for spellings, line in read_list(path) if os.path.exists(path) else ():
        for name in spellings:
            out.exact.setdefault(match_key(name), []).append(line)
            if line not in out.plain.setdefault(bare(name), []):
                out.plain[bare(name)].append(line)
    for b in out.plain:
        for form in LANGUAGES[lang].text.name_forms(b):
            out.cases.setdefault(form, set()).add(b)
    return out


def listed(word: str, urn: str = "") -> str:
    """Who a name is, by the lists, or "". It can be in another case, as many headwords of names are. `urn` is the text
    it's in, as some names are someone else in each."""
    names = the_list(lang_of(word))
    b = bare(word)
    found = _for_text(names.exact.get(match_key(word), ()), urn) or _for_text(names.plain.get(b, ()), urn)
    if not found:               # in another case, if it can be only one name's (Fanniae: rather Fannia's than Fannius's)
        could_be: dict[int, set[str]] = {}
        for n in names.cases.get(b, ()):
            could_be.setdefault(len(os.path.commonprefix((n, b))), set()).add(_for_text(names.plain[n], urn))
        nearest = could_be[max(could_be)] - {""} if could_be else set()
        found = nearest.pop() if len(nearest) == 1 else ""
    return found


def _for_text(lines, urn: str) -> str:
    """The line about this very work, or else its author's texts, or else any."""
    work = urn.rsplit(":", 1)[-1] + "."
    best, who = -1, ""
    for line in lines:
        about = max((len(t) for t in line.texts if work.startswith(t + ".")), default=-1 if line.texts else 0)
        if about > best:
            best, who = about, line.who
    return who


def who(name: str, lexicon, form: str = "", urn: str = "", after: str = "") -> str:
    """Who or what a name is, in a line, or "" if nothing says. `form` is the word as it stands in the text `urn`, and
    `after` what comes next there."""
    text = LANGUAGES[lang_of(name)].text
    full = text.spelled_out(form or name, after)
    if full:
        return f"short for {full}, a first name"
    number = text.numeral(form or name)
    if number:
        return f"the number {number:,}"
    return listed(name, urn) or in_dictionary(name, lexicon) or (listed(form, urn) if form else "")


# ---------------------------------------------------------------- the dictionaries

# what can come before that
_NOT_YET = re.compile(r"^(?:[\s,;:.=·—–)]+|\([^()]*\)|(?:or|and|also|Lat\.|Gr\.|poet\.|collat\. form|the name of|name of|adj\.|"
                      r"init|patr\.|(?:masc|fem)\. pr(?:op)?\. n\.|[A-Z0-9]\.|I+\.)(?=[\s,;:.]|$))")
# where a short answer ends
_ENOUGH = re.compile(r"[;:<]|\.—|(?<=[a-zœæ]{3})\. (?=[A-Z])|,? e\. ?g\.|,? (?:of|to) whom\b|,? acc\. to\b|,? hence\b|"
                     r" cf\.| v\. |,? sc\. |,? [Ss]o,? esp\.?| al\.")
_LEFT_OVER = re.compile(r"(?:[\s,.=—–]|, [A-Z]|\b(?:and|or|to|of|in|by|with|from|as|the|which|where|whence|was|were|is|are|esp|"
                        r"prob|perh|now|the mod|So|mentioned|including|init|etc))+$")
_PLAIN = ((r"in the gens (\w+) and (\w+)", r"in the \1 and \2 families"), (r"in the gens (\w+)", r"in the \1 family"),
          (r"epith\.", "a title"), ("a Roman gens", "a Roman family name"), ("gens", "family"),
          ("gentile name", "family name"), ("pr[æœ]nomen|praenomen", "first name"), ("cognomen", "surname"),
          ("nomen", "family name"), (r"(A|An|The|One|Son|Daughter|King)(?= )", lambda m: m[0].lower()))


def in_dictionary(name: str, lexicon) -> str:
    """What a dictionary's entry for a name says it is, or "": only from an entry that is a name's (Πύλος, not πύλος,
    a gate), and only the start of it."""
    if len(name) < 2 or not name[0].isupper():
        return ""                       # (a letter, or a word that the model took for a name)
    for e in lexicon.entries(name):
        if e["head"][:1].isupper() and bare(e["head"].replace("-", "")) == bare(name):
            said = _start(lexicon.runs(e["id"]))
            if said:
                return said
    return ""


def _start(runs) -> str:
    """The first thing an entry says, without the forms before it and the citations after it."""
    runs = _outside_brackets(runs)
    first = next((k for k, (_, style) in enumerate(runs) if style == "n"), 0)       # Lewis & Short: "…, ae, f., I. a …"
    text = ""
    for t, style in runs[first:]:
        if not text and style in ("h", "g", "f", "n"):
            continue
        if style in ("b", "la", "h", "f", "n"):
            if text:
                break
            continue
        text = text + t if text else _begin(t)
    text = _LEFT_OVER.sub("", _ENOUGH.split(" ".join(text.split()))[0])
    text = _LEFT_OVER.sub("", re.sub(r"\s*\([^)]*$", "", text))
    for k, (theirs, plain) in enumerate(_PLAIN):
        text = re.sub(rf"^{theirs}" if k == len(_PLAIN) - 1 else rf"\b(?:{theirs})(?!\w)", plain, text,
                      flags=re.I)
    if len(text) > LONGEST:
        text = text[:LONGEST].rsplit(" ", 1)[0].rstrip(" ,.") + "…"
    return text if len(text) > 3 and not re.match(r"(?:v|q|id|ib|sc)\b\.?", text) else ""


def _outside_brackets(runs) -> list[tuple[str, str]]:
    """An entry without what's in square brackets: where the word comes from, mostly."""
    out, depth = [], 0
    for t, style in runs:
        kept = ""
        for ch in t:
            depth += (ch == "[") - (ch == "]" and depth > 0)
            if not depth and ch != "]":
                kept += ch
        if kept:
            out.append((kept, style))
    return out


def _begin(text: str) -> str:
    """A text from where it begins to say something."""
    m = _NOT_YET.match(text)
    while m and m.end():
        text = text[m.end():]
        m = _NOT_YET.match(text)
    return text
