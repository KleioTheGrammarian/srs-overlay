"""What the note editor does to Markdown as you write: marks put round words and taken off again, lists that go on by
themselves, lines set in and out. Text in, text out; ui/note_editor.py has the window."""
from __future__ import annotations

import re

LISTED = re.compile(r"((?:[ \t]*>[ \t]?)*[ \t]*)(?:([-*+])|(\d{1,9})([.)]))([ \t]+)(\[[ xX]\][ \t]+)?")
QUOTED = re.compile(r"(?:[ \t]*>[ \t]?)+")
STARTS = {"list": "- ", "numbers": "1. ", "tasks": "- [ ] ", "quote": "> "}    # what a line of each kind begins with
STEP = 4                                                # spaces a line is set in by


def next_line(line: str) -> str | None:
    """What a new line begins with after this one: another item of its list, with the next number, or another line of its
    quotation. None if the line is an item with nothing in it: then the list ends, and the line should be emptied."""
    m = LISTED.match(line)
    if m:
        if not line[m.end():].strip():
            return None
        number = m[2] or f"{int(m[3]) + 1}{m[4]}"
        return f"{m[1]}{number}{m[5]}{'[ ] ' if m[6] else ''}"
    m = QUOTED.match(line)
    if m:
        return m[0] if line[m.end():].strip() else None
    return ""


def wrapped(text: str, a: int, b: int, mark: str) -> tuple[int, int, str, int, int]:
    """Put a mark (**, *, ==) round text[a:b], or take it off if it's there: (from where, to where, what goes there in its
    place, and where the words are then). Spaces at the ends are left outside, as a mark doesn't work with one inside."""
    n = len(mark)
    while a < b and text[a].isspace():
        a += 1
    while b > a and text[b - 1].isspace():
        b -= 1
    inner = text[a:b]

    def there(before: str, after: str) -> bool:
        """Is it just this mark, and not another with this one in it (* in **)?"""
        x, y = len(before) - len(before.rstrip(mark[0])), len(after) - len(after.lstrip(mark[0]))
        return x == y == n or x == y == 3 and mark[0] in "*_"
    if there(text[:a], text[b:]):
        return a - n, b + n, inner, a - n, b - n
    if b - a > 2 * n and there(inner[:len(inner) - len(inner.lstrip(mark[0]))], inner[len(inner.rstrip(mark[0])):]):
        return a, b, inner[n:-n], a, b - 2 * n
    return a, b, f"{mark}{inner}{mark}", a + n, b + n


def begun(lines: list[str], kind: str) -> list[str]:
    """Lines made into a list, numbered lines, tick boxes or a quotation (see STARTS), or back if they all are."""
    def bare(line: str) -> tuple[str, str, str]:
        """(how far in it is, what it begins with, the rest)"""
        space = line[:len(line) - len(line.lstrip(" \t"))]
        rest = line[len(space):]
        if kind == "quote":
            m = re.match(r">[ \t]?", rest)
        else:
            m = LISTED.match(rest) if not rest.startswith(">") else None
        return space, m[0] if m else "", rest[m.end():] if m else rest

    def its(start: str) -> str:
        m = LISTED.match(start)
        return "quote" if start.startswith(">") else "" if not m else "tasks" if m[6] else "list" if m[2] else "numbers"
    parts = [bare(line) for line in lines]
    wanted = [p for p, line in zip(parts, lines) if line.strip()] or parts
    if all(its(start) == kind for _, start, _ in wanted):
        return [space + rest for space, _, rest in parts]
    out, number = [], 0
    for (space, _, rest), line in zip(parts, lines):
        if not line.strip() and len(lines) > 1:
            out.append(line)
            continue
        number += 1
        out.append(space + (f"{number}. " if kind == "numbers" else STARTS[kind]) + rest)
    return out


def heading(line: str) -> str:
    """The line made a heading, or the next size of one, or after the third size a line of text again."""
    m = re.match(r" {0,3}(#{1,6})[ \t]+", line)
    level = len(m[1]) if m else 0
    rest = line[m.end():] if m else line.lstrip()
    return rest if level >= 3 else "#" * (level + 1) + " " + rest


def set_in(line: str, out: bool = False) -> str:
    """The line a step further in, or a step out."""
    if not out:
        return " " * STEP + line
    if line.startswith("\t"):
        return line[1:]
    return line[min(STEP, len(line) - len(line.lstrip(" "))):]
