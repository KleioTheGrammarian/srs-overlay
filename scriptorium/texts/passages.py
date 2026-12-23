"""A text's passages as the reader shows them: pages, cites, and the sentence around a word."""
from __future__ import annotations

import bisect
import re

PAGE_CHARS = 3200          # prose per page
PAGE_LINES = 45            # verse lines per page
SENTENCE_END = re.compile(r"[.;·!?]")


def is_verse(passages) -> bool:
    """Whether a text is verse: more than half of its passages are lines."""
    lines = sum(1 for p in passages if p[2] == "l")
    return lines > len(passages) / 2


def paginate(passages) -> list[tuple[int, int]]:
    """Split a work into pages [(first index, end index)]: a screenful or so,
    never crossing from one book into the next. Headings and speaker names
    stay with the text after them."""
    verse = is_verse(passages)
    limit = PAGE_LINES if verse else PAGE_CHARS
    pages, start, size, group = [], 0, 0, None
    for i, (_, cite, kind, text, _) in enumerate(passages):
        if kind in ("h", "sp"):
            if verse and kind == "sp":
                size += 1
            continue
        g = cite.split(".")[0] if "." in cite else None
        unit = 1 if verse else len(text)
        new_group = group is not None and g is not None and g != group
        if size and (new_group or size + unit > limit):
            lead = i
            while lead - 1 > start and passages[lead - 1][2] in ("h", "sp"):
                lead -= 1
            pages.append((start, lead))
            start, size = lead, 0
        size += unit
        group = g if g is not None else group
    if start < len(passages):
        pages.append((start, len(passages)))
    return pages or [(0, 0)]


def parts_of(cites) -> dict[str, list[int]]:
    """The parts a text is divided into, its books usually: {"1": [0, 1, …], "2": […]}, the places in `cites` (the
    passages' cites, in order) that are in each. Empty for a text that isn't divided: one whose cites have a single
    number, a play's lines say. A passage with no cite goes with the one before it."""
    parts: dict[str, list[int]] = {}
    top, loose, divided = None, [], False
    for i, cite in enumerate(cites):
        if cite:
            top = cite.split(".")[0]
            divided = divided or "." in cite
        if top is None:
            loose.append(i)                     # (before the first cite: with the first part)
        else:
            parts.setdefault(top, []).append(i)
    if not divided or len(parts) < 2:
        return {}
    first = next(iter(parts))
    parts[first] = loose + parts[first]
    return parts


def with_section(cite: str, n: str) -> str:
    """A paragraph's cite with a section that starts inside it in place of its own
    (173a, 173b -> 173b; 1.327a, 327c -> 1.327c)."""
    parts = cite.split(".") if cite else []
    return ".".join(parts[:-1] + [n])


def cite_at(cite: str, marks, offset: int) -> str:
    """The cite of a place in a paragraph: the last section starting before it, or its own."""
    for at, n in marks:
        if at > offset:
            break
        cite = with_section(cite, n)
    return cite


def sentence_around(passages, i: int, start: int, length: int, bounds: tuple[int, int],
                    sections: dict | None = None) -> tuple[str, int, str, tuple]:
    """The whole sentence a word is in: (sentence, where the word starts in it, its cite,
    where the sentence starts and ends in the text as ((passage, letter), (passage, letter))).
    The word is passages[i]'s letters start to start + length. In verse the sentence is
    looked for in the lines around the word's, those between bounds (the page's)."""
    seq, cite, kind, text, _ = passages[i]
    a, b = bounds
    if kind == "l":
        joined, off, starts = "", 0, []
        for j in range(max(a, i - 4), min(b, i + 5)):
            if passages[j][2] != "l":
                continue
            if j == i:
                off = len(joined) + start
            starts.append((len(joined), j))
            joined += passages[j][3] + " "
    else:
        joined, off, starts = text, start, [(0, i)]
        cite = cite_at(cite, (sections or {}).get(seq, ()), off)
    left = 0
    for m in SENTENCE_END.finditer(joined, 0, off):
        left = m.end()
    m = SENTENCE_END.search(joined, off + length)
    right = m.end() if m else len(joined)
    raw = joined[left:right]
    lead = len(raw) - len(raw.lstrip())
    sent = raw.strip()
    first = [s for s, _ in starts]

    def where(p):
        k = max(0, bisect.bisect_right(first, p) - 1)
        return starts[k][1], p - starts[k][0]

    return sent, off - left - lead, cite, (where(left + lead), where(left + lead + len(sent)))


SENTENCE_MAX = 260          # a longer sentence is cut to the part around its word


def shorten(sentence: str, words: list[tuple[int, int]], every: bool = False) -> tuple[str, list[tuple[int, int]]]:
    """A sentence over SENTENCE_MAX letters cut to 240 around its first word, with … where
    it's cut. words are (start, end) in it: they come back moved to where they are in
    what's kept, without any that were cut off. every: keep as much as it takes to have all of them."""
    if len(sentence) <= SENTENCE_MAX:
        return sentence, list(words)
    lo = max(0, (words[0][0] if words else 0) - 120)
    hi = max(lo + 240, words[-1][1] + 60) if every and words else lo + 240
    seg = sentence[lo:hi]
    lead = len(seg) - len(seg.lstrip())
    seg = seg.strip()
    shift = lo + lead - (1 if lo else 0)
    kept = [(s - shift, e - shift) for s, e in words if s >= lo + lead and e <= lo + lead + len(seg)]
    return ("…" if lo else "") + seg + ("…" if hi < len(sentence) or not every else ""), kept


def page_label(passages, a: int, b: int, sections: dict | None = None) -> str:
    """What a page covers, from its first citation to its last: "1.1.1–8", or "—" if nothing on it has one."""
    cites = []
    for p in passages[a:b]:
        if p[1] and p[2] in ("p", "l"):
            cites.append(p[1])
            cites += [with_section(p[1], n) for _, n in (sections or {}).get(p[0], ())]
    if not cites:
        return "—"
    return cite_range(cites[0], cites[-1])


def cite_range(first: str, last: str) -> str:
    """From one citation to another, without saying twice what they share: "1.1.1–8"."""
    if first == last:
        return first
    fa, la = first.split("."), last.split(".")
    if len(fa) == len(la) >= 2 and fa[:-1] == la[:-1]:
        return f"{first}–{la[-1]}"
    return f"{first}–{last}"
