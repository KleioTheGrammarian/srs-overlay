"""Markdown read into blocks of styled text, for whatever draws it: the Notes page, and a node of the graph.

parse(text) gives a list of Blocks (a heading, a paragraph, an item of a list, a table), each with its Runs: stretches
of text in one style, with what they link to and where they are in the source, so a click can find its way back.

It's the Markdown most programs share, with what Obsidian adds: [[links]] to other notes, ![[pictures]], #tags,
==highlights==, tick boxes, footnotes and callouts. In two things it does what suits a page of verse: a new line in a
paragraph is a new line, and spaces at the start of a line are kept, so a pentameter can be set in. (Elsewhere four
spaces make a line code.) HTML isn't read: it shows as it's written.
"""
from __future__ import annotations

import bisect
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from urllib.parse import unquote

PLAIN, BOLD, ITALIC, STRUCK, MARKED, CODE = "", "b", "i", "s", "h", "c"        # a Run's style is some of these, in order
BULLET, TODO, DONE = "•", "☐", "☑"
DEEPEST = 12                                            # quotes and lists inside each other, at most

HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
RULE = re.compile(r" {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
FENCE = re.compile(r"( {0,3})(`{3,}|~{3,})[ \t]*([^`]*)$")
QUOTED = re.compile(r" {0,3}> ?")
ITEM = re.compile(r"([ \t]*)([-*+]|\d{1,9}[.)])(?:([ \t]+)(?=\S)|[ \t]*$)")
TASK = re.compile(r"\[([ xX])\][ \t]+")
FOOT = re.compile(r"\[\^([^\]\s]+)\]:[ \t]*")
UNDERLINE = re.compile(r" {0,3}(=+|-+)[ \t]*$")
DIVIDER = re.compile(r"[ \t]*\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
CALLOUT = re.compile(r"\[!([\w-]+)\][+-]?[ \t]*(.*)")
COMMENT = re.compile(r"%%.*?%%", re.DOTALL)

WIKI = re.compile(r"\[\[([^\[\]|#\n]*)(#[^\[\]|\n]*)?(?:\|([^\[\]\n]*))?\]\]")
ANGLE = re.compile(r"<((?:https?|mailto):[^<>\s]+)>")
BARE_URL = re.compile(r"https?://[^\s<>\[\]\"]+")
TAG = re.compile(r"#([\w/-]*[^\W\d_][\w/-]*)")
FOOT_REF = re.compile(r"\[\^([^\]\s]+)\]")
DEST = re.compile(r"\(\s*(?:<([^<>\n]*)>|((?:[^\s()\\]|\\.|\([^\s()]*\))*))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


@dataclass(frozen=True)
class Link:
    """What a run leads to. `kind` is "note" (target: its name or path, part: a heading in it), "web", "tag", "foot" (a
    footnote's label), "image" (its file, or an address on the web, and part: how wide it's to be), "text" (a place in one of
    the texts: its URN and the place) or "section" (of a grammar: "smyth" or "ag" and the number)."""
    kind: str
    target: str
    part: str = ""


@dataclass
class Run:
    """A stretch of text in one style. `at` is where it starts in the source. What isn't from a source (a node of the
    graph that shows something of the app's) can have a colour too, `look`, and one behind it, `back`: "#RRGGBB", or for a
    look "dim", "muted" or "link". `over` is what's written small over it: a syllable's length in a line of verse, | before
    one that begins a foot, or ‖ for the caesura."""
    text: str
    style: str = PLAIN
    link: Link | None = None
    at: int = 0
    look: str = ""
    back: str = ""
    over: str = ""


@dataclass
class Block:
    """A piece of a note that's drawn by itself. `kind` is "para", "head", "code", "rule", "table", "foot" (what a
    footnote says) or "front" (the lines at the top that say something about the note). A node of something of the app's
    can have a "line" of verse, whose number is its `mark`, "beside": its `columns` stand beside each other, and a
    "figure"."""
    kind: str
    line: int                                           # the line of the source it starts on, from 0
    runs: list[Run] = field(default_factory=list)
    level: int = 0                                      # a heading's, from 1
    quote: int = 0                                      # how many quotations it's in
    depth: int = 0                                      # how many lists it's in
    mark: str = ""                                      # what's before it, if it's the start of an item: • 3. ☐ ☑
    label: str = ""                                     # a footnote's label, a callout's kind, a code block's language
    rows: list[list[list[Run]]] = field(default_factory=list)      # a table's, the first being its heading
    sides: list[str] = field(default_factory=list)      # how a table's columns are set: left, right or center
    gap: bool = False                                   # is there an empty line before it?
    columns: list[list[Block]] = field(default_factory=list)
    sense: str = ""                                     # which sense of a dictionary's entry it is
    figure: object = None                               # what a "figure" is: a chart, or a drawing (notebook/nodes/base.py)

    @property
    def text(self) -> str:
        """Its words, without their styles."""
        return "".join(r.text for r in self.runs)


@dataclass(frozen=True)
class Line:
    """A line of the source, or what's left of it inside a quotation or a list."""
    text: str
    at: int                                             # where its text starts in the source
    number: int


def _width(text: str) -> int:
    """How far in the text after some spaces and tabs is."""
    n = 0
    for c in text:
        n += 4 - n % 4 if c == "\t" else 1
    return n


def _indent(line: str) -> int:
    return _width(line[:len(line) - len(line.lstrip(" \t"))])


def _less(line: Line, cols: int) -> Line:
    """A line without the first `cols` columns of its indentation, or without all of it if there's less. (What's left of
    a tab is spaces: where the line starts is counted back from its text, so the text's own place is right.)"""
    n = at = 0
    while at < len(line.text) and line.text[at] in " \t" and n < cols:
        n += 4 - n % 4 if line.text[at] == "\t" else 1
        at += 1
    left = max(0, n - cols)
    return Line(" " * left + line.text[at:], line.at + at - left, line.number)


def _starts_block(text: str) -> bool:
    """Whether a line can't go on a paragraph, as it begins something else."""
    if not text.strip():
        return True
    return bool(HEADING.match(text) or RULE.match(text) or FENCE.match(text) or QUOTED.match(text)
                or FOOT.match(text) or _begins_item(text))


def _begins_item(text: str) -> re.Match | None:
    m = ITEM.match(text)
    return m if m and not RULE.match(text) else None


# ---------------------------------------------------------------- blocks

def lines_of(text: str) -> list[Line]:
    """The lines of a text, with where each starts."""
    out, at = [], 0
    for n, line in enumerate(text.split("\n")):
        out.append(Line(line, at, n))
        at += len(line) + 1
    return out


def front_matter(text: str) -> tuple[int, dict[str, list[str]]]:
    """What a note says about itself between two lines of --- at its very top: (how many lines that is, {name: its
    values}). Only the plain sort is read: "name: value", "name: [a, b]", and a list with a - on each line."""
    lines = text.split("\n")
    if lines[0].rstrip() != "---":
        return 0, {}
    end = next((i for i, line in enumerate(lines[1:200], 1) if line.rstrip() in ("---", "...")), 0)
    if not end:
        return 0, {}
    out: dict[str, list[str]] = {}
    name = ""
    for line in lines[1:end]:
        if m := re.match(r"([\w][\w -]*):[ \t]*(.*)$", line):
            name, value = m[1].strip(), m[2].strip()
            if value.startswith("[") and value.endswith("]"):
                its = value[1:-1].split(",")
            else:
                its = [value]
            out[name] = [v for v in (x.strip().strip("\"'") for x in its) if v]
        elif name and (m := re.match(r"[ \t]*-[ \t]+(.*)$", line)):
            out[name].append(m[1].strip().strip("\"'"))
    return end + 1, out


def parse(text: str, find: Callable[[str], list[tuple[int, int, Link]]] | None = None) -> list[Block]:
    """A note's blocks. `find` finds more links in plain text, as (start, end, link): references.py's."""
    out: list[Block] = []
    top, about = front_matter(text)
    if top:
        out.append(Block("front", 0, [Run(f"{k}: {', '.join(v)}", at=0) for k, v in about.items()]))
    _blocks(lines_of(text)[top:], out, 0, 0, find)
    return out


def _blocks(lines: list[Line], out: list[Block], quote: int, depth: int, find) -> None:
    i, gap = 0, False

    def add(kind: str, line: Line, runs=None, **more):
        nonlocal gap
        out.append(Block(kind, line.number, runs or [], quote=quote, depth=depth, gap=gap, **more))
        gap = False

    while i < len(lines):
        line = lines[i]
        t = line.text
        if not t.strip():
            gap, i = True, i + 1
        elif m := FENCE.match(t):
            fence, body, i = m[2], [], i + 1
            while i < len(lines) and not re.fullmatch(rf" {{0,3}}{fence[0]}{{{len(fence)},}}[ \t]*", lines[i].text):
                body.append(_less(lines[i], len(m[1])))
                i += 1
            i += 1
            # (a run for each line, as each may have lost some of its indentation)
            add("code", line, [Run(x.text + "\n" * (n < len(body)), CODE, at=x.at) for n, x in enumerate(body, 1)],
                label=m[3].strip())
        elif m := HEADING.match(t):
            a, b = m.span(2) if m[2] is not None else (len(t), len(t))
            add("head", line, inline([Line(t[a:b], line.at + a, line.number)], find), level=len(m[1]))
            i += 1
        elif RULE.match(t):
            add("rule", line)
            i += 1
        elif QUOTED.match(t) and quote < DEEPEST:
            its, lazy = [], False
            while i < len(lines):
                m = QUOTED.match(lines[i].text)
                if m:
                    its.append(Line(lines[i].text[m.end():], lines[i].at + m.end(), lines[i].number))
                    lazy = bool(its[-1].text.strip()) and not _starts_block(its[-1].text)
                elif lazy and not _starts_block(lines[i].text):
                    its.append(lines[i])                # (a paragraph in a quotation can go on without its >)
                else:
                    break
                i += 1
            if m := CALLOUT.match(its[0].text):
                head = Line(m[2], its[0].at + m.start(2), its[0].number)
                runs = inline([head], find) if m[2].strip() else [Run(m[1].capitalize(), at=head.at)]
                out.append(Block("para", line.number, _styled(runs, BOLD), quote=quote + 1, depth=depth, gap=gap,
                                 label=m[1].lower()))
                its, gap = its[1:], False
            n = len(out)
            _blocks(its, out, quote + 1, depth, find)
            if n < len(out) and gap:
                out[n].gap, gap = True, False
        elif m := FOOT.match(t):
            its, i = _hanging(lines, i, 4, Line(t[m.end():], line.at + m.end(), line.number))
            n = len(out)
            _blocks(its, out, quote, depth, find)
            for b in out[n:]:
                if b.kind == "para":
                    b.kind, b.label = "foot", m[1] if b is out[n] else ""
            if n < len(out):
                out[n].gap, gap = gap, False
        elif (m := _begins_item(t)) and depth < DEEPEST:
            # what's in the item: what's as far in as its text, and a paragraph's lines however far in they are
            space = m[3] or " "
            far = _width(m[1]) + len(m[2]) + (_width(space) if _width(space) <= 4 else 1)
            head = Line(t[m.end():], line.at + m.end(), line.number)
            mark = BULLET if m[2] in "-*+" else m[2]
            if task := TASK.match(head.text):
                mark = TODO if task[1] == " " else DONE
                head = Line(head.text[task.end():], head.at + task.end(), head.number)
            its, i = _hanging(lines, i, far, head)
            n = len(out)
            _blocks(its, out, quote, depth + 1, find)
            if n == len(out) or out[n].mark or out[n].kind not in ("para", "head"):
                out.insert(n, Block("para", line.number, quote=quote, depth=depth + 1))     # (it has no words of its own)
            out[n].mark, out[n].gap, gap = mark, gap, False
        elif "|" in t and i + 1 < len(lines) and "|" in lines[i + 1].text and DIVIDER.match(lines[i + 1].text):
            sides = [_side(c.text.strip()) for c in _cells(lines[i + 1])]
            rows = [_cells(line)]
            i += 2
            while i < len(lines) and lines[i].text.strip() and "|" in lines[i].text and not _starts_block(lines[i].text):
                rows.append(_cells(lines[i]))
                i += 1
            wide = max(len(rows[0]), len(sides))
            add("table", line, rows=[[inline([c], find) for c in (row + [Line("", 0, 0)] * wide)[:wide]] for row in rows],
                sides=(sides + ["left"] * wide)[:wide])
        else:
            its, under = [line], ""
            i += 1
            while i < len(lines):
                if m := UNDERLINE.match(lines[i].text):
                    under, i = m[1][0], i + 1
                    break
                if _starts_block(lines[i].text):
                    break
                its.append(lines[i])
                i += 1
            if under:
                add("head", line, inline([Line(x.text.strip(), x.at + _lead(x.text), x.number) for x in its], find),
                    level=1 if under == "=" else 2)
            else:
                add("para", line, inline([_tidy(x) for x in its], find))


def _lead(text: str) -> int:
    return len(text) - len(text.lstrip())


def _tidy(line: Line) -> Line:
    """A paragraph's line, without the spaces at its end."""
    return Line(line.text.rstrip(), line.at, line.number)


def _hanging(lines: list[Line], i: int, far: int, head: Line) -> tuple[list[Line], int]:
    """The lines of an item, or of a footnote, that begins on line i with `head`: those as far in as `far`, with that
    taken off, and those that go on its paragraph. And the line after them."""
    its = [head] if head.text.strip() else []
    lazy = bool(its) and not _starts_block(head.text)
    i += 1
    while i < len(lines):
        t = lines[i].text
        if not t.strip():
            # an empty line is in it if what comes after it is
            n = next((k for k in range(i, len(lines)) if lines[k].text.strip()), None)
            if n is None or _indent(lines[n].text) < far:
                break
            its += lines[i:n]
            i, lazy = n, False
        elif _indent(t) >= far:
            its.append(_less(lines[i], far))
            lazy = not _starts_block(its[-1].text)
            i += 1
        elif lazy and not _starts_block(t):
            its.append(Line(t.lstrip(), lines[i].at + _lead(t), lines[i].number))
            i += 1
        else:
            break
    return its, i


def _cells(line: Line) -> list[Line]:
    """A table's row cut into cells. (A | in code or after a \\ is part of its cell, and so is one in [[a|b]].)"""
    t, cells, a, k = line.text, [], 0, 0
    if m := re.match(r"[ \t]*\|", t):
        a = k = m.end()
    while k < len(t):
        if t[k] == "\\":
            k += 2
        elif t[k] == "`" and (end := t.find("`", k + 1)) > 0:
            k = end + 1
        elif m := WIKI.match(t, k):
            k = m.end()
        elif t[k] == "|":
            cells.append((a, k))
            a = k = k + 1
        else:
            k += 1
    if t[a:].strip():
        cells.append((a, len(t)))
    out = []
    for a, b in cells:
        cell = t[a:b]
        out.append(Line(cell.strip(), line.at + a + (_lead(cell) if cell.strip() else 0), line.number))
    return out


def _side(cell: str) -> str:
    return "center" if cell.startswith(":") and cell.endswith(":") and len(cell) > 1 else \
        "right" if cell.endswith(":") else "left"


# ---------------------------------------------------------------- the text of a block

@dataclass
class _Node:
    """A stretch of text on its way to being a Run, and if it's * _ ~~ or ==, what it can do."""
    text: str
    at: int
    link: Link | None = None
    code: bool = False
    styles: set[str] = field(default_factory=set)
    can_open: bool = False
    can_close: bool = False
    count: int = 0                                      # how long the row of marks was, for the rule of three


def inline(lines: list[Line], find=None) -> list[Run]:
    """The runs of some lines of text, joined by \\n."""
    text = "\n".join(x.text for x in lines)
    if not text:
        return []
    starts, n = [], 0
    for x in lines:
        starts.append(n)
        n += len(x.text) + 1

    def source(i: int) -> int:
        k = bisect.bisect_right(starts, i) - 1
        return lines[k].at + i - starts[k]

    nodes = _nodes(text, 0, len(text), None, _pairs(text) if "[" in text else {})
    _emphasis(nodes)
    runs: list[Run] = []
    end = -1
    for node in nodes:
        if not node.text:
            continue
        style = CODE if node.code else "".join(s for s in (BOLD, ITALIC, STRUCK, MARKED) if s in node.styles)
        last = runs[-1] if runs else None
        if last is not None and last.style == style and last.link == node.link and end == node.at:
            last.text += node.text
        else:
            runs.append(Run(node.text, style, node.link, node.at))
        end = node.at + len(node.text)
    if find is not None:
        runs = _linked(runs, find)
    for r in runs:
        r.at = source(r.at)
    return runs


def _linked(runs: list[Run], find) -> list[Run]:
    """The runs, with the links that `find` finds in them. Code and what's a link already are left out."""
    text = "".join("\0" * len(r.text) if r.link or CODE in r.style else r.text for r in runs)
    found = find(text)
    if not found:
        return runs
    out, at = [], 0
    for r in runs:
        pos = 0
        for a, b, link in found:
            s, e = max(a - at, pos), min(b - at, len(r.text))
            if s >= e:
                continue
            if s > pos:
                out.append(replace(r, text=r.text[pos:s], at=r.at + pos))
            out.append(replace(r, text=r.text[s:e], at=r.at + s, link=link))
            pos = e
        if pos < len(r.text):
            out.append(replace(r, text=r.text[pos:], at=r.at + pos))
        at += len(r.text)
    return out


def _styled(runs: list[Run], style: str) -> list[Run]:
    for r in runs:
        if style not in r.style and CODE not in r.style:
            r.style = "".join(s for s in (BOLD, ITALIC, STRUCK, MARKED) if s in r.style + style)
    return runs


def _pairs(t: str) -> dict[int, int]:
    """{where a [ is: where its ] is}, leaving out code and what's after a \\."""
    out, opened, i = {}, [], 0
    while i < len(t):
        if t[i] == "\\":
            i += 1
        elif t[i] == "`":
            n = _row(t, i, len(t))
            end = _closing(t, i + n, len(t), n)
            i = (end if end >= 0 else i) + n - 1
        elif t[i] == "[":
            opened.append(i)
        elif t[i] == "]" and opened:
            out[opened.pop()] = i
        i += 1
    return out


def _nodes(t: str, i: int, stop: int, link: Link | None, pairs: dict[int, int]) -> list[_Node]:
    """What the text from i to stop is made of. `link` is what it's all in, if it's a link's; `pairs` is _pairs()."""
    out: list[_Node] = []
    plain = i                                           # where the plain text not yet put out starts

    def flush(upto: int):
        if upto > plain:
            out.append(_Node(t[plain:upto], plain, link))

    while i < stop:
        c = t[i]
        got: list[_Node] | None = None
        end = i + 1
        if c == "\\" and i + 1 < stop:
            if t[i + 1] in PUNCTUATION:
                got, end = [_Node(t[i + 1], i + 1, link)], i + 2
            elif t[i + 1] == "\n":
                got, end = [], i + 1
        elif c == "`":
            n = _row(t, i, stop)
            close = _closing(t, i + n, stop, n)
            if close < 0:
                got, end = [_Node(t[i:i + n], i, link)], i + n
            else:
                a, b = i + n, close
                if b - a > 2 and t[a] == t[b - 1] == " " and t[a:b].strip():
                    a, b = a + 1, b - 1
                got, end = [_Node(t[a:b], a, link, code=True)], close + n
        elif c == "%" and (m := COMMENT.match(t, i, stop)):
            got, end = [], m.end()
        elif c in "![" and link is None and (made := _bracket(t, i, stop, pairs)):
            got, end = made
        elif c == "<" and link is None and (m := ANGLE.match(t, i, stop)):
            got, end = [_Node(m[1].removeprefix("mailto:"), m.start(1), Link("web", m[1]))], m.end()
        elif c == "h" and link is None and (i == 0 or not t[i - 1].isalnum()) and (m := BARE_URL.match(t, i, stop)):
            url = m[0].rstrip(".,;:!?'*_~=")
            while url.endswith(")") and url.count(")") > url.count("("):
                url = url[:-1].rstrip(".,;:!?")
            got, end = [_Node(url, i, Link("web", url))], i + len(url)
        elif c == "#" and link is None and (i == 0 or t[i - 1].isspace() or t[i - 1] in "([{,;") and \
                (m := TAG.match(t, i, stop)):
            tag = m[1].rstrip("/-")
            got, end = [_Node("#" + tag, i, Link("tag", tag))], i + 1 + len(tag)
        elif c in "*_":
            n = _row(t, i, stop)
            got, end = [_marks(t, i, n, link)], i + n
        elif c in "~=" and t[i:i + 2] == c * 2:
            n = _row(t, i, stop)
            got, end = [_marks(t, i, n, link) if n == 2 else _Node(t[i:i + n], i, link)], i + n
        if got is None:
            i += 1
            continue
        flush(i)
        out += got
        i = plain = end
    flush(stop)
    return out


def _row(t: str, i: int, stop: int) -> int:
    n = 1
    while i + n < stop and t[i + n] == t[i]:
        n += 1
    return n


def _closing(t: str, i: int, stop: int, n: int) -> int:
    """Where the next row of just n backticks is, or -1."""
    while (i := t.find("`", i, stop)) >= 0:
        k = _row(t, i, stop)
        if k == n:
            return i
        i += k
    return -1


def _bracket(t: str, i: int, stop: int, pairs: dict[int, int]) -> tuple[list[_Node], int] | None:
    """What a [ or ![ at i begins, if it's a link, a picture or a footnote's number: its nodes, and where it ends."""
    picture = t[i] == "!"
    a = i + picture
    if a >= stop or t[a] != "[":
        return None
    if m := WIKI.match(t, a, stop):
        target, part, label = m[1].strip(), (m[2] or "")[1:].strip(), (m[3] or "").strip()
        if not target and not part:
            return None
        if picture:
            return [_Node(target or part, m.start(1), Link("image", target, label))], m.end()
        if label:
            return [_Node(label, m.start(3), Link("note", target, part))], m.end()
        shown = f"{target} › {part}" if target and part else target or part
        return [_Node(shown, m.start(1), Link("note", target, part))], m.end()
    if not picture and (m := FOOT_REF.match(t, a, stop)):
        return [_Node(m[1], m.start(1), Link("foot", m[1]))], m.end()
    k = pairs.get(a, stop)
    if k >= stop or not (m := DEST.match(t, k + 1, stop)):
        return None
    where = m[1] if m[1] is not None else re.sub(r"\\(.)", r"\1", m[2])
    if picture:
        said, _, size = t[a + 1:k].partition("|")
        at = a + 1 if said else m.start(1 if m[1] is not None else 2)
        return [_Node(said or where, at, Link("image", where if "://" in where else unquote(where), size))], m.end()
    link = _to(where)
    if link is None or not t[a + 1:k].strip():
        return None
    inner = _nodes(t, a + 1, k, link, pairs)
    _emphasis(inner)
    for node in inner:
        node.can_open = node.can_close = False
    return inner, m.end()


def _to(where: str) -> Link | None:
    """What a [name](like this) leads to: an address on the web, or a file among the notes."""
    if re.match(r"(https?|mailto):", where, re.IGNORECASE):
        return Link("web", where)
    if re.match(r"[a-z][a-z0-9+.-]+:", where, re.IGNORECASE):
        return None                                     # (file:, javascript: and the like aren't followed)
    path, _, part = where.partition("#")
    return Link("note", unquote(path), unquote(part)) if path or part else None


def _marks(t: str, i: int, n: int, link: Link | None) -> _Node:
    """A row of * _ ~ or =, and whether emphasis can begin or end there, by what's either side of it."""
    before = t[i - 1] if i else " "
    after = t[i + n] if i + n < len(t) else " "

    def punctuation(c: str) -> bool:
        return unicodedata.category(c)[0] in "PS"
    left = not after.isspace() and (not punctuation(after) or before.isspace() or punctuation(before))
    right = not before.isspace() and (not punctuation(before) or after.isspace() or punctuation(after))
    if t[i] == "_":
        can_open, can_close = left and (not right or punctuation(before)), right and (not left or punctuation(after))
    else:
        can_open, can_close = left, right
    return _Node(t[i:i + n], i, link, can_open=can_open, can_close=can_close, count=n)


def _emphasis(nodes: list[_Node]) -> None:
    """Pair up the rows of marks, as CommonMark says: each that can end something ends the nearest before it that can
    begin it. What's between gets the style, and the marks used go."""
    k = 0
    while k < len(nodes):
        close = nodes[k]
        if not close.can_close or not close.text:
            k += 1
            continue
        c = close.text[0]
        for j in range(k - 1, -1, -1):
            o = nodes[j]
            if not o.can_open or not o.text or o.text[0] != c:
                continue
            if c in "*_" and (o.can_close or close.can_open) and (o.count + close.count) % 3 == 0 and \
                    (o.count % 3 or close.count % 3):
                continue
            n = 2 if c in "~=" or (len(o.text) > 1 and len(close.text) > 1) else 1
            style = {"~": STRUCK, "=": MARKED}.get(c, BOLD if n == 2 else ITALIC)
            for x in nodes[j + 1:k]:
                x.styles.add(style)
                x.can_open = x.can_close = False        # (whatever's left unpaired inside stays as it's written)
            o.text, close.text, close.at = o.text[:-n], close.text[n:], close.at + n
            break
        else:
            if not close.can_open:
                close.can_close = False
            k += 1
            continue
        if not close.text:
            k += 1


# ---------------------------------------------------------------- the source, looked at and changed

@dataclass(frozen=True)
class Mention:
    """A link in the source, by the text that says what it leads to: [[this]] or [name](this.md)."""
    start: int
    end: int
    target: str
    wiki: bool


def outside_code(text: str) -> str:
    """A text of the same length, with everything in code put out: for looking for links and tags in it."""
    out, fence = [], None
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is not None:
            out.append("\0" * len(line))
            if m and m[2][0] == fence[0] and len(m[2]) >= len(fence) and not m[3]:
                fence = None
        elif m:
            fence = m[2]
            out.append("\0" * len(line))
        else:
            out.append(line)
    text = "\n".join(out)
    return re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", lambda m: "\0" * len(m[0]), text) if "`" in text else text


_NAMED = re.compile(r"(?<!\\)\[(?:[^\[\]\\\n]|\\.)*\]\(\s*(?:<([^<>\n]*)>|((?:[^\s()\\]|\\.|\([^\s()]*\))*))")


def mentions(text: str) -> list[Mention]:
    """Every link from this text to another file: notes, and pictures."""
    clear, out = outside_code(text), []
    for m in WIKI.finditer(clear):
        if m[1].strip():
            out.append(Mention(*m.span(1), m[1].strip(), True))
    for m in _NAMED.finditer(clear):
        k = 1 if m[1] is not None else 2
        where = m[k]
        a = m.start(k)
        path = where.partition("#")[0]
        if path and not re.match(r"[a-z][a-z0-9+.-]+:", where, re.IGNORECASE):
            out.append(Mention(a, a + len(path), unquote(path), False))
    return sorted(out, key=lambda x: x.start)


def tags(text: str) -> list[str]:
    """The #tags of a note, those its first lines give included, each once."""
    out: dict[str, str] = {}
    top, about = front_matter(text)
    for name in ("tags", "tag"):
        for value in about.get(name, ()):
            for tag in value.split():
                if m := TAG.fullmatch("#" + tag.lstrip("#")):
                    out.setdefault(m[1].casefold(), m[1])
    clear = outside_code(text).split("\n", top)[-1] if top else outside_code(text)
    for m in re.finditer(r"(?:(?<=[\s(\[{,;])|^)" + TAG.pattern, clear, re.MULTILINE):
        tag = m[1].rstrip("/-")
        out.setdefault(tag.casefold(), tag)
    return list(out.values())


def tick(text: str, line: int) -> str:
    """The text with the box on that line ticked, or unticked if it was. As it is, if there's none there."""
    lines = text.split("\n")
    if 0 <= line < len(lines):
        t = lines[line]
        m = re.match(r"((?:[ \t]*>)*[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)+)\[([ xX])\](?=[ \t])", t)
        if m:
            lines[line] = f"{m[1]}[{'x' if m[2] == ' ' else ' '}]{t[m.end():]}"
    return "\n".join(lines)


# ---------------------------------------------------------------- and the other way

_SIGNS = re.compile(r"([\\`*_\[\]<>#|~=^!$%])")
_STARTS = re.compile(r"^([ \t]*)([-+]|\d+(?=[.)]))", re.MULTILINE)
_WRAPS = ((BOLD, "**"), (ITALIC, "*"), (STRUCK, "~~"), (MARKED, "=="))


def escaped(text: str) -> str:
    """Text as Markdown that shows just as it is."""
    text = _SIGNS.sub(r"\\\1", text)
    return _STARTS.sub(lambda m: m[1] + ("\\" + m[2] if not m[2].isdigit() else m[2] + "\\"), text)


def _inline(runs: list[Run]) -> str:
    out, joined = "", []
    for r in runs:                                      # (what only differs in its colour is one stretch here)
        if joined and (joined[-1].style, joined[-1].link) == (r.style, r.link) and (r.link is None or r.link.kind != "image"):
            joined[-1] = replace(joined[-1], text=joined[-1].text + r.text)
        else:
            joined.append(r)
    for r in joined:
        if r.link is not None and r.link.kind == "image":
            out += f"![[{r.link.target}]]"
            continue
        lead, words, tail = re.match(r"(\s*)(.*?)(\s*)$", r.text, re.DOTALL).groups()
        words = escaped(words)
        if r.link is not None and r.link.kind == "web" and words:
            words = f"[{words}](<{r.link.target}>)"
        for style, sign in _WRAPS:
            if style in r.style and words:              # (a style can't go on over the end of a line)
                words = "\n".join(f"{sign}{line}{sign}" if line.strip() else line for line in words.split("\n"))
        out += lead + words + tail
    return out


def written(blocks: list[Block]) -> str:
    """Blocks as Markdown that parse() makes the same of, but for colours."""
    out: list[str] = []
    for b in blocks:
        if out and (b.gap or b.kind in ("head", "table", "rule")):
            out.append(">" * bool(b.quote and out[-1].startswith(">")))
        if b.kind == "beside":
            lines = "\n\n".join(written(its) for its in b.columns).split("\n")
        elif b.kind == "rule":
            lines = ["***"]                             # (three dashes at the top would begin something else)
        elif b.kind == "figure":
            lines = ["- " + escaped(x) for x in b.figure.said()]
        elif b.kind == "table":
            rows = ["| " + " | ".join(_inline(cell).replace("\n", " ") for cell in row) + " |" for row in b.rows]
            dashes = {"left": "---", "right": "--:", "center": ":-:"}
            lines = [*rows[:1], "| " + " | ".join(dashes[side] for side in b.sides) + " |", *rows[1:]]
        else:
            lines = _inline(b.runs).split("\n")
            if b.kind == "head":
                lines[0] = "#" * b.level + " " + lines[0]
            elif b.mark and b.kind != "line":
                mark = {BULLET: "-", TODO: "- [ ]", DONE: "- [x]"}.get(b.mark, b.mark)
                lines = [f"{mark} {lines[0]}", *(" " * 2 + line for line in lines[1:])]
        if any(r.over for r in b.runs):                 # (what's over the words can only go under them)
            lines.append(" ".join(" ".join(r.over) for r in b.runs if r.over))
        out += ["> " * b.quote + line for line in lines]
        if b.kind in ("table", "rule", "head"):
            out.append("")
    while out and not out[-1].strip("> "):
        out.pop()
    return "\n".join(line for n, line in enumerate(out) if line or not n or out[n - 1])
