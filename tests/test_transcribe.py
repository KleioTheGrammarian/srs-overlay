"""Reading a manuscript yourself: what you typed is found in the printed text and compared with it (texts/transcribe.py,
lang/scribes.py), in the manuscript window and for a cutout (ui/reading_panel.py). The pages come from the fake library of
test_manuscript_window on this computer; everything is in a temporary folder.

Run with:  python -m unittest tests.test_transcribe -v

Small windows open while it runs, nearly see-through."""
import os
import random
import re
import tkinter as tk
import unittest

from scriptorium.lang.scribes import GREEK, HANDS, LATIN, has_bar
from scriptorium.texts.page_readings import PageReadings
from scriptorium.texts.transcribe import DIFFERS, EXTRA, MISSING, OUTSIDE, SHORT, SPELLED, Printed, match
from scriptorium.ui import manuscript_window as manuscript, reading_panel
from tests import test_cutouts_window as cw, test_manuscript_window as mw
from tests.test_concordance import make_library

ILIAD = [("1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"), ("1.2", "l", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,"),
         ("1.3", "l", "πολλὰς δ’ ἰφθίμους ψυχὰς Ἄϊδι προΐαψεν"), ("1.4", "l", "ἡρώων, αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν"),
         ("1.5", "l", "οἰωνοῖσί τε πᾶσι, Διὸς δ’ ἐτελείετο βουλή,"), ("1.6", "l", "ἐξ οὗ δὴ τὰ πρῶτα διαστήτην ἐρίσαντε"),
         ("1.7", "l", "Ἀτρεΐδης τε ἄναξ ἀνδρῶν καὶ δῖος Ἀχιλλεύς."), ("", "h", "Β"),
         ("1.8", "l", "τίς τ’ ἄρ σφωε θεῶν ἔριδι ξυνέηκε μάχεσθαι;")]
JOHN = [("1.1", "p", "Ἐν ἀρχῇ ἦν ὁ λόγος, καὶ ὁ λόγος ἦν πρὸς τὸν θεόν, καὶ θεὸς ἦν ὁ λόγος."),
        ("1.3", "p", "πάντα δι’ αὐτοῦ ἐγένετο, καὶ χωρὶς αὐτοῦ ἐγένετο οὐδὲ ἕν."),
        ("1.6", "p", "Ἐγένετο ἄνθρωπος ἀπεσταλμένος παρὰ θεοῦ, ὄνομα αὐτῷ Ἰωάννης·")]
CAESAR = [("1.1.1", "p", "Gallia est omnis divisa in partes tres, quarum unam incolunt Belgae, aliam Aquitani, tertiam qui "
           "ipsorum lingua Celtae, nostra Galli appellantur."),
          ("1.1.2", "p", "Hi omnes lingua, institutis, legibus inter se differunt."),
          ("1.1.3", "p", "Horum omnium fortissimi sunt Belgae, propterea quod a cultu atque humanitate provinciae longissime absunt.")]
WORDS = ("ἄνθρωπος λόγος πόλις ναῦς θεός ἀνήρ γυνή παῖς ὁδός ἔργον χείρ ἡμέρα νύξ ὕδωρ πῦρ γῆ οὐρανός ἥλιος θάλασσα "
         "ἵππος κύων λέων δένδρον οἶκος ξένος φίλος πόλεμος εἰρήνη νόμος δίκη").split()


def text(its, lang="grc") -> Printed:
    return Printed([(n, *p, []) for n, p in enumerate(its)], lang)


class ReadTest(unittest.TestCase):
    def words(self, its, typed, lang="grc", near=None):
        r = text(its, lang).read(typed, near)
        self.assertIsNotNone(r, typed)
        return [tuple(w) for w in r.words]

    def test_as_it_s_printed(self):
        """Without accents, capitals or spaces, with the scribe's σ, and divided at the end of a line."""
        for typed in ("μηνιν αειδε θεα πηληιαδεω αχιληος ουλομενην η μυρι αχαιοις αλγε εθηκε",
                      "ΜΗΝΙΝΑΕΙΔΕΘΕΑΠΗΛΗΙΑΔΕΩΑΧΙΛΗΟϹΟΥΛΟΜΕΝΗΝΗΜΥΡΙΑΧΑΙΟΙϹΑΛΓΕΕΘΗΚΕ",
                      "μῆνιν ἄειδε θεὰ πηληϊά-\nδεω ἀχιλῆοϲ·\nοὐλομένην ἣ μυρί’ ἀχαιοῖϲ ἄλγε’ ἔθηκε"):
            r = text(ILIAD).read(typed)
            self.assertEqual((r.words, r.cites, r.place, r.letters, r.same), ((), ("1.1", "1.2"), (0, 0), 59, 59), typed)
            self.assertEqual(r.pieces, (("μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", ""), ("\n", ""),
                                        ("οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,", "")))

    def test_a_slip_is_shown_by_its_letter(self):
        r = text(ILIAD).read("πολλας δ ιφθιμους ψυχας αιδι προιαψεν ηρωων αυτους δε ελωρια πευχε κυνεσσιν")
        self.assertEqual([tuple(w) for w in r.words], [(DIFFERS, "πευχε", "τεῦχε")])
        self.assertIn(("τ", DIFFERS), r.pieces)
        self.assertEqual((r.letters - r.same, r.cites), (1, ("1.3", "1.4")))

    def test_another_word_one_more_and_one_less(self):
        self.assertEqual(self.words(ILIAD, "πολλας δ ιφθιμους κεφαλας αιδι προιαψεν"), [(DIFFERS, "κεφαλας", "ψυχὰς")])
        self.assertEqual(self.words(ILIAD, "ηρωων αυτους ελωρια καλα τευχε κυνεσσιν"),
                         [(MISSING, "", "δὲ"), (EXTRA, "καλα", "")])
        self.assertEqual(self.words(ILIAD, "ηρωωναυτουςδεελωριακαλατευχεκυνεσσιν"), [(EXTRA, "καλα", "")])

    def test_how_scribes_spelled(self):
        self.assertEqual(self.words(JOHN, "παντα δι αυτου εγενετω και χωρεις αυτου εγενετο ουδε εν"),
                         [(SPELLED, "εγενετω", "ἐγένετο"), (SPELLED, "χωρεις", "χωρὶς")])
        self.assertEqual(self.words(ILIAD, "ουλομενην η μυρια αχαιοις αλγεα εθηκεν"),
                         [(SPELLED, "μυρια", "μυρί’"), (SPELLED, "αλγεα", "ἄλγε’"), (SPELLED, "εθηκεν", "ἔθηκε")])
        self.assertEqual(self.words(JOHN, "εν αρχηι ην ο λογος και ο λογος ην προς"), [], "an iota written beside")
        self.assertEqual(self.words(CAESAR, "propterea quod a cultu adque umanitate prouincie longissime absunt", "la"),
                         [(SPELLED, "adque", "atque"), (SPELLED, "umanitate", "humanitate")])

    def test_words_written_short(self):
        self.assertEqual(self.words(JOHN, "ην προς τον θ̅ν̅ και θϲ ην ο λογος"), [(SHORT, "θ̅ν̅", "θεόν"), (SHORT, "θϲ", "θεὸς")])
        self.assertEqual(self.words(JOHN, "εγενετο ανος απεσταλμενος παρα θυ ονομα αυτω"),
                         [(SHORT, "ανος", "ἄνθρωπος"), (SHORT, "θυ", "θεοῦ")])
        self.assertEqual(self.words(CAESAR, "quarū unam incolunt belge aliā aquitani tertiam qui ipsoꝝ̅ lingua celte", "la")[:2],
                         [(SHORT, "quarū", "quarum"), (SHORT, "aliā", "aliam")])
        self.assertEqual(self.words(CAESAR, "Hi om̅s lingua institutis legib̅ inter se differūt", "la"),
                         [(SHORT, "om̅s", "omnes"), (SHORT, "legib̅", "legibus"), (SHORT, "differūt", "differunt")])
        self.assertEqual(self.words(CAESAR, "Hi oms lingua institutis legibus inter se differunt", "la"),
                         [(DIFFERS, "oms", "omnes")], "without the line over it")

    def test_letters_that_are_one(self):
        """u and v, i and j, ae and e; but the a and e of two words aren't one, even without a space."""
        for typed in ("gallia est omnis diuisa in partes tres", "Galliaestomnisdiuisainpartestres", "GALLIA EST OMNIS DIVISA"):
            self.assertEqual(self.words(CAESAR, typed, "la"), [])
        self.assertEqual(LATIN.letters("Æneæ caelum cęlum cœpit jam & Gallia est"), "eneecelumcelumcepitiametgalliaest")
        self.assertEqual(GREEK.letters("ᾳ Ϲοφοὶ ϛ ʼΑ’"), "ασοφοιστα")
        for hand in HANDS.values():
            for typed in ("Æneæ & maestae", "ϛάϲιϲ ᾧ ποιεῖ"):
                self.assertEqual("".join(x for x, _ in hand.placed(typed)), hand.letters(typed))
        self.assertEqual((has_bar("θ̅ς"), has_bar("quarū"), has_bar("θεὸς")), (True, True, False))

    def test_from_the_middle_of_a_word_to_the_middle_of_one(self):
        r = text(ILIAD).read("δεω αχιληος ουλομενην η μυρι αχαι")
        self.assertEqual((r.words, r.letters, r.same), ((), 28, 28))
        self.assertEqual((r.pieces[0], r.pieces[-1]), (("Πηληϊά", OUTSIDE), ("οῖς", OUTSIDE)))

    def test_a_line_that_was_left_out(self):
        got = self.words(ILIAD, "πολλας δ ιφθιμους ψυχας αιδι προιαψεν οιωνοισι τε πασι διος δ ετελειετο βουλη")
        self.assertEqual(got, [(MISSING, "", "ἡρώων αὐτοὺς δὲ ἑλώρια τεῦχε κύνεσσιν")])

    def test_what_comes_after_isn_t_missing(self):
        """A last letter that the text doesn't have isn't looked for in the lines after it."""
        r = text(ILIAD).read("πολλας δ ιφθιμους ψυχας αιδι προιαψεν ηρωων αυτους δε ελωρια τευχε κυνεσσιναν")
        self.assertEqual([w.state for w in r.words], [DIFFERS])
        self.assertEqual(r.cites, ("1.3", "1.4"))

    def test_the_right_one_of_two_places(self):
        its = [(str(n), "l", "αὐτὰρ ἐπεὶ πόσιος καὶ ἐδητύος ἐξ ἔρον ἕντο" if n % 40 == 9 else
                " ".join(random.Random(n).choices(WORDS, k=6))) for n in range(200)]
        for near, cite in ((None, "9"), (40, "49"), (100, "89"), (199, "169")):
            self.assertEqual(text(its).read("αυταρ επει ποσιος και εδητυος", near).cites[0], cite, near)

    def test_so_many_wrong_that_only_the_place_helps(self):
        its = [(str(n), "l", " ".join(random.Random(n).choices(WORDS, k=6))) for n in range(400)]
        ls = GREEK.letters(its[250][2])
        typed = "".join("ξ" if k % 5 == 4 else ch for k, ch in enumerate(ls))      # never six right in a row
        self.assertIsNone(text(its).read(typed))
        self.assertEqual(text(its).read(typed, 245).cites, ("250", "250"))

    def test_what_isn_t_in_it(self):
        t = text(ILIAD)
        for typed in ("", "μηνιν", "και τοτε δη σχολιαστης λεγει περι του προοιμιου τουτου", "arma uirumque cano troie"):
            self.assertIsNone(t.read(typed), typed)

    def test_headings_and_names_of_speakers_aren_t_in_it(self):
        self.assertEqual(self.words(ILIAD, "διος αχιλλευς τις τ αρ σφωε θεων"), [])

    def test_every_letter_once(self):
        """Made-up slips, by hundreds: every letter typed is matched once and in order, and the printed text shown is what
        is printed."""
        rnd = random.Random(4)
        its = [(str(n), "l", " ".join(rnd.choices(WORDS, k=6))) for n in range(300)]
        t = text(its)
        for _ in range(60):
            k = rnd.randrange(290)
            ls = GREEK.letters(" ".join(x[2] for x in its[k:k + rnd.randrange(1, 9)]))
            typed = "".join(rnd.choice(("", "ξ", ch + "ο")) if rnd.random() < .1 else ch for ch in ls)
            r = t.read(typed, k)
            shown = "".join(x for x, _ in r.pieces)
            self.assertIn(shown.strip().split("\n")[0], its[r.place[0]][2])
            self.assertTrue(abs(k - r.place[0]) < 2 and r.same > r.letters * 0.8, (k, typed, r))
            start = t.starts[r.place[0]]
            word = [n for n, m in enumerate(re.finditer(r"\S+", " ".join(x[2] for x in its[k:k + 9]))) for _ in GREEK.letters(m.group())]
            pairs = match(typed, t.letters[t.starts[k]:t.starts[k] + len(word)], word)
            self.assertEqual([i for i, _ in pairs if i >= 0], list(range(len(typed))))
            js = [j for _, j in pairs if j >= 0]
            self.assertEqual(js, list(range(js[0], js[0] + len(js))) if js else [], start)


class PanelTest(cw.CutTest):
    """The panel in the manuscript window, and the window for a cutout."""
    def setUp(self):
        super().setUp()
        path = os.path.join(self.dir.name, "text.db")
        make_library(path, {mw.URN: ("Homer", "Iliad", ILIAD)}, [])
        from scriptorium.texts.library import Library
        self.app.library.db.close()
        self.app.library = Library(path)

    def tearDown(self):
        if (w := getattr(self.app, "cutout_reading", None)) is not None:
            w.close()
        super().tearDown()


for name in [n for n in dir(PanelTest) if n.startswith("test_")]:       # (only its own, below)
    setattr(PanelTest, name, None)


def shown(panel) -> str:
    return panel.text.get("1.0", "end") if panel.result.winfo_manager() else ""


def write(panel, typed: str):
    panel.box.delete("1.0", "end")
    panel.box.insert("1.0", typed)


def test_on_a_page(self):
    """What's typed is kept for its page, and compared."""
    w = self.w
    w.go(1)
    w.reading.toggle()
    p = w.reading.panel
    self.assertFalse(w.place_bar.winfo_manager())
    p.compare()
    self.assertIn("Type a line of it first", p.said.cget("text"))
    write(p, "μηνιν")
    p.compare()
    self.assertIn("at least 8 letters", p.said.cget("text"))
    write(p, "αλλα τι λεγει ο σχολιαστης")
    p.compare()
    self.assertIn("isn't in the printed text", p.said.cget("text"))
    self.assertEqual(shown(p), "")
    write(p, "μηνιν αειδε θεα πηληιαδεω αχιλλεος")
    p.compare()
    self.assertEqual(p.said.cget("text"), "1.1: you have 28 of the 29 letters printed there.")
    self.assertIn("αχιλλεος  →  Ἀχιλῆος   a slip, or another word here", shown(p))
    write(p, "μηνιν αειδε θεα πηληιαδεω αχιληος ουλομενην")
    p.compare()
    self.assertEqual(p.said.cget("text"), "1.1 to 1.2: every letter is as printed.")
    w.go(2)
    self.assertEqual((p.typed, shown(p)), ("", ""))
    write(p, "πολλας")
    w.go(1)
    self.assertEqual(p.typed, "μηνιν αειδε θεα πηληιαδεω αχιληος ουλομενην")
    self.assertTrue(w.reading.escape())
    self.assertTrue(w.place_bar.winfo_manager() and not p.winfo_manager())
    self.assertFalse(w.reading.escape())
    w.go(2)
    w.reading.toggle()
    self.assertEqual(p.typed, "πολλας")
    write(p, "")
    w.reading.toggle()
    kept = PageReadings(self.app.store)
    manifest = w.entries[0]["manifest"]
    self.assertEqual([kept.get((mw.URN, manifest, w.manifest.pages[n].id)) for n in (1, 2)],
                     ["μηνιν αειδε θεα πηληιαδεω αχιληος ουλομενην", ""])


def test_what_s_typed_is_kept_when_it_closes(self):
    w = self.w
    w.go(1)
    w.reading.toggle()
    write(w.reading.panel, "μηνιν αειδε")
    page = mw.URN, w.entries[0]["manifest"], w.page.id
    w.choose(1)                                             # another manuscript, whose pages are still to come
    self.assertEqual(PageReadings(self.app.store).get(page), "μηνιν αειδε")
    self.assertTrue(self.wait(lambda: w.page is not None))
    self.assertEqual(w.reading.panel.typed, "")
    write(w.reading.panel, "αλλο")
    page = mw.URN, w.entries[1]["manifest"], w.page.id
    w.close()
    self.assertEqual(PageReadings(self.app.store).get(page), "αλλο")


def test_arrows_move_in_the_box(self):
    """While you type, a key is a letter and not a command."""
    w = self.w
    w.go(1)
    w.reading.toggle()
    w.top.focus_get = lambda: w.reading.panel.box
    w._key(lambda: self.fail("it turned the page"))


def test_a_cutout(self):
    work = {"urn": mw.URN, "author": "Homer", "title": "Iliad"}
    ms = {"name": "Venetus A", "siglum": "A", "shelfmark": "", "manifest": "https://x/v"}
    c = self.app.cutouts.add(cw.png(90, 20), work, ms, ("https://x/12r", "12r"), (0, 0, 90, 20), "1.1", "πολλας δ ιφθιμους")
    told = []
    w = reading_panel.CutoutReading.show(self.app, c, lambda: told.append(1))
    self.root.update()
    self.assertEqual(w.panel.typed, "πολλας δ ιφθιμους")
    w.panel.compare()
    self.assertEqual(w.panel.said.cget("text"), "1.3: every letter is as printed.")
    self.assertEqual(told, [], "nothing changed")
    write(w.panel, "πολλας δ\nιφθιμους ψυχας")
    w.panel.compare()
    self.assertEqual((told, self.app.cutouts.by_id(c.id).label), ([1], "πολλας δ ιφθιμους ψυχας"))
    again = reading_panel.CutoutReading.show(self.app, self.app.cutouts.by_id(c.id), lambda: None)
    self.assertFalse(w.top.winfo_exists())
    self.app.library.delete_work(mw.URN)
    again.panel.compare()
    self.assertIn("isn't in your library any more", again.panel.said.cget("text"))


for f in (test_on_a_page, test_what_s_typed_is_kept_when_it_closes, test_arrows_move_in_the_box, test_a_cutout):
    setattr(PanelTest, f.__name__, f)
    del globals()[f.__name__]
del f, name

if __name__ == "__main__":
    unittest.main()
