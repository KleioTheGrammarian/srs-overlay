"""Run with:  python -m unittest tests.test_ankifile -v"""
import base64
import json
import os
import random
import sqlite3
import tempfile
import unittest
import zipfile

from scriptorium.core import ankifile, unzstd
from scriptorium.core.ankifile import mark_deck, read_file, read_package, read_text_export, render, to_html, to_text

# zstd level 19 of SAMPLE_TEXT, made by Python 3.14's compression.zstd. It uses
# Huffman-coded literals and FSE-coded sequences, so it checks the whole decoder.
SAMPLE_TEXT = "".join(f"{i} λόγος {i * i % 97} ἔργον {chr(945 + i % 24)}\n" for i in range(300)).encode()
SAMPLE_ZSTD = base64.b64decode(
    "KLUv/WANJYUjADpXIAshkKvSAT/dog9SFm3bwow2+n3fx93dXQeklEmmlI5Vzw90xgChAJcA9OFc0G+Rk35Rv/PSfRs/lfwk"
    "5BH2IiZyS6siRKmZyAzplDtkmXHNLSRu2a9pNDuTh/+qwHCiigvbVDxIX2FhlwqHIldUIFtBwcKKCUSrkDAcFS8SUTwYMhQO"
    "XKdoUAtXpkhglwLBixQHKqMwwA2KAmNqgkBLEwOkZkIA/4kAGlaZwOCJC5xOPIw5YcHchEPHRIVRCQo+iQnlERLeiwhCERA+"
    "iwdV4cAUDTbBIAOAhwwCNCywsAHAADBAA4YMDjIo0OCQAcAI+2StIRMqr4Y8mfE69zriydirqSdErzXvw6NVx1JHnu5/d5Ju"
    "cydtt7MrWkeOzlIcEXHD4eTnSLghZtVBTW6cPbhXIajQAW4MjHmBVghIeQDfbRuHgTO2eqCxjsPoFXyhUPaEt2NCjn0bqzHm"
    "qlGNqb2EVLm+lpD1rsqj/KIRUYfM01iIY2JpJfEjqUFtzRgabqbyecnYnlWn5rg2Q8ZQXR4k5NCkvCSRHDLSNci6RhrtGV8f"
    "KzJyHsd0bDlKbeTHuNYgaZAzgx80ZbAeHHXQ52B5g+8YFFbto1pNza9NasO1tVir1b5RExbtJVp5aP5pI6HVNLO0MWmc0Tho"
    "a814mknNrP1sjMw4zyqdvTizN1uNWV2fi74h89E/uXxDf0T9LPzIfUXj20smJdk2stNlv8jIlrGV0SgBr2KZiu8UhS9+UiwX"
    "3eJYHCtuVBGLiN8QhSe+Qiyb6Jc4IrEjmoM4riGHZobi4UNhQYbCwUNRoUNBgUNuw8oYvuq06VzNWf90yTnE7ykQ8BQHdhKN"
    "01JCkoRFI9wvlIpws/BU4U8heUJ2CGllMsWEMYWEmzViytjs1OzQlJk5TJGgyhaVYkph4KUoIKUg4FIMaCkEsNxWSke5F1lE"
    "JDmk5SQFglSoQoD86GvYz8JOkUxkjQFCEASPTlhELvU6Bp/E7GIdbolicWIjUDxVxeawCMDcGuy0q64ZMtow/uX4L6b6UKqF"
    "50Tfo2Jw3HIYAPDRYeCaCmZKnDeU0H2bOfRwN4ZC6C6jTg/yEQI6PSE9NYo41ZFPAz8zY6CQMzFaYKiPIBTvijUMZZPnv8nk"
    "S1m98wveOwvjW+JTTuwEigO14lkWgzVfg5121TVDRtuvHK9LFmO/Ha38R1EeVMLvhaBeylTrQn0VoypfiZKtZaS1obZq3Xj/"
    "dOIalzLaSQvqqYxoc2UM18Qo+OMpNNvBS2K1EeIJBCULkAwQsqKSDSwDtES4HyQtLsrgZ58g8DpBbGknhnkKLCRAMkDIimo2"
    "ECXFnuqsk/N9uM3vwf1I2Z+JOGZJvTa1R1EAe4urtj7o/olzabg/pVX2OFRphevlGFV6Ha8Ni63WtB7MBRkwzKmfQBlw12Iu"
    "Wd87F3HJ8qIPHn40gtk+KF3nkRKlnly8c0mXrPedS7hkwVc7eJvkfdcVjy6XbBRn/pxU1Enw6YelqkF4Z7Uin2wF"
)


def stored_zstd(data: bytes) -> bytes:
    """A valid zstd frame that keeps the data as-is (raw blocks)."""
    out = bytearray(b"\x28\xb5\x2f\xfd\x00\x00")       # magic; no size, no checksum; window byte
    chunks = [data[i:i + 100_000] for i in range(0, len(data), 100_000)] or [b""]
    for i, chunk in enumerate(chunks):
        out += ((len(chunk) << 3) | (i == len(chunks) - 1)).to_bytes(3, "little") + chunk
    return bytes(out)


def zstd_compress(data: bytes) -> bytes:
    return unzstd._zstd.compress(data) if unzstd._zstd else stored_zstd(data)


def proto(*fields) -> bytes:
    """A protobuf message of (number, value) fields: ints as varints, str/bytes as length-delimited."""
    def varint(n):
        out = bytearray()
        while True:
            out.append((n & 0x7F) | (0x80 if n > 0x7F else 0))
            n >>= 7
            if not n:
                return bytes(out)
    out = b""
    for num, value in fields:
        if isinstance(value, int):
            out += varint(num << 3) + varint(value)
        else:
            value = value.encode() if isinstance(value, str) else value
            out += varint(num << 3 | 2) + varint(len(value)) + value
    return out


class Temp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        for f in os.listdir(self.dir):
            os.remove(os.path.join(self.dir, f))
        os.rmdir(self.dir)

    def path(self, name):
        return os.path.join(self.dir, name)


class MarkTests(unittest.TestCase):
    def test_top_level_name_gets_the_mark(self):
        self.assertEqual(mark_deck("Greek"), "[anki-Greek]")
        self.assertEqual(mark_deck("Greek::Ch 1::Verbs"), "[anki-Greek]::Ch 1::Verbs")

    def test_never_twice(self):
        self.assertEqual(mark_deck("[anki-Greek]::Ch 1"), "[anki-Greek]::Ch 1")

    def test_blank_names(self):
        self.assertEqual(mark_deck(""), "[anki-Default]")
        self.assertEqual(mark_deck(" Greek :: :: Ch 1 "), "[anki-Greek]::Ch 1")


class TextTests(unittest.TestCase):
    def test_html_becomes_lines(self):
        self.assertEqual(to_text("<b>ὁ λόγος</b><br>word&nbsp;&amp; speech<div>reason</div>"),
                         "ὁ λόγος\nword & speech\nreason")

    def test_source_newlines_are_only_spaces(self):
        self.assertEqual(to_text("quote...\n\n<div>\n{x}\n</div>"), "quote...\n{x}")

    def test_tables_keep_rows(self):
        self.assertEqual(to_text("<table><tr>\n<td>n</td>\n<td>ἀγών</td></tr><tr><td>g</td><td>ἀγῶνος</td></tr></table>"),
                         "n ἀγών\ng ἀγῶνος")

    def test_media_and_comments_go(self):
        self.assertEqual(to_text('road <img src="a.jpg"> [sound:a.mp3]<!-- note -->'), "road")
        self.assertEqual(ankifile.count_media('<img src="a.jpg"> [sound:a.mp3] x'), 2)

    def test_plain_text_keeps_newlines_and_tags(self):
        self.assertEqual(to_text("a <b> c\nd", is_html=False), "a <b> c\nd")

    def test_to_html_escapes(self):
        self.assertEqual(to_html("a < b & c\nd"), "a &lt; b &amp; c<br>d")
        self.assertEqual(to_text(to_html("<b>x</b> & y\nz")), "<b>x</b> & y\nz")


class RenderTests(unittest.TestCase):
    F = {"Greek": "θάλαττα", "Gender": "f.", "English": "sea", "Empty": "<br>"}

    def test_fields_and_sections(self):
        t = "{{Greek}}{{#Gender}} ({{Gender}}){{/Gender}}{{#Empty}}!{{/Empty}}{{^Empty}} none{{/Empty}}"
        self.assertEqual(render(t, self.F, True), "θάλαττα (f.) none")

    def test_front_side_and_unknown_fields(self):
        self.assertEqual(render("{{FrontSide}}<hr id=answer>{{English}}{{Nope}}", self.F, False, front_side="Q"),
                         "Q<hr id=answer>sea")

    def test_cloze(self):
        f = {"Text": "{{c1::Ἀθῆναι}} is the city of {{c2::Athena::goddess}}."}
        self.assertEqual(render("{{cloze:Text}}", f, True, cloze=1), "[...] is the city of Athena.")
        self.assertEqual(render("{{cloze:Text}}", f, True, cloze=2), "Ἀθῆναι is the city of [goddess].")
        self.assertEqual(render("{{cloze:Text}}", f, False, cloze=2), "Ἀθῆναι is the city of Athena.")

    def test_type_in_and_speech(self):
        self.assertEqual(render("{{Greek}}{{type:English}}{{tts en_US:English}}", self.F, True), "θάλαττα")
        self.assertEqual(render("{{type:English}}", self.F, False), "sea")

    def test_special_fields(self):
        self.assertEqual(render("{{Deck}}: {{Tags}}", {}, True, special={"Deck": "G", "Tags": "t1"}), "G: t1")


class ZstdTests(unittest.TestCase):
    def test_compressed_sample(self):
        self.assertEqual(unzstd.decompress_py(SAMPLE_ZSTD), SAMPLE_TEXT)

    def test_raw_frames_and_skippable_frames(self):
        data = bytes(range(256)) * 900
        skip = b"\x50\x2a\x4d\x18" + (3).to_bytes(4, "little") + b"abc"
        self.assertEqual(unzstd.decompress_py(stored_zstd(data) + skip + stored_zstd(b"end")), data + b"end")

    def test_not_zstd(self):
        with self.assertRaises(unzstd.ZstdError):
            unzstd.decompress_py(b"PK\x03\x04 not zstd")

    @unittest.skipUnless(unzstd._zstd, "needs Python 3.14's compression.zstd to make test data")
    def test_matches_the_standard_library(self):
        rng = random.Random(7)
        words = ["λόγος", "ἔργον", "amō", "the", "<br>", "\x1f", "0", "θάλαττα "]
        for size in (0, 1, 50, 5000, 200_000):
            for level in (-3, 1, 3, 12, 19):
                data = "".join(rng.choice(words) for _ in range(size // 4)).encode()[:size]
                data += bytes(rng.getrandbits(8) for _ in range(size // 20))
                self.assertEqual(unzstd.decompress_py(unzstd._zstd.compress(data, level)), data, (size, level))


class PackageTests(Temp):
    CARDS = [("ὁ λόγος", "word, speech\nreason", "Greek::Ch 1"),
             ("<b>not bold</b> & co", "a < b", "Greek::Ch 1"),
             ("λύω", "I loosen", "Greek::Ch 2::Verbs"),
             ("amō", "I love", "Latin"),
             ("amō", "I love", "Latin"),
             ("hola", "hello", "[anki-Spanish]::Basics")]

    def test_round_trip(self):
        p = self.path("out.apkg")
        self.assertEqual(ankifile.write_package(p, self.CARDS), 5)
        got = [(c.front, c.back, c.deck, c.suspended) for c in read_package(p).cards]
        self.assertEqual(got, [("ὁ λόγος", "word, speech\nreason", "[anki-Greek]::Ch 1", False),
                               ("<b>not bold</b> & co", "a < b", "[anki-Greek]::Ch 1", False),
                               ("λύω", "I loosen", "[anki-Greek]::Ch 2::Verbs", False),
                               ("amō", "I love", "[anki-Latin]", False),
                               ("hola", "hello", "[anki-Spanish]::Basics", False)])

    def test_what_anki_needs(self):
        p = self.path("out.apkg")
        ankifile.write_package(p, self.CARDS)
        with zipfile.ZipFile(p) as z:
            self.assertEqual(sorted(z.namelist()), ["collection.anki2", "media"])
            self.assertEqual(z.read("media"), b"{}")
            z.extract("collection.anki2", self.dir)
        db = sqlite3.connect(self.path("collection.anki2"))
        try:
            ver, decks, models = db.execute("SELECT ver, decks, models FROM col").fetchone()
            self.assertEqual(ver, 11)
            names = {d["name"] for d in json.loads(decks).values()}
            self.assertEqual(names, {"Default", "Greek", "Greek::Ch 1", "Greek::Ch 2", "Greek::Ch 2::Verbs",
                                     "Latin", "[anki-Spanish]", "[anki-Spanish]::Basics"})
            (model,) = json.loads(models).values()
            self.assertEqual([f["name"] for f in model["flds"]], ["Front", "Back"])
            self.assertEqual(db.execute("SELECT count(*) FROM cards WHERE type=0 AND queue=0").fetchone()[0], 5)
            flds = db.execute("SELECT flds FROM notes ORDER BY id").fetchall()
            self.assertEqual(flds[0][0], "ὁ λόγος\x1fword, speech<br>reason")
            self.assertEqual(flds[1][0], "&lt;b&gt;not bold&lt;/b&gt; &amp; co\x1fa &lt; b")
            guids = [g for (g,) in db.execute("SELECT guid FROM notes")]
        finally:
            db.close()
        os.remove(self.path("collection.anki2"))
        self.assertEqual(len(set(guids)), 5)
        # the same cards exported again keep their ids, so Anki updates instead of duplicating
        ankifile.write_package(self.path("again.apkg"), self.CARDS)
        with zipfile.ZipFile(self.path("again.apkg")) as z:
            z.extract("collection.anki2", self.dir)
        db = sqlite3.connect(self.path("collection.anki2"))
        try:
            self.assertEqual([g for (g,) in db.execute("SELECT guid FROM notes")], guids)
        finally:
            db.close()

    def test_not_a_package(self):
        p = self.path("bad.apkg")
        with open(p, "wb") as f:
            f.write(b"PK\x03\x04 broken")
        with self.assertRaises(ankifile.AnkiError):
            read_package(p)
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("something.txt", "x")
        with self.assertRaises(ankifile.AnkiError):
            read_package(p)


class NewFormatTests(Temp):
    """Packages from Anki 2.1.50 and later: zstd-compressed, with notetypes in their own tables."""

    def make(self, name="new.apkg"):
        db_path = self.path("c.anki2")
        db = sqlite3.connect(db_path)
        db.executescript("""
            CREATE TABLE notetypes (id INTEGER PRIMARY KEY, name TEXT, mtime_secs INTEGER, usn INTEGER, config BLOB);
            CREATE TABLE fields (ntid INTEGER, ord INTEGER, name TEXT, config BLOB);
            CREATE TABLE templates (ntid INTEGER, ord INTEGER, name TEXT, mtime_secs INTEGER, usn INTEGER, config BLOB);
            CREATE TABLE decks (id INTEGER PRIMARY KEY, name TEXT, mtime_secs INTEGER, usn INTEGER, common BLOB, kind BLOB);
            CREATE TABLE notes (id INTEGER PRIMARY KEY, guid TEXT, mid INTEGER, mod INTEGER, usn INTEGER, tags TEXT,
                                flds TEXT, sfld TEXT, csum INTEGER, flags INTEGER, data TEXT);
            CREATE TABLE cards (id INTEGER PRIMARY KEY, nid INTEGER, did INTEGER, ord INTEGER, mod INTEGER, usn INTEGER,
                                type INTEGER, queue INTEGER, due INTEGER, ivl INTEGER, factor INTEGER, reps INTEGER,
                                lapses INTEGER, left INTEGER, odue INTEGER, odid INTEGER, flags INTEGER, data TEXT);
        """)
        db.executemany("INSERT INTO notetypes (id, name, config) VALUES (?, ?, ?)", [
            (10, "Basic (and reversed card)", proto((3, ".card {}"))),
            (20, "Cloze", proto((1, 1), (3, ".card {}")))])
        db.executemany("INSERT INTO fields (ntid, ord, name) VALUES (?, ?, ?)",
                       [(10, 0, "Front"), (10, 1, "Back"), (20, 0, "Text"), (20, 1, "Back Extra")])
        db.executemany("INSERT INTO templates (ntid, ord, name, config) VALUES (?, ?, ?, ?)", [
            (10, 0, "Card 1", proto((1, "{{Front}}"), (2, "{{FrontSide}}\n\n<hr id=answer>\n\n{{Back}}"), (8, 5))),
            (10, 1, "Card 2", proto((1, "{{Back}}"), (2, "{{FrontSide}}<hr id=answer>{{Front}}"))),
            (20, 0, "Cloze", proto((1, "{{cloze:Text}}"), (2, "{{cloze:Text}}<br>\n{{Back Extra}}")))])
        db.executemany("INSERT INTO decks (id, name) VALUES (?, ?)",
                       [(1, "Default"), (2, "Greek"), (3, "Greek\x1fCh 1"), (4, "Filtered review")])
        db.executemany("INSERT INTO notes (id, mid, flds, tags) VALUES (?, ?, ?, ?)", [
            (100, 10, "καλός\x1fbeautiful <img src=\"k.jpg\">", " adj "),
            (101, 20, "{{c1::Ἀθῆναι}} is the city of {{c2::Athena}}.\x1fAthens", ""),
            (102, 10, "<img src=\"only.jpg\">\x1fpicture only", ""),
            (103, 10, "moneō\x1fto warn", "")])
        db.executemany("INSERT INTO cards (id, nid, did, ord, queue, odid) VALUES (?, ?, ?, ?, ?, ?)", [
            (1, 100, 3, 0, 2, 0), (2, 100, 3, 1, 0, 0),
            (3, 101, 4, 0, 1, 2), (4, 101, 2, 1, 0, 0),     # card 3 sits in a filtered deck
            (5, 102, 2, 0, 0, 0), (6, 103, 2, 0, -1, 0)])
        db.commit()
        db.close()
        with open(db_path, "rb") as f:
            raw = f.read()
        os.remove(db_path)
        p = self.path(name)
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("collection.anki2", b"old Anki: please update")    # what Anki puts there
            z.writestr("collection.anki21b", zstd_compress(raw))
            z.writestr("meta", b"\x08\x03")
        return p

    def test_reads_cards_as_anki_shows_them(self):
        r = read_file(self.make())
        self.assertEqual([(c.front, c.back, c.deck, c.suspended) for c in r.cards], [
            ("καλός", "beautiful", "[anki-Greek]::Ch 1", False),
            ("beautiful", "καλός", "[anki-Greek]::Ch 1", False),
            ("[...] is the city of Athena.", "Ἀθῆναι is the city of Athena.\nAthens", "[anki-Greek]", False),
            ("Ἀθῆναι is the city of [...].", "Ἀθῆναι is the city of Athena.\nAthens", "[anki-Greek]", False),
            ("moneō", "to warn", "[anki-Greek]", True)])
        self.assertEqual((r.media, r.empty), (3, 1))

    def test_colpkg_reads_the_same(self):
        self.assertEqual(len(read_file(self.make("whole.colpkg")).cards), 5)


class TextExportTests(unittest.TestCase):
    def test_all_columns(self):
        text = ("#separator:tab\n#html:true\n#guid column:1\n#notetype column:2\n#deck column:3\n#tags column:6\n"
                "abc\tBasic\tGreek::Ch 1\t<b>ὁ λόγος</b>\tword<br>reason\tvocab\n"
                "def\tCloze\tLatin\t{{c1::Roma}} is in {{c2::Italia::country}}.\tcapital\t\n")
        r = read_text_export(text, "file")
        self.assertEqual([(c.front, c.back, c.deck) for c in r.cards], [
            ("ὁ λόγος", "word\nreason", "[anki-Greek]::Ch 1"),
            ("[...] is in [country].", "Roma is in Italia.\ncapital", "[anki-Latin]")])

    def test_defaults_use_the_file_name(self):
        text = "#separator:tab\n#html:true\n#tags column:3\nλύω\tI loosen [sound:l.mp3]\t\n\n\t\n"
        r = read_text_export(text, "My export")
        self.assertEqual([(c.front, c.back, c.deck) for c in r.cards], [("λύω", "I loosen", "[anki-My export]")])
        self.assertEqual(r.media, 1)

    def test_plain_text_and_quoting(self):
        text = '#separator:Comma\n#html:false\n"a, b",c <b>\n"two\nlines",x\n'
        r = read_text_export(text, "f")
        self.assertEqual([(c.front, c.back) for c in r.cards], [("a, b", "c <b>"), ("two\nlines", "x")])

    def test_no_header(self):
        r = read_text_export("ὁ λόγος\tword\nλύω\tI loosen\n", "f")
        self.assertEqual([(c.front, c.back) for c in r.cards], [("ὁ λόγος", "word"), ("λύω", "I loosen")])


class StoreTests(Temp):
    def test_import_cards_and_card_texts(self):
        from scriptorium.core.store import Store
        st = Store(self.path("cards.db"))
        try:
            st.add("amō", "I love", "Latin")
            added, dupes = st.import_cards([
                ("amō", "I love", "Latin", False),                    # already there
                ("ὁ λόγος ", "word", "[anki-Greek]::Ch 1", False),
                ("ὁ λόγος", "word", "[anki-Greek]::Ch 1", False),     # same once trimmed
                ("moneō", "to warn", "[anki-Greek]", True)])
            self.assertEqual((added, dupes), (2, 2))
            rows = st.db.execute("SELECT front, deck, off FROM cards ORDER BY created").fetchall()
            self.assertEqual([tuple(r) for r in rows], [("amō", "Latin", 0), ("ὁ λόγος", "[anki-Greek]::Ch 1", 0),
                                                        ("moneō", "[anki-Greek]", 1)])
            self.assertEqual(st.card_texts("[anki-Greek]"), [("moneō", "to warn", "[anki-Greek]"),
                                                             ("ὁ λόγος", "word", "[anki-Greek]::Ch 1")])
            self.assertEqual(len(st.card_texts()), 3)
        finally:
            st.db.close()


if __name__ == "__main__":
    unittest.main()
