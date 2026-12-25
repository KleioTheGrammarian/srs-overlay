"""The reader's colours: by level, by case, by part of speech and off, and choosing them in Settings. A small made-up library in a
temporary folder; the colour dialog is replaced, so none opens.

Run with:  python -m unittest tests.test_reader_colors -v

Small windows open while it runs, nearly see-through."""
import json
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import colorchooser
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.vocab import CASE_COLORS, LEVEL_COLORS, POS_COLORS, case_colors, pos_colors
from scriptorium.lang.parses import word_class, word_classes
from scriptorium.ui import reader, settings_page
from scriptorium.ui.theme import TEXT, TEXT_DIM
from tests import test_places_window

ILIAD, GAUL = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:latinLit:phi0448.phi001"
TEXTS = {ILIAD: ("Homer", "Iliad", [("1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος")]),
         GAUL: ("Caesar", "Gallic War", [("1.1", "p", "Gallia est divisa in partes tres quas Romae vidit.")])}
PARSES = {"μῆνιν": ("NOUN", "Case=Acc|Gender=Fem|Number=Sing"), "ἄειδε": ("VERB", "Mood=Imp|Number=Sing|Person=2"),
          "θεὰ": ("NOUN", "Case=Voc|Gender=Fem|Number=Sing"), "Πηληϊάδεω": ("PROPN", ""),
          "Ἀχιλῆος": ("PROPN", "Case=Gen|Gender=Masc|Number=Sing"),
          "Gallia": ("PROPN", "Case=Nom|Gender=Fem|Number=Sing"), "est": ("AUX", "Mood=Ind|Number=Sing|Person=3"),
          "divisa": ("VERB", "Case=Nom|Gender=Fem|Number=Sing|VerbForm=Part"), "in": ("ADP", "Case=Acc"),
          "partes": ("NOUN", "Case=Acc|Gender=Fem|Number=Plur"), "tres": ("NUM", "Case=Acc"),
          "quas": ("PRON", "Case=Acc|Gender=Fem|Number=Plur"), "Romae": ("PROPN", "Case=Loc|Number=Sing"),
          "vidit": ("VERB", "Mood=Ind|Number=Sing|Person=3")}


class App(test_places_window.App):
    """What the reader and the Settings page use of the app. Its texts' words have the parses above."""

    def __init__(self, root, folder):
        super().__init__(root, folder, TEXTS)
        self.lexicon.known = lambda lemma: lemma != "partes"        # every headword is in a dictionary but one
        self.setup = self.import_job = None
        self.sizes, self.size = [100], 100
        self.model_ok = {"grc": False, "la": False}
        with self.library.db as db:
            ids = {}
            for form, parse in PARSES.items():
                ids[form] = 1000 + len(ids)
                db.execute("INSERT INTO morphs VALUES (?, ?, ?)", (ids[form], parse[0], f"{parse[1]}|X={form}"))
            for i, text, toks in db.execute("SELECT id, text, toks FROM passages").fetchall():
                toks = [[s, e, lemma, ids[text[s:e]]] for s, e, lemma, _ in json.loads(toks)]
                db.execute("UPDATE passages SET toks = ? WHERE id = ?", (json.dumps(toks), i))


class ColorsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1000x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append(e)
        self.asked, self.picked = [], "#12ab34"

        def ask(color, title, **_):
            self.asked.append((color, title))
            return None, self.picked

        for p in (mock.patch.object(reader, "style_window", lambda top: top.attributes("-alpha", 0.02)),
                  mock.patch.object(reader, "bring_forward", lambda *a, **k: None),
                  mock.patch.object(colorchooser, "askcolor", ask)):
            p.start()
            self.addCleanup(p.stop)
        self.app = App(self.root, tmp.name)
        self.store = self.app.store

    def tearDown(self):
        self.root.update()
        self.app.close()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def colors(self, r) -> dict[str, str]:
        """{word: the colour it's shown in}"""
        out = {}
        for start, _, info in r.spans:
            tags = r.text.tag_names(f"1.0+{start}c")                # the last one with a colour wins
            out[info["form"]] = next((c for t in reversed(tags) if (c := r.text.tag_cget(t, "foreground"))),
                                     r.text.cget("foreground"))
        return out

    def settings(self) -> settings_page.SettingsPage:
        mgr = NS(app=self.app, s=1.0, top=self.root, pages={})
        page = mgr.pages["settings"] = settings_page.SettingsPage(mgr, self.root)
        page.frame.pack(fill="both", expand=True)
        page.show_category("colours")
        self.root.update()
        return page


class ReaderTest(ColorsTest):
    def test_a_name_has_its_capital(self):
        """Even when a library's one headword for it and for the word it looks like has none."""
        with self.app.library.db as db:
            db.execute("UPDATE lemmas SET lemma = 'ἀχιλῆος' WHERE lemma = 'Ἀχιλῆος'")
        self.app.lexicon.name_of = lambda lemma: "Ἀχιλῆος"
        r = self.app.open_reader(ILIAD)
        its = next(info for _, _, info in r.spans if info["form"] == "Ἀχιλῆος")
        self.assertEqual((its["kind"], its["lemma"], its["orig_lemma"]), ("name", "Ἀχιλῆος", "ἀχιλῆος"))

    def test_an_answered_card_leaves_the_page_alone(self):
        """Its word gets its colour, and nothing else happens: what's selected stays, and the text isn't drawn again."""
        r = self.app.open_reader(ILIAD)
        self.root.update()
        word = next(info for _, _, info in r.spans if info["form"] == "μῆνιν")
        self.assertEqual(word["level"], 0)
        r.text.tag_add("sel", "1.0", "1.0+9c")
        chosen = [str(x) for x in r.text.tag_ranges("sel")]
        card = self.store.add("μῆνις", "wrath", word=word["unit"])
        self.store.q("UPDATE cards SET state = 'review', interval = 3 WHERE id = ?", (card,))
        self.store.save()
        with mock.patch.object(r, "render", side_effect=AssertionError("drawn again")):
            r.cards_changed()
            self.assertEqual(self.colors(r)["μῆνιν"], LEVEL_COLORS[2])
            self.assertEqual(r.legend[2].cget("text"), "Young  1")
            self.assertEqual([str(x) for x in r.text.tag_ranges("sel")], chosen)
            self.store.set_setting("popup_minutes", 20)                 # nor for a setting
            r.cards_changed()
        self.assertEqual(r.spans[0][2]["level"], word["level"])
        with mock.patch.object(r, "render", side_effect=r.render) as drawn:
            self.store.set_lemma_fix(word["form_key"], word["orig_key"], "ἄλλος", "ADJ")
            r.cards_changed()
        self.assertTrue(drawn.called, "a headword is another one")

    def test_words_are_coloured_by_case(self):
        self.store.set_setting("reader_colors", reader.BY_CASE)
        c = CASE_COLORS
        self.assertEqual(self.colors(self.app.open_reader(ILIAD)),
                         {"μῆνιν": c["Acc"], "ἄειδε": TEXT, "θεὰ": c["Voc"], "Πηληϊάδεω": TEXT, "Ἀχιλῆος": c["Gen"]})
        # in has no case, whatever its parse says; partes has one, though no dictionary has it
        self.assertEqual(self.colors(self.app.open_reader(GAUL)),
                         {"Gallia": c["Nom"], "est": TEXT, "divisa": c["Nom"], "in": TEXT, "partes": c["Acc"],
                          "tres": c["Acc"], "quas": c["Acc"], "Romae": c["Loc"], "vidit": TEXT})

    def test_words_are_coloured_by_part_of_speech(self):
        self.store.set_setting("reader_colors", reader.BY_POS)
        c = POS_COLORS
        self.assertEqual(self.colors(self.app.open_reader(ILIAD)),
                         {"μῆνιν": c["NOUN"], "ἄειδε": c["VERB"], "θεὰ": c["NOUN"], "Πηληϊάδεω": c["PROPN"],
                          "Ἀχιλῆος": c["PROPN"]})
        # est is a verb too; partes has its colour, though no dictionary has it
        self.assertEqual(self.colors(self.app.open_reader(GAUL)),
                         {"Gallia": c["PROPN"], "est": c["VERB"], "divisa": c["VERB"], "in": c["ADP"],
                          "partes": c["NOUN"], "tres": c["NUM"], "quas": c["PRON"], "Romae": c["PROPN"],
                          "vidit": c["VERB"]})

    def test_which_part_of_speech(self):
        self.assertEqual([word_class(pos, "grc") for pos in ("AUX", "SCONJ", "CCONJ", "DET", "PROPN", "X", "")],
                         ["VERB", "CONJ", "CONJ", "DET", "PROPN", "", ""])
        self.assertEqual(word_class("DET", "la"), "ADJ")                  # hic, omnis: Latin has no article
        self.assertEqual(word_classes("grc"), list(POS_COLORS))
        self.assertEqual(word_classes("la"), [c for c in POS_COLORS if c != "DET"])

    def test_the_button_goes_through_the_four(self):
        r = self.app.open_reader(GAUL)
        r.top.maxsize(4000, 4000)                   # (room for the button's words, also on GitHub's small screen)
        r.top.geometry("1400x700")
        by_level = {"Gallia": TEXT, "est": LEVEL_COLORS[0], "divisa": LEVEL_COLORS[0], "in": LEVEL_COLORS[0],
                    "partes": TEXT_DIM, "tres": LEVEL_COLORS[0], "quas": LEVEL_COLORS[0], "Romae": TEXT,
                    "vidit": LEVEL_COLORS[0]}
        seen = []
        for _ in range(5):
            self.root.update()
            seen.append((r.color_btn.cget("text"), self.store.setting("reader_colors"),
                         *(bool(f.winfo_manager()) for f in (r.level_frame, r.case_frame, r.pos_frame))))
            if r.color_mode == reader.BY_LEVEL:
                self.assertEqual(self.colors(r), by_level)
            if r.color_mode == reader.PLAIN:
                self.assertEqual(set(self.colors(r).values()), {TEXT, TEXT_DIM})
            r.toggle_colors()
        self.assertEqual(seen, [("Colours: level", "1", True, False, False), ("Colours: case", "2", False, True, False),
                                ("Colours: part of speech", "3", False, False, True),
                                ("Colours: off", "0", True, False, False), ("Colours: level", "1", True, False, False)])

    def test_the_legend_counts_the_words_in_each_case(self):
        r = self.app.open_reader(GAUL)
        self.assertEqual([lbl.cget("text") for _, lbl in r.case_legend.values()],
                         ["Nom  2", "Gen  0", "Dat  0", "Acc  3", "Abl  0", "Voc  0", "Loc  1"])
        self.assertEqual(list(self.app.open_reader(ILIAD).case_legend), ["Nom", "Gen", "Dat", "Acc", "Voc"])

    def test_the_legend_shows_the_parts_of_speech_on_the_page(self):
        self.store.set_setting("reader_colors", reader.BY_POS)
        r = self.app.open_reader(GAUL)
        self.root.update()
        self.assertEqual([lbl.cget("text") for dot, lbl in r.pos_legend.values() if dot.master.winfo_manager()],
                         ["Noun  1", "Name  2", "Pron.  1", "Num.  1", "Verb  3", "Prep.  1"])
        self.assertEqual({line for _, line, _ in r._pos_lines}, {0})       # room for them all in one line
        r.page_cov.config(text="x" * 300)                                  # and when there isn't, in more
        r._flow_pos_legend()
        self.assertGreater(len({line for _, line, _ in r._pos_lines}), 1)
        self.assertEqual([c for c, _, _ in r._pos_lines], ["NOUN", "PROPN", "PRON", "NUM", "VERB", "ADP"])
        self.assertNotIn("DET", r.pos_legend)                             # no article in Latin
        self.assertEqual(r.pos_legend["VERB"][0].cget("fg"), POS_COLORS["VERB"])

    def test_a_setting_it_does_not_know(self):
        self.store.set_setting("reader_colors", "7")
        self.assertEqual(self.app.open_reader(GAUL).color_mode, reader.BY_LEVEL)

    def test_a_long_title_never_hides_the_page_buttons(self):
        r = self.app.open_reader(GAUL)
        r.top.geometry("900x560")
        r.top.winfo_children()[0].winfo_children()[0].config(text="Commentarii de bello Gallico " * 4)
        end = time.time() + 5
        while r.top.winfo_width() != 900 and time.time() < end:
            self.root.update()
        self.root.update()
        self.assertGreaterEqual(r.page_lbl.master.winfo_width(), r.page_lbl.master.winfo_reqwidth())


class SettingsTest(ColorsTest):
    def click(self, w):
        w.event_generate("<ButtonRelease-1>", x=2, y=2)
        self.root.update()

    def test_choosing_a_colour_for_a_case(self):
        self.store.set_setting("reader_colors", reader.BY_CASE)
        r, page = self.app.open_reader(ILIAD), self.settings()
        _, _, swatch, code = page.case_swatches["Gen"]
        self.click(swatch)
        self.assertEqual(self.asked, [(CASE_COLORS["Gen"], "Colour for the genitive")])
        self.assertEqual(json.loads(self.store.setting("case_colors")), {"Gen": "#12AB34"})
        self.assertEqual((swatch.cget("bg"), code.cget("text")), ("#12AB34", "#12AB34"))
        self.assertEqual({w.cget("fg") for w, case in page.case_words if case == "Gen"}, {"#12AB34"})
        # the reader that's open has it at once, and the levels' colours are as they were
        self.assertEqual(self.colors(r)["Ἀχιλῆος"], "#12AB34")
        self.assertEqual(r.case_legend["Gen"][0].cget("fg"), "#12AB34")
        self.assertEqual(self.store.setting("level_colors"), "")

        self.picked = None                                  # the dialog cancelled
        self.click(page.case_swatches["Dat"][3])
        self.assertEqual(case_colors(self.store), CASE_COLORS | {"Gen": "#12AB34"})
        page.save_case_colors({})                           # Use the usual colours
        self.assertEqual((self.store.setting("case_colors"), self.colors(r)["Ἀχιλῆος"]), ("", CASE_COLORS["Gen"]))

    def test_choosing_a_colour_for_a_level(self):
        r, page = self.app.open_reader(ILIAD), self.settings()
        self.click(page.swatches[0][0])
        self.assertEqual(self.asked, [(LEVEL_COLORS[0], "Colour for not in your cards")])
        self.assertEqual(json.loads(self.store.setting("level_colors")), ["#12AB34", "", "", "", ""])
        self.assertEqual((self.colors(r)["μῆνιν"], page.sample_words[0].cget("fg")), ("#12AB34", "#12AB34"))
        self.assertEqual(self.store.setting("case_colors"), "")

    def test_choosing_a_colour_for_a_part_of_speech(self):
        self.store.set_setting("reader_colors", reader.BY_POS)
        r, page = self.app.open_reader(ILIAD), self.settings()
        _, _, swatch, code = page.pos_swatches["VERB"]
        self.click(swatch)
        self.assertEqual(self.asked, [(POS_COLORS["VERB"], "Colour for verbs")])
        self.assertEqual(json.loads(self.store.setting("pos_colors")), {"VERB": "#12AB34"})
        self.assertEqual((swatch.cget("bg"), code.cget("text")), ("#12AB34", "#12AB34"))
        self.assertEqual({w.cget("fg") for w, c in page.pos_words if c == "VERB"}, {"#12AB34"})
        self.assertEqual((self.colors(r)["ἄειδε"], r.pos_legend["VERB"][0].cget("fg")), ("#12AB34", "#12AB34"))
        self.assertEqual((self.store.setting("case_colors"), self.store.setting("level_colors")), ("", ""))
        page.save_pos_colors({})                            # Use the usual colours
        self.assertEqual((self.store.setting("pos_colors"), self.colors(r)["ἄειδε"]), ("", POS_COLORS["VERB"]))

    def test_the_article_only_for_greek(self):
        page = self.settings()

        def shown():
            return [c for c, (name, *_) in page.pos_swatches.items() if name.winfo_manager()]

        self.assertEqual(shown(), list(POS_COLORS))
        self.assertEqual({c for _, c in page.pos_words}, set(POS_COLORS))     # the samples have every one
        page.lang_vars["grc"].set(False)
        page._set_languages("grc")
        self.assertNotIn("DET", shown())
        self.assertEqual({c for _, c in page.pos_words}, set(POS_COLORS) - {"DET"})

    def test_only_the_cases_of_the_languages_you_study(self):
        page = self.settings()

        def shown():
            return [case for case, (name, *_) in page.case_swatches.items() if name.winfo_manager()]

        self.assertEqual(shown(), list(CASE_COLORS))
        page.lang_vars["la"].set(False)
        page._set_languages("la")
        self.assertEqual(shown(), ["Nom", "Gen", "Dat", "Acc", "Voc"])
        self.assertEqual({case for _, case in page.case_words}, {"", "Nom", "Gen", "Dat", "Acc", "Voc"})
        self.store.set_setting("languages", "la")           # chosen in the welcome window
        page.languages_changed()
        self.assertEqual(shown(), list(CASE_COLORS))

    def test_a_setting_that_is_not_colours(self):
        for bad in ("{", "[1, 2]", '{"Gen": "red", "Dat": 5, "Xyz": "#112233"}'):
            self.store.set_setting("case_colors", bad)
            self.assertEqual(case_colors(self.store), CASE_COLORS, bad)
            self.store.set_setting("pos_colors", bad)
            self.assertEqual(pos_colors(self.store), POS_COLORS, bad)


if __name__ == "__main__":
    unittest.main()
