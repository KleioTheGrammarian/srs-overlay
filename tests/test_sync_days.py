"""Many days on two or three computers in step (core/sync.py): somebody adds, edits, answers, takes back and deletes
things on each, at random, and now and then a computer is in step or isn't for a while. At the end they must have the
same, and nothing may be lost: a book is kept beside them of what was done when, and what should be left of it.

Run with:  python -m unittest tests.test_sync_days -v
More days, or others:  python -m tests.test_sync_days 200 7 3   (from the 200th lot, 7 of them, with 3 computers)"""
import collections
import json
import os
import random
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests.computers import ILIAD, MEDEA, TEXTS, WAR, Clock, Desk, contents

HOUR = 3600.0
DECKS = ("Greek", "Greek::Ch 1", "Latin", "Latin::Verbs")
PARTS = ("deck", "front", "back", "hint", "off", "gap")


class Book:
    """What was done, and when a computer noted it (in its next round): the last of two changes counts."""

    def __init__(self):
        self.fields: dict[tuple, dict[str, tuple[float, object]]] = collections.defaultdict(dict)
        self.had: dict[tuple, dict[str, set]] = collections.defaultdict(lambda: collections.defaultdict(set))
        self.gone: dict[tuple, float] = {}
        self.answers: dict[str, dict[tuple, bool]] = collections.defaultdict(dict)      # {card: {answer: still given}}
        self.waiting: dict[str, list] = collections.defaultdict(list)                   # {computer: not noted yet}

    def did(self, desk: Desk, what: str, thing: tuple, *more):
        """Something was done on a computer."""
        self.waiting[desk.name].append((what, thing, more, time.time()))

    def noted(self, desk: Desk, now: float):
        """It had a round."""
        for what, thing, more, at in self.waiting.pop(desk.name, []):
            if what == "set":
                field, val = more
                self.had[thing][field].add(val)
                when = at if thing[0] == "note" else now            # (a note says when it was changed)
                if self.fields[thing].get(field, (0.0,))[0] <= when:
                    self.fields[thing][field] = (when, val)
            elif what == "gone":
                self.gone[thing] = max(now, self.gone.get(thing, 0.0))
            elif what == "answer":
                self.answers[thing[1]].setdefault(more, True)
            elif what == "taken back":
                self.answers[thing[1]][more] = False

    def left(self, kind: str, have: dict[str, dict]) -> dict[str, dict]:
        """What should be there at the end. (Something that was deleted on one computer and stays because it was changed
        later on another is as that one had it: what was changed before it was deleted may have gone with it.)"""
        out = {}
        for thing, its in self.fields.items():
            gone = self.gone.get(thing, 0.0)
            if thing[0] == kind and max(when for when, _ in its.values()) > gone:
                now = have.get(thing[1], {})
                out[thing[1]] = {f: now[f] if when < gone and now.get(f) in self.had[thing][f] else v
                                 for f, (when, v) in its.items()}
        return out


class Days:
    """Some computers, a folder, and somebody who uses them all."""

    def __init__(self, folder: str, seed: int, computers: int):
        self.r, self.clock, self.book, self.n = random.Random(seed), Clock(), Book(), 0
        self.shared = os.path.join(folder, "shared")
        os.mkdir(self.shared)
        names = ("Desktop", "Laptop", "Tablet")[:computers]
        self.desks = [Desk(folder, name, TEXTS if name != "Tablet" else (ILIAD, WAR)) for name in names]
        self.twins, self.versions = 0, False        # versions: another version of a text was read on one of them
        self.last: dict[str, tuple] = {}            # {computer: the last answer given on it}

    def new(self, what: str) -> str:
        """A text there's no other of."""
        self.n += 1
        return f"{what} {self.n}"

    # ------------------------------------------------------------ each thing somebody may do
    def add(self, d: Desk):
        """Add a card."""
        front, back, deck = self.new("λόγος"), self.new("word"), self.r.choice(DECKS)
        uid = d.card(front, back, deck)
        for f, v in zip(PARTS, (deck, front, back, "", 0, 0)):
            self.book.did(d, "set", ("card", uid), f, v)

    def add_twins(self, d: Desk):
        """The same card, on each computer by itself."""
        self.twins += 1
        for other in self.desks:
            other.card(f"twin {self.twins}", "same", "Twins")

    def some_card(self, d: Desk) -> str | None:
        """A card of this computer's."""
        uids = [u for u, in d.store.q("SELECT uid FROM cards WHERE deck <> 'Twins' ORDER BY uid")]
        return self.r.choice(uids) if uids else None

    def edit(self, d: Desk):
        """Change a card."""
        uid = self.some_card(d)
        if uid is None:
            return
        its, card, what = d.id_of(uid), d.get(uid), self.r.choice(("text", "text", "hint", "off", "gap", "deck"))
        if what == "text":
            back = self.new("meaning")
            d.store.set_texts([(its, card.front, back)])
            self.book.did(d, "set", ("card", uid), "back", back)
        elif what == "hint":
            hint = self.new("hint")
            d.store.set_hint(its, hint)
            self.book.did(d, "set", ("card", uid), "hint", hint)
        elif what == "deck":
            deck = self.r.choice([x for x in DECKS if x != card.deck])
            d.store.update_text(its, card.front, card.back, deck)
            self.book.did(d, "set", ("card", uid), "deck", deck)
        else:
            on = not (card.off if what == "off" else card.gap)
            (d.store.set_off if what == "off" else d.store.set_gap)([its], on)
            self.book.did(d, "set", ("card", uid), what, int(on))

    def answer(self, d: Desk):
        """Go through some cards that are due."""
        for _ in range(self.r.randint(1, 8)):
            now = self.clock()
            due = [u for u, in d.store.q("SELECT uid FROM cards WHERE deck <> 'Twins' AND due <= ? ORDER BY due, uid LIMIT 12",
                                         (now,))]
            if not due:
                return
            uid, rating = self.r.choice(due), self.r.choice((1, 3, 6, 7, 7, 8, 10))
            self.last[d.name] = (d.answer(uid, rating, now), uid, now, rating, 0)
            self.book.did(d, "answer", ("card", uid), now, rating, 0)
            self.clock.go_on(self.r.uniform(2, 40))

    def take_back(self, d: Desk):
        """Take back the last answer."""
        if self.last.get(d.name):
            answered, uid, *how = self.last.pop(d.name)
            if d.store.undo_answer(answered):
                self.book.did(d, "taken back", ("card", uid), *how)

    def anew(self, d: Desk):
        """Make a card new again."""
        uid = self.some_card(d)
        if uid:
            d.store.reset([d.id_of(uid)])

    def forget(self, d: Desk):
        """Mark a card as forgotten."""
        uid = self.some_card(d)
        if uid and d.get(uid).sched.state == "review":
            d.store.forget([d.id_of(uid)])
            row = d.store.q("SELECT ts, rating, marked FROM reviews ORDER BY id DESC LIMIT 1").fetchone()
            self.book.did(d, "answer", ("card", uid), *row)

    def delete(self, d: Desk):
        """Delete a card."""
        uid = self.some_card(d)
        if uid:
            d.store.delete([d.id_of(uid)])
            # (what was done to it here just before, and no computer noted, went with it)
            self.book.waiting[d.name] = [w for w in self.book.waiting[d.name] if w[1] != ("card", uid)]
            self.book.did(d, "gone", ("card", uid))

    def pause(self, d: Desk):
        """Pause a deck, or start it again."""
        d.store.set_paused(self.r.choice(DECKS), self.r.random() < 0.5)

    def note(self, d: Desk):
        """Write a note, change one or remove one."""
        its, what = d.notes.all(), self.r.random()
        if not its or what < 0.5:
            text = self.new("note")
            note = d.note(self.r.choice((ILIAD, WAR)), self.r.randint(0, 19), text)
            uid = d.store.q("SELECT uid FROM notes WHERE id = ?", (note.id,)).fetchone()[0]
            self.book.did(d, "set", ("note", uid), "note", text)
            return
        note = self.r.choice(its)
        uid = d.store.q("SELECT uid FROM notes WHERE id = ?", (note.id,)).fetchone()[0]
        if what < 0.85:
            text = self.new("note")
            d.notes.change(note.id, text=text)
            self.book.did(d, "set", ("note", uid), "note", text)
        else:
            d.notes.remove(note.id)
            self.book.waiting[d.name] = [w for w in self.book.waiting[d.name] if w[1] != ("note", uid)]
            self.book.did(d, "gone", ("note", uid))

    def shelve(self, d: Desk):
        """Save quotes and cutouts, and put them in categories."""
        shelf = self.r.choice((d.quotes, d.cutouts, d.library))
        cats, what = [c["id"] for c in shelf.categories()], self.r.random()
        if shelf is d.quotes and what < 0.4:
            d.quote(self.r.choice((ILIAD, WAR)), self.r.randint(0, 19), self.r.choice([0, *cats]))
        elif shelf is d.cutouts and what < 0.4:
            d.cutout(self.r.randint(1, 30), self.r.choice([0, *cats]))
        elif what < 0.55 or not cats:
            name = self.r.choice(("Poetry", "poetry", "Prose", "Homer", "To read"))
            if not shelf.find_category(name, up := self.r.choice([0, *cats])):
                shelf.add_category(name, up)
        elif what < 0.65:
            shelf.delete_category(self.r.choice(cats))
        elif what < 0.75:
            shelf.rename_category(self.r.choice(cats), self.new("Category"))
        else:
            items = [q.item for q in shelf.all()] if shelf is not d.library else [w["urn"] for w in shelf.works()]
            self.r.shuffle(items)
            if what < 0.85:
                shelf.set_category(items[:2], self.r.choice([0, *cats]))
            elif what < 0.93:
                shelf.arrange(items)
            elif items and shelf is not d.library:
                shelf.remove(items[0])

    def read(self, d: Desk):
        """Read: turn a page, mark what's done, and write it in the log."""
        urn = self.r.choice((ILIAD, WAR))
        d.library.set_position(urn, self.r.randint(0, 9) if urn == WAR else 0)
        at = self.r.randint(0, 15)
        (d.finished.mark if self.r.random() < 0.7 else d.finished.unmark)(
            d.library.work(urn), d.library.passages(urn), at, at + self.r.randint(0, 4))
        uid = d.reading.add(urn, TEXTS[urn], f"1.{at}", self.r.randint(30, 900), self.r.randint(40, 400))
        if uid and self.r.random() < 0.2:
            d.reading.change(uid, self.r.randint(1, 60), 100)

    def write(self, d: Desk):
        """Settings, translations, sentences of your own, searches."""
        what = self.r.randrange(6)
        if what == 0:
            d.store.set_setting("new_per_day", self.r.randint(5, 40))
        elif what == 1:
            quotes = d.quotes.all()
            if quotes:
                d.translations.save(self.r.choice(quotes), self.r.choice(("", self.new("translation"))))
        elif what == 2:
            d.store.save_composition("grc", self.new("ὁ παῖς"))
        elif what == 3:
            d.store.save_search(self.r.choice(("Datives", "Aorists")), self.new("case:Dat"))
        elif what == 4:
            d.store.set_lemma_fix("λογος", "λογος", self.r.choice(("λόγος", "λέγω", None)), "NOUN",
                                  *self.r.choice(((), (ILIAD, 2, 10))))
        else:
            d.store.set_setting("retention", self.r.choice((85, 90, 95)))
            d.store.regap_all()

    def import_again(self, d: Desk):
        """Read a text again, on one computer. Another version of it, now and then."""
        extra = self.r.choice((0, 0, 2))
        self.versions |= extra > 0
        d.read_again(ILIAD, extra)

    WHAT = ((add, 10), (add_twins, 1), (edit, 12), (answer, 30), (take_back, 4), (anew, 2), (forget, 2), (delete, 3),
            (pause, 2), (note, 8), (shelve, 14), (read, 8), (write, 7), (import_again, 1))

    # ------------------------------------------------------------ and all of it
    def sync(self, d: Desk):
        """A round. (The app places what came from another copy of a text, after it.)"""
        now = self.clock()
        self.book.noted(d, now)
        done = d.sync(now=now)
        d.notes.settle(d.library)
        d.finished.settle(d.library)
        return done

    def go(self, days: int):
        """So many days."""
        for _ in range(20):
            self.add(self.desks[0])
        for d in self.desks:
            d.step.turn_on(self.shared)
            self.sync(d)
        does, weights = zip(*self.WHAT)
        for _ in range(days):
            self.clock.go_on(self.r.uniform(2, 30) * HOUR)
            away = self.r.random() < 0.15               # the stick is out
            if away:
                os.rename(self.shared, self.shared + " away")
            for d in self.r.sample(self.desks, self.r.randint(1, len(self.desks))):
                for what in self.r.choices(does, weights, k=self.r.randint(1, 9)):
                    self.clock.go_on(self.r.uniform(5, 600))
                    what(self, d)
                if self.r.random() < 0.8:
                    self.clock.go_on(5)
                    self.sync(d)
            if away:
                os.rename(self.shared + " away", self.shared)
        for _ in range(len(self.desks) + 1):
            for d in self.desks:
                self.clock.go_on(60)
                self.sync(d)

    def stop(self):
        """Close everything."""
        for d in self.desks:
            d.stop()


class DaysTest(unittest.TestCase):
    maxDiff = 3000

    def live(self, seed: int, computers: int, days: int):
        """So many days, and look at what's left."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            life = Days(folder, seed, computers)
            try:
                with life.clock.running(), mock.patch("secrets.token_hex", lambda n: life.r.randbytes(n).hex()):
                    life.go(days)
                    self.check(life)
            finally:
                life.stop()

    def check(self, days: Days):
        """The computers have the same, and it's what the book says."""
        desks, book = days.desks, days.book
        copies = {d.name: d.step.prepare(d.step.begin()) for d in desks}
        for done in copies.values():
            self.assertEqual((done.changed, done.new, done.waiting), (set(), set(), []))
            done.files.close()
        first = copies[desks[0].name]
        for d in desks[1:]:
            theirs = copies[d.name]
            self.assertEqual({k for k in first.sums if first.sums[k] != theirs.sums.get(k)}, set())
        # the tables themselves (where a text is another copy, its notes' places and one word's headwords aren't the same)
        same_texts = len({tuple(d.library.cites(ILIAD)) for d in desks}) == 1
        its = [contents(d, places=same_texts) for d in desks]
        for one in its:                         # (a text that's read again puts you on the page its words are on now)
            one["pages"] = [p for p in one["pages"] if p[0] != ILIAD]
            if days.versions:                   # (and what's finished of lines that only one version has stays short)
                one["finished"] = sorted({json.dumps([*x[:1], *x[3:]]) for x in map(json.loads, one["finished"])})
        for d, other in zip(desks[1:], its[1:]):
            for part in its[0]:
                if not same_texts and part == "lemma_fixes":
                    continue
                if d.library.work(MEDEA) is None and part == "library":
                    continue                                            # (it hasn't got one of the texts)
                self.assertEqual(its[0][part], other[part], part)
        # and nothing is lost
        cards = {u: c for u, c in its[0]["cards"].items() if c["deck"] != "Twins"}
        said = {u: {f: c[f] for f in PARTS} for u, c in cards.items()}
        should = book.left("card", said)
        self.assertEqual(cards.keys(), should.keys())
        self.assertEqual(said, should)
        given = {(u, *a) for u in cards for a, still in book.answers[u].items() if still}
        have = [(u, ts, rating, marked) for u, ts, rating, _, marked, *_ in its[0]["answers"]]
        self.assertEqual(len(have), len(set(have)))
        self.assertEqual({a for a in have if a[0] in cards}, given)
        notes = {r["uid"]: {"note": r["note"]} for r in desks[0].store.db.execute("SELECT uid, note FROM notes")}
        self.assertEqual(notes, book.left("note", notes))
        twins = [c["front"] for c in its[0]["cards"].values() if c["deck"] == "Twins"]
        self.assertEqual(sorted(twins), sorted({f"twin {i + 1}" for i in range(days.twins)}))
        for u, c in cards.items():                                      # each schedule comes from answers there are
            n = sum(a[0] == u for a in have)
            self.assertLessEqual(c["reps"], n)
            self.assertEqual(c["state"] == "new", c["reps"] == 0)

    def test_two_computers(self):
        for seed in range(3):
            with self.subTest(seed=seed):
                self.live(seed, 2, 25)

    def test_three_computers(self):
        for seed in range(2):
            with self.subTest(seed=seed):
                self.live(seed, 3, 25)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        start, n, computers = (int(x) for x in sys.argv[1:4])
        length = int(sys.argv[4]) if len(sys.argv) > 4 else 60

        class More(DaysTest):
            """The lots asked for."""
            test_two_computers = test_three_computers = None

        for lot in range(start, start + n):
            setattr(More, f"test_{lot:05}", lambda self, lot=lot: self.live(lot, computers, length))
        result = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromTestCase(More))
        sys.exit(not result.wasSuccessful())
    unittest.main()
