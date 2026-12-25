"""Lua as the editor needs it: what each stretch of a script is, to colour it, and how far in the next line begins."""
from __future__ import annotations

import re

KEYWORDS = frozenset("and break do else elseif end for function goto if in local not or repeat return then until while".split())
VALUES = frozenset(("nil", "true", "false"))
TOKEN = re.compile(r"""
    (?P<comment>--\[(?P<c>=*)\[.*?(?:\](?P=c)\]|\Z)|--[^\n]*)
  | (?P<string>"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|\[(?P<s>=*)\[.*?(?:\](?P=s)\]|\Z))
  | (?P<number>0[xX][0-9a-fA-F.]+(?:[pP][+-]?\d+)?|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_]\w*(?:[ \t]*\.[ \t]*[A-Za-z_]\w*)*)
""", re.VERBOSE | re.DOTALL)
STEP = "  "
OPENS = re.compile(r"\b(?:then|do|else|repeat)\s*$|\bfunction\b[^()]*\([^()]*\)\s*$|[{(]\s*$")
CLOSES = re.compile(r"\s*(?:end|else|elseif|until)\b|\s*[})]")


def tokens(text: str) -> list[tuple[int, int, str]]:
    """[(from, to, what it is)] of a script: "comment", "string", "number", "keyword", "value" (nil, true, false) or "name",
    which is a whole one: text.first."""
    out = []
    for m in TOKEN.finditer(text):
        kind = m.lastgroup if m.lastgroup not in ("c", "s") else "comment" if m["comment"] else "string"
        if m["comment"] is not None:
            kind = "comment"
        elif m["string"] is not None:
            kind = "string"
        if kind == "name" and "." not in m[0]:
            kind = "keyword" if m[0] in KEYWORDS else "value" if m[0] in VALUES else "name"
        out.append((m.start(), m.end(), kind))
    return out


def bare(line: str) -> str:
    """A line without its comment, and with nothing in its texts."""
    out, at = "", 0
    for a, b, kind in tokens(line):
        if kind in ("comment", "string"):
            out += line[at:a] + ('""' if kind == "string" else "")
            at = b
    return out + line[at:]


def indent(line: str) -> str:
    """How far in a line begins."""
    return line[:len(line) - len(line.lstrip(" \t"))]


def next_indent(line: str) -> str:
    """How far in the line after this one begins."""
    return indent(line) + STEP * bool(OPENS.search(bare(line)))


def closes(line: str) -> bool:
    """Whether a line ends a block, so that it stands as far out as what began it: end, else, }."""
    return bool(CLOSES.match(line))


def ends_needed(text: str) -> int:
    """How many blocks of a script haven't got their `end` yet."""
    deep = 0
    for a, b, kind in tokens(text):
        if kind == "keyword":
            word = text[a:b]
            deep += word in ("function", "do", "then", "repeat")
            deep -= word in ("end", "until", "elseif")
    return deep


def commented(lines: list[str]) -> list[str]:
    """Lines made comments, or if they all are, not any more."""
    full = [line for line in lines if line.strip()]
    if full and all(line.lstrip().startswith("--") for line in full):
        return [re.sub(r"^(\s*)-- ?", r"\1", line) for line in lines]
    far = min((len(indent(line)) for line in full), default=0)
    return [line[:far] + "-- " + line[far:] if line.strip() else line for line in lines]
