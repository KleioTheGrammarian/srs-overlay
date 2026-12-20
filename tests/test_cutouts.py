"""Cutouts from manuscripts (texts/cutouts.py) and pictures on cards (core/store.py): keeping them, finding them,
removing them, what they do to the words cards teach, and Anki packages with pictures. Images of your own on cards:
keeping them, and making them ready from a picture file or one copied (ui/pictures.py). Everything is in memory or a
temporary folder; what's copied is stood in for, so nothing you've copied is read.

Run with:  python -m unittest tests.test_cutouts -v
"""
import json
import os
import sqlite3
import struct
import tempfile
import unittest
import zipfile
import zlib
from unittest import mock

from scriptorium.core import ankifile
from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab
from scriptorium.texts.cutouts import Cutouts, matches, narrow, picture_kind, picture_size
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.ui import pictures

try:
    from PIL import Image
except ImportError:
    Image = None

ILIAD, AENEID = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:latinLit:phi0690.phi003"
VENETUS = {"name": "Venetus A", "siglum": "A", "shelfmark": "Venice, Marc. gr. 454", "manifest": "https://x/venetus"}
MEDICEUS = {"name": "Mediceus", "shelfmark": "Florence, Plut. 39.1", "manifest": "https://x/mediceus"}
SOURCE = ("Photo: Biblioteca Marciana", "https://creativecommons.org/licenses/by-nc/4.0/", "https://x/about")


def png(w: int, h: int) -> bytes:
    """A grey PNG of this size, made without Pillow."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"\x80" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def jpeg(w: int, h: int, **save) -> bytes:
    import io
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (120, 90, 60)).save(buf, "JPEG", **save)
    return buf.getvalue()


def opened(data: bytes):
    import io
    return Image.open(io.BytesIO(data))


class PictureTest(unittest.TestCase):
    def test_a_png_s_size(self):
        self.assertEqual(picture_size(png(37, 12)), (37, 12))
        self.assertEqual(picture_kind(png(3, 3)), "png")

    @unittest.skipIf(Image is None, "needs Pillow to make a JPEG")
    def test_a_jpeg_s_size(self):
        data = jpeg(301, 77)
        self.assertEqual(picture_size(data), (301, 77))
        self.assertEqual(picture_kind(data), "jpg")

    def test_something_else(self):
        for data in (b"", b"GIF89a....", b"\xff\xd8\xff"):
            with self.assertRaises(ValueError):
                picture_size(data)


class CutoutsTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.cuts = Cutouts(self.store)
        self.work = {"urn": ILIAD, "author": "Homer", "title": "Iliad", "author_grc": "Ὅμηρος", "title_grc": "Ἰλιάς"}

    def add(self, region=(10, 20, 300, 80), label="μῆνιν", page=("https://x/c/12r", "12r"), ms=VENETUS, work=None,
            when=1000.0, size=(30, 8)):
        return self.cuts.add(png(*size), work or self.work, ms, page, region, "1.1", label, SOURCE, now=when)

    def test_keeping_one(self):
        c = self.add()
        self.assertEqual((c.urn, c.ms, c.shelfmark, c.page, c.region, c.place, c.label, c.size),
                         (ILIAD, "Venetus A (A)", "Venice, Marc. gr. 454", "12r", (10, 20, 300, 80), "1.1", "μῆνιν",
                          (30, 8)))
        self.assertEqual((c.item, c.lang, c.text_name, c.source), (f"cutout:{c.id}", "grc", "Homer, Iliad",
                                                                   "Venetus A (A), 12r"))
        self.assertEqual(c.caption, "Venetus A (A), 12r (the page starts at 1.1) · Photo: Biblioteca Marciana")
        self.assertEqual(self.cuts.picture(c.id), png(30, 8))
        self.assertEqual(self.cuts.get(c.item), c)
        self.assertEqual(self.cuts.by_id(c.id), c)
        self.assertIsNone(self.cuts.picture(c.id + 1))

    def test_the_same_part_of_the_same_page_is_kept_once(self):
        a = self.add(label="")
        b = self.add(label="  θεὰ ")
        self.assertEqual(a.id, b.id)
        self.assertEqual(len(self.cuts.all()), 1)
        self.assertEqual(b.label, "θεὰ")
        self.assertEqual(self.add(region=(10, 20, 300, 81)).id, a.id + 1)       # another part
        self.assertEqual(self.add(page=("https://x/c/12v", "12v")).id, a.id + 2)   # another page

    def test_the_latest_first_and_labels(self):
        a, b = self.add(when=1), self.add(region=(0, 0, 5, 5), when=2)
        self.assertEqual([c.id for c in self.cuts.all()], [b.id, a.id])
        self.cuts.set_label(a.id, " ἄειδε ")
        self.assertEqual(self.cuts.by_id(a.id).label, "ἄειδε")

    def test_categories_and_order(self):
        a, b = self.add(when=1), self.add(region=(0, 0, 5, 5), when=2)
        cid = self.cuts.add_category("Letters")
        self.cuts.set_category([a.item], cid)
        self.assertEqual(self.cuts.layout(), {"": [f"cat:{cid}", "cat:0"], f"cat:{cid}": [a.item],
                                              "cat:0": [b.item]})
        c = self.cuts.add(png(2, 2), self.work, VENETUS, ("https://x/c/1r", "1r"), (1, 1, 1, 1), cid=cid)
        self.assertEqual(self.cuts.layout()[f"cat:{cid}"], [c.item, a.item])
        self.cuts.remove(a.item)
        self.assertEqual(self.cuts.layout()[f"cat:{cid}"], [c.item])
        self.assertEqual(self.store.q("SELECT count(*) FROM category_cutouts").fetchone()[0], 1)

    def test_search_and_filters(self):
        a = self.add(label="μῆνιν", when=100)
        b = self.add(label="arma", region=(1, 1, 2, 2), ms=MEDICEUS, page=("https://x/m/1", "1r"),
                     work={"urn": AENEID, "author": "Virgil", "title": "Aeneid"}, when=200)
        everything = self.cuts.all()
        self.assertEqual(narrow(everything, "μηνιν"), [a])                    # whatever the accents
        self.assertEqual(narrow(everything, "VENETUS 12r"), [a])
        self.assertEqual(narrow(everything, "virgil"), [b])
        self.assertEqual(narrow(everything, "ilias"), [])
        self.assertEqual(narrow(everything, "ἰλιάς"), [a])                    # the Greek title
        self.assertEqual(narrow(everything, lang="la"), [b])
        self.assertEqual(narrow(everything, ms="Venetus A (A)"), [a])
        self.assertEqual(narrow(everything, urn=AENEID), [b])
        self.assertEqual(narrow(everything, since=150), [b])
        self.assertTrue(matches(a, ""))


class CardPicturesTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.cuts = Cutouts(self.store)
        work = {"urn": ILIAD, "author": "Homer", "title": "Iliad"}
        self.a = self.cuts.add(png(4, 4), work, VENETUS, ("https://x/c/1", "1r"), (0, 0, 4, 4), label="μῆνιν")
        self.b = self.cuts.add(png(4, 4), work, VENETUS, ("https://x/c/1", "1r"), (5, 0, 4, 4))

    def test_a_picture_on_each_side(self):
        card = self.store.add("", "μῆνιν", "Manuscripts")
        other = self.store.add("λόγος", "word")
        self.store.set_card_pictures(card, {"front": self.a.id})
        self.store.set_card_pictures(other, {"back": self.a.id, "front": self.b.id})
        self.assertEqual(self.store.card_pictures(card), {"front": self.a.id})
        self.assertEqual(self.store.all_card_pictures(), {card: {"front": self.a.id},
                                                          other: {"back": self.a.id, "front": self.b.id}})
        self.assertEqual(self.store.cards_showing(self.a.id), [card, other])
        self.store.set_card_pictures(other, {"front": None, "back": self.b.id})     # one taken off, one changed
        self.assertEqual(self.store.card_pictures(other), {"back": self.b.id})
        with self.assertRaises(ValueError):
            self.store.set_card_pictures(card, {"middle": self.a.id})

    def test_a_card_deleted_lets_its_pictures_go(self):
        card = self.store.add("", "μῆνιν")
        self.store.set_card_pictures(card, {"front": self.a.id})
        self.store.delete([card])
        self.assertEqual(self.store.all_card_pictures(), {})
        self.assertIsNotNone(self.cuts.by_id(self.a.id))                       # the cutout stays

    def test_a_cutout_removed_leaves_its_cards(self):
        card = self.store.add("λόγος", "word")
        self.store.set_card_pictures(card, {"back": self.a.id})
        self.cuts.remove(self.a.item)
        self.assertEqual(self.store.card_pictures(card), {})
        self.assertEqual(self.store.get(card).front, "λόγος")

    def test_cards_with_pictures_go_out_with_their_text(self):
        card = self.store.add("", "μῆνιν", "Manuscripts")
        self.store.add("λόγος", "word", "Greek")
        self.assertEqual(self.store.cards_to_export(), [(card + 1, "λόγος", "word", "Greek"),     # by deck
                                                        (card, "", "μῆνιν", "Manuscripts")])
        self.assertEqual(self.store.cards_to_export("Greek"), [(card + 1, "λόγος", "word", "Greek")])

    def test_an_older_cards_file_gets_the_new_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cards.db")
            db = sqlite3.connect(path)
            db.executescript("CREATE TABLE cards (id INTEGER PRIMARY KEY, deck TEXT NOT NULL DEFAULT 'Default', "
                             "front TEXT NOT NULL, back TEXT NOT NULL, created REAL NOT NULL, state TEXT NOT NULL "
                             "DEFAULT 'new', interval REAL NOT NULL DEFAULT 0, ease REAL NOT NULL DEFAULT 2.5, reps "
                             "INTEGER NOT NULL DEFAULT 0, lapses INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL "
                             "DEFAULT 0, last_review REAL);"
                             "INSERT INTO cards (front, back, created) VALUES ('λόγος', 'word', 1);")
            db.close()
            store = Store(path)
            try:
                self.assertEqual(Cutouts(store).all(), [])
                self.assertEqual(store.all_card_pictures(), {})
                self.assertEqual(store.get(1).front, "λόγος")
            finally:
                store.db.close()


class CardImagesTest(unittest.TestCase):
    """An image of your own on a side of a card, besides any cutout."""

    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)

    def test_an_image_on_each_side(self):
        card, other = self.store.add("", "ἵππος"), self.store.add("λόγος", "word")
        self.store.set_card_images(card, {"front": png(3, 3)})
        self.store.set_card_images(other, {"back": png(4, 4)})
        self.assertEqual(self.store.card_images(card), {"front": png(3, 3)})
        self.assertEqual(self.store.all_card_image_sides(), {card: {"front"}, other: {"back"}})
        self.store.set_card_images(card, {"front": png(5, 5), "back": png(6, 6)})       # one changed, one put on
        self.assertEqual(self.store.card_images(card), {"front": png(5, 5), "back": png(6, 6)})
        self.store.set_card_images(card, {"front": None})                               # one taken off
        self.assertEqual(self.store.card_images(card), {"back": png(6, 6)})
        with self.assertRaises(ValueError):
            self.store.set_card_images(card, {"middle": png(1, 1)})

    def test_images_and_cutouts_are_apart(self):
        cut = Cutouts(self.store).add(png(4, 4), {"urn": "x", "author": "", "title": "x"}, VENETUS,
                                      ("https://x/c/1", "1r"), (0, 0, 4, 4))
        card = self.store.add("", "μῆνιν")
        self.store.set_card_pictures(card, {"front": cut.id})
        self.store.set_card_images(card, {"front": png(3, 3)})
        self.store.set_card_pictures(card, {"front": None})
        self.assertEqual((self.store.card_pictures(card), self.store.card_images(card)), ({}, {"front": png(3, 3)}))

    def test_a_card_deleted_takes_its_images(self):
        card = self.store.add("", "ἵππος")
        self.store.set_card_images(card, {"front": png(3, 3)})
        self.store.delete([card])
        self.assertEqual(self.store.all_card_image_sides(), {})
        self.assertEqual(self.store.q("SELECT count(*) FROM card_images").fetchone()[0], 0)


class MakingImagesTest(unittest.TestCase):
    """A picture file, or one copied, made ready to keep on a card."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def file(self, name: str, data: bytes) -> str:
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    @unittest.skipIf(Image is None, "needs Pillow")
    def test_a_large_photo_is_made_smaller(self):
        out = pictures.prepare_image(jpeg(4000, 3000))
        self.assertEqual((picture_kind(out), picture_size(out)), ("jpg", (1600, 1200)))
        small = pictures.prepare_image(png(300, 200))                     # (grey, with nothing see-through)
        self.assertEqual((picture_kind(small), picture_size(small)), ("jpg", (300, 200)))

    @unittest.skipIf(Image is None, "needs Pillow")
    def test_see_through_parts_are_kept(self):
        import io
        buf = io.BytesIO()
        Image.new("RGBA", (40, 30), (255, 0, 0, 0)).save(buf, "PNG")
        out = pictures.prepare_image(buf.getvalue())
        self.assertEqual(picture_kind(out), "png")
        self.assertEqual(opened(out).getpixel((5, 5))[3], 0)

    @unittest.skipIf(Image is None, "needs Pillow")
    def test_a_photo_turned_the_way_the_camera_meant(self):
        exif = Image.Exif()
        exif[0x0112] = 6                                            # taken on its side
        out = pictures.prepare_image(jpeg(400, 300, exif=exif))
        self.assertEqual(picture_size(out), (300, 400))

    @unittest.skipIf(Image is None, "needs Pillow")
    def test_other_kinds_of_picture(self):
        import io
        buf = io.BytesIO()
        Image.new("P", (20, 10)).save(buf, "GIF")
        self.assertEqual(picture_size(pictures.prepare_image(buf.getvalue())), (20, 10))

    def test_not_a_picture(self):
        with self.assertRaises(ValueError):
            pictures.prepare_image(b"not a picture at all")
        with self.assertRaises(ValueError):
            pictures.image_file(os.path.join(self.tmp.name, "nowhere.png"))
        with mock.patch.object(pictures, "MAX_BYTES", 10), self.assertRaisesRegex(ValueError, "too large"):
            pictures.image_file(self.file("big.png", png(30, 30)))

    def test_without_pillow_only_pngs(self):
        with mock.patch.object(pictures, "Image", None):
            self.assertEqual(pictures.prepare_image(png(30, 30)), png(30, 30))
            with self.assertRaisesRegex(ValueError, "only PNG"):
                pictures.prepare_image(b"\xff\xd8\xff\xe0 a JPEG")
            self.assertIsNone(pictures.clipboard_image())

    @unittest.skipIf(Image is None, "needs Pillow")
    def test_what_s_copied(self):
        with mock.patch("PIL.ImageGrab.grabclipboard", return_value=Image.new("RGB", (50, 40), (1, 2, 3))):
            self.assertEqual(picture_size(pictures.clipboard_image()), (50, 40))
        files = [os.path.join(self.tmp.name, "notes.txt"), self.file("a.png", png(12, 8))]
        with open(files[0], "w") as f:
            f.write("words")
        with mock.patch("PIL.ImageGrab.grabclipboard", return_value=files):             # files copied in Explorer
            self.assertEqual(picture_size(pictures.clipboard_image()), (12, 8))
        for nothing in (None, [], [files[0]]):
            with mock.patch("PIL.ImageGrab.grabclipboard", return_value=nothing):
                self.assertIsNone(pictures.clipboard_image())


class WordsTest(unittest.TestCase):
    """A card with a side that's only a picture teaches a script, not a word."""

    def test_a_side_with_only_a_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "cards.db"))
            lib, lex = Library(os.path.join(tmp, "library.db")), Lexicon(os.path.join(tmp, "lexicon.db"))
            try:
                vocab = Vocab(store, lib, lex)
                self.assertEqual(vocab.card_word("", "λόγος"), "")
                self.assertEqual(vocab.card_word("λόγος", ""), "")
                self.assertEqual(vocab.card_word("  ", "λόγος"), "")
            finally:
                for x in (store, lib, lex):
                    if x.db is not None:
                        x.db.close()


class AnkiTest(unittest.TestCase):
    CARDS = [("", "μῆνιν", "Manuscripts"), ("", "μῆνιν", "Manuscripts"), ("μῆνιν", "", "Manuscripts"),
             ("λόγος", "word", "Greek")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "out.apkg")

    def notes(self):
        with zipfile.ZipFile(self.path) as z:
            z.extract("collection.anki2", self.tmp.name)
            media = json.loads(z.read("media"))
            files = {name: z.read(n) for n, name in media.items()}
        db = sqlite3.connect(os.path.join(self.tmp.name, "collection.anki2"))
        try:
            return [tuple(f.split("\x1f")) for f, in db.execute("SELECT flds FROM notes ORDER BY id")], files
        finally:
            db.close()

    def test_pictures_go_with_their_cards(self):
        one = ankifile.Picture("scriptorium-cutout-1.png", png(3, 3), "Venetus A, 12r · Photo: <Marciana>")
        two = ankifile.Picture("scriptorium-cutout-2.png", png(4, 4), "")
        n = ankifile.write_package(self.path, self.CARDS, {0: {"front": one}, 1: {"front": two}, 2: {"back": one}})
        self.assertEqual(n, 4)              # two cards alike in their text, but not in their pictures
        notes, files = self.notes()
        self.assertEqual(files, {"scriptorium-cutout-1.png": png(3, 3), "scriptorium-cutout-2.png": png(4, 4)})
        self.assertEqual(notes[0], ('<div><img src="scriptorium-cutout-1.png"></div><div style="font-size:11px;'
                                    'color:#888">Venetus A, 12r · Photo: &lt;Marciana&gt;</div>', "μῆνιν"))
        self.assertEqual(notes[1][0], '<div><img src="scriptorium-cutout-2.png"></div>')
        self.assertEqual(notes[2], ("μῆνιν", '<div><img src="scriptorium-cutout-1.png"></div><div style="font-size:'
                                             '11px;color:#888">Venetus A, 12r · Photo: &lt;Marciana&gt;</div>'))
        self.assertEqual(notes[3], ("λόγος", "word"))

    def test_without_pictures_nothing_changes(self):
        ankifile.write_package(self.path, self.CARDS[3:])
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(sorted(z.namelist()), ["collection.anki2", "media"])
            self.assertEqual(z.read("media"), b"{}")
        self.assertEqual(ankifile._guid("λόγος", "word", "Greek"), ankifile._guid(*self.CARDS[3]))

    def test_a_cutout_and_an_image_on_one_side(self):
        cut = ankifile.Picture("scriptorium-cutout-1.png", png(3, 3), "Venetus A, 12r")
        own = ankifile.Picture("scriptorium-image-1-front.png", png(5, 5))
        ankifile.write_package(self.path, self.CARDS[:1], {0: {"front": [cut, own]}})
        notes, files = self.notes()
        self.assertEqual(set(files), {"scriptorium-cutout-1.png", "scriptorium-image-1-front.png"})
        self.assertEqual(notes[0][0], '<div><img src="scriptorium-cutout-1.png"></div><div style="font-size:11px;'
                                      'color:#888">Venetus A, 12r</div><div><img src="scriptorium-image-1-front.png">'
                                      '</div>')
        self.assertNotEqual(ankifile._guid("", "μῆνιν", "Manuscripts", "scriptorium-cutout-1.png", ""),
                            ankifile._guid("", "μῆνιν", "Manuscripts",
                                           "scriptorium-cutout-1.png scriptorium-image-1-front.png", ""))

    def test_a_picture_with_text_under_it(self):
        pic = ankifile.Picture("p.png", b"", "")
        self.assertEqual(ankifile.picture_html("a < b\nc", pic), '<div><img src="p.png"></div><div>a &lt; b<br>c</div>')
        self.assertEqual(ankifile.picture_html("a < b", None), "a &lt; b")


if __name__ == "__main__":
    unittest.main()
