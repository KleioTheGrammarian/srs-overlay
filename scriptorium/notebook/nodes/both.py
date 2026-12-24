"""Nodes of what Greek and Latin have to do with each other: a word of each that go together, and the same rule in both
grammars."""
from __future__ import annotations

from scriptorium.grammar import links
from scriptorium.notebook.markdown import BOLD, Block, Link
from scriptorium.notebook.nodes.base import (Gives, Offer, Option, Shown, Source, Things, bold, head, para, run, short, text)
from scriptorium.notebook.nodes.learning import BOOKS, Section
from scriptorium.notebook.nodes.words import looked_up
from scriptorium.texts import greek_and_latin
from scriptorium.texts.across import FROM_GREEK, FROM_LATIN, SIDES, Across, evidence, meaning
from scriptorium.texts.across import Link as Pair

CHOICES = 15                                            # other words for one, in the menu
LONGEST = 420                                           # letters of a grammar's section


def across_of(things: Things) -> Across | None:
    """The dictionaries between Greek and Latin, if they're here."""
    its = next(iter(getattr(things.app.lexicon, "across", {}).values()), None)
    return its.across if its is not None and its.available else None


def studies_both(things: Things) -> bool:
    """Whether somebody learns both languages, so that one is worth bringing up beside the other."""
    return across_of(things) is not None and set(SIDES) <= set(things.app.store.languages())


class PairNode(Source):
    """A Greek and a Latin word that go together, and how that's known."""
    kind, name = "across", "Greek ↔ Latin"
    about = "The word in the other language"
    known_as = "greek latin pair translation equivalent"
    what = "Which word? Greek, Beta Code or Latin"
    nothing = "Type a Greek or a Latin word."
    size = (380.0, 200.0)

    @staticmethod
    def of(greek: str, latin: str) -> dict:
        """What a node says that is of these two."""
        return {"kind": "across", "greek": greek, "latin": latin}

    @staticmethod
    def _link(across: Across, greek: str, latin: str) -> Pair | None:
        word = across.word(greek)
        its = across.links(word, unsure=True) if word is not None and word.head == greek else []
        return next((x for x in its if x.word.head == latin), None)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        greek, latin, across = text(of, "greek"), text(of, "latin"), across_of(things)
        if across is None:
            return None
        words = [across.word(w) for w in (greek, latin)]
        link = self._link(across, greek, latin)
        alike = next((x.why for x in greek_and_latin.lookalikes() if (x.greek, x.latin) == (greek, latin)), "")
        if None in words or link is None and not alike:
            return None
        said = [words[0].gloss, (meaning(link) if link is not None else "") or words[1].gloss]
        columns = [[Block("para", 0, [bold(w)]), para(short(gloss, 120)), para(things.level_run(things.level(w)), gap=False)]
                   for w, gloss in zip((greek, latin), said)]
        blocks = [Block("beside", 0, columns=columns)]
        if link is not None:
            how = evidence(words[0], link)
            blocks.append(para(run(how[:1].upper() + how[1:] + "." if how else "Of like meaning: only a guess, from the English.",
                                   look="dim")))
            for c in greek_and_latin.changes(greek, latin) if link.how & FROM_GREEK and not link.how & FROM_LATIN else ():
                blocks.append(para(run(f"{c.greek} → {c.latin}", BOLD), run(f"  {c.why}" if c.why else "", look="muted"),
                                   gap=False))
        if alike:
            blocks.append(para(run("They look related, and aren’t: ", BOLD), run(alike, look="dim")))
        return Shown(f"{greek} and {latin}", blocks, opens=("entry", greek, SIDES[words[0].lang].dictionary))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "greek"), text(of, "latin")])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        across, out = across_of(things), []
        for mine, other in (("greek", "latin"), ("latin", "greek")) if across is not None else ():
            word = across.word(of[mine])
            for x in across.links(word)[:CHOICES] if word is not None else ():
                out.append(Option(f"{x.word.head}  {short(x.word.gloss, 40)}", {**of, other: x.word.head},
                                  x.word.head == of[other],
                                  f"Another {SIDES[word.lang].name} word for {of[mine]}"))
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source. The words for one come with the usual first."""
        across, out = across_of(things), []
        for word in map(across.word, looked_up(things, text, 6)) if across is not None else ():
            for x in across.links(word)[:CHOICES] if word is not None else ():
                pair = {SIDES[x.word.lang].other: word.head, word.lang: word.head, x.word.lang: x.word.head}
                its = Offer(self.of(*(pair[lang] for lang in SIDES)), f"{word.head} and {x.word.head}",
                            f"{short(meaning(x) or x.word.gloss, 40)} · {evidence(word, x)}")
                if its not in out:
                    out.append(its)
        return out[:most]


class CounterpartNode(Source):
    """The same rule in both languages: where each grammar has it, how it begins there, and how the two compare."""
    kind, name = "counterpart", "Greek vs Latin"
    about = "The same rule in both"
    known_as = "greek and latin counterpart compare"
    what = "Which rule? Words to look for, or a section’s number"
    nothing = "There’s no rule here with those words."
    size = (560.0, 300.0)

    @staticmethod
    def of(rule: greek_and_latin.Rule) -> dict:
        """What a node says that is of this rule."""
        return {"kind": "counterpart", "rule": rule.name}

    @staticmethod
    def rule(of: dict) -> greek_and_latin.Rule | None:
        """The rule that one is of."""
        name = text(of, "rule")
        return next((r for r in greek_and_latin.rules() if r.name == name), None)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        rule = self.rule(of)
        if rule is None:
            return None
        columns = [self._column(things, rule, book) for book in BOOKS]
        return Shown(rule.name, [head(rule.name, 3), *([para(run(rule.note, look="dim"))] if rule.note else []),
                                 Block("beside", 0, columns=columns)],
                     opens=("section", next(iter(BOOKS.values()))[1], rule.smyth.partition("-")[0]))

    @staticmethod
    def _column(things: Things, rule: greek_and_latin.Rule, name: str) -> list[Block]:
        """One grammar's: a link to it, and its beginning."""
        first, book = rule.ref(name).partition("-")[0], links.opened(things.app.dir, name)
        out = [Block("para", 0, [run(f"{BOOKS[name][0]} {rule.label(name)}", BOLD, link=Link("section", name, first))])]
        ord_ = book.resolve(first) if book is not None else None
        if ord_ is None:
            return [*out, para(run("This grammar isn’t set up yet.", look="muted"))]
        used = 0
        for _, _, blocks in book.blocks([ord_]):
            for kind, data in blocks:
                if kind == "t":
                    continue
                runs = [Section._run(r, name) for r in data]
                out.append(para(*runs))
                used += sum(len(r.text) for r in runs)
                if used > LONGEST:
                    return [*out, para(run("…", look="muted"), gap=False)]
        return out

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        rule = self.rule(of)
        return Gives(sections=[(book, rule.ref(book).partition("-")[0]) for book in BOOKS] if rule is not None else [])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source. With nothing typed, all of them, in Smyth's order."""
        typed = text.strip(" §").casefold()
        its = [r for r in greek_and_latin.rules() if any(r.holds(b, typed) for b in BOOKS)
               or typed in f"{r.name} {r.note}".casefold()]
        its.sort(key=lambda r: bool(typed) and typed not in r.name.casefold())
        return [Offer(self.of(r), r.name,
                      " · ".join(f"{BOOKS[b][0]} {r.label(b)}" for b in BOOKS)) for r in its[:most if typed else 200]]


PAIR, COUNTERPART = PairNode(), CounterpartNode()
