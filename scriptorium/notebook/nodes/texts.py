"""Nodes from your texts: a passage, a saved quote, a highlight, a word where it stands, a cutout, a whole text."""
from __future__ import annotations

import re
import time

from scriptorium.core.vocab import LEVEL_NAMES
from scriptorium.lang.languages import bare, lang_of_urn, match_key
from scriptorium.lang.parses import describe_morph
from scriptorium.notebook import references
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Link, Run
from scriptorium.notebook.nodes.base import (NOT_HERE, PLAIN, Chart, Gives, Offer, Option, Part, Shown, Source, Things, bold,
                                             head, number, of_quote, para, place, run, short, text)
from scriptorium.texts import notes as highlights
from scriptorium.texts import quotes as saved
from scriptorium.texts.finished import percent
from scriptorium.texts.quotes import Quote

ENGLISH = {"": "None", "below": "Below it", "beside": "Beside it"}
NAMED = re.compile(r"\s*(?P<name>\S.*?)[\s,]+(?P<from>\d[\d.:]*[a-f]?\d*)(?:\s?[-–]\s?(?P<to>[\d.:]*[a-f]?\d*))?\s*$")
STEP = 5                                                # lines more or fewer at a time


def quote_blocks(quote: Quote, back: str = "") -> list[Block]:
    """The words of a saved quote, a line to a block."""
    out, at = [], 0
    for line in quote.text.split("\n"):
        out.append(Block("line" if quote.verse else "para", 0, [Run(line, at=at, back=back)], gap=not quote.verse))
        at += len(line) + 1
    return out


def passage_of(part: Part, **more) -> dict:
    """What a node says that is of this part of a text."""
    q = part.quote
    return {"kind": "passage", "urn": part.urn, "from": list(q.start), "to": list(q.end), "opening": q.opening[:40], **more}


def between(urn: str, start: tuple[int, int], end: tuple[int, int], opening: str) -> dict:
    """What a node says that is of a text from one place, (a passage's seq, a letter), to another. `opening` is how it
    begins."""
    return {"kind": "passage", "urn": urn, "from": list(start), "to": list(end), "opening": opening[:40]}


class Passage(Source):
    """Some lines of a text, with the reader's colours, your highlights and notes, and the English."""
    kind, name = "passage", "Passage"
    about = "Any lines of a text"
    known_as = "lines verse quote"
    what = "Which lines? For example Il. 1.1-7"
    size = (490.0, 240.0)

    def _part(self, things: Things, of: dict) -> Part | None:
        return things.part(text(of, "urn"), place(of, "from"), place(of, "to"), text(of, "opening", ""))

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        part = self._part(things, of)
        if part is None:
            return None
        q = part.quote
        notes = [] if of.get("notes") is False else [
            n for n in things.app.notes.of(part.urn) if not n.lost and n.quote.start < q.end and n.quote.end > q.start]
        blocks = self._lines(things, part, notes, PLAIN if of.get("colors") is False else None)
        mine = [n for n in notes if n.text.strip()]
        for n in mine:
            blocks.append(para(run(short(n.quote.line, 60), back=things.paint.get(n.color, "")),
                               run("  " + n.text.strip(), look="dim")))
        english = of.get("english")
        if english in ("below", "beside"):
            its = self.english(things, part)
            if english == "beside":
                blocks = [Block("beside", 0, columns=[blocks, its])]
            else:
                its[0].gap = True
                blocks += its
        return Shown(f"{q.source} {q.cite}".strip(), blocks, q, opens=("text", part.urn, *q.start))

    @staticmethod
    def _lines(things: Things, part: Part, notes: list, by: str | None) -> list[Block]:
        """The text itself: a block for each line of verse, or paragraph."""
        q, rows, out = part.quote, part.passages, []
        lang, sections = lang_of_urn(part.urn), things.app.library.sections(part.urn)
        here: dict[int, list] = {}
        for w in part.words:
            here.setdefault(w.k, []).append(w)
        notes = highlights.topmost(notes)
        verse = [rows[k][1] for k in range(part.first[0], part.last[0] + 1) if rows[k][2] == "l"]
        every = 5 * sum(a == b != "" for a, b in zip(verse, verse[1:])) > len(verse)     # (verses with lines of their own)
        speaker, before = "", ""
        if any(rows[k][2] == "sp" for k in range(part.first[0], part.last[0])):
            speaker = next((rows[k][3] for k in range(part.first[0] - 1, -1, -1) if rows[k][2] == "sp"), "")
        for k in range(part.first[0], part.last[0] + 1):
            seq, cite, kind, words, _ = rows[k]
            if kind == "sp":
                speaker = words
            if kind not in ("l", "p"):
                continue
            a = part.first[1] if k == part.first[0] else 0
            b = part.last[1] if k == part.last[0] else len(words)

            def paint(s: int, e: int) -> str:
                """The colour of a highlight that all of this is in."""
                its = next((n for n in notes if n.quote.start <= (seq, s) and (seq, e) <= n.quote.end), None)
                return things.paint.get(its.color, "") if its is not None else ""
            marks = [(at, n) for at, n in sections.get(seq, ()) if a <= at < b] if kind == "p" else []
            runs = []
            if speaker and kind == "l":
                out.append(para(run(speaker, BOLD, "muted"), gap=bool(out)))
            elif speaker:
                runs.append(run(speaker + "  ", BOLD, "muted"))
            speaker = ""
            if kind == "p" and cite and cite != before and not (marks and marks[0][0] <= a):
                runs.insert(0, run(cite + "  ", look="muted"))
            cur = a
            for w in [*here.get(k, ()), None]:
                s = w.start if w is not None else b
                while marks and marks[0][0] <= s:
                    at, n = marks.pop(0)
                    if at > cur:
                        runs.append(run(words[cur:at], back=paint(cur, at)))
                        cur = at
                    runs.append(run(n + " ", look="muted"))
                if s > cur:
                    runs.append(run(words[cur:s], back=paint(cur, s)))
                if w is not None:
                    runs.append(Run(words[s:w.end], at=w.at, look=things.color(w, lang, by), back=paint(s, w.end)))
                    cur = w.end
            n = cite.rsplit(".", 1)[-1]
            shows = kind == "l" and cite != before and (not before or every or n.isdigit() and int(n) % 5 == 0)
            out.append(Block("line" if kind == "l" else "para", 0, runs, mark=n if shows else "", gap=kind == "p"))
            before = cite
        return out

    @staticmethod
    def english(things: Things, part: Part) -> list[Block]:
        """The published translation of a part of a text."""
        lined = things.translation(part.urn)
        if lined is None or isinstance(lined, str):
            its = [run(lined or "Getting the translation…", ITALIC, "muted")]
            return [para(*its, *[run("  "), run("Get it", link=Link("get", part.urn))] * (lined == NOT_HERE))]
        its, (i, a), (j, b) = lined.numbering, part.first, part.last
        first, last = (its.holding(things.index(part.urn, part.passages[k][0]), at) for k, at in ((i, a), (j, max(0, b - 1))))
        got = lined.passage(first, last)
        if got is None:
            return [para(run("The translation hasn’t got these lines.", ITALIC, "muted"))]
        out = []
        for kind, words in got[0]:
            if words.strip():
                out.append(Block("line" if kind == "l" else "para", 0, [run(words.strip(), BOLD if kind == "sp" else "",
                                                                            "dim")],
                                 gap=kind != "l"))
        about = got[1].about
        if not got[1].exact or about > 2:               # (it's only divided into longer parts)
            out.insert(0, para(run("From a longer passage:", ITALIC, "muted")))
        return out or [para(run("The translation hasn’t got these lines.", ITALIC, "muted"))]

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        out = [Option(name, {**of, "english": key}, (of.get("english") or "") == key, "English translation")
               for key, name in ENGLISH.items()]
        out.append(Option("Your highlights and notes", {**of, "notes": of.get("notes") is False},
                          of.get("notes") is not False))
        out.append(Option("Word colours", {**of, "colors": of.get("colors") is False}, of.get("colors") is not False))
        more, fewer = self.longer(things, of, STEP), self.longer(things, of, -STEP)
        out += [Option("More lines", more)] if more else []
        return out + ([Option("Fewer lines", fewer)] if fewer else [])

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        part = self._part(things, of)
        return Gives(parts=[part], quotes=[part.quote]) if part is not None else Gives()

    def longer(self, things: Things, of: dict, by: int) -> dict | None:
        """The same, with so many places (lines, or sections) more at its end, or fewer. None if there are no more, or it would
        be nothing."""
        part = self._part(things, of)
        if part is None:
            return None
        its, (j, b) = things.numbering(part.urn), part.last
        first = its.holding(things.index(part.urn, part.quote.start[0]), part.quote.start[1])
        last = its.holding(things.index(part.urn, part.passages[j][0]), max(0, b - 1))
        to = min(len(its.places) - 1, max(first, last + by))
        if to == last:
            return None
        seq = its.passages[its.places[to].passage][0]
        if to + 1 < len(its.places):
            after = its.places[to + 1]
            end = (its.passages[after.passage][0], after.at) if after.at else (its.passages[after.passage - 1][0], 10 ** 6)
        else:
            end = seq, 10 ** 6
        new = things.part(part.urn, part.quote.start, end, part.quote.opening)
        more = {k: v for k, v in of.items() if k not in ("kind", "urn", "from", "to", "opening")}
        return passage_of(new, **more) if new is not None and new.quote.end != part.quote.end else None

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source. The places that are named in what's typed; and texts by their names, from the start."""
        out = []
        its = [(link.target, link.part) for _, _, link in things.find(text) if link.kind == "text"]
        m = NAMED.match(text)
        if m and not its:                               # Medea 1-5, whoever it's by
            its = [(w["urn"], references.span(references.place(m["from"]), references.place(m["to"] or "")))
                   for w in matching(things, m["name"].replace(".", " "))[:8]]
        for urn, loc in its:
            span = things.span(urn, loc)
            part = things.part(urn, *span) if span else None
            if part is not None:
                out.append(Offer(passage_of(part), f"{part.quote.source} {part.quote.cite}", short(part.quote.line, 90)))
        for work in matching(things, text)[:most]:
            its = things.numbering(work["urn"])
            if its.places:
                end = its.places[min(9, len(its.places) - 1)]
                part = things.part(work["urn"], (its.passages[its.places[0].passage][0], its.places[0].at),
                                   (its.passages[end.passage][0], 10 ** 6))
                if part is not None:
                    out.append(Offer(passage_of(part), f"{part.quote.source} {part.quote.cite}", short(part.quote.line, 90)))
        return out[:most]


def matching(things: Things, text: str) -> list[dict]:
    """The texts of the library with all of these words in their names."""
    want = [bare(w) for w in text.split()]
    return [w for w in things.works()
            if all(any(part.startswith(b) for part in bare(" ".join(str(w.get(k) or "") for k in (
                "author", "title", "author_grc", "title_grc"))).split()) for b in want)]


class SavedQuote(Source):
    """A quote you've saved."""
    kind, name = "quote", "Quote"
    about = "One you've saved"
    known_as = "saved quote"
    nothing = "You haven’t saved any quotes yet."
    size = (380.0, 150.0)

    @staticmethod
    def of(q: Quote) -> dict:
        """What a node says that is of this one."""
        return {"kind": "quote", "id": q.id, "urn": q.urn, "cite": q.cite, "words": q.text[:60]}

    @staticmethod
    def get(things: Things, of: dict) -> Quote | None:
        """The quote it's of. (Its number can be another's in another copy of your cards: its words tell.)"""
        words, urn, its = text(of, "words"), text(of, "urn"), things.app.quotes
        q = its.get(f"quote:{number(of, 'id')}")
        if q is None or q.urn != urn or not q.text.startswith(words):
            q = next((x for x in its.all() if x.urn == urn and x.text.startswith(words)), None)
        return q

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        q = self.get(things, of)
        return of_quote(things, q) if q is not None else Gives()

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        q = self.get(things, of)
        if q is None:
            return None
        return Shown(f"{q.source} {q.cite}".strip(), quote_blocks(q), q, opens=("quote", q.item))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        its = saved.narrow(things.app.quotes.all(), text)[:most]
        return [Offer(self.of(q), f"{q.source} {q.cite}".strip(), short(q.line, 90)) for q in its]


class Highlight(Source):
    """Something you've highlighted, and what you wrote about it."""
    kind, name = "highlight", "Highlight"
    about = "One, with your note on it"
    known_as = "mark"
    nothing = "You haven’t highlighted anything yet."
    size = (360.0, 160.0)

    @staticmethod
    def of(note: highlights.Note) -> dict:
        """What a node says that is of this one."""
        return {"kind": "highlight", "uid": note.uid}

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        n = self.get(things, of)
        return of_quote(things, n.quote) if n is not None else Gives()

    @staticmethod
    def get(things: Things, of: dict) -> highlights.Note | None:
        """The highlight it's of."""
        uid = text(of, "uid")
        return next((n for n in things.app.notes.all() if n.uid == uid), None)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        n = self.get(things, of)
        if n is None:
            return None
        blocks = quote_blocks(n.quote, things.paint.get(n.color, ""))
        blocks += [para(line, gap=not k) for k, line in enumerate(n.text.strip().split("\n")) if n.text.strip()]
        return Shown(f"{n.quote.source} {n.quote.cite}".strip(), blocks, n.quote, opens=("highlight", n.id))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        its = highlights.narrow(things.app.notes.all(), text)[:most]
        return [Offer(self.of(n), f"{n.quote.source} {n.quote.cite}".strip(),
                      short(n.quote.line, 60) + (f" — {short(n.text, 60)}" if n.text.strip() else "")) for n in its]


class WordInPlace(Source):
    """A word of a text, with its parse and its line."""
    kind, name = "word", "Word in context"
    about = "One word, its parse and its line"
    known_as = "one word in its place parse"
    what = "Which line? For example Aen. 1.1"
    size = (320.0, 170.0)

    @staticmethod
    def of(urn: str, seq: int, start: int, form: str) -> dict:
        """What a node says that is of this word."""
        return {"kind": "word", "urn": urn, "seq": seq, "start": start, "form": form}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        urn, seq, start, form = text(of, "urn"), number(of, "seq"), number(of, "start"), text(of, "form")
        part = things.part(urn, (seq, 0), (seq, 10 ** 6))
        w = next((w for w in part.words if w.start == start and w.form == form), None) if part is not None else None
        if w is None:                                   # the text has been read again: the same word, near where it was
            near = things.part(urn, (max(0, seq - 20), 0), (seq + 20, 10 ** 6)) or things.part(urn, (0, 0),
                                                                                               (seq + 20, 10 ** 6))
            its = [w for w in near.words if w.form == form] if near is not None else []
            if not its:
                return None
            w = min(its, key=lambda w: (abs(near.passages[w.k][0] - seq), abs(w.start - start)))
            seq = near.passages[w.k][0]
            part = things.part(urn, (seq, 0), (seq, 10 ** 6))
            w = next(x for x in part.words if x.start == w.start)
        lang, read = lang_of_urn(urn), w.read
        about = [head(w.form)]
        gloss = things.app.lexicon.gloss(read.lemma) if read.lemma else ""
        about.append(para(*([bold(read.lemma)] if read.lemma and match_key(read.lemma) != match_key(w.form) else []),
                          run(("  " if match_key(read.lemma or "") != match_key(w.form) else "") + gloss)))
        parse = describe_morph(read.pos, read.feats, lang)
        if parse:
            about.append(para(run(parse, look="dim"), gap=False))
        if w.level is not None:
            about.append(para(things.level_run(w.level), gap=False))
        lines = Passage._lines(things, part, [], PLAIN)
        for b in lines:
            b.mark, b.gap = "", True
            for r in b.runs:
                if r.at == w.at:
                    r.style = BOLD
        if sum(len(b.text) for b in lines) > 300:       # a long paragraph: what's round the word
            lines = [self._round(lines[-1], w.at)]
        q = part.quote
        return Shown(f"{q.source} {q.cite}".strip(), about + lines, q, opens=("text", urn, seq, w.start))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        its = self.shown(things, of)
        if its is None:
            return Gives()
        word = next((w for w in things.part(its.opens[1], (its.opens[2], 0), (its.opens[2], 10 ** 6)).words
                     if w.start == its.opens[3]), None)
        return Gives(words=[word.read.lemma] if word is not None and word.level is not None else [], quotes=[its.quote])

    @staticmethod
    def _round(b: Block, at: int) -> Block:
        """Part of a paragraph, with this word in the middle."""
        k = next(k for k, r in enumerate(b.runs) if r.at == at)
        a, z, n = k, k + 1, 0
        while n < 200 and (a > 0 or z < len(b.runs)):
            if a > 0:
                a -= 1
                n += len(b.runs[a].text)
            if z < len(b.runs):
                n += len(b.runs[z].text)
                z += 1
        runs = [run("… ")] * (a > 0) + b.runs[a:z] + [run(" …")] * (z < len(b.runs))
        return Block("para", 0, runs, gap=True)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source. The words of the lines named."""
        out = []
        for o in Passage().offers(things, text, 3) if any(c.isdigit() for c in text) else ():
            part = things.part(o.of["urn"], tuple(o.of["from"]), tuple(o.of["to"]), o.of["opening"])
            for w in part.words if part is not None else ():
                gloss = things.app.lexicon.gloss(w.read.lemma) if w.read.lemma else ""
                out.append(Offer(self.of(part.urn, part.passages[w.k][0], w.start, w.form), w.form,
                                 short(f"{w.read.lemma}  {gloss}", 70)))
        return out[:most]


class CutoutPicture(Source):
    """A part of a manuscript page you've cut out. Its picture is put among the notes' own, so the graph keeps it."""
    kind, name = "cutout", "Cutout"
    about = "A piece you've cut out"
    known_as = "manuscript cutout crop"
    nothing = "You haven’t cut anything out yet."
    size = (320.0, 240.0)

    @staticmethod
    def of(cutout, file: str = "") -> dict:
        """What a node says that is of this one. `file` is what its picture is called among the notes."""
        return {"kind": "cutout", "id": cutout.id, "canvas": cutout.canvas, "region": list(cutout.region), "file": file}

    @staticmethod
    def get(things: Things, of: dict):
        """The cutout it's of, or None."""
        c = things.app.cutouts.by_id(number(of, "id"))
        same = lambda c: c.canvas == of["canvas"] and list(c.region) == list(of["region"])  # noqa: E731
        return c if c is not None and same(c) else next((c for c in things.app.cutouts.all() if same(c)), None)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        c, file = self.get(things, of), text(of, "file")
        if c is None or not file:
            return None
        blocks = [para(run(file, link=Link("image", file)))]
        if c.label.strip():
            blocks.append(para(c.label.strip()))
        blocks.append(para(run(c.caption, look="muted")))
        return Shown(c.source, blocks, opens=("cutout", c.item))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        from scriptorium.texts import cutouts
        its = cutouts.narrow(things.app.cutouts.all(), text)[:most]
        return [Offer(self.of(c), c.source, short(" · ".join(x for x in (c.label, c.text_name, c.place) if x),
                                                  90)) for c in its]


class WholeText(Source):
    """A text of the library, and how you're getting on with it."""
    kind, name = "text", "Work overview"
    about = "How far you've read, how much you know"
    known_as = "text book progress"
    nothing = "There are no texts in your library yet."
    size = (320.0, 150.0)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        urn, app = text(of, "urn"), things.app
        work = things.work(urn)
        if work is None:
            return None
        cov = app.vocab.coverage(urn)
        done = app.finished.share(app.library, urn)
        said = [f"{cov.pct(1, tokens=True):.0f}% of its words are in your cards" if cov.tokens else "",
                "You’ve finished it" if done >= 1 else f"You’ve finished {percent(done)} of it" if done else "Not begun"]
        parts = tuple(("", n, things.level_color(lvl), f"{LEVEL_NAMES[lvl]}: {n:,}")
                      for lvl, n in reversed(list(enumerate(cov.tokens_by_level))) if n)
        last = max((r.at for r in app.reading.lines() if r.urn == urn), default=0.0)
        if last:
            said.append(f"Last read {time.strftime('%d %B %Y', time.localtime(last)).lstrip('0')}")
        blocks = [para(run(line, look="" if n == 0 else "dim"), gap=n == 0) for n, line in enumerate(x for x in said if x)]
        return Shown(things.called(work), blocks, chart=Chart(parts, True) if parts else None, opens=("text", urn))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(urns=[of["urn"]] if things.work(text(of, "urn")) is not None else [])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        return [Offer({"kind": "text", "urn": w["urn"]}, things.called(w), f"{w.get('n_tokens') or 0:,} words")
                for w in matching(things, text)[:most]]


SOURCES = [Passage(), SavedQuote(), Highlight(), WordInPlace(), CutoutPicture(), WholeText()]
