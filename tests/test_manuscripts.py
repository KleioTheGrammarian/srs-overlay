"""Run with:  python -m unittest tests.test_manuscripts -v"""
import json
import os
import sqlite3
import tempfile
import unittest

from scriptorium.manuscripts import catalogue as manuscripts, iiif
from scriptorium.texts.library import Library

HTTPS = "https://example.org/iiif/manifest.json"


def ms(covers, manifest=HTTPS, **kw):
    return {"name": "x", "shelfmark": "y", "manifest": manifest, "covers": covers, **kw}


class ListTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "manuscripts.json")

    def tearDown(self):
        self.dir.cleanup()

    def write(self, data, raw=None):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps(data))
        self.n = getattr(self, "n", 0) + 1         # a new time each write, however quick
        t = 1_700_000_000_000_000_000 + self.n * 1_000_000_000
        os.utime(self.path, ns=(t, t))

    def texts(self, *entries):
        self.write({"version": 1, "texts": [{"urn": u, "checked": "2026-12", "manuscripts": m}
                                            for u, m in entries]})
        return manuscripts.Manuscripts(self.path)

    def test_best_manuscript_counts(self):
        m = self.texts(("a", [ms("fragments"), ms("full"), ms("partial")]),
                       ("b", [ms("fragments"), ms("partial")]),
                       ("c", [ms("fragments")]))
        self.assertEqual([m.coverage(u) for u in "abc"], ["full", "partial", "fragments"])
        self.assertEqual([m.label(u) for u in "abc"], ["Full", "Partial", "Fragments"])
        self.assertEqual([m.rank(u) for u in "abc"], [3, 2, 1])

    def test_none_and_blank_differ(self):
        m = self.texts(("looked", []))
        self.assertEqual((m.coverage("looked"), m.label("looked"), m.rank("looked")), ("none", "None", 0))
        self.assertEqual((m.coverage("other"), m.label("other"), m.rank("other")), (None, "", -1))

    def test_unusable_entries_are_left_out(self):
        m = self.texts(("a", [ms("full", manifest="http://insecure.example/m.json"), ms("partial")]),
                       ("b", [ms("most"), "not an entry", ms("full", manifest=None)]))
        self.assertEqual(m.coverage("a"), "partial")
        self.assertEqual(len(m.of("a")), 1)
        # entries there, none usable: not "None" (someone did find manuscripts)
        self.assertEqual((m.coverage("b"), m.label("b")), (None, ""))
        self.assertEqual(m.of("b"), [])

    def test_order_is_kept(self):
        m = self.texts(("a", [ms("partial", name="first"), ms("full", name="second")]))
        self.assertEqual([x["name"] for x in m.of("a")], ["first", "second"])

    def test_missing_or_broken_file(self):
        m = manuscripts.Manuscripts(os.path.join(self.dir.name, "nowhere.json"))
        self.assertEqual((len(m), m.label("a"), m.error), (0, "", ""))
        self.write(None, raw="{ not json")
        m = manuscripts.Manuscripts(self.path)
        self.assertEqual((len(m), m.label("a")), (0, ""))
        self.assertIn("can't be read", m.error)
        self.write({"version": 2, "texts": [{"urn": "a", "manuscripts": [ms("full")]}]})
        m = manuscripts.Manuscripts(self.path)
        self.assertEqual((len(m), m.label("a")), (0, ""))
        self.assertIn("version 1", m.error)
        self.write({"version": 1, "texts": [{"urn": "a"}, {"manuscripts": []}, "x"]})
        m = manuscripts.Manuscripts(self.path)
        self.assertEqual((len(m), m.error), (0, ""))

    def test_read_again_when_the_file_changes(self):
        m = self.texts(("a", [ms("partial")]))
        self.assertEqual(m.label("a"), "Partial")
        self.texts(("a", [ms("full")]), ("b", []))
        self.assertEqual((m.label("a"), m.label("b")), ("Full", "None"))
        os.remove(self.path)
        self.assertEqual((m.label("a"), len(m)), ("", 0))


class ShippedListTest(unittest.TestCase):
    """The list that comes with the program."""

    def test_it_reads_and_every_entry_is_usable(self):
        m = manuscripts.Manuscripts()
        self.assertEqual(m.error, "")
        self.assertGreater(len(m), 0)
        with open(manuscripts.LIST, encoding="utf-8") as f:
            data = json.load(f)
        urns = [t["urn"] for t in data["texts"]]
        self.assertEqual(len(urns), len(set(urns)), "a text is listed twice")
        for t in data["texts"]:
            self.assertRegex(t["urn"], r"^urn:cts:(greekLit|latinLit):\w+\.\w+$")
            self.assertRegex(t["checked"], r"^\d{4}-\d{2}$")
            for x in t["manuscripts"]:
                self.assertTrue(manuscripts.usable(x), f"{t['urn']}: {x.get('shelfmark')}")
                self.assertTrue(x.get("name") and x.get("shelfmark"), t["urn"])
            self.assertIsNotNone(m.coverage(t["urn"]), t["urn"])

    def test_the_starter_texts_are_in_it(self):
        from scriptorium.importing.sources import LATIN_STARTER, STARTER
        starter = set(STARTER) | set(LATIN_STARTER)
        self.assertEqual(len(starter), 20)
        listed = {u for u in starter if manuscripts.Manuscripts().coverage(u)}
        self.assertGreaterEqual(len(listed), 18, sorted(starter - listed))


class MarksTest(unittest.TestCase):
    """Your own marks, in library.db."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "library.db")
        sqlite3.connect(self.path).close()
        self.lib = Library(self.path)

    def tearDown(self):
        self.lib.db.close()
        self.dir.cleanup()

    def test_marks(self):
        lib, urn = self.lib, "urn:cts:greekLit:tlg0059.tlg002"
        self.assertEqual(lib.manuscript_marks(urn, HTTPS), [])
        lib.set_manuscript_mark(urn, HTTPS, "canvas/15", "17a")
        lib.set_manuscript_mark(urn, HTTPS, "canvas/20", "20c")
        lib.set_manuscript_mark(urn, "https://other/m.json", "canvas/1", "17a")
        self.assertEqual(lib.manuscript_marks(urn, HTTPS), [("canvas/15", "17a"), ("canvas/20", "20c")])
        lib.set_manuscript_mark(urn, HTTPS, "canvas/20", "21a")        # one mark a page: replaced
        self.assertEqual(dict(lib.manuscript_marks(urn, HTTPS)), {"canvas/15": "17a", "canvas/20": "21a"})
        lib.delete_manuscript_mark(urn, HTTPS, "canvas/15")
        self.assertEqual(lib.manuscript_marks(urn, HTTPS), [("canvas/20", "21a")])
        self.assertEqual(lib.manuscript_marks(urn, "https://other/m.json"), [("canvas/1", "17a")])

    def test_marks_outlast_reopening_and_removing_the_text(self):
        urn = "urn:cts:greekLit:tlg0059.tlg002"
        self.lib.set_manuscript_mark(urn, HTTPS, "canvas/15", "17a")
        self.lib.reload()
        self.assertEqual(self.lib.manuscript_marks(urn, HTTPS), [("canvas/15", "17a")])
        with self.lib.db:
            for t in ("works", "passages", "work_forms"):
                self.lib.db.execute(f"CREATE TABLE IF NOT EXISTS {t} (urn TEXT)")
        self.lib.delete_work(urn)
        self.assertEqual(self.lib.manuscript_marks(urn, HTTPS), [("canvas/15", "17a")])


if __name__ == "__main__":
    unittest.main()


def manifest(n):
    """A manifest of n pages labelled p0, p1, …, with canvases c0, c1, …"""
    return iiif.Manifest({"@context": "http://iiif.io/api/presentation/3/context.json", "id": "m",
                          "type": "Manifest", "items": [{"id": f"c{i}", "type": "Canvas", "label": {"none": [f"p{i}"]},
                                                         "width": 10, "height": 10, "items": []} for i in range(n)]}, "m")


AT = {"A": 0, "B": 100, "C": 200, "D": 300}         # four sections, 100 letters each


class PlacementTest(unittest.TestCase):
    def place(self, entry, own=(), n=10, at=AT, total=400):
        return manuscripts.Placement({"covers": "full", **entry}, manifest(n), at, total, list(own))

    def test_text_places(self):
        passages = [(0, "", "h", "Title", []), (1, "17a", "p", "x" * 100, []), (2, "17a", "p", "y" * 50, []),
                    (3, "18a", "p", "z" * 100, []), (4, "", "sp", "SOCRATES", []), (5, "1.18b", "l", "w" * 20, [])]
        starts, order, at, total = manuscripts.text_places(passages, {1: [(40, "17b")]})
        self.assertEqual(order, ["17a", "17b", "18a", "1.18b"])
        self.assertEqual(at, {"17a": 0, "17b": 40, "18a": 150, "1.18b": 250})
        self.assertEqual(starts, [0, 0, 100, 150, 250, 250])
        self.assertEqual(total, 270)
        _, order, at, _ = manuscripts.text_places([(0, "1.327a", "p", "x" * 10, [])], {0: [(5, "327c")]})
        self.assertEqual(at, {"1.327a": 0, "1.327c": 5})

    def test_a_guess_from_where_the_text_starts_and_ends(self):
        pl = self.place({"range": ["p2", "p6"]})          # 5 pages, 80 letters each
        self.assertEqual(pl.page_of(0), (2, False))
        self.assertEqual(pl.page_of(250), (5, False))
        self.assertEqual(pl.page_of(399), (6, False))
        self.assertEqual(pl.per_page(), 80)
        self.assertEqual(pl.start_of(4), 160)
        self.assertEqual(pl.start_of(0), 0)               # before the text: its start
        pl = self.place({"range": ["#3", "p6"]})          # "#n": the nth page
        self.assertEqual(pl.page_of(0), (2, False))

    def test_nothing_to_go_by(self):
        self.assertIsNone(self.place({}).page_of(50))
        self.assertIsNone(self.place({"covers": "fragments", "range": ["p2", "p6"]}).page_of(50))
        self.assertIsNone(self.place({"range": ["p2", "nowhere"]}).page_of(50))
        self.assertIsNone(self.place({}).start_of(3))
        one = self.place({}, own=[("c4", "B")])           # one mark: only its own place
        self.assertEqual(one.page_of(100), (4, True))
        self.assertIsNone(one.page_of(150))

    def test_marks_make_it_exact(self):
        pl = self.place({"range": ["p2", "p6"], "marks": [["p3", "B"]]}, own=[("c4", "C")])
        self.assertEqual(pl.page_of(100), (3, True))      # B starts on p3
        self.assertEqual(pl.page_of(150), (3, True))      # between marks on p3 and p4
        self.assertEqual(pl.page_of(200), (4, True))
        self.assertEqual(pl.page_of(250), (4, False))     # after C: a guess towards the end (p6)
        self.assertEqual(pl.page_of(50), (2, False))
        self.assertEqual(pl.marks, {3: ("B", "list"), 4: ("C", "yours")})
        self.assertEqual(pl.start_of(4), 200)

    def test_marks_without_a_range(self):
        pl = self.place({}, own=[("c2", "A"), ("c4", "C")])
        self.assertEqual(pl.page_of(100), (3, False))     # between p2 and p4: not next to each other
        self.assertEqual(pl.page_of(300), (5, False))     # past the last mark, at the same pace
        self.assertEqual(pl.start_of(6), 400)

    def test_yours_beat_the_lists_and_the_newest_wins(self):
        pl = self.place({"marks": [["p3", "A"], ["p5", "D"]]}, own=[("c3", "B")])
        self.assertEqual(pl.marks[3], ("B", "yours"))
        pl = self.place({}, own=[("c5", "B"), ("c3", "C")])     # C (newer) on an earlier page than B
        self.assertEqual(pl.ignored, {5})
        self.assertEqual(pl.page_of(200), (3, True))
        pl = self.place({"range": ["p2", "p6"]}, own=[("c4", "A")])    # A on p4, not p2: the mark wins
        self.assertEqual(pl.page_of(0), (4, True))

    def test_yours_at_a_chapter_that_has_its_sections_now(self):
        pl = self.place({}, own=[("c4", "5"), ("c6", "7")], at={"4.1": 0, "5.1": 100, "5.2": 150, "57.1": 300})
        self.assertEqual(pl.marks, {4: ("5.1", "yours")})

    def test_unknown_pages_and_sections_are_left_out(self):
        pl = self.place({"marks": [["p99", "A"], ["p3", "Z"], "junk", ["p4"]]}, own=[("c99", "B"), ("c2", "Z")])
        self.assertEqual(pl.marks, {})

class MarksFileTest(unittest.TestCase):
    """Marks files beside the list (manuscripts/marks)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "manuscripts.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "texts": [{"urn": "a", "checked": "2026-12", "manuscripts": [
                ms("full", name="One"), ms("full", manifest="https://example.org/other.json", marks=[["p1", "B"]])]}]}, f)
        os.mkdir(os.path.join(self.dir.name, "marks"))

    def tearDown(self):
        self.dir.cleanup()

    def marks(self, name, data, raw=None):
        path = os.path.join(self.dir.name, "marks", name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps(data))
        self.n = getattr(self, "n", 0) + 1
        t = 1_700_000_000_000_000_000 + self.n * 1_000_000_000
        os.utime(path, ns=(t, t))

    def test_added_to_its_manuscript(self):
        self.marks("x.json", {"version": 1, "urn": "a", "manifest": HTTPS, "source": "A project", "url": "https://p",
                              "licence": "CC BY", "complete": True, "pages": [["c1", "1r"]], "marks": [["1r", "A"]]})
        one, other = manuscripts.Manuscripts(self.path).of("a")
        self.assertEqual(one["project_marks"], [["1r", "A"]])
        self.assertNotIn("marks", one)
        self.assertEqual(one["pages"], [["c1", "1r"]])
        self.assertTrue(one["marks_complete"])
        self.assertEqual(one["marks_source"], {"source": "A project", "url": "https://p", "licence": "CC BY"})
        self.assertNotIn("marks_source", other)

    def test_beside_the_lists_own_marks(self):
        self.marks("x.json", {"version": 1, "urn": "a", "manifest": "https://example.org/other.json",
                              "complete": True, "marks": [["p2", "C"], ["p1", "A"]]})
        other = manuscripts.Manuscripts(self.path).of("a")[1]
        self.assertEqual((other["marks"], other["project_marks"]), ([["p1", "B"]], [["p2", "C"], ["p1", "A"]]))
        pl = manuscripts.Placement(other, manifest(5), AT, 400)
        self.assertEqual(pl.marks, {1: ("B", "list"), 2: ("C", "project")})    # the list's over the project's

    def test_read_again_and_bad_files_left_out(self):
        m = manuscripts.Manuscripts(self.path)
        self.assertNotIn("marks_source", m.of("a")[0])
        self.assertEqual(m.marked(), 0)
        self.marks("x.json", {"version": 1, "urn": "a", "manifest": HTTPS, "marks": [["1r", "A"]]})
        self.marks("bad.json", None, raw="{not json")
        self.marks("old.json", {"version": 2, "urn": "a", "manifest": HTTPS, "marks": []})
        self.assertEqual(m.of("a")[0]["project_marks"], [["1r", "A"]])
        self.assertEqual(m.marked(), 1)


class MakeMarksTest(unittest.TestCase):
    """The marks makers in maintenance/find_manuscripts.py, on small samples of the projects' data."""

    @classmethod
    def setUpClass(cls):
        from maintenance import find_manuscripts
        cls.fm = find_manuscripts

    def test_the_catalogs_text_urns_are_text_urns(self):
        for urn in ("urn:cts:greekLit:tlg0059.tlg001", "urn:cts:greekLit:tlg0093.ogl001", "urn:cts:latinLit:phi0474.phi013",
                    "urn:cts:greekLit:tlg0093.tlg010x01", "urn:cts:greekLit:tlg0593.1st1K001",
                    "urn:cts:greekLit:tlg0732.tlgX01", "urn:cts:latinLit:stoa0255.stoa009"):
            self.assertTrue(self.fm.URN.fullmatch(urn), urn)
        for urn in ("urn:cts:greekLit:tlg0059", "urn:cts:greekLit:tlg0059.tlg001.perseus-grc2",
                    "urn:cts:greekLit:tlg0059.tlg001:17a", "tlg0059.tlg001"):
            self.assertFalse(self.fm.URN.fullmatch(urn), urn)

    def test_homer_multitext(self):
        cex = "\n".join([
            "#!citelibrary", "name|Homer Multitext project, release 2026f",
            "license|Creative Commons Attribution, Non-Commercial 4.0 License <https://creativecommons.org/licenses/by-nc/4.0/>.",
            "#!citedata", "sequence|urn|rv|label|image",
            "2|urn:cite2:hmt:msA.v1:12v|verso|f. 12v|urn:cite2:hmt:vaimg.2017a:VA012VN_0514",
            "1|urn:cite2:hmt:msA.v1:12r|recto|f. 12r|urn:cite2:hmt:vaimg.2017a:VA012RN_0013",
            "3|urn:cite2:hmt:msA.v1:13r|recto|f. 13r|urn:cite2:hmt:vaimg.2017a:VA013RN_0014",
            "#!citerelationset", "psg|img|surface",
            "urn:cts:greekLit:tlg0012.tlg001.msA:1.title|urn:cite2:hmt:vaimg.2017a:VA012RN_0013@0,0,1,1|urn:cite2:hmt:msA.v1:12r",
            "urn:cts:greekLit:tlg0012.tlg001.msA:1.2|urn:cite2:hmt:vaimg.2017a:VA012RN_0013@0,0,1,1|urn:cite2:hmt:msA.v1:12r",
            "urn:cts:greekLit:tlg0012.tlg001.msA:1.1|urn:cite2:hmt:vaimg.2017a:VA012RN_0013@0,0,1,1|urn:cite2:hmt:msA.v1:12r",
            "urn:cts:greekLit:tlg0012.tlg001.msA:1.26a|urn:cite2:hmt:vaimg.2017a:VA012VN_0514@0,0,1,1|urn:cite2:hmt:msA.v1:12v",
            "urn:cts:greekLit:tlg0012.tlg001.msA:1.27|urn:cite2:hmt:vaimg.2017a:VA012VN_0514@0,0,1,1|urn:cite2:hmt:msA.v1:12v",
            "urn:cts:greekLit:tlg0012.tlg001.msA.diplomatic:1.28|not a placing",
            "urn:cts:greekLit:tlg0012.tlg001.msB:1.28|urn:cite2:hmt:vbimg:X@0,0,1,1|urn:cite2:hmt:msB.v1:1r"])
        release, lic, order, marks = self.fm.hmt_marks(cex)
        self.assertEqual(release, "Homer Multitext project, release 2026f")
        self.assertIn("by-nc/4.0", lic)
        self.assertEqual(order, [("12r", "VA012RN_0013"), ("12v", "VA012VN_0514"), ("13r", "VA013RN_0014")])
        self.assertEqual(marks, [("12r", "1.1"), ("12v", "1.27")])      # 1.26a: a plus-verse; 13r: no lines

    def test_your_marks_the_lists_way(self):
        man = manifest(6)
        man.pages[4].label = "p1"                       # two pages labelled p1: both by their ids
        self.assertEqual(self.fm.name_marks(man, [("c3", "C"), ("c1", "A"), ("c4", "D"), ("gone", "Z")]),
                         [["c1", "A"], ["p3", "C"], ["c4", "D"], ["gone", "Z"]])

    def test_your_marks_read_without_changing_the_library(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "library.db")
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE manuscript_marks (urn TEXT, manifest TEXT, page TEXT, section TEXT, ts REAL)")
            db.executemany("INSERT INTO manuscript_marks VALUES (?, ?, ?, ?, ?)",
                           [("u", "m", "c2", "B", 2), ("u", "m", "c1", "A", 1), ("v", "n", "c9", "Z", 3)])
            db.commit()
            db.close()
            before = os.stat(path).st_mtime_ns
            self.assertEqual(self.fm.read_my_marks(path), {("u", "m"): [("c1", "A"), ("c2", "B")],
                                                            ("v", "n"): [("c9", "Z")]})
            self.assertEqual(os.stat(path).st_mtime_ns, before)
            self.assertEqual(self.fm.read_my_marks(os.path.join(d, "missing.db")), {})

    def test_ntvmr(self):
        def page(folio, content, order):
            return f'<page folio="{folio}" sortOrder="{order:05d}" indexContent="{content}"/>'
        xml = ("<manuscripts><manuscript><pages>" + "".join([
            page("1348", "Luke 24:7-32", 1),
            page("1349", "Luke 24:32-53; Luke subscriptio; John inscriptio; John 1:1-14", 2),
            page("1350", "John 1:14-41", 3),                    # 1:14 began on 1349
            page("1351", "John 1:41; John 2:1-16", 4),          # 1:41 carried over, alone: then 2:1
            page("1352", "John 2:16", 5),                       # nothing begins here
            page("1353", "John 2:16-25; John 3:1-17", 6),
            page("1354", "John 3:17-4:5", 7),                   # across a chapter
            page("1400", "1John 1:1-10", 10),
            page("1398", "John 21:2-25", 8),
            page("1399", "John 21:25; John subscriptio; Acts 1:1-15", 9)]) + "</pages></manuscript></manuscripts>")
        self.assertEqual(self.fm.ntvmr_marks(xml.encode()), [
            ("1349", "1.1"), ("1350", "1.15"), ("1351", "2.1"), ("1353", "2.17"), ("1354", "3.18"),
            ("1398", "21.2")])                              # 1399: 21:25 carried over, then Acts


class CompleteMarksTest(unittest.TestCase):
    def test_complete_marks_are_exact_between_pages_far_apart(self):
        pl = manuscripts.Placement({"covers": "full", "marks": [["p2", "A"], ["p5", "C"]], "marks_complete": True},
                                   manifest(10), AT, 400)
        self.assertEqual(pl.page_of(150), (2, True))      # nothing starts on p3 or p4
        self.assertEqual(pl.page_of(350), (5, True))      # after the last mark: still its page
        self.assertEqual(pl.page_of(0), (2, True))
        pl = manuscripts.Placement({"covers": "full", "marks": [["p2", "A"], ["p5", "C"]]}, manifest(10), AT, 400)
        self.assertEqual(pl.page_of(150), (4, False))     # the same marks, not complete: a guess (2 + 150/200 × 3)

    def test_pages_named_by_canvas(self):
        pl = manuscripts.Placement({"covers": "full", "marks": [["c3", "B"]]}, manifest(10), AT, 400)
        self.assertEqual(pl.marks, {})                    # "c3" is a canvas id, but not a web address
        man = manifest(10)
        for i, p in enumerate(man.pages):
            p.id = f"https://x/c{i}"
        man._at = {p.id: i for i, p in enumerate(man.pages)}
        pl = manuscripts.Placement({"covers": "full", "marks": [["https://x/c3", "B"]]}, man, AT, 400)
        self.assertEqual(pl.marks, {3: ("B", "list")})

    def test_not_complete_once_one_of_them_is_set_aside(self):
        pl = manuscripts.Placement({"covers": "full", "marks": [["p2", "A"], ["p5", "C"]], "marks_complete": True},
                                   manifest(10), AT, 400, [("c6", "B")])      # yours: B on p6, after C's p5
        self.assertIn(5, pl.ignored)
        self.assertFalse(pl.complete)


class ShippedMarksTest(unittest.TestCase):
    """The marks files that come with the program."""

    def test_they_belong_to_listed_manuscripts(self):
        folder = os.path.join(os.path.dirname(manuscripts.LIST), manuscripts.MARKS)
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
        self.assertEqual(names, ["hmt-venetus-a.json", "ntvmr-vaticanus-john.json"])
        m = manuscripts.Manuscripts()
        self.assertEqual(m.marked(), 2)
        for name in names:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                d = json.load(f)
            entry = next(x for x in m.of(d["urn"]) if x["manifest"] == d["manifest"])
            self.assertTrue(entry["marks_complete"], name)
            self.assertTrue(d["source"] and d["licence"] and d["made"], name)
            pages = [p for p, _ in d["marks"]]
            self.assertEqual(len(pages), len(set(pages)), f"{name}: a page marked twice")
            for _, sec in d["marks"]:
                self.assertRegex(sec, r"^\d+\.\d+$", name)
            secs = [tuple(map(int, s.split("."))) for _, s in d["marks"]]
            self.assertEqual(secs, sorted(secs), f"{name}: marks out of the text's order")
            names_ = [n for _, n in d.get("pages") or []]
            self.assertEqual(len(names_), len(set(names_)), f"{name}: two pages with one name")
            self.assertTrue(set(pages) <= set(names_) or not names_, f"{name}: a mark on a page it doesn't list")
