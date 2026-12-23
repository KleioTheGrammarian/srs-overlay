"""The principal parts of Greek verbs (texts/principal_parts.py), on new cards and on the ones you have (ui/parts_button.py).

Run with:  python -m unittest tests.test_principal_parts -v
"""
import os
import re
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace as NS

from scriptorium.core.store import Store
from scriptorium.core.vocab import dictionary_form, with_parts
from scriptorium.lang.greek import GREEK_LETTER, bare, headword_from_card
from scriptorium.texts.principal_parts import PREVERBS, joined, principal_parts, the_list
from scriptorium.ui.parts_button import PartsButton

LABELS = {"or", "1 aor.", "2 aor.", "fut.", "impf.", "plup.", "infin.", "mid."}


class ListTest(unittest.TestCase):
    def test_every_part_is_greek_and_accented(self):
        self.assertGreater(len(the_list()), 400)
        for verb, *parts in the_list().values():
            for p in parts:
                for label in sorted(LABELS, key=len, reverse=True):
                    p = p.replace(label, " ")
                self.assertTrue(p.split(), verb)
                for form in p.split():
                    self.assertRegex(form, f"^-?[{GREEK_LETTER}]+$", verb)
                    self.assertRegex(form, "[άέήίόύώΐΰάέήίόύώᾶῆῖῦῶἄἔἤἴὄὔὤἅἕἥἵὅὕὥἆἦἶὖὦἇἧἷὗὧᾴῄῴᾷῇῷᾄᾔᾤᾅᾕᾥᾖᾗᾆᾦἂἃ]", f"{verb}: no accent")

    def test_a_card_with_them_is_still_about_the_verb(self):
        for verb, *_ in the_list().values():
            self.assertEqual(headword_from_card(principal_parts(verb))[0], verb)


class PartsTest(unittest.TestCase):
    def test_from_the_list(self):
        self.assertEqual(principal_parts("λαμβάνω"), "λαμβάνω, λήψομαι, ἔλαβον, εἴληφα, εἴλημμαι, ἐλήφθην")
        self.assertEqual(principal_parts("γίγνομαι"), "γίγνομαι, γενήσομαι, ἐγενόμην, γέγονα, γεγένημαι")

    def test_compounds(self):
        for verb, parts in {
            "παρέχω": "παρέξω or παρασχήσω, παρέσχον, παρέσχηκα, παρέσχημαι",
            "κατέχω": "καθέξω or κατασχήσω, κατέσχον, κατέσχηκα, κατέσχημαι",
            "συμβαίνω": "συμβήσομαι, συνέβην, συμβέβηκα",
            "ἐκβάλλω": "ἐκβαλῶ, ἐξέβαλον, ἐκβέβληκα, ἐκβέβλημαι, ἐξεβλήθην",
            "συνίστημι": "συστήσω, 1 aor. συνέστησα, 2 aor. συνέστην, συνέστηκα, συνέσταμαι, συνεστάθην",
            "ἀφίημι": "ἀφήσω, ἀφῆκα, ἀφεῖκα, ἀφεῖμαι, ἀφείθην",
            "ἀπέρχομαι": "fut. ἄπειμι or ἀπελεύσομαι, ἀπῆλθον, ἀπελήλυθα",
            "διεξέρχομαι": "fut. διέξειμι or διεξελεύσομαι, διεξῆλθον, διεξελήλυθα",
            "ἐξανίστημι": "ἐξαναστήσω, 1 aor. ἐξανέστησα, 2 aor. ἐξανέστην, ἐξανέστηκα, ἐξανέσταμαι, ἐξανεστάθην",
            "ἀπορρίπτω": "ἀπορρίψω, ἀπέρριψα, ἀπέρριφα, ἀπέρριμμαι, ἀπερρίφθην or ἀπερρίφην",
            "ἀφηγέομαι": "ἀφηγήσομαι, ἀφηγησάμην, ἀφήγημαι, ἀφηγήθην",
        }.items():
            self.assertEqual(principal_parts(verb), f"{verb}, {parts}")

    def test_attic_spelling(self):
        self.assertEqual(principal_parts("πράττω"), "πράττω, πράξω, ἔπραξα, πέπραχα or πέπραγα, πέπραγμαι, ἐπράχθην")
        self.assertEqual(principal_parts("ἡττάομαι"), "ἡττάομαι, ἡττήσομαι, ἥττημαι, ἡττήθην")

    def test_none_when_it_isnt_sure(self):
        """ἄπειμι is εἰμί's or εἶμι's, δέω "bind" or "lack"; the rest have none, or aren't verbs."""
        for word in ("ἄπειμι", "δέω", "εἶπον", "πέλω", "ἔξω", "λόγος", "ἀντί", "ἐνέω", ""):
            self.assertEqual(principal_parts(word), "", word)
        self.assertEqual(principal_parts("ἐγείρω").split(", ")[1], "ἐγερῶ")          # not ἐν + a verb εἴρω

    def test_joining(self):
        by_name = {p[0]: p for p in PREVERBS}
        for preverb, word, both in (("ἀπο", "ἕξω", "ἀφέξω"), ("συν", "λήψομαι", "συλλήψομαι"), ("ἐν", "βέβηκα", "ἐμβέβηκα"),
                                    ("συν", "ζεύξω", "συζεύξω"), ("συν", "σώσω", "συσσώσω"), ("κατα", "-εδήδεσμαι", "κατεδήδεσμαι"),
                                    ("προ", "οἴσω", "προοίσω"), ("συν", "ᾔδη", "συνῄδη")):
            self.assertEqual(joined(by_name[preverb], word), both)


class CardsTest(unittest.TestCase):
    def test_a_new_card_has_them(self):
        self.assertEqual(dictionary_form("βάλλω", "VERB"), "βάλλω, βαλῶ, ἔβαλον, βέβληκα, βέβλημαι, ἐβλήθην")
        self.assertEqual(dictionary_form("πέλω", "VERB"), "πέλω")

    def test_only_a_side_thats_the_verb_alone_gets_them(self):
        self.assertEqual(with_parts("γράφω", "write"), ("γράφω, γράψω, ἔγραψα, γέγραφα, γέγραμμαι, ἐγράφην", "write"))
        self.assertEqual(with_parts("flee", "φεύγω")[1], "φεύγω, φεύξομαι, ἔφυγον, πέφευγα")
        for front in ("γράφω, γράψω", "γράφω (+dat.)", "τί γράφω;", "λόγος", "amō", ""):
            self.assertIsNone(with_parts(front, "x"), front)

    def test_the_button(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(os.path.join(folder, "cards.db"))
            self.addCleanup(store.db.close)
            try:
                root = tk.Tk()
            except tk.TclError:
                self.skipTest("no screen")
            self.addCleanup(root.destroy)
            root.withdraw()
            changed = []
            b = PartsButton(NS(store=store, changed=lambda: changed.append(1)), root)
            verb, noun, form = store.add("γράφω", "write"), store.add("λόγος", "word"), store.add("λύω", "loosen", kind="form")
            store.q("UPDATE cards SET word = 'L:γράφω', difficulty = 7 WHERE id = ?", (verb,))
            self.assertFalse(b.show_for([noun]))
            self.assertFalse(b.show_for([form]), "a form's card asks for that form")
            self.assertTrue(b.show_for([verb, noun, form]))
            self.assertEqual(b.button.cget("text"), "Add principal parts to 1 verb")
            b.click()
            card = store.get(verb)
            self.assertTrue(card.front.startswith("γράφω, γράψω"))
            self.assertEqual((card.sched.difficulty, store.word_rows()[0]["word"]), (7, "L:γράφω"), "its schedule stays")
            self.assertTrue(b.show_for([verb, noun, form]), "Undo is there")
            b.click()
            self.assertEqual(store.get(verb).front, "γράφω")
            b.show_for([verb])
            self.assertEqual((b.button.cget("text"), len(changed)), ("Add principal parts", 2))
            store.db.close()


if __name__ == "__main__":
    unittest.main()
