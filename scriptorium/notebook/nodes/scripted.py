"""The node that people write themselves, in Lua (docs/scripting). It's one kind of node, "script", that says which script it's of
(notebook/scripts.py). Like the others that use what's connected to them it has that made into plain values, which the script is
given in a process of its own (scripting/host.py), and what the script gives back is made into what every node shows.

Nothing in what comes back is trusted: a script may be somebody else's."""
from __future__ import annotations

import hashlib
import json
import os
import re

from scriptorium.core.look import pick
from scriptorium.core.vocab import KNOWN_FROM, parse_unit
from scriptorium.lang.languages import lang_of, lang_of_urn
from scriptorium.lang.parses import asked_of, can_ask
from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT
from scriptorium.notebook.markdown import BOLD, BULLET, ITALIC, STRUCK, Block, Link, Run, parse
from scriptorium.notebook.nodes import answers
from scriptorium.notebook.nodes.base import (MANY, NOWHERE, Chart, Drawing, Failed, Gives, Mark, NotYet, Offer, Option, Part, Shown,
                                             Things, Word, para, run, text)
from scriptorium.notebook.nodes.working import MOST_IN, Did, Working, button, called, gives, headword, loose
from scriptorium.paths import RESOURCES
from scriptorium.scripting.host import NotRunning, Result

# the colours that a script can name, as a graph has them
COLORS = {"red": pick("#E5605E", "#C0322F"), "orange": pick("#E9973F", "#B35F00"), "yellow": pick("#E0C64A", "#8A6D00"),
          "green": pick("#5FB46B", "#2E7D3A"), "blue": pick("#4F9BE8", "#1F6FC4"), "purple": pick("#A585F0", "#6D45CF"),
          "gray": pick("#9AA3B2", "#5B6474"), "accent": pick("#A585F0", "#6D45CF")}
BEHIND = {"red": pick("#5A2B2E", "#F8D9D6"), "orange": pick("#573D22", "#FBE3C6"), "yellow": pick("#4F4720", "#F8EDB4"),
          "green": pick("#28452E", "#D5EDD8"), "blue": pick("#233F5C", "#D3E5F8"), "purple": pick("#3F3463", "#E5DCFA"),
          "gray": pick("#3A3D47", "#E6E4DE"), "accent": pick("#3F3463", "#E5DCFA")}
LOOKS = {"level": "1", "case": "2", "pos": "3", "reader": None}     # what the words of a text can be coloured by (base.py)
STYLES = {"b": BOLD, "i": ITALIC, "s": STRUCK}
HEX = re.compile(r"#[0-9A-Fa-f]{6}$")
MOST_BLOCKS, MOST_RUNS, MOST_ROWS, MOST_COLUMNS, MOST_BARS, MOST_MARKS = 400, 4000, 300, 12, 60, 3000
SAMPLE = "sample"                                       # what's connected to a script that's only being tried (sample.json)
MOST_DRAWN = 2000                                       # units that a drawing can be wide or high
PARSED = ("case", "number", "gender", "person", "tense", "mood", "voice", "degree")
RUNS = "Running the script…"


class Given:
    """What's connected to a script's node, as the script gets it: `items`. Its words are told apart by a number, `_at`, which
    says where they are among the `quotes`."""

    def __init__(self, things: Things, entries: list[dict]):
        self.things = things
        self.quotes: list = []
        self.words: dict[int, tuple[Word, str]] = {}
        self._left = MOST_IN
        self.items = [self._item(e) for e in entries if self._left > 0]

    def _item(self, entry: dict) -> dict:
        self._left -= 1
        if entry["kind"] == SAMPLE:
            return _sample(entry["text"])
        out = {"kind": entry["of"].get("kind", "") if entry["kind"] == APP else entry["kind"], "title": called(entry),
               "text": plain(entry)}
        if "in" in entry:
            return {**out, "items": [self._item(e) for e in entry["in"] if self._left > 0]}
        its, words = gives(self.things, entry), []
        words += [self.word(w) for w in its.words]
        for card in its.cards:
            unit = self.things.app.vocab.unit_of(card)
            if unit:
                words.append(self.word(headword(self.things, parse_unit(unit)[0])))
        words += [self.word(head, form, pos) for form, head, pos in loose(self.things, entry, its)]
        return {**out, "passages": [self.passage(p) for p in its.parts], "words": words,
                "notes": [{"title": out["title"], "text": out["text"]}] if entry["kind"] in (NOTE, TEXT, HEADING) else []}

    def word(self, head: str, form: str = "", pos: str = "") -> dict:
        """A word that isn't in a text here: a headword, or one that's written in a note."""
        level = self.things.level(head)
        return {"form": form or head, "lemma": head, "language": lang_of(head), "level": level, "known": level >= KNOWN_FROM,
                "name": False, **_parsed(pos, "", lang_of(head))}

    def passage(self, part: Part) -> dict:
        """Some lines of a text, with their words."""
        q, rows, lang, n = part.quote, part.passages, lang_of_urn(part.urn), len(self.quotes)
        self.quotes.append(q)
        vocab, words, lines = self.things.app.vocab, [], []
        here: dict[int, list[Word]] = {}
        for w in part.words:
            here.setdefault(w.k, []).append(w)
        for k in range(part.first[0], part.last[0] + 1):
            _, cite, kind, said, _ = rows[k]
            if kind not in ("l", "p"):
                continue
            cur, stop = part.first[1] if k == part.first[0] else 0, part.last[1] if k == part.last[0] else len(said)
            begins, pieces = cur, []
            for w in here.get(k, ()):
                if w.start > cur:
                    pieces.append(said[cur:w.start])
                at = n * MANY + w.at
                self.words[at] = w, lang
                name = vocab.kind(w.read.lemma, w.read.pos, bool(w.read.fixed)) == "name"
                words.append({"form": said[w.start:w.end], "lemma": w.read.lemma, "language": lang, "level": w.level or 0,
                              "known": (w.level or 0) >= KNOWN_FROM, "name": name, "cite": cite, "line": len(lines) + 1,
                              "_at": at, **_parsed(w.read.pos, w.read.feats, lang)})
                pieces.append(len(words))
                cur = w.end
            if cur < stop:
                pieces.append(said[cur:stop])
            lines.append({"cite": cite, "text": said[begins:stop], "pieces": pieces})
        _numbered(lines, q.verse)
        return {"title": f"{q.source} {q.cite}".strip(), "cite": q.cite, "source": q.source, "language": lang, "verse": q.verse,
                "text": "\n".join(line["text"] for line in lines), "lines": lines, "words": words}


def _sample(name: str) -> dict:
    """The beginning of the Iliad or of the Aeneid, for whoever hasn't got them."""
    with open(os.path.join(RESOURCES, "scripting", "sample.json"), encoding="utf-8") as f:
        return json.load(f).get(name) or {"kind": SAMPLE, "title": name, "text": ""}


def _numbered(lines: list[dict], verse: bool) -> None:
    """Which lines have their number beside them: each fifth of verse, and a paragraph where a new one begins."""
    before = None
    for n, line in enumerate(lines):
        last = line["cite"].rsplit(".", 1)[-1]
        if line["cite"] != before and (not n or not verse or last.isdigit() and not int(last) % 5):
            line["number"] = last if verse else line["cite"]
        before = line["cite"]


def _parsed(pos: str, feats: str, lang: str) -> dict:
    """What there is to say of a parse, in words: {"pos": "noun", "case": "genitive", …}"""
    names = can_ask(lang)
    its = asked_of(pos, feats, lang) if pos else {}
    out = {k: names[k][its[k]] for k in PARSED if k in its}
    if "pos" in its:
        out["pos"] = names["pos"][its["pos"]]
    return out


def plain(entry: dict) -> str:
    """What a connected thing says, without its Markdown."""
    if entry["kind"] == FRAME:
        return entry["text"]
    out = []
    for b in parse(entry["text"]):
        out += [" | ".join("".join(r.text for r in cell) for cell in row) for row in b.rows] or [b.text]
    return "\n".join(out)


class Scripted(Working):
    """A node that somebody wrote."""
    kind, name = "script", "Script"
    about = "A node of your own, written in Lua"
    known_as = "lua code program script my own"
    what = "Which script?"
    nothing = "You haven’t written one yet. The Scripting tab is where they’re written."
    wants = "something"
    size = (360.0, 180.0)
    highest = 620.0

    # ------------------------------------------------------------ running it
    def result(self, things: Things, of: dict) -> tuple[Result, Given]:
        """What came of the script, with what it was given. NotYet while it's being run."""
        its = things.scripts.get(text(of, "script"))
        name = its.name if its is not None else of["script"]        # (one that's being written may have no file yet)
        source, now, given = things.scripts.text(name), of.get("now") or {}, Given(things, of.get("with") or [])
        job = {"source": source, "items": given.items, "settings": of.get("set") if isinstance(of.get("set"), dict) else {},
               "state": now.get("state") or {}, "click": now.get("click")}
        sum_ = hashlib.sha256(json.dumps(job, sort_keys=True).encode("utf-8", "surrogatepass")).hexdigest()
        version = sum_, things.app.library.stamp, things.app.store.version
        # (while it's run again, the node goes on showing what came of it last)
        key = ("script", name, of["me"]) if isinstance(of.get("me"), str) else ("script", name, "", *version)
        try:
            its = things.helpers.steps(key, version, lambda: things.lua.running(
                job, lambda what, args: answers.answer(things, given, what, args)))
        except NotRunning as e:                         # (only from what does it all at once)
            raise Failed(str(e)) from e
        if its.shows.get("settings") is not None:
            things.scripts.known[name] = _settings(its.shows["settings"])
        return its, given

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        its = things.scripts.get(text(of, "script")) if things.scripts is not None else None
        if its is None and (things.scripts is None or things.scripts.text(text(of, "script")) is None):
            return None
        name = its.name if its is not None else of["script"]
        opens = ("script", name)
        if its is not None and its.off:
            return Shown(name, [para("This script came from somebody else, so it doesn’t run until you say so."),
                                para(run("It can’t reach your files, your cards or the internet, only what’s connected to it and "
                                         "what it asks Scriptorium for.", look="muted")),
                                para(button("Let it run", "allow"), run("      "), button("Read it first", "edit"))], opens=opens)
        if things.lua is None or things.lua.missing:
            return Shown(name, [para("Scripts need Lua, which isn’t here yet."), para(button("Get it…", "edit"))], opens=opens)
        try:
            got, given = self.result(things, of)
        except NotYet:
            return Shown(name, [para(run(RUNS, look="muted"))], waiting=True)
        if got.wrong:
            where = f"Line {got.line}: " if got.line else ""
            return Shown(name, [para(run(where, BOLD, COLORS["red"]), run(got.wrong)), para(button("Open the script", "edit"))],
                         opens=opens)
        blocks = _Reader(things, given).blocks(got.shows)
        q = given.quotes
        wide = _number(got.shows.get("width")) or 0.0
        return Shown(str(got.shows.get("title") or name)[:120], blocks, q[0] if q else None, others=tuple(q[1:]), opens=opens,
                     wide=max(160.0, min(1200.0, wide)) if wide else 0.0)

    def gives(self, things: Things, of: dict) -> Gives:
        """What the script gave on, with give()."""
        if things.scripts is None or things.lua is None or things.lua.missing:
            return Gives()
        its = things.scripts.get(text(of, "script"))
        if its.off if its is not None else things.scripts.text(of["script"]) is None:
            return Gives()
        words = self.result(things, {**of, "me": None})[0].shows.get("given")
        return Gives(words=[w for w in words if isinstance(w, str) and 0 < len(w) < 80][:2000] if isinstance(words, list) else [])

    def do(self, things: Things, of: dict, what: str) -> Did | None:
        """See Working."""
        if what == "allow":
            things.scripts.allow(text(of, "script"))
            return Did(act=("scripts",))
        if what == "edit":
            return Did(act=("script", text(of, "script")))
        if not what.startswith("click "):
            return None
        state = self.result(things, of)[0].shows.get("state")
        return Did(now={"state": state if isinstance(state, dict) else {}, "click": what[6:]})

    # ------------------------------------------------------------ choosing one, and what can be changed about it
    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        words = text.casefold().split()
        return [Offer(self.of(script=s.name), s.name, s.about) for s in (things.scripts.scripts if things.scripts else ())
                if all(w in f"{s.name} {s.about}".casefold() for w in words)][:most]

    def options(self, things: Things, of: dict) -> list[Option]:
        """The script's settings."""
        chosen, out = of.get("set") if isinstance(of.get("set"), dict) else {}, []

        def put(key: str, value) -> dict:
            return {**of, "set": {**chosen, key: value}}
        for s in things.scripts.known.get(text(of, "script"), []) if things.scripts else ():
            key, kind, label = s["key"], s["kind"], s["label"]
            now = chosen.get(key, s["usual"])
            now = now if isinstance(now, type(s["usual"])) or kind == "number" and isinstance(now, (int, float)) else s["usual"]
            if kind == "choice":
                out += [Option(c, put(key, c), c == now, label) for c in s["choices"]]
            elif kind == "yesno":
                out.append(Option(label, put(key, not now), bool(now)))
            else:
                shows = f"{now:g}" if kind == "number" else f"“{now}”" if now else ""
                out.append(Option(f"{label}{': ' if shows else ''}{shows}…", of,
                                  ask=(label, f"{now:g}" if kind == "number" else now, _typed(put, key, s))))
        return out + super().options(things, of)


def _typed(put, key: str, s: dict):
    """What's done with what was typed for a setting."""
    def its(typed: str) -> dict:
        if s["kind"] != "number":
            return put(key, typed[:400])
        try:
            n = float(typed.replace(",", "."))
        except ValueError:
            return put(key, s["usual"])
        n = max(s.get("low", n), min(s.get("high", n), n))
        return put(key, int(n) if n == int(n) else n)
    return its


def _settings(its) -> list[dict]:
    """What a script says of its settings, but for what can't be so."""
    out = []
    for s in its if isinstance(its, list) else ():
        if not isinstance(s, dict) or not all(isinstance(s.get(k), str) and s[k] for k in ("key", "kind", "label")):
            continue
        usual, kind = s.get("usual"), s["kind"]
        new = {"key": s["key"][:60], "kind": kind, "label": s["label"][:80], "usual": usual}
        if kind == "choice" and isinstance(s.get("choices"), list) and isinstance(usual, str):
            new["choices"] = [str(c)[:80] for c in s["choices"][:40]]
        elif kind == "number" and isinstance(usual, (int, float)):
            new |= {k: s[k] for k in ("low", "high") if isinstance(s.get(k), (int, float))}
        elif not (kind == "yesno" and isinstance(usual, bool) or kind == "text" and isinstance(usual, str)):
            continue
        out.append(new)
    return out[:20]


class _Reader:
    """Makes blocks of what a script gave back."""

    def __init__(self, things: Things, given: Given):
        self.things, self.given, self.left = things, given, MOST_RUNS

    def blocks(self, shows: dict) -> list[Block]:
        """All of them."""
        if shows.get("needs"):
            return [para(f"Connect {str(shows.get('wants') or 'something')[:80]} to it."),
                    para(run("Pull a line from one of its dots, or to it.", look="muted"), gap=False)]
        out: list[Block] = []
        its = shows.get("blocks")
        for b in its if isinstance(its, list) else ():
            if isinstance(b, dict) and len(out) < MOST_BLOCKS:
                out += self._block(b)
        return out or [para(run("It has nothing to show.", look="muted"))]

    def _block(self, b: dict) -> list[Block]:
        kind, runs = b.get("k"), self._runs(b.get("runs"))
        if kind == "head":
            level = b.get("level")
            return [Block("head", 0, runs, level=level if level in (1, 2, 3) else 2)]
        if kind == "para":
            return [Block("para", 0, runs, quote=1 if b.get("quote") else 0, gap=True)]
        if kind == "line":
            mark = b.get("mark")
            return [Block("line", 0, runs, mark=mark[:8] if isinstance(mark, str) else "")]
        if kind == "buttons":
            return [Block("para", 0, [x for r in runs for x in (r, run("      "))][:-1], gap=True)]
        if kind == "rule":
            return [Block("rule", 0)]
        if kind == "list":
            return [Block("para", 0, self._runs(x), depth=1, mark=f"{n}." if b.get("numbered") else BULLET, gap=n == 1)
                    for n, x in enumerate(_listed(b.get("items"), MOST_ROWS), 1)]
        if kind == "table":
            return self._table(b)
        if kind == "chart":
            return self._chart(b)
        return self._drawing(b) if kind == "drawing" else []

    def _runs(self, its) -> list[Run]:
        out = []
        for r in _listed(its, MOST_RUNS):
            if isinstance(r, dict) and isinstance(r.get("t"), str) and self.left > 0:
                self.left -= 1
                out.append(self._run(r))
        return out

    def _run(self, r: dict) -> Run:
        style = "".join(STYLES[c] for c in str(r.get("s", "")) if c in STYLES)
        look, at, link = "", NOWHERE, None
        if isinstance(r.get("do"), str):
            return button(r["t"][:200], f"click {r['do'][:200]}")
        word = self.given.words.get(r.get("w")) if isinstance(r.get("w"), int) else None
        if word is not None:
            at, by = r["w"], r.get("by")
            look = self.things.color(*word, LOOKS[by]) if by in LOOKS else ""
        if isinstance(r.get("to"), str):
            link = self._link(r["to"][:500])
        return Run(r["t"], "".join(sorted(style)), link, at, _color(r.get("c"), look), _color(r.get("b"), "", BEHIND))

    def _link(self, to: str) -> Link | None:
        if re.match(r"https?://\S+$", to):
            return Link("web", to)
        m = re.fullmatch(r"\[\[([^\[\]|]+)\]\]", to)
        if m is not None:
            return Link("note", m[1])
        return next((link for _, _, link in self.things.find(to)), None)

    def _table(self, b: dict) -> list[Block]:
        rows = [[self._runs(cell) for cell in _listed(row, MOST_COLUMNS)] for row in _listed(b.get("rows"), MOST_ROWS)]
        wide = max(map(len, rows), default=0)
        if not wide:
            return []
        rows = [row + [[] for _ in range(wide - len(row))] for row in rows]
        sides = [s if s in ("left", "right", "center") else "left" for s in _listed(b.get("sides"), wide)]
        if b.get("plain"):
            rows.insert(0, [[] for _ in range(wide)])
        return [Block("table", 0, rows=rows, sides=sides + ["left"] * (wide - len(sides)), gap=True)]

    @staticmethod
    def _chart(b: dict) -> list[Block]:
        bars = []
        for x in _listed(b.get("bars"), MOST_BARS):
            if isinstance(x, list) and len(x) >= 2 and _number(x[1]) is not None:
                bars.append((str(x[0])[:60], max(0.0, _number(x[1])), _color(x[2] if len(x) > 2 else "", ""), str(x[0])[:60]))
        if not bars:
            return []
        if b.get("kind") == "share":
            usual = list(COLORS)[:6]
            bars = [(label, n, color or COLORS[usual[k % 6]], said) for k, (label, n, color, said) in enumerate(bars)]
        return [Block("figure", 0, figure=Chart(tuple(bars), b.get("kind") == "share", b.get("kind") == "rows",
                                                       _number(b.get("whole"))), gap=True)]

    @staticmethod
    def _drawing(b: dict) -> list[Block]:
        wide, high = _number(b.get("w")), _number(b.get("h"))
        if not wide or not high or not 0 < wide <= MOST_DRAWN or not 0 < high <= MOST_DRAWN:
            return []
        marks = []
        for m in _listed(b.get("shapes"), MOST_MARKS):
            points = [_number(p) for p in _listed(m.get("p"), 4000)] if isinstance(m, dict) else []
            kind = m.get("k") if isinstance(m, dict) else None
            least = {"line": 4, "area": 6, "box": 4, "oval": 4, "text": 2}.get(kind)
            if least is None or len(points) < least or len(points) % 2 or None in points:
                continue
            width, size = _number(m.get("w")), _number(m.get("size"))
            marks.append(Mark(kind, tuple(points), _color(m.get("c"), ""), _color(m.get("f"), ""),
                              min(40.0, max(.2, width)) if width else 1.4, bool(m.get("dash")), bool(m.get("arrow")),
                              str(m.get("t", ""))[:200], min(120.0, max(4.0, size)) if size else 10,
                              m.get("side") if m.get("side") in ("left", "right", "center") else "left", m.get("s") == "b"))
        return [Block("figure", 0, figure=Drawing(wide, high, tuple(marks)), gap=True)]


def _listed(x, most: int) -> list:
    return x[:most] if isinstance(x, list) else []


def _number(x) -> float | None:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return max(-1e9, min(1e9, float(x)))


def _color(name, usual: str, among: dict[str, str] = COLORS) -> str:
    """The colour that a script calls this."""
    if not isinstance(name, str):
        return usual
    if name in ("muted", "dim"):
        return name
    return among.get({"grey": "gray"}.get(name, name)) or (name if HEX.match(name) else usual)
