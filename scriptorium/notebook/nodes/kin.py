"""Nodes of a word among others: its principal parts, its family, who uses it and how, one you mix up with another, and
words of like meaning."""
from __future__ import annotations

from difflib import SequenceMatcher

from scriptorium.core.mixups import ALIKE, alike, mixups
from scriptorium.core.vocab import card_level, parse_unit
from scriptorium.lang.languages import LANGUAGES, bare, lang_of, match_key
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Run
from scriptorium.notebook.nodes.base import Gives, Offer, Option, Shown, Source, Things, bold, para, run, short, table, text
from scriptorium.notebook.nodes.words import CardNode, Entry, looked_up
from scriptorium.texts.families import PREFIXES, Family, families
from scriptorium.texts.meanings import Meanings
from scriptorium.texts.principal_parts import named_parts
from scriptorium.texts.word_profile import PER, profile

LISTED = 8                                              # words of a list that are shown at first
LATIN_PARTS = (("Present", ("v1spia---", "v1spip---")), ("Infinitive", ("v--pna---", "v--pnp---")),
               ("Perfect", ("v1sria---", "v1srip---")), ("Supine", ("v-s-u-na-",)))
MOST_LIKE = 24                                          # words in a node of like meaning


def word_line(things: Things, word: str, before: str = "", after: str = "") -> Block:
    """A line for a word: a dot in the colour of how well it's known, the word, and what it means."""
    dot = things.level_run(things.level(word))
    gloss = short(things.app.lexicon.gloss(word), 64)
    b = para(run("● ", look=dot.look), *([run(before, look="muted")] if before else []), bold(word),
             run(f"  {gloss}{after}", look="dim"), gap=False)
    b.sense = word
    return b


def headwords_of(things: Things, typed: str, most: int) -> list[str]:
    """The headwords that what's typed can be, each once: amō and ămo are one word."""
    return list({match_key(w): w for w in reversed(looked_up(things, typed, 2 * most))}.values())[::-1][:most]


def left_out(of: dict) -> list[str]:
    """The words that a node is to leave out."""
    its = of.get("without")
    return [w for w in its if isinstance(w, str)] if isinstance(its, list) else []


def leaving_out(of: dict, block: Block) -> list[Option]:
    """The line of the menu that has a node leave out the word that was clicked."""
    return [Option(f"Leave “{block.sense}” out", {**of, "without": [*left_out(of),
                                                                    block.sense][-200:]})] if block.sense else []


def all_back(of: dict) -> list[Option]:
    """And the one that brings back what's been left out."""
    return [Option("Bring back what’s left out", {k: v for k, v in of.items() if k != "without"})] if left_out(of) else []


def _latin_parts(things: Things, verb: str) -> list[tuple[str, str]]:
    """A Latin verb's principal parts, from its forms."""
    forms = things.app.forms
    p = forms.paradigm("la", verb, "VERB") if forms.available("la") else None
    if p is None or p.pos != "v":
        return []
    out = [(name, next((f for t in tags if (f := p.form(t))), "")) for name, tags in LATIN_PARTS]
    if " " in out[2][1]:                                # (secūtus sum: there's no other part)
        del out[3]
    return [(name, form) for name, form in out if form]


PARTS_OF = {"grc": lambda things, verb: named_parts(verb), "la": _latin_parts}


class Parts(Source):
    """A verb's principal parts."""
    kind, name = "parts", "Principal parts"
    about = "Of a verb"
    known_as = "verb"
    what = "Which verb? Greek, Beta Code or Latin"
    size = (280.0, 220.0)

    @staticmethod
    def of(verb: str) -> dict:
        """What a node says that is of this verb's."""
        return {"kind": "parts", "head": verb}

    @staticmethod
    def _parts(things: Things, verb: str) -> list[tuple[str, str]]:
        its = PARTS_OF.get(lang_of(verb))
        return its(things, verb) if its is not None else []

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        verb = text(of, "head")
        its = self._parts(things, verb)
        if not its:
            return None
        rows = [[[run("")], [run(verb)]]] + [[[run(name, look="muted")], [run(form)]] for name, form in its]
        level = things.level_run(things.level(verb))
        return Shown("", [table(rows), para(run(short(things.app.lexicon.gloss(verb), 80), look="dim")),
                          para(level, gap=False)],
                     opens=("entry", verb, None))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "head")])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out = []
        for word in headwords_of(things, text, 30):
            its = self._parts(things, word)
            if its:
                out.append(Offer(self.of(word), word, ", ".join(form for _, form in its[1:])))
        return out[:most]


class FamilyNode(Source):
    """What a word comes from, what's made from it, and its English relatives."""
    kind, name = "family", "Word family"
    about = "Related words"
    known_as = "root etymology"
    what = Entry.what
    size = (360.0, 320.0)

    @staticmethod
    def of(word: str) -> dict:
        """What a node says that is of this word's."""
        return {"kind": "family", "head": word}

    @staticmethod
    def lists(found: Family) -> list[tuple[str, list[tuple[str, str]]]]:
        """Its relatives by what they are to it: [(what the list is called, [(what's said before one, the word)])]."""
        akin = [("", o.word) for o in found.origins if o.kind == "akin"]
        out = [("Comes from", [("", o.word) for o in found.origins if o.kind == "word"] +
                [("which is from ", w) for w in found.further]),
               ("Made from it", [("", w) for w in found.made]), ("Of the same root", akin + [("", w) for w in found.akin])]
        out += [(f"Others that go back to {top}", [("", w) for w in words]) for top, words in found.others]
        return [(title, words) for title, words in out if words]

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "head"), *self.words(of)])

    def words(self, of: dict) -> list[str]:
        """The words it shows, for putting them on the graph as branches."""
        found, without = families(lang_of(text(of, "head"))).of(text(of, "head")), left_out(of)
        whole = of.get("all") is True
        return [w for _, words in self.lists(found) for _,
                w in [x for x in words if x[1] not in without][:None if whole else LISTED]]

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        word, without, whole = text(of, "head"), left_out(of), of.get("all") is True
        if lang_of(word) not in LANGUAGES:
            return None
        found = families(lang_of(word)).of(word)
        if not found:
            return None
        blocks, said = [], []
        for title, words in self.lists(found):
            its = [x for x in words if x[1] not in without]
            if not its:
                continue
            blocks.append(para(run(title, BOLD, "muted")))
            blocks += [word_line(things, w, before) for before, w in (its if whole else its[:LISTED])]
            if len(its) > LISTED and not whole:
                blocks.append(para(run(f"and {len(its) - LISTED} more", look="muted"), gap=False))
        prefixes = [o.word for o in found.origins if o.kind == "prefix"]
        if prefixes:
            blocks.insert(0, para(run("With ", look="muted"), run(", ".join(prefixes)),
                                  run("  " + "; ".join(PREFIXES.get(p, "") for p in prefixes), look="dim")))
        for _, words in found.english:
            said += [e for e in words.split("akin:")[0].strip("; ").split(", ") if e and e not in said]
        if said and "English" not in without:
            blocks += [para(run("English relatives", BOLD, "muted")), para(", ".join(said), gap=False)]
            blocks[-1].sense = "English"
        return Shown(word, [para(run(short(things.app.lexicon.gloss(word), 80), look="dim")), *blocks], opens=("entry",
                                                                                                               word, None))

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        whole = of.get("all") is True
        return [Option("Show all of them", {**of, "all": not whole}, whole), *all_back(of)]

    def options_at(self, things: Things, of: dict, block: Block) -> list[Option]:
        """See Source."""
        return leaving_out(of, block)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out = []
        for word in headwords_of(things, text, 30):
            its = [w for _, words in self.lists(families(lang_of(word)).of(word)) for _, w in words]
            if its:
                out.append(Offer(self.of(word), word, ", ".join(its[:8])))
        return out[:most]


class ProfileNode(Source):
    """Which of your texts use a word most, in which forms, and with which others."""
    kind, name = "profile", "Usage"
    about = "Who uses it, and how"
    known_as = "word profile authors frequency"
    what = Entry.what
    size = (400.0, 380.0)
    waits = "Going through your texts…"
    PARTS = {"uses": "Who uses it", "forms": "In which forms", "beside": "With which words"}

    @staticmethod
    def of(word: str) -> dict:
        """What a node says that is of this word's."""
        return {"kind": "profile", "head": word}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        word, lib = text(of, "head"), things.app.library
        lang, key = lang_of(word), match_key(word)
        if lang not in LANGUAGES:
            return None
        parsed = things.app.vocab.parsed(lang)
        its = things.helpers.later(("profile", key), (lib.stamp, parsed),
                                   lambda: lambda stop, path=lib.path: profile(path, key, parsed, stop))
        if its is None:
            return None
        parts = [p for p in self.PARTS if not isinstance(of.get("only"), str) or of["only"] == p]
        opens = ("profile", word, key)
        if not its.times:
            return Shown(word, [para(run("It isn’t in any of your texts.", ITALIC, "muted"))], opens=opens)
        each = f"{its.rate:.1f}" if its.rate < 10 else f"{its.rate:.0f}"
        blocks = [para(run(f"{its.times:,} times in {len(its.uses)} of your {its.texts} texts: about {each} in {PER:,} words",
                           look="muted"))]
        if "uses" in parts:
            rows = [[[run("Who uses it")], [run("Times")], [run(f"In {PER:,}")]]]
            for u in its.uses[:8]:
                work = things.work(u.urn)
                rows.append([[run(things.called(work) if work is not None else u.urn)], [run(f"{u.times:,}")],
                             [run(f"{u.rate:.1f}" if u.rate < 10 else f"{u.rate:.0f}")]])
            blocks.append(table(rows, ["left", "right", "right"]))
        if "forms" in parts and its.forms:
            rows = [[[run("In which forms")], [run("")], [run("Times")]]]
            rows += [[[run(f.said, look="dim")], [run(f.spelt[0][0] if f.spelt else "")], [run(f"{f.times:,}")]]
                     for f in its.forms[:8]]
            blocks.append(table(rows, ["left", "left", "right"]))
        if "beside" in parts and its.beside:
            blocks.append(para(run("With which words  ", BOLD, "muted"), run(", ".join(b.lemma for b in its.beside[:14]))))
        return Shown(word, blocks, opens=opens)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "head")])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        every, now = {k: v for k, v in of.items() if k != "only"}, of.get("only")
        return [Option("All of it", every, not now, "What it shows")] + \
            [Option(name, {**every, "only": key}, now == key, "What it shows") for key, name in self.PARTS.items()]

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        return [Offer(self.of(w), w, short(things.app.lexicon.gloss(w), 80)) for w in headwords_of(things, text, most)]


class Mixups(Source):
    """Two words of your cards that are easily taken for each other, and what tells them apart."""
    kind, name = "mixup", "Lookalikes"
    about = "Words you confuse, and how to tell them apart"
    known_as = "words you mix up confuse"
    what = "Which word of your cards?"
    nothing = "There are no cards that look alike yet."
    size = (420.0, 210.0)

    @staticmethod
    def of(a, b) -> dict:
        """What a node says that is of these two cards."""
        its = [{k: v for k, v in CardNode.of(c).items() if k != "kind"} for c in (a, b)]
        return {"kind": "mixup", "a": its[0], "b": its[1]}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        cards = [CardNode.get(things, of[k]) for k in ("a", "b")]
        if None in cards:
            return None
        fronts = [c.front.strip().split("\n")[0] for c in cards]
        things.app.vocab.refresh()
        units = [parse_unit(things.app.vocab.unit_of(c.id) or "L:") for c in cards]
        words = [its_word(front, form or bare(key)) for front, (key, form) in zip(fronts, units)]
        looks = all(words) and alike(*(bare(w) for w in words)) >= ALIKE
        columns, back = [], things.paint.get("yellow", "")
        for n, c in enumerate(cards):
            s = c.sched
            level = things.level_run(card_level(s.state, s.interval, s.difficulty, s.lapses))
            at = fronts[n].find(words[n]) if looks else -1
            its = [bold(fronts[n])] if at < 0 else [bold(fronts[n][:at]), *differing(words[n], words[1 - n], back),
                                                    bold(fronts[n][at + len(words[n]):])]
            columns.append([Block("para", 0, [r for r in its if r.text]),
                            *(para(line, gap=not k) for k, line in enumerate(c.back.strip().split("\n")[:6])),
                            para(level, gap=False)])
        slips = sum(c.sched.lapses for c in cards)
        blocks = [Block("beside", 0, columns=columns)]
        if not looks:
            blocks.append(para(run("They mean nearly the same.", look="muted")))
        if slips:
            blocks.append(para(run(f"You’ve forgotten one or the other {slips} time{'s' * (slips != 1)}.", look="muted")))
        return Shown("Not to be mixed up", blocks, opens=("card", cards[0].id))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        cards = [CardNode.get(things, of[k]) for k in ("a", "b")]
        return Gives(cards=[c.id for c in cards if c is not None])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source. With nothing typed, those among the cards you've forgotten most."""
        store, vocab, out, seen = things.app.store, things.app.vocab, [], set()
        vocab.refresh()
        ids = [c.id for c in store.search(text.strip())[:12]] if text.strip() else \
            [r[0] for r in store.q("SELECT id FROM cards WHERE lapses > 0 ORDER BY lapses DESC LIMIT 20")]
        for i in ids:
            card = store.get(i)
            for m in mixups(vocab, i):
                if frozenset((i, m.card_id)) not in seen and len(out) < most:
                    seen.add(frozenset((i, m.card_id)))
                    other = store.get(m.card_id)
                    out.append(Offer(self.of(card, other), f"{short(card.front, 30)} and {short(m.front, 30)}",
                                     f"They look alike: {short(card.back, 34)}; {short(m.back, 34)}" if m.looks else
                                     f"They mean nearly the same: {short(m.back, 60)}"))
        return out


def its_word(front: str, letters: str) -> str:
    """The word that a card is of, as it's written on its front."""
    return next((w for w in (x.strip(",.;:()") for x in front.split()) if bare(w) == letters), "")


def differing(word: str, other: str, back: str) -> list[Run]:
    """A word, with the letters that the other hasn't got in a colour."""
    letters, theirs = [bare(c) or c for c in word], [bare(c) or c for c in other]
    same = [False] * len(word)
    for a, _, n in SequenceMatcher(None, letters, theirs, autojunk=False).get_matching_blocks():
        same[a:a + n] = [True] * n
    out: list[Run] = []
    for c, s in zip(word, same):
        if out and (out[-1].back == "") == s:
            out[-1].text += c
        else:
            out.append(run(c, BOLD, back="" if s else back))
    return out


class LikeNode(Source):
    """Words that mean nearly the same, side by side with what the dictionary says of each. Which they are is yours to say:
    what's offered is only what the dictionaries' English has in common."""
    kind, name = "like", "Synonyms"
    about = "Words of similar meaning"
    known_as = "words of like meaning similar"
    what = "Which word? Or several, with commas between them"
    size = (440.0, 280.0)
    waits = "Going through the dictionary…"

    @staticmethod
    def of(words: list[str]) -> dict:
        """What a node says that is of these."""
        return {"kind": "like", "words": words[:MOST_LIKE]}

    @staticmethod
    def _meanings(things: Things, lang: str) -> Meanings:
        path = things.app.lexicon.part(lang).path
        return things.helpers.later(("meanings", lang), path, lambda: lambda stop: Meanings(path, lang))

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        words, lex = of["words"], things.app.lexicon
        if not isinstance(words, list) or not words or len(words) > MOST_LIKE or not all(isinstance(w, str) for w in words):
            raise ValueError("words")
        keep = {}
        if of.get("fill") is True:                      # (only a word was said, and not which are like it)
            words = [words[0], *(x.word for x in self._like(things, words[0], 5))]
            keep = {"words": words, "fill": False}
        its = [(w, lex.gloss(w)) for w in words if w not in left_out(of)]
        if not any(g for _, g in its):
            return None
        found = self._meanings(things, lang_of(words[0]))
        rows = [[[run("")], [run("Word")], [run("Meaning")], [run("Texts")]]]
        for w, gloss in its:
            rows.append([[run("●", look=things.level_run(things.level(w)).look)], [run(w)],
                         [run(short(gloss, 110), look="dim")],
                         [run(f"{found.texts.get(match_key(w), 0):,}", look="muted")]])
        t = table(rows, ["left", "left", "left", "right"])
        t.sense = "words"
        return Shown("", [t, para(run("How many of the catalogue’s texts have each, and in what colour you know it",
                                      look="muted"))],
                     opens=("entry", words[0], None), keep=keep)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[w for w in of["words"] if isinstance(w, str) and w not in left_out(of)][:MOST_LIKE])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        now = [w for w in of["words"] if w not in left_out(of)]
        out = [Option(w, {**of, "words": [x for x in now if x != w]}, True, "Words") for w in now if len(now) > 1]
        for x in self._like(things, now[0], MOST_LIKE) if now else ():
            if x.word not in now and len(now) < MOST_LIKE:
                out.append(Option(x.word, {**of, "words": [*now, x.word]}, False, "Words"))
        return out[:40]

    def options_at(self, things: Things, of: dict, block: Block) -> list[Option]:
        """See Source."""
        return leaving_out(of, block)

    def _like(self, things: Things, word: str, most: int) -> list:
        lang, forms = lang_of(word), things.app.forms

        def same_kind(a: str, b: str) -> bool:
            if not forms.available(lang):
                return True
            its, theirs = forms.letters(lang, a), forms.letters(lang, b)
            return bool(its & theirs) or not theirs or not its
        return self._meanings(things, lang).like(word, most, same_kind)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        picked = [h[0] for w in text.replace("\n", ",").split(",") if w.strip() and (h := looked_up(things, w, 1))]
        if len(picked) > 1:
            return [Offer(self.of(picked), " · ".join(picked), "These, one under another")]
        out = []
        for word in headwords_of(things, text, 5):
            its = [x.word for x in self._like(things, word, 9)]
            if its:
                out.append(Offer(self.of([word, *its[:5]]), " · ".join([word, *its[:5]]),
                                 "As the dictionaries’ English has it: leave out what doesn’t belong, or put in others"))
        return out[:most]


SOURCES = [Parts(), FamilyNode(), ProfileNode(), Mixups(), LikeNode()]
