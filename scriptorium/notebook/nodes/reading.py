"""Nodes for reading some lines closely: a sentence taken apart, lines scanned, two passages side by side, and two editions."""
from __future__ import annotations

import re
from collections import Counter

from scriptorium.core.vocab import CLAUSE_VERB
from scriptorium.lang.languages import lang_of_urn, match_key
from scriptorium.lang.meter import MARK, Scansion
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Link, Run
from scriptorium.notebook.nodes.base import (MANY, PLAIN, Gives, Offer, Option, Part, Shown, Source, Things, bold, para,
                                             place, run,
                                             short, table, text)
from scriptorium.notebook.nodes.texts import Passage
from scriptorium.texts import clauses
from scriptorium.texts.passages import is_verse
from scriptorium.texts.scansion import text_metres
from scriptorium.texts.search import Text

LONG = 90                                               # words: a longer sentence can't be laid out well
STEP_IN = "    "                                        # how far in a clause goes that's inside another
CONTENT = {"NOUN", "PROPN", "VERB", "ADJ", "ADV", "NUM"}        # words that say something when two passages share them
EVERYWHERE = {match_key(w) for w in (                   # and those that don't, though they're called one of these
    "εἰμί ἔχω πᾶς πολύς γίγνομαι ποιέω οὐ μή δέ μέν γάρ τε δή οὖν ἄρα ἄν γε ὡς ἀλλά καί οὕτως νῦν ἔτι μάλα "
    "sum nōn nē omnis multus faciō habeō enim autem igitur etiam quoque nunc tum iam ita sīc tam").split()}
MOST_PAIRED = 24                                        # words two passages share that are named under them


def part_of(things: Things, of: dict) -> Part | None:
    """The part of a text that a node says it's of."""
    return things.part(text(of, "urn"), place(of, "from"), place(of, "to"), text(of, "opening", ""))


def places(things: Things, typed: str, most: int) -> list[dict]:
    """What a passage's node would be of, for the lines that are named in what's typed."""
    return [o.of for o in Passage().offers(things, typed, most)]


# ---------------------------------------------------------------- a sentence

def sentences_at(things: Things, urn: str, seq: int, letter: int, most: int = 1) -> list[dict]:
    """What a node of the sentence there is of, and of so many after it."""
    its = Text(things.app.library.db, urn)
    i = next((k for k, p in enumerate(its.passages) if p[0] == seq and p[2] in ("l", "p")), None)
    out = []
    while i is not None and len(out) < most:
        first, a, b = its.sentence_of(i, letter)
        words = its.sentence((first, a, b)).words
        if not words:
            break
        out.append(sentence_of(its, words))
        last = words[-1]
        after = next(((k, w[0]) for k in range(last.pidx, min(last.pidx + 40, len(its.passages))) for w in its.words(k)
                      if (k, w[0]) > (last.pidx, last.start)), None)
        if after is None:
            break
        i, letter = after
    return out


def sentence_of(its: Text, words: list) -> dict:
    """What a node of a sentence is of, by its words (texts/search.py: Token)."""
    a, z = words[0], words[-1]
    line = its.passages[z.pidx][3]
    end = z.end + len(re.match(r"[^\w\s]*", line[z.end:]).group())
    return {"kind": "clauses", "urn": its.urn, "from": [its.passages[a.pidx][0], a.start], "to": [its.passages[z.pidx][0],
                                                                                                  end],
            "opening": its.passages[a.pidx][3][a.start:a.start + 40]}


class Sentence(Source):
    """A sentence, clause by clause. What the model made of it is kept in the node, so it's only read once, and can be shown
    where there's no model."""
    kind, name = "clauses", "Sentence diagram"
    about = "Its clauses, and how they hang together"
    known_as = "sentence taken apart clause syntax tree"
    what = "The sentence at which line? For example Il. 1.1"
    size = (460.0, 260.0)
    waits = "Reading the sentence…"

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        part = part_of(things, of)
        if part is None or not part.words:
            return None
        q, lang = part.quote, lang_of_urn(part.urn)
        line, keep = q.text.replace("\n", " "), {}
        its = Shown(f"{q.source} {q.cite}".strip(), [], q, opens=("clauses", part.urn, *q.start))
        tokens = of.get("tokens")
        if not isinstance(tokens, list):
            tokens = things.helpers.tokens(lang, line) if len(part.words) <= LONG else \
                "This sentence is too long to be laid out well."
            if isinstance(tokens, str):
                its.blocks = [*Passage._lines(things, part, [], PLAIN), para(run(tokens, ITALIC, "muted"))]
                return its
            keep = {"tokens": [[t[0], t[1], t[2], t[3], t[4]] for t in tokens]}
        morph = things.app.vocab.parsed(lang).morph
        cans = [morph.analyses(w.form) if morph is not None and morph.available else [] for w in part.words]
        spans = [(w.at, w.at + len(w.form)) for w in part.words]
        lay = clauses.lay_out(lang, clauses.gather(line, spans, [w.read for w in part.words], cans, tokens))
        its.blocks, its.keep = self._blocks(lay, part), keep
        return its

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Passage().gives(things, of)

    @staticmethod
    def _blocks(lay: clauses.Layout, part: Part) -> list[Block]:
        out: list[Block] = []
        before, begun = None, set()
        for i, (w, word) in enumerate(zip(lay.words, part.words)):
            k = lay.of[i]
            c = lay.clauses[k]
            within = STEP_IN * min(lay.depth(k), 7)
            if k != before:
                if k not in begun:
                    out.append(para(within, run(lay.label(k), look="muted"), gap=bool(out)))
                    begun.add(k)
                out.append(para(within, gap=False))
                before = k
            main = i == c.verb and c.opens is None and c.beside is None and not c.aside
            out[-1].runs += [Run(w.form, BOLD if main else "", at=word.at, look=CLAUSE_VERB if i == c.verb else
                                 "link" if i == c.opens else ""), run(w.after.replace("\n", " "))]
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source. The sentences from the line named on."""
        out = []
        for of in places(things, text, 2) if any(c.isdigit() for c in text) else ():
            for its in sentences_at(things, of["urn"], *of["from"], most=6):
                part = part_of(things, its)
                if part is not None:
                    out.append(Offer(its, short(part.quote.line, 70), f"{part.quote.source} {part.quote.cite}"))
        return out[:most]


# ---------------------------------------------------------------- scansion

def marks_over(words: str, sc: Scansion) -> list[tuple[int, int, str]]:
    """A line of verse in parts, each (from, to, what's over it): a syllable's length, with | before one that begins a foot,
    and ‖ at the caesura."""
    cuts: list[tuple[int, int, str]] = []
    last = len(sc.syllables) - 1
    for k, s in enumerate(sc.syllables):
        mark = "×" if k == last or s.anceps else MARK[s.length]
        if k and s.first_in_slot and (sc.metre.feet or s.slot in sc.metre.bars):
            at = s.onset - 1 if s.onset and words[s.onset - 1].isspace() else s.onset
            if at < s.start and at != sc.caesura:
                cuts.append((at, at + 1, "|"))
            elif at == s.start:
                mark = "|" + mark
        cuts.append((s.start, s.end, mark))
    if sc.caesura is not None and 0 <= sc.caesura < len(words):
        cuts.append((sc.caesura, sc.caesura + 1, "‖"))
    out, at = [], 0
    for a, b, mark in sorted(cuts):
        if a < at:                                      # (two marks on one letter: only the first has room)
            continue
        if a > at:
            out.append((at, a, ""))
        out.append((a, b, mark))
        at = b
    return out + [(at, len(words), "")] * (at < len(words))


class Scanned(Source):
    """Lines of verse with how they scan over them, as the reader shows it."""
    kind, name = "scan", "Scansion"
    about = "Longs, shorts and feet"
    known_as = "scanned lines metre meter"
    what = "Which lines? For example Il. 1.1-5"
    size = (500.0, 240.0)
    waits = "Scanning…"

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        part = part_of(things, of)
        if part is None:
            return None
        q, urn, rows = part.quote, part.urn, part.passages
        said, lines = self.scanned(things, part)
        blocks = Passage._lines(things, part, [], PLAIN)
        starts: dict[int, int] = {}                     # where a line would begin among the quote's letters, by a word of it
        for w in part.words:
            starts.setdefault(w.k, w.at - w.start)
        its = iter(b for b in blocks if b.kind == "line")
        for k in range(part.first[0], part.last[0] + 1):
            if rows[k][2] != "l":
                continue
            block, sc = next(its), lines.get(rows[k][0])
            if sc is not None and k in starts:
                cut = part.first[1] if k == part.first[0] else 0
                block.runs = [Run(rows[k][3][a:b], at=starts[k] + a, over=mark)
                              for a, b, mark in marks_over(rows[k][3], sc) if a >= cut]
        if not lines or not any(lines.values()):
            blocks.append(para(run("These lines aren’t in a metre that can be scanned here.", ITALIC, "muted")))
        elif said:
            blocks.append(para(run(said, look="muted")))
        return Shown(f"{q.source} {q.cite}".strip(), blocks, q, opens=("text", urn, *q.start))

    @staticmethod
    def scanned(things: Things, part: Part) -> tuple[str, dict[int, Scansion | None]]:
        """(what metre the lines are in, {a line's seq: how it scans})"""
        lib, urn, rows = things.app.library, part.urn, part.passages
        first, last = rows[part.first[0]][0], rows[part.last[0]][0]

        def begin():
            all_, lemmas, morphs = lib.passages(urn), lib.lemmas(), lib.morphs()
            a = next(k for k, r in enumerate(all_) if r[0] == first)
            b = next(k for k in range(len(all_) - 1, -1, -1) if all_[k][0] <= last)

            def do(stop):
                metres = text_metres(all_, lang_of_urn(urn), is_verse(all_), lemmas, (a, b + 1), morphs)
                if not metres:
                    return "", {}
                return metres.describe((a, b + 1)), {all_[k][0]: metres.scan(k, all_[k][3]) for k in range(a, b + 1)
                                                     if all_[k][2] == "l" and not stop.is_set()}
            return do
        return things.helpers.later(("scan", urn, first, last), lib.stamp, begin)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Passage().gives(things, of)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        its, out = Passage(), []
        for name, by in (("More lines", 5), ("Fewer lines", -5)):
            new = its.longer(things, of, by)
            out += [Option(name, {**new, "kind": self.kind})] if new else []
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        return [o._replace(of={**o.of, "kind": self.kind}) for o in Passage().offers(things, text, most)
                if is_verse(things.app.library.passages(o.of["urn"], (o.of["from"][0], o.of["to"][0])))]


# ---------------------------------------------------------------- two passages

class Pair(Source):
    """Two passages beside each other, with the words they share in the same colour in both."""
    kind, name = "pair", "Parallel passages"
    about = "Two side by side, shared words marked"
    known_as = "two passages side by compare"
    what = "Which two? For example Il. 1.1-7 and Od. 1.1-10"
    size = (760.0, 300.0)

    @staticmethod
    def of(a: dict, b: dict) -> dict:
        """What a node says that is of these two, each as a passage's node has it."""
        its = [{k: x[k] for k in ("urn", "from", "to", "opening")} for x in (a, b)]
        return {"kind": "pair", "a": its[0], "b": its[1]}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        parts = [part_of(things, of[k]) for k in ("a", "b")]
        if None in parts:
            return None
        counts = [Counter(w.read.key for w in p.words if self._says_something(w)) for p in parts]
        shared = [k for k in counts[0] if k in counts[1]] if lang_of_urn(parts[0].urn) == lang_of_urn(parts[1].urn) else []
        paints = list(things.paint.values()) or [""]
        color = {k: paints[n % len(paints)] for n, k in enumerate(shared)}
        columns = []
        for n, p in enumerate(parts):
            by_at = {w.at: w for w in p.words}
            lines = Passage._lines(things, p, [], PLAIN)
            for r in (r for b in lines for r in b.runs if r.at >= 0):
                w = by_at.get(r.at)
                r.back = color.get(w.read.key, "") if w is not None and self._says_something(w) else ""
                r.at += n * MANY
            columns.append([para(bold(f"{p.quote.source} {p.quote.cite}")), *lines])
        blocks = [Block("beside", 0, columns=columns)]
        if shared:
            heads = {w.read.key: w.read.lemma for w in parts[0].words}
            its = [heads[k] for k in shared[:MOST_PAIRED]]
            blocks.append(para(run(f"They share {len(shared)} word{'s' * (len(shared) != 1)}: ", look="muted"),
                               run(", ".join(its) + "…" * (len(shared) > MOST_PAIRED))))
        elif lang_of_urn(parts[0].urn) == lang_of_urn(parts[1].urn):
            blocks.append(para(run("They share no words but the commonest.", ITALIC, "muted")))
        return Shown("Side by side", blocks, parts[0].quote, opens=("text", parts[0].urn, *parts[0].quote.start),
                     others=(parts[1].quote,))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        parts = [p for k in ("a", "b") if (p := part_of(things, of[k])) is not None]
        return Gives(parts=parts, quotes=[p.quote for p in parts])

    @staticmethod
    def _says_something(w) -> bool:
        return w.read.pos in CONTENT and bool(w.read.key) and w.read.key not in EVERYWHERE

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        out, its = [], Passage()
        for k, name in (("a", "The first"), ("b", "The second")):
            for said, by in (("More lines", 5), ("Fewer lines", -5)):
                new = its.longer(things, {**of[k], "kind": "passage"}, by)
                if new:
                    out.append(Option(said, {**of, k: {x: new[x] for x in ("urn", "from", "to", "opening")}}, under=name))
        return [*out, Option("Swap them", {**of, "a": of["b"], "b": of["a"]})]

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        for sign in (r"\s+and\s+", r"\s*[&;+]\s*", r"\s*,\s*(?=\D)", r"\s+(?=[A-Z][a-z]*\.?\s)"):
            two = re.split(sign, text.strip())
            if len(two) != 2 or not all(two):
                continue
            its = [places(things, t, 3) for t in two]
            if all(its):
                out = []
                for a in its[0][:3]:
                    for b in its[1][:3]:
                        names = [f"{p.quote.source} {p.quote.cite}" for x in (a, b) if (p := part_of(things, x)) is not None]
                        out.append(Offer(self.of(a, b), " and ".join(names), "Side by side"))
                return out[:most]
        return []


# ---------------------------------------------------------------- two editions

class Editions(Source):
    """Where your text of a passage and another edition of it have something else."""
    kind, name = "editions", "Edition differences"
    about = "Where two editions disagree"
    known_as = "two editions variants compare"
    what = "Which lines? For example Ag. 1-50"
    size = (460.0, 240.0)
    waits = "Comparing the two…"
    nothing = "Name some lines of a text that there’s another edition of."

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        part, key = part_of(things, of), text(of, "other")
        if part is None:
            return None
        q, urn = part.quote, part.urn
        title, opens = f"{q.source} {q.cite}".strip(), ("editions", urn)
        its = things.helpers.collated(urn, key)
        if isinstance(its, str):
            return Shown(title, [para(run(its, ITALIC, "muted"), run("  "), run("Get it", link=Link("get", "")))],
                         opens=opens)
        seqs, theirs = [r[0] for r in things.numbering(urn).passages], dict(things.helpers.editions(urn)).get(key, "The other")
        rows = things.app.library.passages(urn)
        first = next(k for k, r in enumerate(rows) if r[0] == part.passages[part.first[0]][0])
        last = next(k for k in range(len(rows) - 1, -1, -1) if rows[k][0] <= part.passages[part.last[0]][0])
        a, b = its.first_row[first], its.first_row[last + 1]
        found = [d for d in its.differences if a <= d.row < b and (of.get("marks") or not d.only_marks)]
        out = [[[run("")], [run("Yours")], [run(theirs)]]]
        out += [[[run(d.cite, look="muted")], [run(d.mine or "–")], [run(d.other or "–")]] for d in found[:80]]
        many = f"{len(found)} place{'s' * (len(found) != 1)} where they differ"
        if of.get("marks") is not True:
            small = sum(d.only_marks for d in its.differences if a <= d.row < b)
            many += f", and {small} more only in accents or spelling" if small else ""
        if not seqs or its.covers is None or last < its.covers[0] or first > its.covers[1]:
            return Shown(title, [para(run(f"{theirs} hasn’t got these lines.", ITALIC, "muted"))], opens=opens)
        blocks = [table(out)] if found else [para("Here the two have the same words.")]
        return Shown(title, [para(run(many if found else f"Yours beside {theirs}", look="muted")), *blocks], opens=opens)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Passage().gives(things, of)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        out = [Option(name, {**of, "other": key}, key == of.get("other"), "Compare with")
               for key, name in things.helpers.editions(text(of, "urn"))]
        on = of.get("marks") is True
        return [*out, Option("Accents and spelling too", {**of, "marks": not on}, on)]

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out = []
        for of in places(things, text, 6):
            for key, name in things.helpers.editions(of["urn"]):
                part = part_of(things, of)
                out.append(Offer({**of, "kind": self.kind, "other": key}, f"{part.quote.source} {part.quote.cite}",
                                 f"Beside {name}"))
        return out[:most]


SOURCES = [Sentence(), Scanned(), Pair(), Editions()]
