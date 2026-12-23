"""Reading a text's TEI file (importing/tei.py), and its titles (importing/names.py), on small made-up files.

Run with:  python -m unittest tests.test_tei -v
"""
import unittest
import xml.etree.ElementTree as ET

from scriptorium.importing.names import greek_title, tei_greek_title, tei_title, work_metadata
from scriptorium.importing.tei import PARSER, citation_units, clean, parse_tei
from scriptorium.texts import old_copies


def tei(body: str, refs: str, titles: str = "<title>A title</title>") -> bytes:
    return (f'<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt>{titles}</titleStmt></fileDesc>'
            f'<encodingDesc><refsDecl>{refs}</refsDecl></encodingDesc></teiHeader>'
            f'<text><body><div type="edition">{body}</div></body></text></TEI>').encode()


PROSE = tei("""<head>ΑΠΟΛΟΓΙΑ</head>
<div type="textpart" subtype="section" n="17"><p><milestone unit="section" n="17a"/>ὅτι μὲν ὑμεῖς, ὦ ἄνδρες
  Ἀθηναῖοι, πεπόνθατε, οὐκ οἶδα· <milestone unit="section" n="17b"/>ἐγὼ δ' οὖν <note>leave this out</note>ἐπελαθόμην.</p></div>
<div type="textpart" subtype="section" n="18"><p><label>ΣΩ.</label> πρῶτον μὲν οὖν δίκαιός εἰμι.</p>
  <p>καὶ ἔπειτα <del>δὲ</del> πρὸς τὰ ὕστερον.</p></div>
<div type="textpart" subtype="section" n="19"><p>English words only</p></div>""",
            '<refState unit="section"/>', '<title xml:lang="grc">Ἀπολογία Σωκράτους</title><title>Apology</title>')
VERSE = tei("""<div type="textpart" subtype="book" n="1"><head>ΡΑΨΩΙΔΙΑ Α</head>
<lg><l n="1">μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος</l><l>οὐλομένην, ἣ μυρί' Ἀχαιοῖς ἄλγε' ἔθηκε,</l></lg>
<sp><speaker>Τροφός</speaker><l n="4">εἴθ' ὤφελ' Ἀργοῦς μὴ διαπτάσθαι σκάφος</l></sp></div>
<div type="textpart" subtype="book" n="2"><l n="1">ἄλλοι μέν ῥα θεοί τε καὶ ἀνέρες ἱπποκορυσταὶ</l></div>""",
            '<cRefPattern n="line"/><cRefPattern n="book"/>')


class PassagesTest(unittest.TestCase):
    def test_prose(self):
        inside = {}
        self.assertEqual(parse_tei(PROSE, sections=inside), [
            ("", "h", "ΑΠΟΛΟΓΙΑ"),
            ("17a", "p", "ὅτι μὲν ὑμεῖς, ὦ ἄνδρες Ἀθηναῖοι, πεπόνθατε, οὐκ οἶδα· ἐγὼ δ’ οὖν ἐπελαθόμην."),
            ("", "sp", "ΣΩ."),
            ("18", "p", "πρῶτον μὲν οὖν δίκαιός εἰμι."),
            ("18", "p", "καὶ ἔπειτα πρὸς τὰ ὕστερον.")])
        (at, section), = inside[1]                  # 17b starts inside the paragraph 17a starts
        self.assertEqual((section, parse_tei(PROSE)[1][2][at:][:3]), ("17b", "ἐγὼ"))

    def test_verse(self):
        self.assertEqual(parse_tei(VERSE), [
            ("", "h", "ΡΑΨΩΙΔΙΑ Α"),
            ("1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος"),
            ("", "l", "οὐλομένην, ἣ μυρί’ Ἀχαιοῖς ἄλγε’ ἔθηκε,"),
            ("", "sp", "Τροφός"),
            ("1.4", "l", "εἴθ’ ὤφελ’ Ἀργοῦς μὴ διαπτάσθαι σκάφος"),
            ("2.1", "l", "ἄλλοι μέν ῥα θεοί τε καὶ ἀνέρες ἱπποκορυσταὶ")])

    def test_only_passages_in_the_text_s_language_are_kept(self):
        self.assertNotIn("English words only", [text for _, _, text in parse_tei(PROSE)])
        self.assertIn("English words only", [text for _, _, text in parse_tei(PROSE, lang="la")])

    def test_the_start_of_a_file(self):
        whole = parse_tei(VERSE)
        self.assertEqual(parse_tei(VERSE[:VERSE.index("<sp>".encode())], partial=True), whole[:3])
        with self.assertRaises(ET.ParseError):
            parse_tei(VERSE[:-100])

    def test_how_it_is_cited(self):
        self.assertEqual(citation_units(ET.fromstring(PROSE)), ["section"])
        self.assertEqual(citation_units(ET.fromstring(VERSE)), ["book", "line"])

    def test_an_abbreviation_and_what_it_stands_for(self):
        """Nepos has both, "Gaium" and "C.": read as they stand they'd be one word, GaiumC."""
        for both in ("<choice><expan>Gaium</expan><abbr>C.</abbr></choice>", "<choice><abbr>C.</abbr><expan>Gaium</expan></choice>",
                     "<abbr><expan>Gaium</expan>C.</abbr>"):
            body = f'<div type="textpart" subtype="chapter" n="4"><p>ferretur, {both} Flaminium et <abbr>L.</abbr> Paulum vicit.</p></div>'
            self.assertEqual(parse_tei(tei(body, '<refState unit="chapter"/>'), lang="la"),
                             [("4", "p", "ferretur, Gaium Flaminium et L. Paulum vicit.")])

    def test_clean(self):
        self.assertEqual(clean("  ἀλλ'  ἐγὼ\n δ᾽ οὖν "), "ἀλλ’ ἐγὼ δ’ οὖν")


class TitlesTest(unittest.TestCase):
    def test_from_the_header(self):
        self.assertEqual([tei_greek_title(PROSE), tei_greek_title(VERSE), tei_title(VERSE)],
                         ["Ἀπολογία Σωκράτους", "", "A title"])

    def test_greek_titles_are_tidied(self):
        self.assertEqual(greek_title("εἰς  ἑαυτὸν."), "Εἰς ἑαυτόν")         # an acute at the end, a capital to start
        self.assertEqual([greek_title("Apology"), greek_title("")], ["", ""])

    def test_from_the_catalogue_files(self):
        ns = 'xmlns:ti="http://chs.harvard.edu/xmlns/cts"'
        group = f'<ti:textgroup {ns}><ti:groupname xml:lang="eng">Plato</ti:groupname></ti:textgroup>'.encode()
        work = (f'<ti:work {ns} urn="urn:cts:greekLit:tlg0059.tlg002" xml:lang="grc"><ti:title xml:lang="eng">Apology'
                '</ti:title><ti:edition urn="urn:cts:greekLit:tlg0059.tlg002.perseus-grc2"><ti:label xml:lang="grc">'
                'Ἀπολογία</ti:label></ti:edition><ti:translation urn="t" xml:lang="eng"/></ti:work>').encode()
        self.assertEqual(work_metadata(work, group),
                         {"title": "Apology", "author": "Plato", "title_grc": "Ἀπολογία",
                          "editions": ["urn:cts:greekLit:tlg0059.tlg002.perseus-grc2"]})
        work = (f'<ti:work {ns} urn="urn:cts:latinLit:phi0690.phi003" xml:lang="lat"><ti:title xml:lang="lat">aeneis.'
                '</ti:title><ti:edition urn="urn:cts:latinLit:phi0690.phi003.perseus-lat2"/></ti:work>').encode()
        got = work_metadata(work, None, "la")
        self.assertEqual((got["title"], got["author"], got["author_grc"], len(got["editions"])),
                         ("Aeneis", "Vergil", "P. Vergilius Maro", 1))


# the Republic at 4.424a: 423e is still running when the page's division starts, and the letters come inside it
REPUBLIC = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc><refsDecl><refState unit="book"/>
<refState unit="section"/></refsDecl></encodingDesc></teiHeader><text><body><div type="edition">
<div type="textpart" subtype="book" n="4">
<div type="textpart" subtype="section" n="423"><p><milestone unit="section" n="423a"/>ἕως ἂν <milestone unit="section"
 n="423e"/> πάντα φαῦλα.</p></div>
<div type="textpart" subtype="section" n="424"><p><milestone unit="para"/>τὴν παιδείαν, ὅτι <milestone unit="page"
 n="424"/><milestone unit="section" n="424a"/>
δεῖ ταῦτα. <milestone unit="section" n="424b"/> γεννᾶν. <milestone unit="section" n="424c"/> μὴ πολλάκις.</p></div>
</div></div></body></text></TEI>""".encode()


class RepublicTest(unittest.TestCase):
    def test_every_letter_of_a_page_is_kept(self):
        marks = {}
        passages = parse_tei(REPUBLIC, sections=marks)
        self.assertEqual([cite for cite, _, _ in passages], ["4.423a", "4.423e"])
        text = passages[1][2]
        self.assertEqual([(n, text[at:].split()[0]) for at, n in marks[1]],
                         [("424a", "δεῖ"), ("424b", "γεννᾶν."), ("424c", "μὴ")])


def part(kind: str, n: str, inside: str) -> str:
    return f'<div type="textpart" subtype="{kind}" n="{n}">{inside}</div>'


class NothingLeftOutTest(unittest.TestCase):
    """What versions before 1.2.3 left out, or gave no number."""

    def read(self, body: str, refs: str, lang: str = "grc") -> tuple[list, dict]:
        marks = {}
        return parse_tei(tei(body, refs), lang=lang, sections=marks), marks

    def test_the_speeches_beside_a_song(self):
        """Medea: a scene has speeches, then a song in a division of its own, then more speeches."""
        got, _ = self.read(part("episode", "1", """<sp><speaker>Χορός</speaker><l n="357">φεῦ φεῦ</l></sp>
            <div type="textpart" subtype="choral"><div type="textpart" subtype="strophe" n="1"><sp><speaker>Χορός</speaker>
            <l n="410">ἄνω ποταμῶν</l></sp></div></div>
            <sp><speaker>Ἰάσων</speaker><l n="446">οὐ νῦν κατεῖδον</l></sp>"""), '<cRefPattern n="line"/>')
        self.assertEqual(got, [("", "sp", "Χορός"), ("357", "l", "φεῦ φεῦ"), ("", "sp", "Χορός"),
                               ("410", "l", "ἄνω ποταμῶν"),                 # (the song's own number isn't in it)
                               ("", "sp", "Ἰάσων"), ("446", "l", "οὐ νῦν κατεῖδον")])

    def test_sections_that_are_numbers(self):
        """Sallust: they're marked inside a chapter, and a paragraph can start with one, or between two."""
        chapter = '<milestone unit="section" n="{}"/>'.format
        got, marks = self.read(
            part("chapter", "1", f"<p>{chapter(1)}Omnis homines {chapter(2)} sed nostra</p><p>{chapter(5)}Sed diu</p>")
            + part("chapter", "2", f"<p>Igitur initio {chapter(2)} postea</p><p>Nam imperium</p>{chapter(6)}<p>Verum</p>"),
            '<refState unit="chapter"/>', "la")
        self.assertEqual(got, [("1.1", "p", "Omnis homines sed nostra"), ("1.5", "p", "Sed diu"),
                               ("2.1", "p", "Igitur initio postea"), ("2.2", "p", "Nam imperium"), ("2.6", "p", "Verum")])
        self.assertEqual(marks, {0: [(14, "2")], 2: [(14, "2")]})

    def test_what_stands_beside_the_divisions(self):
        got, marks = self.read('<p>πρόλογος πρῶτος</p>' + part("book", "1", "<p>ἀρχὴ λόγου</p>"), '<refState unit="book"/>')
        self.assertEqual(got, [("", "p", "πρόλογος πρῶτος"), ("1", "p", "ἀρχὴ λόγου")])

    def test_verse_quoted_in_prose(self):
        """John 1.23: the lines of the prophet have no numbers, and are part of the verse they're in."""
        refs = '<cRefPattern n="verse"/><cRefPattern n="chapter"/>'
        got, _ = self.read(part("chapter", "1", part("verse", "23", "<p>ἔφη <q><l>Ἐγὼ φωνὴ βοῶντος</l><l>Εὐθύνατε τὴν ὁδὸν</l>"
                                                              "</q>, καθὼς εἶπεν</p>")
                                + part("verse", "24", "<p>καὶ ἀπεσταλμένοι</p>")), refs)
        self.assertEqual(got, [("1.23", "p", "ἔφη Ἐγὼ φωνὴ βοῶντος Εὐθύνατε τὴν ὁδὸν, καθὼς εἶπεν"),
                               ("1.24", "p", "καὶ ἀπεσταλμένοι")])

    def test_verses_that_are_lines(self):
        """The Psalms: a verse is a paragraph of nothing but lines, whatever an editor's note between them says. A
        Hebrew letter before the lines (Lamentations) is a paragraph of its own."""
        refs = '<cRefPattern n="verse"/><cRefPattern n="chapter"/>'
        lines = "<lg><l>Κύριος ποιμαίνει με</l><note>om. B</note><l>καὶ οὐδέν με ὑστερήσει</l></lg>"
        got, _ = self.read(part("chapter", "22", part("verse", "1", f"<p>{lines}</p>")
                                + part("verse", "2", "<p>Ἄλεφ.</p><l>Πῶς ἐκάθισεν</l><l>μόνη ἡ πόλις</l>")), refs)
        self.assertEqual(got, [("22.1", "l", "Κύριος ποιμαίνει με"), ("22.1", "l", "καὶ οὐδέν με ὑστερήσει"),
                               ("22.2", "p", "Ἄλεφ."), ("22.2", "l", "Πῶς ἐκάθισεν"), ("22.2", "l", "μόνη ἡ πόλις")])

    def test_prose_among_verse(self):
        """A letter of Ausonius that quotes a line, and one that's all verse."""
        got, _ = self.read(part("book", "1", "<p><cit><bibl>Plin. Nat. praef. 7</bibl><quote><l>nec doctissimis</l></quote></cit></p>"),
                           '<cRefPattern n="book"/>', "la")
        self.assertEqual(got, [("1", "l", "nec doctissimis")])              # (nothing but a line, whatever it's in)
        got, _ = self.read(part("letter", "1", "<p>Ut ait poeta <quote><l>arma virumque cano</l></quote> vale</p>")
                           + part("letter", "2", '<l n="1">Aurea mala</l>'), '<cRefPattern n="line"/><cRefPattern n="letter"/>', "la")
        self.assertEqual(got, [("1", "p", "Ut ait poeta arma virumque cano vale"), ("2.1", "l", "Aurea mala")])

    def test_a_word_between_the_lines_of_an_epigram(self):
        """The Greek Anthology: its file doesn't say that lines are numbered, but they are."""
        lines = [f'<l n="{n}">γραμματικοὶ Μώμου</l>' for n in (1, 2, 3)]
        got, _ = self.read(part("poem", "321", lines[0] + "<p>σφὶν</p>" + lines[1] + lines[2]), '<cRefPattern n="poem"/>')
        self.assertEqual([x[:2] for x in got], [("321.1", "l"), ("321", "p"), ("321.2", "l"), ("321.3", "l")])

    def test_cards_are_not_parts_of_a_text(self):
        """Horace's Satires only say what Perseus's old site showed at a time, but their numbers are there."""
        refs = '<refState unit="card"/><cRefPattern n="line"/><cRefPattern n="poem"/><cRefPattern n="book"/>'
        got, _ = self.read(part("book", "1", part("poem", "4", '<milestone unit="card" n="1"/><l n="1">Eupolis atque</l>')), refs, "la")
        self.assertEqual(got, [("1.4.1", "l", "Eupolis atque")])

    def test_parts_with_another_name_than_the_file_says(self):
        got, _ = self.read(part("satire", "1", '<l n="1">O curas hominum</l>') + part("satire", "2", '<l n="1">Hunc, Macrine</l>'),
                           '<cRefPattern n="line"/><cRefPattern n="poem"/>', "la")
        self.assertEqual([cite for cite, _, _ in got], ["1.1", "2.1"])
        line = '<l n="{}">ἔθνεά τοι πόντοιο</l>'.format         # Oppian: the file only says there are lines
        books = [part("book", str(book), line(1) + line(2)) for book in range(1, 4)]
        got, _ = self.read("".join(books), '<refState unit="line"/>')
        self.assertEqual([cite for cite, _, _ in got], ["1.1", "1.2", "2.1", "2.2", "3.1", "3.2"])

    def test_the_text_and_not_the_commentary(self):
        """Lucan: the file has a commentary too."""
        text = tei('<l n="1">Bella per Emathios</l>', '<cRefPattern n="line"/>').replace(
            b"<body>", b'<body><div type="commentary"><p>The subject of the poem</p></div>')
        self.assertEqual(parse_tei(text, lang="la"), [("1", "l", "Bella per Emathios")])

    def test_the_older_format(self):
        """TEI P4, which four of the Latin texts are still in: no namespace, and its divisions have a number."""
        def old(body, refs):
            return ('<?xml version="1.0"?>\n<!DOCTYPE TEI.2 SYSTEM "tei.dtd">\n<TEI.2><teiHeader><encodingDesc>'
                    f'<refsDecl>{refs}</refsDecl></encodingDesc></teiHeader><text><body>{body}</body></text></TEI.2>').encode()

        sidonius = old('<div1 type="book" n="1"><div2 type="poem" n="1"><head>Sidonius Constantio suo salutem</head><p>'
                       '<milestone unit="section" n="1"/>Diu praecipis&mdash;<milestone unit="section" n="2"/>nam de '
                       'Tullio</p></div2><div2 type="letter" n="2"><p><milestone unit="section" n="1"/>Saepe</p></div2>'
                       '</div1>',
                       '<state unit="book"/><state unit="poem" n="chunk"/><state unit="section"/>')
        inside = {}
        self.assertEqual(parse_tei(sidonius, lang="la", sections=inside), [
            ("", "h", "Sidonius Constantio suo salutem"), ("1.1.1", "p", "Diu praecipis—nam de Tullio"),
            ("1.2.1", "p", "Saepe")])
        self.assertEqual(inside, {1: [(14, "2")]})
        carmina = old('<div1 type="poem" n="2"><head>Panegyricus</head><l n="1">Auspicio et numero</l><l n="2">sume</l>'
                      '</div1>', '<state unit="poem"/><state unit="section"/>')
        self.assertEqual(parse_tei(carmina, lang="la")[1:], [("2.1", "l", "Auspicio et numero"), ("2.2", "l", "sume")])
        bede = old('<div1 type="book" n="1"><div2 type="chapter" n="1"><argument><p>De situ</p></argument><p>'
                   '<milestone n="5 a." unit="folio page"/>Brittania <note>an island</note>Oceani</p></div2></div1>',
                   '<state unit="book" delim="."/><state unit="chapter" n="chunk"/><state unit="folio page"/>')
        self.assertEqual(parse_tei(bede, lang="la"), [("", "h", "De situ"), ("1.1", "p", "Brittania Oceani")])
        self.assertEqual(parse_tei(bede[:-60], partial=True, lang="la")[0], ("", "h", "De situ"))

    def test_the_app_knows_which_copies_are_from_before(self):
        self.assertEqual(old_copies.PARSER, PARSER)


if __name__ == "__main__":
    unittest.main()
