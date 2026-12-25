"""Texts of your own: how a pasted text is divided and numbered (importing/plain.py), keeping them with your cards
(texts/own.py), importing them (tools/build_library.py --own), and the window they're added in. Made-up dictionaries, and
everything in a temporary folder.

Run with:  python -m unittest tests.test_own_texts -v

A small window opens while it runs, nearly see-through."""
import json
import os
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.carry import carry_over
from scriptorium.core.store import Store
from scriptorium.importing.plain import guess_lang, guess_verse, read_plain
from scriptorium.lang.languages import lang_of_urn
from scriptorium.texts import own
from scriptorium.ui import own_text_dialog
from tests.computers import WAR, Desk
from tests.test_import import ImportTest as _ImportTest

GALLIC = """C. IVLI CAESARIS COMMENTARIORVM LIBER PRIMVS

[1] 1 Gallia est omnis divisa in partes tres. 2 Hi omnes lingua differunt. 3 Horum omnium fortissimi sunt.

[2] 1 Apud Helvetios longe nobilissimus fuit. 2 Id hoc facilius iis persuasit."""


def cites(text: str, lang: str = "la", verse: bool = False) -> list:
    """[(cite, kind, first word)], with the sections inside a passage after it as (cite, "in", first word)"""
    out, read = [], read_plain(text, lang, verse)
    for i, (cite, kind, words) in enumerate(read.passages):
        out.append((cite, kind, words.split()[0]))
        out += [(n, "in", words[at:].split()[0]) for at, n in read.sections.get(i, ())]
    return out


class PlainProseTest(unittest.TestCase):
    def test_chapters_and_sections(self):
        self.assertEqual(cites(GALLIC), [
            ("", "h", "C."), ("1.1", "p", "Gallia"), ("2", "in", "Hi"), ("3", "in", "Horum"), ("2.1", "p", "Apud"),
            ("2", "in", "Id")])
        self.assertEqual(read_plain(GALLIC, "la", False).passages[1][2],
                         "Gallia est omnis divisa in partes tres. Hi omnes lingua differunt. Horum omnium fortissimi sunt.")

    def test_other_ways_of_numbering(self):
        for name, text, want in (
                ("chapters", "1. Omnia bona.\n2. Omnes homines.\nSed nostra vis.\n3. Igitur.",
                 [("1", "p", "Omnia"), ("2", "p", "Omnes"), ("2", "p", "Sed"), ("3", "p", "Igitur.")]),
                ("dotted", "1.1 Omnia bona. 2 Omnes homines.\n1.2 Sed nostra.\n2.1 Igitur vis.",
                 [("1.1", "p", "Omnia"), ("2", "in", "Omnes"), ("1.2", "p", "Sed"), ("2.1", "p", "Igitur")]),
                ("Plato's", "[17a] Omnia bona. [17b] Omnes homines.\n\nSed nostra. [17c] Igitur vis.",
                 [("17a", "p", "Omnia"), ("17b", "in", "Omnes"), ("17b", "p", "Sed"), ("17c", "in", "Igitur")]),
                ("Roman", "I. Omnia bona.\n\nII. Omnes homines. 2 Sed nostra vis.\n\nIII. Igitur vis.",
                 [("1", "p", "Omnia"), ("2.1", "p", "Omnes"), ("2", "in", "Sed"), ("3", "p", "Igitur")]),
                ("starting again", "Liber I\n1 Omnia bona. 2 Omnes homines.\nLiber II\n1 Sed nostra. 2 Igitur vis.",
                 [("", "h", "Liber"), ("1.1", "p", "Omnia"), ("2", "in", "Omnes"), ("", "h", "Liber"), ("2.1", "p", "Sed"),
                  ("2", "in", "Igitur")]),
                ("on lines of their own", "I\n\n1\n\nOmnia bona.\n\n2\n\nOmnes homines.",
                 [("1.1", "p", "Omnia"), ("1.2", "p", "Omnes")]),
                ("against the words", "1Omnia bona.2Omnes homines.3Sed nostra.",
                 [("1", "p", "Omnia"), ("2", "in", "Omnes"), ("3", "in", "Sed")]),
                ("before the first number", "Omnia bona. [2] Omnes homines.",
                 [("1", "p", "Omnia"), ("2", "in", "Omnes")])):
            with self.subTest(name):
                self.assertEqual(cites(text), want)

    def test_no_numbers(self):
        text = "Gallia est omnis divisa in partes tres, quarum unam inco-\nlunt Belgae,\naliam Aquitani.\n\nHi omnes lingua."
        read = read_plain(text, "la", False)
        self.assertFalse(read.numbered)
        self.assertEqual(read.passages, [
            ("1", "p", "Gallia est omnis divisa in partes tres, quarum unam incolunt Belgae, aliam Aquitani."),
            ("2", "p", "Hi omnes lingua.")])

    def test_what_isnt_a_number_of_its_own(self):
        for text, kept in (("Gallia1 est omnis2 divisa.3 Quarum unam.", "Gallia est omnis divisa. Quarum unam."),
                           ("Gallia est[1] omnis divisa.[2] Quarum.", "Gallia est omnis divisa. Quarum."),
                           ("Anno 1492 Columbus venit.", "Anno 1492 Columbus venit."),
                           ("C. Caesar venit.\n\nL. Brutus fuit.\n\nM. Tullius dixit.", "C. Caesar venit.")):
            with self.subTest(text):
                read = read_plain(text, "la", False)
                self.assertEqual((read.numbered, read.passages[0]), (False, ("1", "p", kept)))

    def test_headings_and_other_letters(self):
        self.assertEqual(cites("Book 2\n\nὁ παῖς γράφει.\n\n# Τέλος καλόν", "grc"),
                         [("", "h", "Book"), ("1", "p", "ὁ"), ("", "h", "Τέλος")])
        self.assertEqual(read_plain("only English 1 2 3", "grc", False).passages, [])
        self.assertEqual(read_plain("", "la", True).passages, [])

    def test_a_long_paragraph_is_divided(self):
        read = read_plain("Gallia est omnis divisa. " * 400, "la", False)
        self.assertEqual({cite for cite, *_ in read.passages}, {"1"})
        self.assertTrue(all(600 < len(text) < 1900 for *_, text in read.passages), [len(t) for *_, t in read.passages])
        read = read_plain(" ".join(f"{n} Gallia est omnis divisa in partes tres." for n in range(1, 101)), "la", False)
        found = [int(n) for i, (cite, *_) in enumerate(read.passages)
                 for n in [cite, *(n for _, n in read.sections.get(i, ()))]]
        self.assertEqual(found, list(range(1, 101)))
        self.assertTrue(all(text.startswith("Gallia") for *_, text in read.passages))


class PlainVerseTest(unittest.TestCase):
    LINES = ["Arma virumque cano", "Italiam fato venit", "litora multum alto", "vi superum iram;", "multa quoque urbem,",
             "inferretque deos", "Albanique patres"]

    def numbers(self, text: str) -> list[str]:
        return [cite for cite, kind, _ in read_plain(text, "la", True).passages if kind == "l"]

    def test_lines(self):
        for name, text, want in (
                ("none", "\n".join(self.LINES), "1 2 3 4 5 6 7"),
                ("the fifth", "\n".join(l + "    5" * (i == 4) for i, l in enumerate(self.LINES)), "1 2 3 4 5 6 7"),
                ("against its last word", "\n".join(l + "5" * (i == 4) for i, l in enumerate(self.LINES)), "1 2 3 4 5 6 7"),
                ("from the middle", "\n".join(l + " 105" * (i == 2) for i, l in enumerate(self.LINES)),
                 "103 104 105 106 107 108 109"),
                ("a line left out", "\n".join(f"{n} {l}" for n, l in zip((1, 2, 4, 5, 6, 7, 8), self.LINES)), "1 2 4 5 6 7 8"),
                ("a line of its own", "\n".join(self.LINES[:4] + ["5"] + self.LINES[4:]), "1 2 3 4 5 6 7"),
                ("books", "\n".join(f"{b}.{n} {l}" for b in (1, 2) for n, l in enumerate(self.LINES[:2], 1)),
                 "1.1 1.2 2.1 2.2"),
                ("poems", "V\n" + "\n".join(self.LINES[:2]) + "\n\nVII\n" + "\n".join(self.LINES[2:4]), "5.1 5.2 7.1 7.2"),
                ("starting again", "\n".join((l + " 5" * (i == 4)) for _ in "ab" for i, l in enumerate(self.LINES)),
                 "1.1 1.2 1.3 1.4 1.5 1.6 1.7 2.1 2.2 2.3 2.4 2.5 2.6 2.7")):
            with self.subTest(name):
                self.assertEqual(self.numbers(text), want.split())
        self.assertEqual(read_plain("\n".join(self.LINES) + " 7", "la", True).passages[-1][2], self.LINES[-1])

    def test_a_play(self):
        text = "ΙΣΜΗΝΗ\nτί δ᾽ ἔστι;\nΑΝΤΙΓΟΝΗ\nοὐ γὰρ τάφου νῷν\nΙΣΜΗΝΗ\nτί;\nΑΝΤΙΓΟΝΗ\nοὐ γάρ"
        self.assertEqual([kind for _, kind, _ in read_plain(text, "grc", True).passages], ["sp", "l"] * 4)

    def test_guesses(self):
        self.assertTrue(guess_verse("\n".join(self.LINES)))
        self.assertFalse(guess_verse(GALLIC))
        self.assertFalse(guess_verse("Gallia est omnis divisa in partes tres, quarum unam inco-\nlunt Belgae, aliam Aqui-\n"
                                     "tani, tertiam qui ipsorum\nlingua Celtae appellantur."))
        self.assertEqual((guess_lang("ὁ παῖς (the boy) γράφει"), guess_lang(GALLIC)), ("grc", "la"))


class OwnImportTest(_ImportTest):
    """The import tool with texts of your own. (It has test_import's folder and dictionaries.)"""

    def test_a_text_of_your_own(self):
        store = Store(os.path.join(self.dir, "cards.db"))
        self.addCleanup(store.db.close)
        mine = own.OwnTexts(store)
        latin = mine.save("la", "", " Mea ", "[1] 1 Puella rosam amat. 2 Puella amat.\n\n[2] 1 Rosam amat.", False)
        greek = mine.save("grc", "Διδάσκαλος", "Ἐμόν", "ὁ διδάσκαλος\nβλέπει", True)
        self.assertEqual((latin.title, lang_of_urn(latin.urn), lang_of_urn(greek.urn)), ("Mea", "la", "grc"))
        self.assertTrue(own.is_own(latin.urn))
        path = os.path.join(self.dir, "mine.json")

        def bring(*texts):
            with open(path, "w", encoding="utf-8") as f:
                f.write(own.dump(list(texts)))
            return self.run_tool("--own", path)

        out = bring(latin, greek)
        self.assertIn("  Mea: 7 words, 0 not in the dictionaries, 2 passages", out)
        self.assertEqual(self.rows("SELECT urn, title, source, edition, n_tokens FROM works ORDER BY urn DESC"),
                         [(latin.urn, "Mea", "own", "", 7), (greek.urn, "Ἐμόν", "own", "", 3)])
        self.assertEqual(self.rows("SELECT cite, kind FROM passages WHERE urn=?", greek.urn), [("1", "l"), ("2", "l")])
        self.assertEqual(self.rows("SELECT seq, n FROM sections"), [(0, "2")])
        self.assertEqual([lemma for _, lemma in self.words(latin.urn)[:3]], ["puella", "rosa", "amo"])
        # changed: the same text, with your place in it
        again = mine.save("la", "Ego", "Mea", "Puella amat.", False, latin.urn)
        self.assertEqual(again.urn, latin.urn)
        bring(again)
        self.assertEqual(self.rows("SELECT author, n_tokens FROM works WHERE urn=?", latin.urn), [("Ego", 2)])
        self.assertEqual([t.text for t in mine.all()], ["Puella amat.", "ὁ διδάσκαλος\nβλέπει"])
        self.assertIn("no Greek text found", bring(own.OwnText(greek.urn, "", "X", "nothing", False)))
        mine.remove(latin.urn)
        self.assertIsNone(mine.get(latin.urn))
        self.assertEqual(mine.get(greek.urn), greek)


for name in [n for n in dir(_ImportTest) if n.startswith("test_")]:     # (they're run in test_import)
    setattr(OwnImportTest, name, None)
del _ImportTest


class OtherLanguageTest(unittest.TestCase):
    """A text that turns out to be in the other language: it gets another name, and what you've kept about it follows."""

    def test_what_follows(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            desk = Desk(folder, "Desktop")
            self.addCleanup(desk.stop)
            texts, store = own.OwnTexts(desk.store), desk.store
            was = texts.save("la", "", "Mine", "x", False).urn
            desk.import_text(was)
            desk.library.reload()
            note, quote = desk.note(was, 3, "look here"), desk.quote(was, 4)
            for table, name in (("lemma_fixes", "a"), ("lemma_fixes", "b")):
                store.set_lemma_fix(name, "x", "y", "NOUN", was, 1, 2)
            store.set_setting("mnemotype_places", json.dumps({was: [2, 0], WAR: [1, 1]}))
            cat = desk.library.add_category("Class")
            desk.library.set_category([was], cat)
            store.save()
            uid = store.q("SELECT uid FROM notes").fetchone()[0]

            now = texts.save("grc", "", "Mine", "x", False, was)
            self.assertNotEqual(now.urn, was)
            self.assertEqual([t.urn for t in texts.all()], [now.urn])
            desk.library.replace_work(was, now.urn)
            desk.import_text(now.urn)
            desk.library.reload()
            carry_over(store, desk.library)
            desk.quotes.read_again()
            its = [n for n in desk.notes.all() if n.id == note.id][0]
            self.assertEqual((its.urn, its.text, bool(its.lost)), (now.urn, "look here", False))
            self.assertNotEqual(store.q("SELECT uid FROM notes").fetchone()[0], uid)
            self.assertEqual([q.urn for q in desk.quotes.all() if q.id == quote.id], [now.urn])
            self.assertEqual(json.loads(store.setting("mnemotype_places")), {now.urn: [2, 0], WAR: [1, 1]})
            self.assertEqual(store.lemma_fixes(), [], "those were the other language's")
            self.assertEqual(desk.library.category_of(), {now.urn: cat})
            self.assertIsNone(desk.library.work(was))


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.store = Store(":memory:")
        self.app = NS(root=self.root, scale=1.0, store=self.store, lexicon=NS(available_for=lambda lang: True))
        self.got = []
        for p in (mock.patch.object(own_text_dialog, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(own_text_dialog, "bring_forward", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.root.update()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.store.db.close()
        self.assertEqual(self.errors, [])

    def open(self, **kw):
        return own_text_dialog.OwnTextDialog(self.app, self.root, ["grc", "la"], self.got.append, **kw)

    def test_adding_one(self):
        d = self.open()
        d.save()
        self.assertIn("Paste a text", d.said.cget("text"))
        d.box.insert("1.0", GALLIC)
        self.root.update()                              # (it waits a moment before it looks)
        d.look()
        self.assertEqual((d.lang.get(), d.verse.get()), ("la", False))
        self.assertEqual(d.said.cget("text"), "5 sections, 25 words, numbered 1.1–2.2 as in the text.")
        d.save()
        self.assertIn("title", d.said.cget("text"))
        d.title.insert(0, "De bello")
        d.save()
        self.assertFalse(d.top.winfo_exists())
        self.assertEqual([(t.title, t.author, t.lang, t.verse, t.text) for t in self.got],
                         [("De bello", "", "la", False, GALLIC)])
        self.assertEqual(own.OwnTexts(self.store).all(), self.got)

    def test_what_you_say_isnt_guessed_again(self):
        d = self.open()
        d.box.insert("1.0", "\n".join(PlainVerseTest.LINES))
        d.look()
        self.assertEqual((d.lang.get(), d.verse.get()), ("la", True))
        d.verse.set(False)
        d._chosen("verse")
        d.look()
        self.assertFalse(d.verse.get())
        d.lang.set("grc")
        d._chosen("lang")
        self.assertIn("no Greek words", d.said.cget("text"))
        d.save()
        self.assertEqual(self.got, [])

    def test_changing_one_and_closing(self):
        had = own.OwnTexts(self.store).save("la", "A", "T", "Puella amat.", False)
        with mock.patch.object(own_text_dialog.messagebox, "askyesno", return_value=False) as ask:
            d = self.open(text=had)
            self.assertEqual((d.title.get(), d.author.get(), d.text()), ("T", "A", "Puella amat."))
            d.box.insert("end", " Rosam amat.")
            d.close()                                   # it would be lost: it asks
            self.assertTrue(ask.called and d.top.winfo_exists())
            d.save()
            self.assertEqual((self.got[0].urn, self.got[0].text), (had.urn, "Puella amat. Rosam amat."))
            ask.reset_mock()
            self.open(text=self.got[0]).close()
            self.assertFalse(ask.called)

    def test_a_file(self):
        d = self.open()
        path = os.path.join(os.path.dirname(__file__), "data", "own.txt")
        with mock.patch.object(own_text_dialog.filedialog, "askopenfilename", return_value=path), \
                mock.patch.object(own_text_dialog.textfile, "read", return_value="ὁ παῖς γράφει."):
            d.open_file()
        self.assertEqual((d.title.get(), d.text(), d.lang.get()), ("own", "ὁ παῖς γράφει.", "grc"))
        with mock.patch.object(own_text_dialog.filedialog, "askopenfilename", return_value=path), \
                mock.patch.object(own_text_dialog.textfile, "read", return_value="PK\x00\x03"), \
                mock.patch.object(own_text_dialog.messagebox, "showwarning") as warned:
            d.open_file()
        self.assertTrue(warned.called)
        self.assertEqual(d.text(), "ὁ παῖς γράφει.")
        with mock.patch.object(own_text_dialog.messagebox, "askyesno", return_value=True):
            d.close()

    def test_without_dictionaries(self):
        self.app.lexicon = NS(available_for=lambda lang: False)
        d = self.open()
        d.title.insert(0, "T")
        d.box.insert("1.0", "Puella amat.")
        d.save()
        self.assertIn("Dictionaries page", d.said.cget("text"))
        self.assertEqual(self.got, [])


if __name__ == "__main__":
    unittest.main()
