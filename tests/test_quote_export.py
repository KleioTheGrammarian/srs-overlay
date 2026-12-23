"""Saved quotes exported for a paper: the formats (texts/quote_export.py), the editions they name (texts/editions.py) and
the window that saves them (ui/quote_export_dialog.py).

Run with:  python -m unittest tests.test_quote_export -v
"""
import html.parser
import os
import re
import tempfile
import unittest
from unittest import mock

from maintenance import list_editions
from scriptorium.texts import editions, quote_export
from scriptorium.texts.editions import Printed
from scriptorium.texts.quote_export import Source, as_bibtex, as_html, as_text, described
from scriptorium.texts.quotes import Quote
from scriptorium.ui.quote_export_dialog import QuoteExportDialog
from tests.test_quotes_window import APOLOGY, GAUL, TabTest

BURNET = Printed("Platonis Opera", "1", ("John Burnet",), "Oxford", "Clarendon Press", "1905", "", "https://archive.org/x?a=1&b=2")
EDITION = APOLOGY + ".perseus-grc2"
PLATO = Source(APOLOGY, "Plato", "Apology", EDITION, BURNET)


def quote(n, urn, author, title, cite, text, verse=False) -> Quote:
    return Quote(n, urn, {"author": author, "title": title, "author_grc": "", "title_grc": ""}, cite, verse, text, [], (0, 0),
                 (0, 0), "", 0)


ONE = quote(1, APOLOGY, "Plato", "Apology", "17a", "ὅτι μὲν ὑμεῖς, ὦ ἄνδρες Ἀθηναῖοι")
TWO = quote(2, "urn:cts:latinLit:phi0690.phi003", "Vergil", "Aeneid", "1.1–2", "Arma virumque canō\nItaliam <fato>", True)
OWN = quote(3, "urn:cts:greekLit:own.t1", "", "Ἡ ἀρχή", "", "50% & {more}_#1")


class FormatTest(unittest.TestCase):
    def test_an_edition(self):
        self.assertEqual(described(PLATO), "Plato, Apology. In Platonis Opera, vol. 1, edited by John Burnet. Oxford: Clarendon "
                         f"Press, 1905. Text from the Perseus Digital Library ({EDITION}).")
        three = BURNET._replace(editors=("A. B.", "C. D.", "E. F."), volume="", series="Loeb Classical Library", place="")
        self.assertEqual(described(PLATO._replace(book=three, edition="")), "Plato, Apology. In Platonis Opera, edited by "
                         "A. B., C. D. and E. F. Loeb Classical Library. Clarendon Press, 1905.")
        self.assertIn("Platonis Opera, vols. 1–5, edited", described(PLATO._replace(book=BURNET._replace(volume="1–5"))))
        self.assertEqual(described(Source("x", "", "Ἡ ἀρχή", "", None)), "Ἡ ἀρχή.")

    def test_text(self):
        got = as_text([("", [ONE]), ("On war", [TWO, OWN])], [PLATO])
        self.assertEqual(got.split("\n\n"), [
            "ὅτι μὲν ὑμεῖς, ὦ ἄνδρες Ἀθηναῖοι\n(Plato, Apology 17a)", "ON WAR",
            "Arma virumque canō\nItaliam <fato>\n(Vergil, Aeneid 1.1–2)", "50% & {more}_#1\n(Ἡ ἀρχή)", "EDITIONS",
            described(PLATO) + "\n"])

    def test_html(self):
        got = as_html([("A & B", [ONE, TWO, OWN])], [PLATO])
        self.assertIn("<h1>A &amp; B</h1>", got)
        self.assertIn('<span lang="grc" style="mso-no-proof: yes">ὅτι μὲν ὑμεῖς, ὦ ἄνδρες Ἀθηναῖοι</span> \n(Plato, <i>Apology'
                      "</i> 17a)</blockquote>", got)
        self.assertIn("Arma virumque canō<br>\nItaliam &lt;fato&gt;</span><br>\n(Vergil, <i>Aeneid</i> 1.1–2)", got)
        self.assertIn("\n(<i>Ἡ ἀρχή</i>)", got)
        self.assertIn("Plato, <i>Apology</i>. In <i>Platonis Opera</i>, vol. 1, edited by John Burnet.", got)
        self.assertIn('<a href="https://archive.org/x?a=1&amp;b=2">Scan</a>', got)
        stack = []

        class Check(html.parser.HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag not in ("meta", "br"):
                    stack.append(tag)

            def handle_endtag(self, tag):
                assert stack.pop() == tag
        Check().feed(got)
        self.assertEqual(stack, [])

    def test_bibtex(self):
        own = Source(OWN.urn, "", "Ἡ ἀρχή", "", None)
        got = as_bibtex([("", [ONE, OWN, ONE])], [PLATO, own, own])
        first, second, third = got.split("\n\n@")
        self.assertTrue(first.startswith("@incollection{plato-apology,\n  author = {{Plato}},\n  title = {{Apology}},\n  booktitle "
                                         "= {{Platonis Opera}},\n  volume = {1},\n  editor = {John Burnet},\n"), first)
        self.assertIn("url = {https://archive.org/x?a=1&b=2}", first)
        self.assertEqual(first.count("17a: ὅτι"), 2)
        self.assertTrue(second.startswith("misc{text,"), second)
        self.assertIn(r"annote = {50\% \& \{more\}\_\#1}", second)
        self.assertTrue(third.startswith("misc{text-2,"), third)
        for entry in got.replace(r"\{", "").replace(r"\}", "").split("\n}\n"):
            self.assertIn(entry.count("{") - entry.count("}"), (0, 1))
        homer = Source("u", "Homer", "Iliad", "", BURNET._replace(year="1908–1920", editors=("D. Monro", "T. Allen")))
        got = as_bibtex([("", [ONE])], [homer])
        self.assertIn("year = {1908--1920}", got)
        self.assertIn("editor = {D. Monro and T. Allen}", got)

    def test_sources(self):
        got = quote_export.sources([TWO, ONE, OWN, ONE], {OWN.urn: "", APOLOGY: EDITION}.get)
        self.assertEqual([(s.author, s.title) for s in got], [("", "Ἡ ἀρχή"), ("Plato", "Apology"), ("Vergil", "Aeneid")])
        self.assertEqual((got[0].edition, got[0].book), ("", None))
        self.assertEqual(got[1].book.editors, ("John Burnet",))
        self.assertEqual(got[2].edition, "urn:cts:latinLit:phi0690.phi003.perseus-lat2", "it's not in the library any more")

    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for ending, start in ((".txt", b"\xef\xbb\xbf"), (".html", b"<!DOCTYPE"), (".bib", b"@incollection")):
                path = os.path.join(folder, "q" + ending)
                quote_export.write(path, [("", [ONE])], [PLATO], ending)
                with open(path, "rb") as f:
                    written = f.read()
                self.assertTrue(written.startswith(start))
                self.assertIn(ONE.text, written.decode("utf-8-sig"))


class EditionsTest(unittest.TestCase):
    def test_the_list(self):
        books = editions.the_list()
        self.assertGreater(len(books), 2100)
        for name, book in books.items():
            self.assertRegex(name, r"^[\w-]+\.[\w-]+\.[\w-]+$")
            self.assertTrue(book.title and book.publisher, name)
            self.assertRegex(book.year, r"^\d{4}(–\d{2,4})?$", name)
            self.assertRegex(book.link, r"^(https?://\S+)?$", name)
            self.assertIsNone(re.search("[<>&\t]|  ", " ".join((book.title, *book.editors, book.place))), name)
        self.assertGreater(sum(bool(b.editors) for b in books.values()) / len(books), 0.99)
        self.assertIsNone(editions.printed("urn:cts:greekLit:tlg9999.tlg001.perseus-grc1"))
        self.assertEqual(editions.only_edition("urn:cts:greekLit:tlg9999.tlg001"), "")
        self.assertEqual([editions.collection(e) for e in ("x.1st1K-grc1", "x.opp-grc2", "x.perseus-lat2")],
                         [editions.FIRST1K, editions.FIRST1K, editions.PERSEUS])

    def test_reading_a_header(self):
        def tei(source):
            return (f'<TEI><teiHeader><fileDesc><sourceDesc>{source}</sourceDesc></fileDesc></teiHeader><text><body><div n="urn:'
                    'cts:latinLit:phi0474.phi001.perseus-lat2"/></body></text></TEI>')
        got = list_editions.read(tei(
            "<biblStruct><monogr><title>Orationes</title><title type='sub'>x</title><editor>A. C. Clark,</editor><editor role="
            "'translator'>No One</editor><imprint><pubPlace>Oxonii</pubPlace><publisher>Clarendon</publisher><date type="
            "'reprint'>1950</date><date>1908</date></imprint><biblScope unit='volume'>2-3</biblScope></monogr><series><title>"
            "Scriptorum Classicorum Bibliotheca Oxoniensis</title></series><ref type='login_restricted' target='https://a'/>"
            "<ref target='https://b'/></biblStruct>"))
        self.assertEqual(got, ("phi0474.phi001.perseus-lat2", Printed(
            "Orationes", "2–3", ("A. C. Clark",), "Oxford", "Clarendon Press", "1908", "Oxford Classical Texts", "https://b")))
        bare = list_editions.read(tei("<bibl><title>T</title><editor>E</editor><publisher>P</publisher><date>1900</date></bibl>"))
        self.assertEqual(bare[1], Printed("T", "", ("E",), "", "P", "1900"))
        for nothing in ("", "<p>Typed in</p>", "<biblStruct><monogr><title>T</title></monogr></biblStruct>", "<bibl"):
            self.assertIsNone(list_editions.read(tei(nothing)), nothing)


class WindowTest(TabTest):
    """Export… on the Saved Quotes tab. (Only these tests: TabTest's own are in test_quotes_window.)"""

    def export(self, dialog, name="Quotes"):
        path = os.path.join(self.folder, name + dialog.ending.get())
        with mock.patch("tkinter.filedialog.asksaveasfilename", return_value=path), \
                mock.patch("tkinter.messagebox.showinfo") as told:
            dialog.save()
        self.assertTrue(told.called)
        with open(path, encoding="utf-8-sig") as f:
            return f.read()

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def test_all_by_category(self):
        cat = self.category("Beginnings", self.gaul, self.homer)
        d = QuoteExportDialog(self.tab)
        self.assertEqual((d.choices[""], d.which.get()), ("All 3", ""))
        d.ending.set(".txt")
        got = self.export(d)
        self.assertLess(got.index("BEGINNINGS"), got.index(self.gaul.text))
        self.assertEqual(got.count("\n(Plato, Apology"), 1)
        self.choose(cat)
        d = QuoteExportDialog(self.tab)
        self.assertEqual(d.choices, {"": "All 3", cat: "Those in Beginnings (2)"})
        d.which.set(cat)
        self.assertEqual([[q.item for q in quotes] for _, quotes in d.groups()], [[self.homer.item, self.gaul.item]])
        d.top.destroy()

    def test_the_one_chosen_or_found(self):
        self.choose(self.plato.item)
        d = QuoteExportDialog(self.tab)
        self.assertEqual(d.choices[self.plato.item], f"The one chosen: Plato, Apology {self.plato.cite}")
        d.which.set(self.plato.item)
        self.assertIn(self.plato.text, self.export(d))
        self.search("gallia")
        self.choose(self.gaul.item)
        d = QuoteExportDialog(self.tab)
        self.assertEqual(d.choices[""], "The one that your search and filters leave")
        self.assertEqual([q.urn for _, quotes in d.groups() for q in quotes], [GAUL])
        d.top.destroy()

    def test_it_cant_be_saved(self):
        d = QuoteExportDialog(self.tab)
        with mock.patch("tkinter.filedialog.asksaveasfilename", return_value=os.path.join(self.folder, "no", "x.html")), \
                mock.patch("tkinter.messagebox.showerror") as told:
            d.save()
        self.assertTrue(told.called)
        self.assertTrue(d.top.winfo_exists(), "to try somewhere else")
        with mock.patch("tkinter.filedialog.asksaveasfilename", return_value=""):
            d.save()
        d.top.destroy()


def load_tests(loader, tests, pattern):
    """TabTest is only what WindowTest is made from: its own tests aren't run again."""
    suite = unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (FormatTest, EditionsTest))
    suite.addTests(WindowTest(name) for name in vars(WindowTest) if name.startswith("test_"))
    return suite


if __name__ == "__main__":
    unittest.main()
