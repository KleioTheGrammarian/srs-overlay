"""Grow: what's related to something on a graph, that can be put beside it. A dictionary entry has its card, its forms,
its relatives and the places in your texts; a passage has its scansion, its words, the lines after it; a note has the
notes it links to and the passages it names."""
from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from scriptorium.grammar import links
from scriptorium.lang.languages import LANG_NAMES, lang_of, match_key
from scriptorium.manuscripts import catalogue
from scriptorium.notebook.graph import APP, NOTE, TEXT
from scriptorium.notebook.markdown import Block, Link, parse
from scriptorium.notebook.nodes import KINDS, WRONG
from scriptorium.notebook.nodes.base import Failed, NotYet, Part, Things
from scriptorium.notebook.nodes.both import across_of, studies_both
from scriptorium.notebook.nodes.kin import FamilyNode
from scriptorium.notebook.nodes.learning import BOOKS
from scriptorium.notebook.nodes.reading import sentences_at
from scriptorium.notebook.nodes.texts import passage_of
from scriptorium.notebook.nodes.working import Item, gives, words_of
from scriptorium.texts import greek_and_latin
from scriptorium.texts.across import SIDES
from scriptorium.texts.passages import is_verse
from scriptorium.texts.search import Part as Sought
from scriptorium.texts.search import Query

BRANCHES = 10                                           # things that one line of the menu brings, at most
WORDS = ("entry", "meaning", "forms", "parts", "family", "profile", "card", "word")
LISTS = ("words", "like", "rare", "inwords", "compare", "tocards", "mixup")
PASSAGES = ("passage", "scan", "clauses", "editions", "pair", "quote", "highlight", "translation", "word")


class Growth(NamedTuple):
    """A line of the menu: what it says, and what it brings: what each node is of, or a note's path."""
    name: str
    its: list[dict | str]


def growths(things: Things, entry: dict, notes: Callable[[str], tuple[list[str], list[str]]] = lambda path: ([], [])
            ) -> list[Growth]:
    """What there is to bring for a node, as working.connected() has it. `notes(path)` gives the notes that a note links
    to, and those that link to it."""
    out: list[Growth] = []
    kind = entry["of"].get("kind") if entry["kind"] == APP else entry["kind"]
    for its in (_passage, _word, _pair, _list, _grammar, _text, _manuscript, _found, _written, _name):
        try:
            out += its(things, entry, kind)
        except (NotYet, Failed, *WRONG):
            continue
    if entry["kind"] == NOTE:
        to, from_ = notes(entry["path"])
        out += [Growth("The notes it links to", to[:BRANCHES]), Growth("The notes that link to it", from_[:BRANCHES])]
    if entry["kind"] == APP:                            # (not itself, nor the same of it once more)
        out = [Growth(g.name, [x for x in g.its if x != entry["of"]]) for g in out]
        out = [g for g in out if not (kind in WORDS and len(g.its) == 1 and g.its[0]["kind"] == kind)]
    return [g for g in out if g.its]


# ---------------------------------------------------------------- words

def _word(things: Things, entry: dict, kind: str) -> list[Growth]:
    """What there is of a headword: its entry, its card, its relatives."""
    if kind not in WORDS:
        return []
    found, _ = words_of(things, [entry])
    if not found:
        return []
    return of_word(things, next(iter(found.values())))


def of_word(things: Things, w: Item) -> list[Growth]:
    """What there is of a word."""
    app, word, lang = things.app, w.lemma, lang_of(w.lemma)
    lex, out = app.lexicon.part(lang), []
    entry_ = next((e for name in (lex.SMALL, lex.BIG) for e in lex.entries(word,
                                                                           name) if match_key(e["head"]) == match_key(word)),
                  None)
    out.append(Growth("Its entry in the dictionary", [KINDS["entry"].of(entry_)] if entry_ is not None else []))
    out.append(Growth("Its meaning, in short", [KINDS["meaning"].of(word)] if app.lexicon.gloss(word) else []))
    cards = [c for i in app.vocab.cards.get(w.unit, ()) if (c := app.store.get(i)) is not None]
    out.append(Growth("Its card" if len(cards) == 1 else "Its cards", [KINDS["card"].of(c) for c in cards[:BRANCHES]]))
    if app.forms.available(lang) and app.forms.letters(lang, word):
        out.append(Growth("Its forms", [KINDS["forms"].of(lang, word, "", w.form if w.form != word else "")]))
    parts = KINDS["parts"].of(word)
    out.append(Growth("Its principal parts", [parts] if KINDS["parts"].shown(things, parts) is not None else []))
    family = KINDS["family"].of(word)
    if KINDS["family"].shown(things, family) is not None:
        out.append(Growth("Its family", [family]))
        near = FamilyNode().words(family)
        out.append(Growth("Its relatives, as branches", [KINDS["meaning"].of(x) for x in dict.fromkeys(near)
                                                         if app.lexicon.gloss(x)][:BRANCHES]))
    out += _across(things, word, lang)
    out.append(Growth("Words of like meaning", [{**KINDS["like"].of([word]), "fill": True}]))
    if app.library.available:
        out.append(Growth("Its profile in your texts", [KINDS["profile"].of(word)]))
        out.append(Growth("Every place in your texts", [KINDS["search"].of(Query(lang, (Sought(word),)))]))
    return out


def _across(things: Things, word: str, lang: str) -> list[Growth]:
    """The other language's words for one, for those who learn both."""
    across = across_of(things) if studies_both(things) else None
    its = across.word(word) if across is not None else None
    if its is None:
        return []
    name, said = SIDES[lang].name, across.said_of(its, BRANCHES)
    pairs = [{lang: its.head, SIDES[lang].other: x} for x in said[:1]]
    return [Growth(f"The {name} for it", [KINDS["across"].of(*(p[x] for x in SIDES)) for p in pairs]),
            Growth(f"Each {name} word for it", [KINDS["meaning"].of(x) for x in said if things.app.lexicon.gloss(x)]
                   if len(said) > 1 else [])]


def _pair(things: Things, entry: dict, kind: str) -> list[Growth]:
    """What there is of a Greek and a Latin word that go together."""
    if kind != "across":
        return []
    words, app = [entry["of"]["greek"], entry["of"]["latin"]], things.app
    forms = [KINDS["forms"].of(lang_of(w), w) for w in words
             if app.forms.available(lang_of(w)) and app.forms.letters(lang_of(w), w)]
    return [Growth("Each word by itself", [KINDS["meaning"].of(w) for w in words if app.lexicon.gloss(w)]),
            Growth("The forms of both", forms)]


def _name(things: Things, entry: dict, kind: str) -> list[Growth]:
    """Where a name comes."""
    if kind != "name" or not things.app.library.available:
        return []
    name = entry["of"]["name"]
    return [Growth("Every place in your texts", [KINDS["search"].of(Query(lang_of(name), (Sought(name),)))])]


def _list(things: Things, entry: dict, kind: str) -> list[Growth]:
    """Each word of a list by itself."""
    if kind not in LISTS:
        return []
    its, _ = words_of(things, [entry])
    words = [w.lemma for w in its.values() if things.app.lexicon.gloss(w.lemma)]
    n = len(words[:2 * BRANCHES])
    name = "Each word by itself" if n == len(words) else f"The first {n} words, each by itself"
    return [Growth(name, [KINDS["meaning"].of(w) for w in words[:2 * BRANCHES]])]


# ---------------------------------------------------------------- texts

def _passage(things: Things, entry: dict, kind: str) -> list[Growth]:
    """What there is of a passage, or of the one that a quote is from."""
    if kind not in PASSAGES:
        return []
    got = gives(things, entry)
    if kind == "word":
        of = entry["of"]
        part = things.part(of["urn"], (of["seq"], 0), (of["seq"], 10 ** 6))
        got.parts = [part] if part is not None else []
    if not got.parts:
        return []
    out = []
    if kind != "passage":
        out.append(Growth("The passage" if len(got.parts) == 1 else "Each of the passages",
                          [passage_of(p) for p in got.parts]))
    part = got.parts[0]
    here = passage_of(part)
    if len(got.parts) == 1:
        out += _of_part(things, part, here, kind)
    return out


def _of_part(things: Things, part: Part, here: dict, kind: str) -> list[Growth]:
    out, passage, urn = [], KINDS["passage"], part.urn
    if kind != "scan" and is_verse(part.passages[part.first[0]:part.last[0] + 1]):
        out.append(Growth("Its scansion", [{**here, "kind": "scan"}]))
    if kind != "clauses":
        its = sentences_at(things, urn, *part.quote.start, most=6)
        its = [s for s in its if tuple(s["from"]) < part.quote.end]
        out.append(Growth("Its sentence, taken apart" if len(its) == 1 else "Its sentences, taken apart", its))
    words, seen = [], set()
    for w in part.words:
        if w.level == 0 and w.read.key not in seen and things.app.lexicon.gloss(w.read.lemma):
            seen.add(w.read.key)
            words.append(w.read.lemma)
    out.append(Growth("The words you don’t have cards for", [KINDS["meaning"].of(w) for w in words[:2 * BRANCHES]]))
    n = max(1, sum(r[2] in ("l", "p") for r in part.passages[part.first[0]:part.last[0] + 1]))
    more = passage.longer(things, here, n)
    if more is not None:                                # what's after it, as long again
        rows = things.numbering(urn).passages
        seq, letter = part.quote.end
        k = things.index(urn, seq)
        start = (seq, letter) if letter < len(part.passages[part.last[0]][3]) else (rows[min(k + 1, len(rows) - 1)][0], 0)
        after = things.part(urn, start, tuple(more["to"]))
        out.append(Growth("What comes after it", [passage_of(after)] if after is not None else []))
    editions = things.helpers.editions(urn)
    out.append(Growth("Another edition beside it", [{**here, "kind": "editions",
                                                     "other": editions[0][0]}] if editions else []))
    out.append(Growth("Its page in a manuscript", [KINDS["page"].of(urn, m["manifest"], at=part.quote.start)
                                                   for m in catalogue.shared().of(urn)[:1]]))
    marked = [KINDS["highlight"].of(x) for x in things.app.notes.of(urn)
              if not x.lost and x.quote.start < part.quote.end and x.quote.end > part.quote.start]
    out.append(Growth("Your highlights in it", marked[:BRANCHES] if kind != "highlight" else []))
    out.append(Growth("The whole text", [{"kind": "text", "urn": urn}]))
    return out


def _text(things: Things, entry: dict, kind: str) -> list[Growth]:
    """What there is of a whole text."""
    if kind not in ("text", "goal"):
        return []
    urn = entry["of"]["urn"]
    if things.work(urn) is None:
        return []
    quotes = [KINDS["quote"].of(q) for q in things.app.quotes.all() if q.urn == urn]
    marked = [n for n in things.app.notes.all() if n.urn == urn]
    return [Growth("How much of it you know", [KINDS["stats"].of("known", urn)]),
            Growth("Its rare words", [KINDS["rare"].of(urn)]),
            Growth("Your highlights in it", [KINDS["highlights"].of(urn=urn)] if marked else []),
            Growth("The quotes you’ve saved from it", quotes[:BRANCHES]),
            Growth("The whole text", [{"kind": "text", "urn": urn}] if kind != "text" else [])]


def _manuscript(things: Things, entry: dict, kind: str) -> list[Growth]:
    """A cutout's page, a page's reading, and a reading's page."""
    of = entry["of"] if entry["kind"] == APP else {}
    if kind == "cutout":
        c = KINDS["cutout"].get(things, of)
        return [Growth("The page it’s from", [KINDS["page"].of(c.urn, c.manifest, c.canvas)])] if c is not None else []
    if kind == "page" and of.get("canvas"):
        its = KINDS["read"].of((of["urn"], of["manifest"], of["canvas"]))
        return [Growth("What you’ve read on it", [its] if KINDS["read"].shown(things, its) is not None else [])]
    return [Growth("The page", [KINDS["page"].of(of["urn"], of["manifest"], of["canvas"])])] if kind == "read" else []


def _found(things: Things, entry: dict, kind: str) -> list[Growth]:
    """Each place that a search or an example is at, and each highlight of a colour."""
    if kind == "highlights":
        its = KINDS["highlights"]._these(things, entry["of"])
        return [Growth("Each by itself", [KINDS["highlight"].of(n) for n in its[:2 * BRANCHES]])]
    if kind not in ("search", "examples"):
        return []
    shown = KINDS[kind].shown(things, entry["of"])
    out = []
    for link in (r.link for b in shown.blocks for r in b.runs if r.link is not None and r.link.kind == "text"):
        span = things.span(link.target, link.part)
        part = things.part(link.target, *span) if span is not None else None
        if part is not None:
            out.append(passage_of(part))
    return [Growth("The places, each by itself", out[:BRANCHES])]


# ---------------------------------------------------------------- grammar, and what you've written

def _grammar(things: Things, entry: dict, kind: str) -> list[Growth]:
    """What there is of a section of a grammar."""
    if kind == "counterpart":
        rule = KINDS["counterpart"].rule(entry["of"])
        here = [b for b in BOOKS if links.opened(things.app.dir, b) is not None]
        return [Growth("Each grammar’s section", [KINDS["section"].of(b, rule.ref(b).partition("-")[0]) for b in here])]
    if kind != "section":
        return []
    of = entry["of"]
    book = links.opened(things.app.dir, of["book"]) if of["book"] in BOOKS else None
    ord_ = book.resolve(of["n"]) if book is not None else None
    if ord_ is None:
        return []
    out = []
    if things.app.library.available:
        out.append(Growth("Examples from your texts", [KINDS["examples"].of(s) for s in book.searches(ord_)[:3]]))
    shown = KINDS["section"].shown(things, of)
    named = dict.fromkeys(r.link.part for b in shown.blocks for r in b.runs if r.link is not None and r.link.kind == "section")
    out.append(Growth("The sections it refers to", [KINDS["section"].of(of["book"], n) for n in named
                                                    if book.resolve(n) is not None and n != of["n"]][:BRANCHES]))
    if studies_both(things):
        other = BOOKS[greek_and_latin.OTHER_BOOK[of["book"]]][1]
        out.append(Growth(f"The same rule in {LANG_NAMES[other]}", [KINDS["counterpart"].of(r) for r in
                                                                  greek_and_latin.rules_of(of["book"], of["n"])[:2]]))
    after = book.blocks([ord_ + 1])
    out.append(Growth("The section after it", [KINDS["section"].of(of["book"], after[0][1])] if after and after[0][1] else []))
    return out


def _written(things: Things, entry: dict, kind: str) -> list[Growth]:
    """What a note, a quick text or a sentence of yours has in it: the passages and sections it names, and its words."""
    if kind not in (NOTE, TEXT, "written"):
        return []
    named: list[dict] = []
    for link in _links(parse(entry["text"], things.find)):
        its = None
        if link.kind == "text":
            span = things.span(link.target, link.part)
            part = things.part(link.target, *span) if span is not None else None
            its = passage_of(part) if part is not None else None
        elif link.kind == "section" and link.target in BOOKS:
            its = KINDS["section"].of(link.target, link.part)
        if its is not None and its not in named:
            named.append(its)
    words, _ = words_of(things, [entry])
    new = [w.lemma for w in words.values() if things.app.lexicon.gloss(w.lemma)]
    return [Growth("The passages and sections it names", named[:BRANCHES]),
            Growth("Its Greek and Latin words", [KINDS["meaning"].of(w) for w in new[:2 * BRANCHES]])]


def _links(blocks: list[Block]) -> list[Link]:
    return [r.link for b in blocks for r in [*b.runs,
                                             *(r for row in b.rows for cell in row for r in cell)] if r.link is not None]
