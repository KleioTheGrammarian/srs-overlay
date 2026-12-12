"""The manuscript harvest's matching (tools/match_manuscripts.py), on made-up samples: no network."""
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import match_manuscripts as mm  # noqa: E402

import manuscripts  # noqa: E402

LUCIAN = "urn:cts:greekLit:tlg0062"
DEM = "urn:cts:greekLit:tlg0014"
WORKS = [  # urn, author, title, author_grc, title_grc, source, size (bytes: about 16 a word)
    (f"{LUCIAN}.tlg001", "Lucian of Samosata", "Phalaris", "Λουκιανός", "Φάλαρις", "greekLit", 80000),
    (f"{LUCIAN}.tlg003", "Lucian of Samosata", "Hippias", "Λουκιανός", "Ἱππίας", "greekLit", 30000),
    (f"{LUCIAN}.tlg012", "Lucian of Samosata", "Verae Historiae", "Λουκιανός", "Ἀληθῆ διηγήματα", "greekLit", 300000),
    (f"{LUCIAN}.tlg019", "Lucian of Samosata", "Piscator", "Λουκιανός", "Ἀναβιοῦντες ἢ Ἁλιεύς", "greekLit", 200000),
    (f"{DEM}.tlg001", "Demosthenes", "Olynthiac 1", "Δημοσθένης", "Ὀλυνθιακὸς α΄", "greekLit", 60000),
    (f"{DEM}.tlg002", "Demosthenes", "Olynthiac 2", "Δημοσθένης", "Ὀλυνθιακὸς β΄", "greekLit", 60000),
    (f"{DEM}.tlg003", "Demosthenes", "Olynthiac 3", "Δημοσθένης", "Ὀλυνθιακὸς γ΄", "greekLit", 60000),
    ("urn:cts:latinLit:phi0914.phi001", "Livy", "History of Rome", "", "", "latinLit", 9000000),
]
WIKIDATA = {"authors": {"tlg0062": ["Lucianus Samosatensis", "Lucianus"], "tlg0014": ["Demosthenes"],
                        "phi0914": ["Titus Livius", "Livius"]},
            "works": {"phi0914": {"Q1": ["History of Rome", "Ab Urbe Condita", "Ab urbe condita libri"]}}}


def record(ms_id, contents, date="sec. X", microfilm=False):
    """A harvested manuscript as harvest_manuscripts.py writes one."""
    return {"id": ms_id, "library": "vatican", "fond": ms_id.rsplit(".", 1)[0], "microfilm": microfilm,
            "manifest": f"https://digi.vatlib.it/iiif/MSS_{ms_id}/manifest.json", "title": ms_id, "pages": 400,
            "credit": "", "rights": "", "meta": {"Date": date},
            "contents": [{"label": lab, "depth": d, "first": a, "last": b, "from": f, "to": t}
                         for lab, d, a, b, f, t in contents]}


def hand_list(path):
    """A list as people write it, before the harvest adds to it: laid out as the shipped one."""
    texts = [
        {"urn": "urn:cts:greekLit:tlg0059.tlg002", "title": "Plato, Apology", "checked": "2026-12",
         "manuscripts": [{"name": "Clarke Plato", "shelfmark": "Oxford, Bodleian Library, MS. E. D. Clarke 39",
                          "siglum": "B", "date": "895", "manifest": "https://iiif.bodleian.ox.ac.uk/iiif/manifest/x.json",
                          "covers": "full", "range": ["fol. 8r", "fol. 20v"], "note": "Ff. 8–20v (Pinakes)."}]},
        {"urn": f"{LUCIAN}.tlg001", "title": "Lucian, Phalaris", "checked": "2026-12",
         "manuscripts": [{"name": "Vat. gr. 90", "shelfmark": "Vatican City, Biblioteca Apostolica Vaticana, Vat. gr. 90",
                          "date": "10th century", "manifest": "https://digi.vatlib.it/iiif/MSS_Vat.gr.90/manifest.json",
                          "covers": "full", "range": ["2r", "6v"], "to_check": ["covers"], "note": "Ff. 2r–6v."}]},
        {"urn": f"{LUCIAN}.tlg003", "title": "Lucian, Hippias", "checked": "2026-12", "manuscripts": []},
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write('{\n "version": 1,\n "texts": [\n' + ",\n\n".join(mm.text_block(t) for t in texts) + "\n ]\n}\n")


class HeadingTest(unittest.TestCase):
    def test_the_shapes_of_a_heading(self):
        cases = {
            "2r-6v Phalaris (Lucianus, 120-c. 180). Greco": ("Lucianus", "Phalaris", False),
            "1r-138v Plato: Leges": ("Plato", "Leges", False),
            "139r-146v Plato. Opere spurie e dubbie: Epinomis": ("Plato", "Epinomis", True),
            "64r-70v Autolycus, sec. IV a.C., De ortibus et occasibus": ("Autolycus", "De ortibus et occasibus", False),
            "200r-237v Vettius Valens, sec. II Florilegium": ("Vettius Valens", "Florilegium", False),
            "128v-169v Ptolemaeus, Claudius, sec. II, Geographia": ("Ptolemaeus", "Geographia", False),
            "1r-9v Plutarchus, c. 50-127. Opere spurie e dubbie, De liberis educandis":
                ("Plutarchus", "De liberis educandis", True),
            "45r-60v Iohannes Chrysostomus, santo: Homiliae in Genesim":
                ("Iohannes Chrysostomus", "Homiliae in Genesim", False),
            "142r + 147v, 142v + 147r &lt;inf.&gt; Iohannes Chrysostomus: In Matthaeum homilia XLVI (fragmentum)":
                ("Iohannes Chrysostomus", "In Matthaeum homilia XLVI (fragmentum)", False),
            "Theodosius Tripolita, astronomo, sec. I a.C.: Sphaerica; sec. X in":
                ("Theodosius Tripolita", "Sphaerica", False),
            "2r-306r Livius, Titus: Ab urbe condita, Decas III, Lib. XXI-XXX":
                ("Livius", "Ab urbe condita, Decas III, Lib. XXI-XXX", False),
            "12r-30v Ilias (Homerus). Greco": ("Homerus", "Ilias", False),
            "1v/2ra-va Hieronymus, Prologus in Pentateuchum": ("Hieronymus", "Prologus in Pentateuchum", False),
            "79rb/va-92va Cicero: De officiis (Ende fehlt)": ("Cicero", "De officiis (Ende fehlt)", False),
        }
        for label, want in cases.items():
            self.assertEqual(mm.split_heading(label), want, label)

    def test_headings_that_arent_works_or_name_no_author(self):
        for label in ["Legatura", "Einband", "1r-17v\xa0Teil I", "68r-76v Lib. I", "118r-136r &lt;Lib. I&gt;",
                      "Vat.gr.170", "112v Subscriptio scribae"]:
            self.assertEqual(mm.readings(label), [], label)
        self.assertEqual(mm.readings("342rv An virtus doceri possit"), [(None, "An virtus doceri possit", False)])
        # a qualifier in brackets isn't an author
        self.assertIsNone(mm.split_heading("1r-11r Scholia in Dionysii Thracis artem (Prolegomena)"))

    def test_the_author_a_heading_surely_names(self):
        self.assertEqual(mm.named_author("1r-12v Aristea: Aristeae epistola"), "Aristea")
        self.assertEqual(mm.named_author("<XI.1> 276r-283v Olynthiac (Demosthenes, 384-322 a.C.)"), "Demosthenes")
        self.assertEqual(mm.named_author("64r-70v Autolycus, sec. IV a.C., De ortibus et occasibus"), "Autolycus")
        self.assertIsNone(mm.named_author("342rv An virtus doceri possit"))
        self.assertIsNone(mm.named_author("1r-11r Scholia in Dionysii Thracis artem (Prolegomena)"))

    def test_folios_go_but_names_that_look_like_numerals_stay(self):
        self.assertEqual(mm.clean("1r Livius: Ab urbe condita"), "Livius: Ab urbe condita")
        self.assertEqual(mm.clean("IVr-Vr Fragmentum de re ascetica."), "Fragmentum de re ascetica")
        self.assertEqual(mm.clean("218ar-295v Physica"), "Physica")
        self.assertEqual(mm.clean("297r-v Nicomachus"), "Nicomachus")
        self.assertEqual(mm.clean("Ir Iliad"), "Iliad")
        self.assertEqual(mm.clean("Cyrillus: Lexicon"), "Cyrillus: Lexicon")
        self.assertEqual(mm.clean("9ra-25vb/26ra Exodus (Anfang fehlt)"), "Exodus (Anfang fehlt)")
        self.assertEqual(mm.readings("2va-8vb Genesis (Ende fehlt)"), [(None, "Genesis (Ende fehlt)", False)])


class LikenessTest(unittest.TestCase):
    def test_titles_across_spellings_and_alphabets(self):
        self.assertEqual(mm.similar("Iuppiter confutatus", "Juppiter Confutatus"), 1.0)
        self.assertEqual(mm.similar("Ilias", "Ἰλιάς"), 1.0)
        self.assertGreater(mm.similar("Ethica Nicomachea", "Ἠθικὰ Νικομάχεια"), 0.9)
        self.assertGreater(mm.similar("Respublica", "Republic"), 0.85)
        self.assertLess(mm.similar("Leges", "Letters"), 0.8)
        self.assertEqual(mm.similar("In Agoratum", "Against Agoratus"), 1.0)      # Latin and English alike
        self.assertEqual(mm.similar("Ad Nicoclem", "To Nicocles"), 1.0)
        self.assertFalse(mm.agree("Hippias Maior", "Hippias Minor"))
        self.assertFalse(mm.agree("Analytica posteriora", "Analytica priora"))
        self.assertTrue(mm.agree("In se ipsum", "Ad Se Ipsum"))
        self.assertFalse(mm.close("Against Alcibiades 1", "Against Alcibiades 2"))

    def test_translations_are_left_out(self):
        self.assertFalse(mm.in_its_language("63r-64r Homerus: Ilias. Latino", "urn:cts:greekLit:tlg0012.tlg001"))
        self.assertFalse(mm.in_its_language("28v-29v Diogenes Laertius: Vitae philosophorum Latino", "urn:cts:greekLit:x"))
        self.assertTrue(mm.in_its_language("2r-6v Phalaris (Lucianus, 120-c. 180). Greco", "urn:cts:greekLit:x"))
        self.assertTrue(mm.in_its_language("1r Ilias. Greco e latino", "urn:cts:greekLit:tlg0012.tlg001"))
        self.assertTrue(mm.in_its_language("Aristophanes, Ranae", "urn:cts:greekLit:tlg0019.tlg009"))
        self.assertFalse(mm.in_its_language("1r Vergilius: Aeneis. Greco", "urn:cts:latinLit:phi0690.phi003"))
        g, l = "urn:cts:greekLit:tlg0086.tlg013", "urn:cts:latinLit:phi0474.phi013"
        self.assertFalse(mm.in_its_language("Aristoteles: Periermenias (Translatio Boethii)", g, "Pal lat Pal lat 986"))
        self.assertFalse(mm.in_its_language("Origenes, Commentarius (interprete Rufino)", g, ""))
        self.assertFalse(mm.in_its_language("Galenus: In Hippocratis Aphorismos commentum", g, "Pal lat Pal lat 1079"))
        self.assertTrue(mm.in_its_language("Galenus: In Hippocratis Aphorismos. Greco", g, "Pal lat Pal lat 1079"))
        self.assertTrue(mm.in_its_language("Aristoteles: Physica", g, "Vat gr Vat gr 1"))
        self.assertTrue(mm.in_its_language("Aristoteles, Physica", g, " cpgraec161"))
        self.assertFalse(mm.in_its_language("Cicero, Somnium Scipionis", l, "Vat gr Vat gr 2"))
        self.assertTrue(mm.in_its_language("Cicero: Pro Archia", l, "Pal lat Pal lat 1476"))
        self.assertTrue(mm.in_its_language("Cicero: Pro Archia", l, "Chig Chig H VI 1"))       # Chigi: both

    def test_numbers_in_titles(self):
        self.assertEqual(mm.numbers("Ὀλυνθιακὸς α΄"), {1})
        self.assertEqual(mm.numbers("First Olynthiac"), {1})
        self.assertEqual(mm.numbers("Olynthiaca II"), {2})
        self.assertEqual(mm.numbers("Homilia XXXVI in Genesim"), {36})
        self.assertEqual(mm.numbers("De Bello Civili"), set())
        self.assertEqual(mm.numbers("Livius"), set())

    def test_dates_and_shelfmarks(self):
        self.assertEqual(mm.date_of("sec. IX-X"), ("9th–10th century", 840.0))
        self.assertEqual(mm.date_of("sec. XV ex."), ("late 15th century", 1485.0))
        self.assertEqual(mm.date_of("Sec. XIII-XIV")[0], "13th–14th century")
        self.assertEqual(mm.date_of("1425"), ("1425", 1425.0))
        self.assertEqual(mm.date_of("sec. XI med")[0], "mid-11th century")
        self.assertEqual(mm.date_of(""), ("", 9999.0))
        self.assertEqual(mm.date_of("1. Hälfte 9. Jh."), ("first half of the 9th century", 825.0))
        self.assertEqual(mm.date_of("Ende 15. Jh.")[0], "late 15th century")
        self.assertEqual(mm.date_of("15. Jh.")[0], "15th century")
        self.assertEqual(mm.date_of("um 1450")[0], "1450")
        self.assertEqual(mm.date_of("10./11. Jh.")[0], "10th–11th century")
        self.assertEqual(mm.date_of("ca. 870-890"), ("about 870–890", 870.0))
        self.assertEqual(mm.date_of("ca. 1450")[0], "about 1450")
        self.assertEqual(mm.date_of("I., III. 14.–15. Jh. / II. 15. Jh.")[0], "14th–15th century")
        self.assertEqual(mm.short_shelfmark("Vat.gr.90"), "Vat. gr. 90")
        self.assertEqual(mm.short_shelfmark("Vat.gr.82.pt.2"), "Vat. gr. 82, pt. 2")
        self.assertEqual(mm.short_shelfmark("Pal.lat.1632"), "Pal. lat. 1632")

    def test_how_much_a_heading_covers(self):
        self.assertEqual(mm.covers_of("1r-2v De Deo (fragmentum)", "De Deo", 4, 5000), "fragments")
        self.assertEqual(mm.covers_of("x", "Ab urbe condita, Decas III, Lib. XXI-XXX", 600, 500000), "partial")
        self.assertEqual(mm.covers_of("x", "Verae historiae", 4, 20000), "partial")     # far too few pages
        self.assertEqual(mm.covers_of("x", "Verae historiae", 40, 20000), "full")
        self.assertEqual(mm.covers_of("x", "Libanius", 60, 5000), "full")
        self.assertEqual(mm.covers_of("2va-8vb Genesis (Ende fehlt)", "Genesis", 13, 0), "partial")
        self.assertEqual(mm.covers_of("x", "Bellum civile III 1,1-IV 3,15", 80, 150000), "partial")
        self.assertEqual(mm.covers_of("x", "Elementa astronomiae 3–15", 22, 20000), "partial")
        self.assertEqual(mm.covers_of("x", "Leucippe et Clitophon 1,1–8,16", 140, 60000), "full")


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, mm, "RULES", mm.RULES)
        mm.RULES = []                                # the shipped answers are tested apart
        quiet = contextlib.redirect_stdout(io.StringIO())     # the tools' progress lines
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.dir = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.dir.name, "harvest")
        os.mkdir(self.out)
        self.db = os.path.join(self.dir.name, "library.db")
        db = sqlite3.connect(self.db)
        db.execute("CREATE TABLE catalog (urn TEXT PRIMARY KEY, author TEXT, title TEXT, source TEXT, edition TEXT,"
                   " size INTEGER, author_grc TEXT, title_grc TEXT, grade_info TEXT)")
        db.executemany("INSERT INTO catalog (urn, author, title, author_grc, title_grc, source, size)"
                       " VALUES (?,?,?,?,?,?,?)", WORKS)
        db.commit()
        db.close()
        with open(os.path.join(self.out, "wikidata.json"), "w", encoding="utf-8") as f:
            json.dump(WIKIDATA, f)
        recs = [
            record("Vat.gr.90", [("Vat.gr.90", 0, None, None, None, None),
                                 ("Legatura", 1, 0, 0, "Piatto", "Piatto"),
                                 ("2r-6v Phalaris (Lucianus, 120-c. 180). Greco", 1, 28, 37, "2r", "6v"),
                                 ("101r-108v Reviviscentes sive piscator (Lucianus, 120-c. 180). Greco", 1, 200, 215,
                                  "101r", "108v")], date="sec. IX-X"),
            record("Urb.gr.118", [("Demosthenes, 384-322 a.C.: Orationes", 0, None, None, None, None),
                                  ("1r-5v Olynthiaca II", 1, 10, 20, "1r", "5v"),        # the author from above
                                  ("6r-9v Olynthiaca", 1, 21, 28, "6r", "9v"),          # which one? a close call
                                  ("10r-12v Lucianus: Phalaris (fragmentum)", 1, 29, 34, "10r", "12v")],
                   date="sec. XIV", microfilm=True),
            record("Pal.lat.1", [("2r-306r Livius, Titus: Ab urbe condita, Decas III, Lib. XXI-XXX", 1, 3, 600,
                                  "2r", "306r"),
                                 ("307r Anonymus: Phalaris", 1, 601, 601, "307r", "307r")], date="1460"),
        ]
        with open(os.path.join(self.out, "vatican.jsonl"), "w", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.write(json.dumps({"id": "Vat.gr.2", "library": "vatican", "error": "HTTP 404"}) + "\n")
        self.list = os.path.join(self.dir.name, "manuscripts.json")
        hand_list(self.list)

    def tearDown(self):
        self.dir.cleanup()

    def found(self):
        with open(os.path.join(self.out, "matches.json"), encoding="utf-8") as f:
            return {(x["urn"].rsplit(":", 1)[1], x["id"]): x for x in json.load(f)}

    def test_matches(self):
        mm.match(self.out, self.db)
        got = self.found()
        phal = got[("tlg0062.tlg001", "Vat.gr.90")]
        self.assertEqual((phal["status"], phal["from"], phal["to"], phal["covers"], phal["date"]),
                         ("auto", "2r", "6v", "full", "9th–10th century"))
        self.assertEqual(got[("tlg0062.tlg019", "Vat.gr.90")]["status"], "auto")          # X sive Y
        self.assertEqual(got[("tlg0014.tlg002", "Urb.gr.118")]["status"], "auto")         # II, not 1 or 3
        self.assertEqual(got[("tlg0062.tlg001", "Urb.gr.118")]["covers"], "fragments")
        liv = got[("phi0914.phi001", "Pal.lat.1")]
        self.assertEqual((liv["status"], liv["covers"]), ("auto", "partial"))
        close = [x for x in got.values() if x["from"] == "6r"]
        self.assertTrue(all(x["status"] == "review" for x in close), close)
        self.assertNotIn(("tlg0062.tlg001", "Pal.lat.1"), got)                            # anonymous: left alone
        with open(os.path.join(self.out, "matches.txt"), encoding="utf-8") as f:
            self.assertIn("== review:", f.read())

    def test_decisions_overrule(self):
        mm.match(self.out, self.db)
        close = next(x for x in self.found().values() if x["from"] == "6r")
        phal = self.found()[("tlg0062.tlg001", "Vat.gr.90")]
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump({close["key"]: True, phal["key"]: False}, f)
        mm.match(self.out, self.db)
        got = self.found()
        self.assertEqual(got[(close["urn"].rsplit(":", 1)[1], "Urb.gr.118")]["status"], "yes")
        self.assertEqual(got[("tlg0062.tlg001", "Vat.gr.90")]["status"], "no")

    def test_added_to_the_list(self):
        with open(self.list, encoding="utf-8") as f:
            before = f.read()
        old = json.loads(before)
        mm.match(self.out, self.db)
        mm.add(self.out, self.list)
        with open(self.list, encoding="utf-8") as f:
            after = f.read()
        new = json.loads(after)
        self.assertTrue(after.startswith(before[:before.index("tlg0062.tlg001")]))      # what was there stays put
        texts = {t["urn"]: t for t in new["texts"]}
        self.assertEqual(len(texts), len(new["texts"]))
        # Phalaris had Vat. gr. 90 by hand: not again, but the fragment in Urb. gr. 118 joins it
        phal = texts[f"{LUCIAN}.tlg001"]["manuscripts"]
        self.assertEqual([m["manifest"].split("MSS_")[1][:-14] for m in phal], ["Vat.gr.90", "Urb.gr.118"])
        self.assertEqual(phal[0], next(t for t in old["texts"] if t["urn"] == f"{LUCIAN}.tlg001")["manuscripts"][0])
        frag = phal[1]
        self.assertEqual((frag["name"], frag["covers"], frag["range"]), ("Urb. gr. 118", "fragments", ["10r", "12v"]))
        self.assertIn("microfilm", frag["note"])
        self.assertIn('contents list: "Lucianus: Phalaris (fragmentum)"', frag["note"])
        dem = texts[f"{DEM}.tlg002"]
        self.assertEqual((dem["title"], dem["manuscripts"][0]["shelfmark"]),
                         ("Demosthenes, Olynthiac 2", "Vatican City, Biblioteca Apostolica Vaticana, Urb. gr. 118"))
        self.assertNotIn(f"{DEM}.tlg001", texts)                     # the close call isn't added
        for t in new["texts"]:
            for x in t["manuscripts"]:
                self.assertTrue(manuscripts.usable(x), x)
        # added again: nothing changes
        mm.add(self.out, self.list)
        with open(self.list, encoding="utf-8") as f:
            self.assertEqual(f.read(), after)

    def test_no_more_than_so_many_for_a_text(self):
        recs = [record(f"Vat.gr.{900 + i}", [("1r-9v Lucianus: Phalaris", 1, 2, 19, "1r", "9v")]) for i in range(12)]
        with open(os.path.join(self.out, "vatican.jsonl"), "w", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r) + "\n")
        mm.match(self.out, self.db)
        mm.add(self.out, self.list)
        with open(self.list, encoding="utf-8") as f:
            t = next(t for t in json.load(f)["texts"] if t["urn"] == f"{LUCIAN}.tlg001")
        self.assertEqual(sum("contents list:" in m["note"] for m in t["manuscripts"]), mm.PER_TEXT)


class TiesTest(unittest.TestCase):
    """Two works that a heading fits about as well."""

    WORKS = [
        ("urn:cts:greekLit:tlg0014.tlg004", "Demosthenes", "First Philippic", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0014.tlg010", "Demosthenes", "Fourth Philippic", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0010.tlg013", "Isocrates", "To Nicocles", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0010.tlg014", "Isocrates", "Nicocles or the Cyprians", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0093.ogl001", "Theophrastus", "De odoribus", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0093.tlg010x01", "Theophrastus", "De Odoribus", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0093.tlg004", "Theophrastus", "De lapidibus", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg0652.tlg001", "Philostratus Minor", "Imagines", "", "", "greekLit", 60000),
        ("urn:cts:greekLit:tlg1600.tlg001", "Philostratus the Lemnian", "Imagines", "", "", "greekLit", 60000),
    ]
    WIKIDATA = {"authors": {"tlg0014": ["Demosthenes"], "tlg0010": ["Isocrates"], "tlg0093": ["Theophrastus"],
                            "tlg0652": ["Philostratus"], "tlg1600": ["Philostratus"]},
                "works": {"tlg0014": {"Q1": ["First Philippic", "Dem. 4", "Philippica I"],
                                      "Q2": ["Fourth Philippic", "Dem. 10", "Philippica IV"]},
                          "tlg0010": {"Q3": ["To Nicocles", "A Nicocles", "Ad Nicoclem"],
                                      "Q4": ["Nicocles or the Cyprians", "Nicocles"]}}}

    def setUp(self):
        self.addCleanup(setattr, mm, "RULES", mm.RULES)
        mm.RULES = []                                # the shipped answers are tested apart
        quiet = contextlib.redirect_stdout(io.StringIO())     # the tools' progress lines
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.dir = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.dir.name, "harvest")
        os.mkdir(self.out)
        self.db = os.path.join(self.dir.name, "library.db")
        db = sqlite3.connect(self.db)
        db.execute("CREATE TABLE catalog (urn TEXT PRIMARY KEY, author TEXT, title TEXT, source TEXT, edition TEXT,"
                   " size INTEGER, author_grc TEXT, title_grc TEXT, grade_info TEXT)")
        db.executemany("INSERT INTO catalog (urn, author, title, author_grc, title_grc, source, size)"
                       " VALUES (?,?,?,?,?,?,?)", self.WORKS)
        db.commit()
        db.close()
        with open(os.path.join(self.out, "wikidata.json"), "w", encoding="utf-8") as f:
            json.dump(self.WIKIDATA, f)
        r = record("Pal.gr.172", [("Demosthenes, Philippica 4", 1, 10, 30, "#11", "#31"),
                                  ("Isocrates, Nicocles", 1, 31, 50, "#32", "#51"),
                                  ("Theophrastus, De Odoribus (usque ad cap. 20)", 1, 51, 60, "#52", "#61"),
                                  ("Philostratus, Imagines", 1, 61, 100, "#62", "#101")])
        with open(os.path.join(self.out, "palatina.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(r) + "\n")

    def tearDown(self):
        self.dir.cleanup()

    def found(self):
        mm.match(self.out, self.db)
        with open(os.path.join(self.out, "matches.json"), encoding="utf-8") as f:
            everything = json.load(f)
        return {x["from"]: x for x in everything}, everything

    def test_ties(self):
        by_page, everything = self.found()
        self.assertEqual((by_page["#11"]["work"], by_page["#11"]["status"]),
                         ("Demosthenes, Fourth Philippic", "auto"))          # "Dem. 4" is the First's speech number
        self.assertEqual((by_page["#32"]["work"], by_page["#32"]["status"]),
                         ("Isocrates, Nicocles or the Cyprians", "auto"))    # not "A Nicocles"
        odor = [x for x in everything if x["from"] == "#52"]                  # both of the catalog's copies
        self.assertEqual(sorted(x["urn"].rsplit(".", 1)[1] for x in odor), ["ogl001", "tlg010x01"])
        self.assertTrue(all(x["status"] == "auto" and x["covers"] == "partial" for x in odor), odor)
        self.assertEqual(by_page["#62"]["status"], "review")                 # the elder or the younger?

    def test_rules_answer_close_calls_and_a_decision_comes_first(self):
        mm.RULES = [(re.compile(r"Philostratus Minor, Imagines"), re.compile(r"^Philostratus, Imagines"),
                     "urn:cts:greekLit:tlg1600.tlg001"),
                    (re.compile(r"Fourth Philippic"), re.compile(r"Philippica 4"), False),
                    (re.compile(r"Theophrastus"), re.compile(r"Odoribus"), "fragments")]
        by_page, everything = self.found()
        self.assertEqual((by_page["#62"]["work"], by_page["#62"]["status"]), ("Philostratus the Lemnian, Imagines", "yes"))
        self.assertEqual(by_page["#11"]["status"], "no")                  # a no overrules a sure match
        self.assertTrue(all(x["covers"] == "fragments" and x["status"] == "yes"
                            for x in everything if x["from"] == "#52"))
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump({by_page["#11"]["key"]: True}, f)
        by_page, _ = self.found()
        self.assertEqual(by_page["#11"]["status"], "yes")

    def test_a_decision_can_name_the_work_and_how_much_is_there(self):
        by_page, _ = self.found()
        with open(os.path.join(self.out, "decisions.json"), "w", encoding="utf-8") as f:
            json.dump({by_page["#62"]["key"]: "urn:cts:greekLit:tlg1600.tlg001",
                       by_page["#32"]["key"]: "fragments"}, f)
        by_page, _ = self.found()
        self.assertEqual((by_page["#62"]["urn"], by_page["#62"]["work"], by_page["#62"]["status"]),
                         ("urn:cts:greekLit:tlg1600.tlg001", "Philostratus the Lemnian, Imagines", "yes"))
        self.assertEqual((by_page["#32"]["covers"], by_page["#32"]["status"]), ("fragments", "yes"))


class ShippedRulesTest(unittest.TestCase):
    """tools/harvest_decisions.py: every rule can be read and answers in a way the matcher knows."""

    def test_the_rules(self):
        import harvest_decisions
        self.assertGreater(len(harvest_decisions.RULES), 100)
        for work, heading, answer in harvest_decisions.RULES:
            re.compile(work), re.compile(heading)
            self.assertTrue(answer in (True, False) or answer in mm.COVERS
                            or (isinstance(answer, str) and re.fullmatch(r"urn:cts:(greekLit|latinLit):[a-z]+\d{4}[a-z]?\.\w+", answer)),
                            (work, heading, answer))
        self.assertEqual(len(mm.RULES), len(harvest_decisions.RULES))


class HarvestTest(unittest.TestCase):
    """tools/harvest_manuscripts.py's Vatican harvest, from a saved list and a stand-in for the library."""

    def setUp(self):
        quiet = contextlib.redirect_stdout(io.StringIO())     # the tools' progress lines
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        import harvest_manuscripts
        self.hm = harvest_manuscripts
        self.dir = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.dir.name, "out")
        os.makedirs(os.path.join(self.out, "lists"))
        with open(os.path.join(self.out, "lists", "vatican-Test.gr.html"), "w", encoding="utf-8") as f:
            f.write('<ul><li><a href="/mss/edition/MSS_Test.gr.1" data-item-id="x">Test.gr.1</a></li>'
                    '<li><a class="low-quality" href="/mss/edition/MSS_Test.gr.2" data-item-id="x">Test.gr.2</a></li>'
                    '<li><a href="/mss/edition/bav_test_gr_3" data-item-id="x">Test.gr.3</a></li></ul>')
        self.asked = []
        self.saved = (self.hm.fetch, self.hm.PAUSE, os.getcwd())
        self.hm.fetch, self.hm.PAUSE = self.fake, 0
        self.cwd = os.path.join(self.dir.name, "cwd")
        os.mkdir(self.cwd)
        os.chdir(self.cwd)                       # nothing may be written here

    def tearDown(self):
        self.hm.fetch, self.hm.PAUSE, cwd = self.saved
        os.chdir(cwd)
        self.dir.cleanup()

    def fake(self, url):
        self.asked.append(url)
        if "Pal.gr.140" in url:                  # 366 pictures: covers, 1r … 174v, the colour chart
            labels = ["piatto.anteriore", "controguardia", "guardia.Ir", "guardia.Iv", "guardia.IIr", "guardia.IIv"]
            labels += [f"{n}{s}" for n in range(1, 175) for s in "rv"]
            labels += [f"x{i}" for i in range(366 - len(labels) - 1)] + ["colorchecker"]
            canvases = [{"@id": f"{url}/c{i}", "label": lab, "width": 10, "height": 10,
                         "images": [{"resource": {"service": {"@id": f"https://img.test/{i}"}}}]}
                        for i, lab in enumerate(labels)]
            return json.dumps({"@context": "http://iiif.io/api/presentation/2/context.json", "@id": url,
                               "label": "x", "sequences": [{"canvases": canvases}]}).encode()
        if "Test.gr.2" in url:
            import urllib.error
            raise urllib.error.HTTPError(url, 404, "gone", {}, io.BytesIO(b""))
        canvases = [{"@id": f"{url}/c{i}", "label": f"{i}r", "width": 10, "height": 10,
                     "images": [{"resource": {"service": {"@id": f"https://img.test/{i}"}}}]} for i in range(1, 6)]
        return json.dumps({"@context": "http://iiif.io/api/presentation/2/context.json", "@id": url,
                           "label": "x", "metadata": [{"label": "Date", "value": "sec. X"}],
                           "sequences": [{"canvases": canvases}],
                           "structures": [{"@id": f"{url}/r1", "label": "2r-4r Lucianus: Phalaris",
                                           "canvases": [f"{url}/c2", f"{url}/c3", f"{url}/c4"]}]}).encode()

    def test_harvest(self):
        self.hm.harvest_vatican(self.out, ["Test.gr"])
        self.assertEqual(os.listdir(self.cwd), [])
        with open(os.path.join(self.out, "vatican.jsonl"), encoding="utf-8") as f:
            recs = {r["id"]: r for r in map(json.loads, f)}
        self.assertEqual(sorted(recs), ["Test.gr.1", "Test.gr.2", "Test.gr.3"])
        self.assertTrue(recs["Test.gr.2"]["microfilm"] and recs["Test.gr.2"]["gone"])
        self.assertEqual(recs["Test.gr.3"]["manifest"], "https://digi.vatlib.it/iiif/bav_test_gr_3/manifest.json")
        c = recs["Test.gr.1"]["contents"][0]
        self.assertEqual((c["label"], c["from"], c["to"]), ("2r-4r Lucianus: Phalaris", "2r", "4r"))
        self.assertEqual(recs["Test.gr.1"]["meta"]["Date"], "sec. X")
        n = len(self.asked)                      # again: only what's left (nothing)
        self.hm.harvest_vatican(self.out, ["Test.gr"])
        self.assertEqual(len(self.asked), n)


    def test_heidelbergs_contents_on_the_vaticans_pictures(self):
        def vat(n, pages):
            return {"id": f"Pal.gr.{n}", "library": "vatican", "fond": "Pal.gr", "microfilm": False, "pages": pages,
                    "manifest": f"https://digi.vatlib.it/iiif/MSS_Pal.gr.{n}/manifest.json", "meta": {"Date": "sec. XIV"},
                    "contents": []}
        with open(os.path.join(self.out, "vatican.jsonl"), "w", encoding="utf-8") as f:
            for r in (vat(140, 366), vat(141, 300)):            # 141: not the same photographs
                f.write(json.dumps(r) + "\n")
        top = [{"class_s": "meta", "level_i": 0, "id": f"digi.ub.uni-heidelberg.de/diglit/bav_pal_gr_{n}",
                "lastpage_i": last, "meta_title_txt": ["Hellenica"], "meta_date_txt": ["1. Hälfte 14. Jh."]}
               for n, last in ((140, 365), (141, 365))]
        with open(os.path.join(self.out, "lists", "heidelberg-palatini-graeci.json"), "w", encoding="utf-8") as f:
            json.dump({"_hl_meta": {"response": {"docs": top}}}, f)
        parts = [{"class_s": "meta", "level_i": 1, "id": f"digi.ub.uni-heidelberg.de/diglit/bav_pal_gr_{n}$0001",
                  "parent_ids": [f"digi.ub.uni-heidelberg.de/diglit/bav_pal_gr_{n}"], "firstpage_i": 7,
                  "lastpage_i": 354, "meta_title_txt": ["Xenophon, Hellenica"]} for n in (140, 141)]
        with open(os.path.join(self.out, "lists", "heidelberg-palatini-graeci-contents.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"numFound": 2, "docs": parts}, f)
        self.hm.palatina(self.out)
        self.assertEqual(self.asked, ["https://digi.vatlib.it/iiif/MSS_Pal.gr.140/manifest.json"])
        with open(os.path.join(self.out, "palatina.jsonl"), encoding="utf-8") as f:
            recs = [json.loads(line) for line in f]
        self.assertEqual([r["id"] for r in recs], ["Pal.gr.140"])
        r = recs[0]
        self.assertEqual((r["name"], r["described_by"], r["meta"]["Date"]),
                         ("Pal. gr. 140", "Heidelberg University Library", "1. Hälfte 14. Jh."))
        self.assertEqual([(c["label"], c["depth"], c["first"], c["from"], c["to"]) for c in r["contents"]],
                         [("Hellenica", 0, None, "", ""), ("Xenophon, Hellenica", 1, 6, "1r", "174v")])
        self.hm.palatina(self.out)                       # the labels are kept: not asked for again
        self.assertEqual(len(self.asked), 1)
        e = mm.manuscript_entry({"id": r["id"], "library": "vatican", "name": r["name"], "holder": r["holder"],
                                 "described_by": r["described_by"], "from": "1r", "to": "174v",
                                 "label": "Xenophon, Hellenica", "microfilm": False, "date": "first half of the "
                                 "14th century", "manifest": r["manifest"], "covers": "full"})
        self.assertEqual(e["note"], 'Ff. 1r–174v (Heidelberg University Library\'s contents list: '
                                    '"Xenophon, Hellenica").')
        self.assertEqual(e["shelfmark"], "Vatican City, Biblioteca Apostolica Vaticana, Pal. gr. 140")


if __name__ == "__main__":
    unittest.main()
