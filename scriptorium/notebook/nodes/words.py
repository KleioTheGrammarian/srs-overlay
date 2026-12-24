"""Nodes about words: a dictionary entry, a short meaning, a card, a list of words, a table of forms, and who a name is."""
from __future__ import annotations

import re
import time

from scriptorium.core.scheduler import DAY
from scriptorium.core.vocab import card_level
from scriptorium.forms.words import same_word
from scriptorium.lang.greek import beta_to_unicode
from scriptorium.lang.languages import LANGUAGES, lang_of, match_key
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Run
from scriptorium.notebook.nodes.base import (Gives, Offer, Option, Shown, Source, Things, head, number, para, run, short,
                                             table,
                                             text)
from scriptorium.notebook.words import headwords
from scriptorium.texts.names import who

LONGEST = 5000                                          # letters: of a longer entry only its beginning is shown
MOST_WORDS = 300                                        # in a list
# how a dictionary's styles are written here: (style, look)
STYLES = {"h": (BOLD, ""), "f": ("", "muted"), "g": ("", ""), "tr": (ITALIC, ""), "b": ("", "muted"), "n": (BOLD, ""),
          "la": (ITALIC, ""), "lab": (BOLD, ""), "lh": (BOLD, ""), "gb": (BOLD, "")}
SENSE = re.compile(r"^\s*(?:[A-Z]|[IVX]+|\d+|[a-z]|\(?[a-zα-ω]\)?)\.?\s*$")


def names_of(lex) -> dict[str, str]:
    """{short name: name} of every dictionary, with those from one language to the other."""
    return getattr(lex, "names", None) or lex.DICTS


def looked_up(things: Things, typed: str, most: int) -> list[str]:
    """The headwords that a word can be, and those that begin with it. Beta Code is Greek where there's no such Latin word."""
    typed = typed.strip()
    if not typed:
        return []
    lex, out = things.app.lexicon, []
    for word in dict.fromkeys((typed, beta_to_unicode(typed) if typed.isascii() else typed)):
        if lex.available_for(lang_of(word)) if hasattr(lex, "available_for") else lex.available:
            its = [e["head"] for e in lex.entries(word) if match_key(e["head"]) == match_key(word)]
            its += [h for h in headwords(lex, word) if lex.gloss(h)] + lex.search(word, most)
            out += its
    return list(dict.fromkeys(out))[:most]


class Entry(Source):
    """A dictionary's entry, or one sense of it."""
    kind, name = "entry", "Dictionary entry"
    about = "All of it, or one sense"
    known_as = "lsj lewis definition"
    what = "Which word? Greek, Beta Code or Latin"
    size = (380.0, 300.0)

    @staticmethod
    def of(entry: dict) -> dict:
        """What a node says that is of this one (as Dictionaries.entries() has it)."""
        return {"kind": "entry", "dict": entry["dict"], "head": entry["head"], "gloss": (entry["gloss"] or "")[:60]}

    @staticmethod
    def senses(runs: list) -> list[tuple[str, list]]:
        """An entry cut where its senses begin: [(what one is called, "" for what's before the first; its runs)]."""
        out: list[tuple[str, list]] = [("", [])]
        for words, style, *_ in runs:
            if style == "n" and SENSE.match(words):
                if out[-1][0] and not any(w.strip() for w, *_ in out[-1][1][1:]):      # "I. 1." is where one begins
                    out[-1] = (f"{out[-1][0]} {words.strip()}", [*out[-1][1], [words, style]])
                    continue
                out.append((words.strip(), []))
            out[-1][1].append([words, style])
        return out

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        name, word, gloss, lex = text(of, "dict"), text(of, "head"), text(of, "gloss", ""), things.app.lexicon
        its = [e for e in lex.entries(word, name) if e["head"] == word] if name in names_of(lex) else []
        if not its:
            return None
        entry = next((e for e in its if (e["gloss"] or "").startswith(gloss)), its[0])
        senses, only = self.senses(lex.runs(entry["id"])), of.get("sense")
        if isinstance(only, str) and only:
            its = [s for s in senses if s[0] == only]
            senses = [("", [[entry["head"], "h"]]), *its[:1]] if its else senses
        blocks, used = [], 0
        for n, (label, runs) in enumerate(senses):
            made = [self._run(words, style, name) for words, style in runs]
            while made and not made[0].text.strip():
                del made[0]
            if made:
                made[0].text = made[0].text.lstrip()
                blocks.append(Block("para", n, made, gap=True, sense=label))
            used += sum(len(r.text) for r in made)
            if used > LONGEST and n + 1 < len(senses):
                blocks.append(para(run("… The rest is in the dictionary.", ITALIC, "muted")))
                break
        return Shown(f"{entry['head']} · {names_of(lex)[name]}", blocks, opens=("entry", entry["head"], name))

    @staticmethod
    def _run(words: str, style: str, name: str) -> Run:
        its, look = STYLES.get(style, ("", "dim"))
        return run(re.sub(r"\s+", " ", words), its, look)

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        lex, its = things.app.lexicon, self.shown(things, {k: v for k, v in of.items() if k != "sense"})
        out = []
        if its is not None:
            entry = next(e for e in lex.entries(of["head"], of["dict"]) if e["head"] == of["head"])
            senses = [s for s in self.senses(lex.runs(entry["id"])) if s[0]]
            now = of.get("sense") or ""
            whole = {k: v for k, v in of.items() if k != "sense"}
            if len(senses) > 1 or now:
                out.append(Option("All of it", whole, not now, "Which sense"))
                seen = set()
                for label, runs in senses:
                    if label not in seen and len(seen) < 40:
                        seen.add(label)
                        said = short("".join(w for w, *_ in runs[label.count(" ") + 1:]), 50)
                        out.append(Option(f"{label}  {said}", {**whole, "sense": label}, now == label, "Which sense"))
        for d, name in lex.DICTS.items():
            other = next((e for e in lex.entries(of["head"], d) if match_key(e["head"]) == match_key(of["head"])), None) \
                if d in lex.of(of["head"]).DICTS else None
            if other is not None:
                out.append(Option(name, self.of(other), d == of["dict"], "Dictionary"))
        return out

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "head")])

    def options_at(self, things: Things, of: dict, block: Block) -> list[Option]:
        """See Source."""
        return [Option(f"Only this sense, {block.sense}",
                       {**of, "sense": block.sense})] if block.sense and not of.get("sense") \
            else []

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        lex, out = things.app.lexicon, []
        for word in looked_up(things, text, 20):
            for e in lex.entries(word):
                if e["head"] == word:
                    out.append(Offer(self.of(e), word, f"{lex.DICTS[e['dict']]} · {short(e['gloss'] or '', 60)}"))
        return out[:most]


class Meaning(Source):
    """A word and what it means, in short."""
    kind, name = "meaning", "Word"
    about = "Meaning, and how well you know it"
    known_as = "short meaning gloss vocabulary"
    what = Entry.what
    size = (210.0, 110.0)

    @staticmethod
    def of(word: str) -> dict:
        """What a node says that is of this headword."""
        return {"kind": "meaning", "head": word}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        word = text(of, "head")
        gloss = things.app.lexicon.gloss(word)
        if not gloss:
            return None
        return Shown("", [head(word), para(gloss), para(things.level_run(things.level(word)), gap=False)],
                     opens=("entry", word, None))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "head")])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        return [Offer(self.of(w), w, short(things.app.lexicon.gloss(w), 80)) for w in looked_up(things, text, most)]


def when_due(card, now: float) -> str:
    """When a card comes up next, in words."""
    if card.off:
        return "turned off"
    if card.sched.state == "new":
        return "not studied yet"
    days = (card.sched.due - now) / DAY
    if days <= 0:
        return "due now"
    return "due today" if days < .5 else "due tomorrow" if days < 1.5 else f"due in {round(days)} days"


class CardNode(Source):
    """A card. It shows its front until it's clicked."""
    kind, name = "card", "Flashcard"
    about = "Click to turn it over"
    known_as = "card"
    size = (240.0, 140.0)

    @staticmethod
    def of(card) -> dict:
        """What a node says that is of this one."""
        return {"kind": "card", "id": card.id, "uid": card.uid, "front": card.front[:60]}

    @staticmethod
    def get(things: Things, of: dict):
        """The card it's of, or None. (Its number can be another's in another copy of your cards: its words tell.)"""
        store, uid, front = things.app.store, text(of, "uid", ""), text(of, "front")
        card = store.get(number(of, "id"))
        if card is None or not (card.uid == uid if uid else card.front.startswith(front)):
            r = store.q("SELECT id FROM cards WHERE uid = ? AND uid != ''", (uid,)).fetchone() if uid else None
            card = store.get(r[0]) if r is not None else next(
                (c for c in store.search(front) if c.front.startswith(front)), None) if front else None
        return card

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source. With `turned`, its back too."""
        card = self.get(things, of)
        if card is None:
            return None
        lines = card.front.strip().split("\n")
        blocks = [head(lines[0])] + [para(line, gap=False) for line in lines[1:]]
        if of.get("turned"):
            blocks += [Block("rule", 0), *(para(line, gap=not k) for k, line in enumerate(card.back.strip().split("\n")))]
        s = card.sched
        level = things.level_run(card_level(s.state, s.interval, s.difficulty, s.lapses))
        blocks.append(para(level, run(f"  ·  {when_due(card, time.time())}", look="muted")))
        return Shown("", blocks, opens=("card", card.id))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        card = self.get(things, of)
        return Gives(cards=[card.id] if card is not None else [])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        its = things.app.store.search(text.strip())[:most]
        return [Offer(self.of(c), short(c.front, 40), short(c.back, 80)) for c in its]


class WordList(Source):
    """A deck's words, or some you've picked."""
    kind, name = "words", "Word list"
    about = "A deck, or words you choose"
    known_as = "vocabulary deck"
    what = "Which deck? Or some words, with commas between them"
    nothing = "There are no decks yet."
    size = (340.0, 260.0)

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        app = things.app
        if "deck" in of:
            deck = text(of, "deck")
            ids = app.store.card_ids(deck)[:MOST_WORDS + 1] if deck else []
            cards = [c for c in map(app.store.get, ids) if c is not None]
            if not cards:
                return None
            rows = [(c.front.split("\n")[0], short(c.back, 60), card_level(c.sched.state, c.sched.interval, c.sched.difficulty,
                                                                          c.sched.lapses)) for c in cards]
            title, opens = deck.replace("::", " › "), ("deck", deck)
        else:
            its = of["words"]
            if not isinstance(its, list) or not its or not all(isinstance(w, str) and len(w) < 200 for w in its):
                raise ValueError("words")
            rows = [(w, short(app.lexicon.gloss(w), 60), things.level(w)) for w in its[:MOST_WORDS + 1]]
            title, opens = text(of, "title", "") or f"{len(its)} word{'s' * (len(its) != 1)}", ()
        dots = [things.level_run(n) for n in range(5)]
        its = table([[[run("")], [run("Word")], [run("Meaning")]]] +
                    [[[run("●", look=dots[level].look)], [run(word)], [run(meaning, look="dim")]]
                     for word, meaning, level in rows[:MOST_WORDS]])
        more = [para(run(f"… and more: only the first {MOST_WORDS} are shown.", ITALIC,
                         "muted"))] if len(rows) > MOST_WORDS else []
        return Shown(title, [its, *more], opens=opens)

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        if "deck" in of:
            return Gives(cards=things.app.store.card_ids(text(of, "deck"))[:MOST_WORDS] if of["deck"] else [])
        return Gives(words=[w for w in of["words"] if isinstance(w, str)][:MOST_WORDS])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want, out = text.casefold().split(), []
        picked = [h[0] for w in text.replace("\n", ",").split(",") if w.strip() and (h := looked_up(things, w, 1))]
        if picked and ("," in text or "\n" in text):
            out.append(Offer({"kind": "words", "words": picked[:MOST_WORDS]}, f"These {len(picked)} words",
                             ", ".join(picked)[:90]))
        counts = things.app.store.deck_counts(time.time())
        for deck in things.app.store.decks():
            if all(w in deck.casefold() for w in want):
                n = sum(c[2] for d, c in counts.items() if d == deck or d.startswith(deck + "::"))
                out.append(Offer({"kind": "words", "deck": deck}, deck.replace("::", " › "), f"{n:,} card{'s' * (n != 1)}"))
        return out[:most]


class FormsTable(Source):
    """A word's forms, as a grammar has them, with one of them lit up."""
    kind, name = "forms", "Forms table"
    about = "Its declension or conjugation"
    known_as = "paradigm declension conjugation"
    what = "Which word? A form of it is lit up"
    size = (360.0, 220.0)
    LIT = 2                                             # how many tables are shown if none is chosen

    @staticmethod
    def of(lang: str, lemma: str, pos: str = "", form: str = "") -> dict:
        """What a node says that is of this word's."""
        return {"kind": "forms", "lang": lang, "lemma": lemma, "pos": pos, "form": form}

    @staticmethod
    def _tables(things: Things, of: dict) -> tuple | None:
        """(its paradigm, its tables, which are shown, the cells that are the form)"""
        forms, lang, lemma = things.app.forms, text(of, "lang"), text(of, "lemma")
        if lang not in LANGUAGES or not forms.available(lang):
            return None
        pos, form = text(of, "pos", ""), text(of, "form", "")
        p = (forms.paradigm(lang, lemma, pos) if pos else None) or forms.paradigm(lang, lemma)
        if p is None:
            return None
        tables = p.tables()
        lit = forms.of(p, form) or forms.of(p, form, loose=True) if form else set()
        chosen = of.get("tables")
        if isinstance(chosen, list) and any(t.title in chosen for t in tables):
            here = [t for t in tables if t.title in chosen]
        else:
            here = [t for t in tables if lit & set(t.tags())][:1] or tables[:1 if p.pos == "v" else FormsTable.LIT]
        return p, tables, here, lit

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        its = self._tables(things, of)
        if its is None or not its[1]:
            return None
        p, _, here, lit = its
        blocks, back = [], things.paint.get("yellow", "")
        for t in here:
            rows = [[[run(t.title)], *([run(h)] for h in t.head)]]
            for name, cells in t.rows:
                rows.append([[run(name, look="dim")], *([run(p.form(c) if c else "–", BOLD if c in lit else "",
                                                             back=back if c in lit else "")] for c in cells)])
            blocks.append(table(rows))
        gloss = things.app.lexicon.gloss(p.lemma)
        blocks.insert(0, para(run(f"{p.kind[:1].upper()}{p.kind[1:]}", look="dim"),
                              run(f"  {short(gloss, 60)}" if gloss else "")))
        return Shown(p.lemma, blocks, opens=("entry", p.lemma, None))

    def gives(self, things: Things, of: dict) -> Gives:
        """See Source."""
        return Gives(words=[text(of, "lemma")])

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        its = self._tables(things, of)
        if its is None:
            return []
        _, tables, here, _ = its
        now, out = [t.title for t in here], []
        for t in tables[:60]:
            new = [x for x in now if x != t.title] if t.title in now else [*now, t.title]
            out.append(Option(t.title, {**of, "tables": new or now}, t.title in now, "Tables"))     # (the only one stays)
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out, typed = [], text.strip()
        for word in looked_up(things, typed, 6):
            lang = lang_of(word)
            if things.app.forms.available(lang) and (p := things.app.forms.paradigm(lang, word)) is not None:
                form = "" if same_word(typed, word) else typed
                out.append(Offer(self.of(lang, word, "", form if things.app.forms.of(p, form, True) else ""), word,
                                 f"{p.kind} · {short(things.app.lexicon.gloss(word), 60)}"))
        return out[:most]


class NameNode(Source):
    """Who or what a name is."""
    kind, name = "name", "Name"
    about = "A person or place"
    known_as = "person or place character"
    what = "Which name?"
    size = (280.0, 110.0)

    @staticmethod
    def of(name: str, form: str = "", urn: str = "", after: str = "") -> dict:
        """What a node says that is of this name; the last three tell where it stands, as some names are several people's."""
        return {"kind": "name", "name": name, "form": form, "urn": urn, "after": after[:40]}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        name, urn = text(of, "name"), text(of, "urn", "")
        said = who(name, things.app.lexicon, text(of, "form", ""), urn, text(of, "after", ""))
        if not said:
            return None
        blocks = [head(name), para(said)]
        work = things.work(urn) if urn else None
        if work is not None:
            blocks.append(para(run(f"In {things.called(work)}", look="muted"), gap=False))
        return Shown("", blocks, opens=("entry", name, None))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        typed, out = text.strip(), []
        if not typed:
            return out
        for name in dict.fromkeys((typed, *looked_up(things, typed, 30), *looked_up(things, typed.capitalize(), 30))):
            said = who(name, things.app.lexicon) if name[:1].isupper() else ""
            if said:
                out.append(Offer(self.of(name), name, short(said, 90)))
        return out[:most]


SOURCES = [Entry(), Meaning(), CardNode(), WordList(), FormsTable(), NameNode()]
