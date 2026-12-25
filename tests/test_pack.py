"""Class packs (core/pack.py): what goes in one, what comes out of it on another computer, and files that aren't what they
say.

Run with:  python -m unittest tests.test_pack -v
"""
import dataclasses
import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.core import pack
from scriptorium.core.pack import BadPack, Chosen
from scriptorium.texts.reading_sets import MySets, ReadingSet, SetText
from tests.computers import ILIAD, MEDEA, TEXTS, WAR, Desk, contents, png


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.path = tmp.name, os.path.join(tmp.name, "class.scriptorium")
        self.teacher = self.desk("Teacher")

    def desk(self, name: str, texts=TEXTS) -> Desk:
        its = Desk(self.dir, name, texts)
        self.addCleanup(its.stop)
        return its

    def make(self, **chosen) -> pack.Pack:
        """The teacher makes a pack, and this is what's read from it."""
        its = pack.gather(self.teacher.store, self.teacher.library, Chosen("Greek 101", "A Teacher", "For term one.", **chosen))
        pack.save(its, self.path)
        return pack.read(self.path)

    def open(self, desk: Desk) -> pack.Brought:
        """It's opened somewhere, and does what it said it would."""
        its = pack.read(self.path)
        said = pack.look(its, desk.store, desk.library)
        did = pack.bring_in(its, desk.store, desk.library)
        desk.cutouts.read_again()
        said.to_get, to_get = [None] * len(said.to_get), did.to_get        # (a new text's name goes by the time)
        self.assertEqual(said, dataclasses.replace(did, to_get=[None] * len(to_get)))
        return did


class MakingTest(Case):
    def test_only_what_s_chosen(self):
        for deck in ("Greek", "Greek::One", "Greek::Two", "Latin"):
            self.teacher.store.add(f"λόγος {deck}", "word", deck)
        its = self.make(decks={"Greek", "Greek::Two"})
        self.assertEqual((its.name, its.by, its.about), ("Greek 101", "A Teacher", "For term one."))
        self.assertEqual(its.decks(), {"Greek": 1, "Greek::Two": 1})
        self.assertEqual((its.texts, its.own, its.notes, its.sets, its.pictures), ([], [], [], [], {}))

    def test_nothing_about_you(self):
        """The file has no answers, schedules, hints or anything else of how you're doing in it."""
        store = self.teacher.store
        one = store.add("λόγος", "word", "Greek")
        uid = store.db.execute("SELECT uid FROM cards").fetchone()[0]
        self.teacher.answer(uid, 7, 1_790_000_500.0)
        store.set_hint(one, "a secret of mine")
        self.teacher.finished.mark(self.teacher.library.work(ILIAD), self.teacher.library.passages(ILIAD), 0, 5)
        self.teacher.note(ILIAD, 2, "look here")
        self.make(decks={"Greek"}, texts={ILIAD}, notes={ILIAD})
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(z.namelist(), ["pack.json"])
            its = json.loads(z.read("pack.json"))
        self.assertEqual(its["cards"], [{"front": "λόγος", "back": "word", "deck": "Greek"}])
        self.assertEqual(set(its), {"format", "name", "by", "about", "made", "cards", "cutouts", "texts", "notes", "own", "sets", "papers", "shown",
                                    "scripts"})
        self.assertEqual(set(its["notes"][0]), {"urn", "author", "title", "author_grc", "title_grc", "cite", "verse", "text", "words",
                                                "seq", "start", "end_seq", "stop", "opening", "color", "note", "raw", "before",
                                                "after"})
        self.assertNotIn("a secret of mine", json.dumps(its))

    def test_the_texts_notes_and_sets_are_about(self):
        own = self.teacher.own.save("grc", "Me", "Mine", "ὁ λόγος καὶ ὁ νόμος", False)
        self.teacher.note(ILIAD, 2)
        its_set = MySets(self.teacher.store).save(ReadingSet("", "grc", "Two texts", "", (
            SetText(MEDEA, "", "a play"), SetText(own.urn, "", "mine"))))
        its = self.make(notes={ILIAD}, sets={its_set.id})
        self.assertEqual([t["urn"] for t in its.texts], sorted([ILIAD, MEDEA]))
        self.assertEqual(its.own, [own])
        self.assertEqual(pack.names_of(its)[MEDEA], "A, Medea")
        self.assertEqual(pack.names_of(its)[own.urn], "Me, Mine")
        self.assertEqual(self.make(texts={WAR}).texts[0]["title"], "Gallic War")

    def test_no_file_is_left_half_done(self):
        its = pack.gather(self.teacher.store, self.teacher.library, Chosen("x"))
        with self.assertRaises(OSError):
            pack.save(its, os.path.join(self.dir, "nowhere", "x.scriptorium"))
        its.pictures["no such"] = None
        with self.assertRaises(Exception):
            pack.save(its, self.path)
        self.assertFalse(os.path.exists(self.path) or os.path.exists(self.path + ".part"))


class OpeningTest(Case):
    def test_everything_arrives(self):
        t = self.teacher
        plain = t.store.add("λόγος, λόγου, ὁ", "word", "Greek::One")
        gap = t.store.add("νόμος", "law", "Greek::One", word="νομος")
        t.store.set_gap([gap], True)
        t.store.add("λύσω", "I shall set free", "Forms", kind="form")
        t.store.set_card_images(plain, {"back": png(1)})
        cut = t.cutout(7)
        t.cutouts.set_label(cut.id, "μῆνιν")
        t.store.set_card_pictures(gap, {"front": cut.id})
        t.note(ILIAD, 3, "Notice this.", "green")
        its_set = MySets(t.store).save(ReadingSet("", "grc", "Term one", "Read these.", (SetText(ILIAD, "1", "It begins."),)))
        self.make(decks={"Greek::One", "Forms"}, notes={ILIAD}, sets={its_set.id})
        s = self.desk("Student")
        s.store.add("mine", "my own card", "Greek::One")
        got = self.open(s)
        self.assertEqual((got.cards, got.cards_had, got.notes, got.sets, got.to_get), (3, 0, 1, 1, []))
        rows = {r["front"]: r for r in s.store.db.execute("SELECT * FROM cards")}
        self.assertEqual(set(rows), {"mine", "λόγος, λόγου, ὁ", "νόμος", "λύσω"})
        self.assertEqual((rows["νόμος"]["gap"], rows["λύσω"]["kind"], rows["νόμος"]["state"], rows["νόμος"]["hint"]),
                         (1, "form", "new", ""))
        self.assertEqual(rows["νόμος"]["word"], "νομος")
        self.assertEqual(s.store.card_images(rows["λόγος, λόγου, ὁ"]["id"]), {"back": png(1)})
        its = s.cutouts.by_id(s.store.card_pictures(rows["νόμος"]["id"])["front"])
        self.assertEqual((its.label, its.ms, its.page, its.region, s.cutouts.picture(its.id)),
                         ("μῆνιν", "Venetus A (A)", "7r", (7, 7, 40, 20), png(7)))
        note, = s.notes.of(ILIAD)
        theirs, = t.notes.of(ILIAD)
        self.assertEqual((note.text, note.color, note.quote.text, note.quote.start, note.lost),
                         ("Notice this.", "green", theirs.quote.text, theirs.quote.start, False))
        self.assertEqual(MySets(s.store).all(), [its_set])

    def test_a_second_time_nothing_happens(self):
        t = self.teacher
        one = t.store.add("λόγος", "word", "Greek")
        t.store.set_card_pictures(one, {"front": t.cutout(1).id})
        own = t.own.save("grc", "Me", "Mine", "ὁ λόγος", False)
        t.note(ILIAD, 3, "Notice this.")
        its_set = MySets(t.store).save(ReadingSet("", "grc", "Term one", "", (SetText(own.urn, "", ""),)))
        self.make(decks={"Greek"}, notes={ILIAD}, sets={its_set.id})
        s = self.desk("Student")
        self.open(s)
        s.store.update_text(1, "λόγος", "word, speech: my own words", "My deck")       # (what the student did since stays)
        note, = s.notes.of(ILIAD)
        s.notes.change(note.id, "pink", "I see.")
        before = contents(s)
        got = self.open(s)
        self.assertEqual((got.cards, got.cards_had, got.notes, got.notes_had, got.own, got.sets), (0, 1, 0, 1, 0, 0))
        self.assertEqual(contents(s), before)
        before = contents(t)
        got = self.open(t)                                                              # and the teacher has it all
        self.assertEqual((got.cards, got.notes, got.own, got.sets), (0, 0, 0, 0))
        self.assertEqual(contents(t), before)

    def test_notes_in_another_copy_of_the_text(self):
        self.teacher.note(ILIAD, 3, "Notice this.")
        self.make(notes={ILIAD})
        s = self.desk("Student", {MEDEA: "Medea"})
        got = self.open(s)
        self.assertEqual(got.to_get, [ILIAD])
        self.assertEqual([n.quote.source for n in s.notes.of(ILIAD)], ["A, Iliad"])      # (they can be read already)
        s.read_again(ILIAD, extra=4)                                                   # their copy has more at the start
        note, = s.notes.of(ILIAD)
        theirs, = self.teacher.notes.of(ILIAD)
        self.assertEqual((note.quote.text, note.quote.start[0], note.lost), (theirs.quote.text, theirs.quote.start[0] + 4, False))
        other = self.desk("Other", {MEDEA: "Medea"})                                  # and where the text was there first
        other.read_again(ILIAD, extra=2)
        self.assertEqual(self.open(other).to_get, [])
        self.assertEqual(other.notes.of(ILIAD)[0].quote.start[0], theirs.quote.start[0] + 2)

    def test_a_text_of_yours_with_the_same_name(self):
        """Two people's own texts can have got the same urn: the student's stays, and the notes go with the teacher's."""
        own = self.teacher.own.save("grc", "Me", "Mine", "ὁ λόγος", False)
        its_set = MySets(self.teacher.store).save(ReadingSet("", "grc", "Term one", "", (SetText(own.urn, "", ""),)))
        self.make(texts={own.urn}, sets={its_set.id})
        s = self.desk("Student")
        s.own.save("grc", "Student", "Theirs", "ἄλλος λόγος", False, own.urn)
        got = self.open(s)
        texts = {t.title: t for t in s.own.all()}
        self.assertEqual(texts["Theirs"].text, "ἄλλος λόγος")
        self.assertEqual((texts["Mine"].text, texts["Mine"].urn != own.urn), ("ὁ λόγος", True))
        self.assertEqual(got.to_get, [texts["Mine"].urn])
        self.assertEqual(MySets(s.store).all()[0].urns(), [texts["Mine"].urn])
        self.assertEqual((self.open(s).own, len(s.own.all())), (0, 2))

    def test_a_cutout_you_have(self):
        cut = self.teacher.cutout(3)
        self.teacher.cutouts.set_label(cut.id, "the teacher's")
        self.teacher.store.set_card_pictures(self.teacher.store.add("λόγος", "word", "Greek"), {"front": cut.id})
        self.make(decks={"Greek"})
        s = self.desk("Student")
        mine = s.cutout(3)
        s.cutouts.set_label(mine.id, "my own")
        self.open(s)
        self.assertEqual([(c.id, c.label) for c in s.cutouts.all()], [(mine.id, "my own")])
        self.assertEqual(len(s.store.cards_showing(mine.id)), 1)

    def test_on_two_computers_in_step(self):
        """Opened on both, it's there once."""
        self.teacher.store.add("λόγος", "word", "Greek")
        self.teacher.note(ILIAD, 3, "Notice this.")
        self.make(decks={"Greek"}, notes={ILIAD})
        shared = os.path.join(self.dir, "shared")
        a, b = self.desk("A"), self.desk("B")
        for d in (a, b):
            self.open(d)
        for d in (a, b):
            d.turn_on(shared)
        a.sync()
        for d in (a, b):
            self.assertEqual((len(d.store.decks()), d.store.db.execute("SELECT COUNT(*) FROM cards").fetchone()[0],
                              len(d.notes.all())), (1, 1, 1))


class BadFilesTest(Case):
    """Nothing in a file is taken on trust."""

    def setUp(self):
        super().setUp()
        one = self.teacher.store.add("λόγος", "word", "Greek")
        self.teacher.store.set_card_pictures(one, {"front": self.teacher.cutout(1).id})
        self.teacher.store.set_card_images(one, {"back": png(2)})
        self.teacher.own.save("grc", "Me", "Mine", "ὁ λόγος", False)
        self.teacher.note(ILIAD, 3, "Notice this.")
        its_set = MySets(self.teacher.store).save(ReadingSet("", "grc", "Term one", "", (SetText(ILIAD, "", ""),)))
        self.make(decks={"Greek"}, texts={t.urn for t in self.teacher.own.all()}, notes={ILIAD}, sets={its_set.id})
        with zipfile.ZipFile(self.path) as z:
            self.files = {n: z.read(n) for n in z.namelist()}
        self.index = json.loads(self.files["pack.json"])

    def write(self, index, files=None):
        with zipfile.ZipFile(self.path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in (self.files if files is None else files).items():
                z.writestr(name, data if name != "pack.json" else json.dumps(index) if not isinstance(index, bytes) else index)

    def test_as_it_is(self):
        self.write(self.index)
        self.assertEqual(len(pack.read(self.path).cards), 1)

    def test_other_files(self):
        for data in (b"", b"PK\x03\x04 and nothing", b"front\tback\n", self.files["pack.json"]):
            with open(self.path, "wb") as f:
                f.write(data)
            with self.assertRaisesRegex(BadPack, "isn't a class pack"):
                pack.read(self.path)
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("word/document.xml", "a Word file")
        with self.assertRaisesRegex(BadPack, "isn't a class pack"):
            pack.read(self.path)
        with self.assertRaisesRegex(BadPack, "couldn't be read"):
            pack.read(os.path.join(self.dir, "none.scriptorium"))
        for index in ([], 7, {}, {"format": "1"}):
            self.write(index)
            with self.assertRaisesRegex(BadPack, "isn't a class pack"):
                pack.read(self.path)

    def test_a_later_scriptorium_s(self):
        self.write(self.index | {"format": pack.FORMAT + 1, "cards": "something new"})
        with self.assertRaisesRegex(BadPack, "newer Scriptorium"):
            pack.read(self.path)

    def test_things_that_aren_t_right(self):
        card, note, cut, own = (self.index[k][0] for k in ("cards", "notes", "cutouts", "own"))
        name = cut["picture"]
        wrong = {
            "a number for a front": {"cards": [card | {"front": 7}]},
            "half a letter": {"cards": [card | {"front": "\ud800"}]},
            "no list": {"cards": card},
            "a card that's a text": {"cards": ["λόγος"]},
            "an unknown kind": {"cards": [card | {"kind": "game"}]},
            "a third side": {"cards": [card | {"images": {"edge": name}}]},
            "sides in a list": {"cards": [card | {"images": ["front"]}]},
            "a cutout that isn't there": {"cards": [card | {"cutouts": {"front": 1}}]},
            "a cutout before the first": {"cards": [card | {"cutouts": {"front": -1}}]},
            "a picture somewhere else": {"cards": [card | {"images": {"front": "../../cards.db"}}]},
            "a picture that isn't there": {"cards": [card | {"images": {"front": "0" * 64 + ".png"}}]},
            "an address that isn't one": {"cutouts": [cut | {"homepage": "file:///C:/Windows/System32/calc.exe"}]},
            "another": {"cutouts": [cut | {"manifest": "javascript:alert(1)"}]},
            "no text's name": {"texts": [{"urn": "../../library.db"}]},
            "a text in another language": {"texts": [{"urn": "urn:cts:none:tlg0012.tlg001"}]},
            "an own text that's Homer's": {"own": [own | {"urn": ILIAD}]},
            "an empty text": {"own": [own | {"text": ""}]},
            "a colour": {"notes": [note | {"color": "url(x)"}]},
            "nowhere": {"notes": [note | {"seq": -5}]},
            "far too far": {"notes": [note | {"seq": 2 ** 70}]},
            "a truth for a number": {"notes": [note | {"seq": True}]},
            "words past the end": {"notes": [note | {"words": [[0, 10_000, "x"]]}]},
            "words the wrong way round": {"notes": [note | {"words": [[5, 6, "x"], [0, 2, "y"]]}]},
            "words that aren't": {"notes": [note | {"words": [[0, 2]]}]},
            "a set's name": {"sets": [self.index["sets"][0] | {"id": "trial"}]},
            "a set's language": {"sets": [self.index["sets"][0] | {"lang": []}]},
            "very long": {"name": "x" * 5000},
        }
        for what, its in wrong.items():
            with self.subTest(what):
                self.write(self.index | its)
                with self.assertRaisesRegex(BadPack, "damaged"):
                    pack.read(self.path)

    def test_a_missing_part(self):
        for key in ("back", "deck"):                    # (what may be left out is empty)
            self.write(self.index | {"cards": [{k: v for k, v in self.index["cards"][0].items() if k != key}]})
            pack.read(self.path)
        for kind, key in (("notes", "raw"), ("notes", "seq"), ("notes", "words"), ("cutouts", "picture"), ("cutouts", "x"),
                          ("sets", "lang"), ("sets", "texts"), ("own", "text"), ("texts", "urn")):
            with self.subTest(f"{kind}, {key}"):
                self.write(self.index | {kind: [{k: v for k, v in self.index[kind][0].items() if k != key}]})
                with self.assertRaisesRegex(BadPack, "damaged"):
                    pack.read(self.path)

    def test_pictures(self):
        name = self.index["cutouts"][0]["picture"]
        for what, data in (("another picture", png(9)), ("no picture", b"MZ a program"), ("cut short", self.files[f"pictures/{name}"][:9])):
            with self.subTest(what):
                self.write(self.index, self.files | {f"pictures/{name}": data})
                with self.assertRaisesRegex(BadPack, "damaged"):
                    pack.read(self.path)

    def test_a_picture_that_would_fill_the_memory(self):
        import hashlib
        huge = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (60_000).to_bytes(4, "big") * 2 + b"\x08\x02\0\0\0"
        name = hashlib.sha256(huge).hexdigest() + ".png"
        self.write(self.index | {"cards": [self.index["cards"][0] | {"images": {"front": name}}]}, self.files | {f"pictures/{name}": huge})
        with self.assertRaisesRegex(BadPack, "damaged"):
            pack.read(self.path)

    def test_far_too_much(self):
        from unittest import mock
        with mock.patch.object(pack, "MOST_INDEX", 500):
            self.write(self.index)
            with self.assertRaisesRegex(BadPack, "damaged"):
                pack.read(self.path)
        with mock.patch.dict(pack.MOST, {"cards": 0}), self.assertRaisesRegex(BadPack, "damaged"):
            pack.read(self.path)
        with mock.patch.object(pack, "MOST_PICTURES", 40), self.assertRaisesRegex(BadPack, "damaged"):
            pack.read(self.path)

    def test_deeper_and_deeper(self):
        self.write(b'{"format": 1, "cards": ' + b"[" * 100_000 + b"]" * 100_000 + b"}")
        with self.assertRaises(BadPack):
            pack.read(self.path)

    def test_it_can_t_be_brought_in_halfway(self):
        self.write(self.index)
        its = pack.read(self.path)
        s = self.desk("Student")
        before = s.store.db.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        its.notes.append(dict(its.notes[0], nothing="like this in the table", raw="other"))
        with self.assertRaises(Exception):
            pack.bring_in(its, s.store, s.library)
        self.assertEqual(s.store.db.execute("SELECT COUNT(*) FROM cards").fetchone()[0], before)


class MySetsTest(Case):
    def test_kept_changed_and_removed(self):
        mine = MySets(self.teacher.store)
        one = mine.save(ReadingSet("", "grc", "Trial", "About it", (SetText(ILIAD, "1", "why"),)))
        two = mine.save(ReadingSet("", "la", "Caesar", "", (SetText(WAR, "", ""),)))
        self.assertEqual([x.name for x in mine.all()], ["Caesar", "Trial"])
        self.assertEqual(mine.sets_in("grc"), [one])
        mine.save(one._replace(name="The trial"))
        self.assertEqual([x.name for x in mine.all()], ["Caesar", "The trial"])
        mine.remove(two.id)
        self.assertEqual([x.id for x in mine.all()], [one.id])
        self.teacher.store.set_setting(MySets.KEY, "nonsense")
        self.assertEqual(mine.all(), [])


if __name__ == "__main__":
    unittest.main()
