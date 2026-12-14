"""Reading a text's TEI file (importing/tei.py), and its titles (importing/names.py), on small made-up files.

Run with:  python -m unittest tests.test_tei -v
"""
import unittest
import xml.etree.ElementTree as ET

from scriptorium.importing.names import greek_title, tei_greek_title, tei_title, work_metadata
from scriptorium.importing.tei import citation_units, clean, parse_tei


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


if __name__ == "__main__":
    unittest.main()
