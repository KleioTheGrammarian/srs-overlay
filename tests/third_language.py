"""A made-up third language, "Runic", added to every table that has one entry per language, and tests that the app then
treats it as neither Greek nor Latin: what adding a real one takes (docs/adding-a-language.md), done as small as it
can be. It can read and check nothing: each answer here is only one that Greek and Latin wouldn't give.

It adds the language as it's imported, before the rest of the app is, and for good. So it's no test_….py of its own:
tests/test_third_language.py runs it in another Python.

    python -m unittest tests.third_language -v
"""
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import tkinter as tk
import traceback
import unittest
import zlib
from types import ModuleType, SimpleNamespace as NS
from unittest import mock

from scriptorium.lang import languages, latin
from scriptorium.lang.languages import LANGUAGES, Language, Model

CODE, BOOK, ENGINE = "xrn", "futhark", "runecy"
RUNES = re.compile("[ᚠ-ᛪ]+")
STOP = "᛭"

# ------------------------------------------------------------------ 1. what it is
runic = ModuleType("runic")
runic.LETTER, runic.WORD_RE = re.compile("[ᚠ-ᛪ]"), RUNES
runic.match_key = lambda word: "".join(RUNES.findall(word))
runic.bare = runic.match_key
runic.sort_key = lambda text: text.lower()
runic.tokenize = lambda text: ((m.start(), m.end(), m.group()) for m in RUNES.finditer(text))
runic.headword_from_card = lambda front: (next(iter(RUNES.findall(front)), None), [])
runic.name_forms, runic.spelled_out, runic.numeral = lambda name: set(), lambda form, after: "", lambda form: None
runic.TENSES, runic.POS_NAMES, runic.CASES = latin.TENSES, {"DET": "pointer"}, ("Nom", "Acc")

LANGUAGES[CODE] = Language(
    CODE, "Runic", "Made-up Runic", runic, "runeLit", "run", BOOK,
    Model("RuneCy", ENGINE, ("run_model",), lambda: os.path.join(tempfile.gettempdir(), "no-runecy-here"), 1),
    any_letters=False, beta_code=False, capital_is_name=False, many_forms=False)
languages.LANG_NAMES[CODE] = "Runic"
languages._LETTERS.append((CODE, runic.LETTER.search))

# ------------------------------------------------------------------ 2. every table (imported now, so that those worked
# out from LANGUAGES have it already)
from scriptorium.core import mnemotype, store as store_module, vocab                                      # noqa: E402
from scriptorium.grammar import books, links, rules as grammar_rules                                      # noqa: E402
from scriptorium.importing import importers, names, sources                                               # noqa: E402
from scriptorium.importing.lemmatizers import lemmatize_passages                                          # noqa: E402
from scriptorium.jobs import setup, tools                                                                 # noqa: E402
from scriptorium.lang import grade                                                                        # noqa: E402
from scriptorium.production import checker, gloss, reading                                                # noqa: E402
from scriptorium.texts import citations, dictionaries, own, scansion, sentences                                      # noqa: E402
from scriptorium.tools import build_lexicon, build_library                                                # noqa: E402
from scriptorium.ui import dictionary_page, import_dialog, language_ui, mnemotype_page                    # noqa: E402

store_module.DEFAULT_SETTINGS["languages"] = ",".join(LANGUAGES)


class RunicGrading:
    SENTENCE_END = re.compile(STOP)

    def also(self, words, core):
        return {"runes": len(words)}

    def level(self, m):
        return 9.5

    def plain(self, m):
        return False

    def explain(self, m, kind):
        return f"Runes, {m['sent']:.0f} to a sentence, in {kind}."


grade.GRADING[CODE] = RunicGrading()
scansion.METRES[CODE] = scansion.TextMetres
sentences.RULES[CODE] = sentences.Rules(STOP, frozenset(), lambda word: False)


class NoForms:
    """A table of forms that knows none."""
    db, available = None, True

    def __init__(self, *_):
        pass

    def analyses(self, form, loose=False):
        return []

    def headwords(self, form, loose=True):
        return []


class RunicDictionaries(dictionaries.Dictionaries):
    LANG, FILE = CODE, "runic.db"
    DICTS = {"rs": "Rune-Staff", "rh": "Rune-Hoard"}
    SMALL, BIG = "rs", "rh"
    LOOKED_UP_IN = FORMS_FROM = "rh"
    MORPH_NAME = "The rune-master"
    FIRST_ID = 20_000_000

    def _new_morph(self):
        return NoForms()


dictionaries.KINDS[CODE] = RunicDictionaries
vocab.Vocab.CARD_WORD[CODE] = lambda self, front, back: "L:" + (runic.headword_from_card(front + " " + back)[0] or "")
vocab.DICTIONARY_FORM[CODE] = lambda lemma, pos, feats, gender, lexicon: f"{lemma} {STOP}"
names.METADATA[CODE] = lambda w, group, title, editions: {
    "title": title, "author": "Rune-master", "title_grc": "ᚠᚢᚦ", "editions": [e.get("urn") for e in editions]}


class RunicListing(sources.GreekListing):
    def edition(self, files):
        return files[0]

    def author(self, meta, group, names):
        meta["author_grc"] = "ᛖᚱᛁᛚᚨᛉ"


sources.LISTINGS[CODE] = RunicListing()
sources.STARTERS[CODE] = ["urn:cts:runeLit:rune1.rune1"]
sources.SOURCES["runes"] = "https://runes.test/data"
sources.TREES["runes"] = "https://runes.test/tree"
sources.SOURCE_LANG["runes"], sources.REPOSITORIES["runes"], sources.SOURCE_NAMES["runes"] = CODE, "runes", "Runes"
import_dialog.CHOICES["runes"] = ("Runes", "Runes")


class RunicImporter(importers.Importer):
    lang, core = CODE, {"ᚠᚢᚦ"}
    engine = NS(name=ENGINE, lemmatize=lambda chunks: [[(m.start(), m.end(), m.group(), m.group(), "NOUN", "Case=Nom")
                                                        for m in RUNES.finditer(c)] for c in chunks])

    def lemmatize(self, passages):
        return lemmatize_passages(self.engine, passages)

    def known(self, lemma):
        return True

    def name(self, meta, urn, xml):
        pass

    def read_already(self, engine):
        return True


importers.IMPORTERS[CODE] = RunicImporter

books.SOURCES[BOOK] = {**books.SOURCES["ag"], "title": "A Rune Grammar", "short": "Futhark", "lang": CODE}
grammar_rules.BOOKS[BOOK], grammar_rules.LANG[BOOK] = [grammar_rules.T("ᚠᚢᚦ", "ᚠᚢᚦ", "1 overview")], CODE
citations.TABLES[BOOK] = {"Rune.": "rune1.rune1"}
citations._PATTERNS[BOOK] = citations._pattern(citations.TABLES[BOOK])
citations._SQUEEZED[BOOK], citations.QUOTED[BOOK] = citations.TABLES[BOOK], ("g",)
links.BOOK_NAME[BOOK] = links.BOOK_SHORT[BOOK] = "Futhark"
links.DEPONENT[CODE], links.PREFIXES[CODE], links.SMALL[CODE] = "ᛪ", ["ᚠ"], set()
links.CASES_OF[CODE], links.OPENS_CLAUSE[CODE], links.MORPHS[CODE] = {}, set(), NoForms

reading.SENTENCE[CODE] = re.compile(f"[^{STOP}]+{STOP}*")
reading.AS_READ[CODE] = lambda text: text


class RunicSentences(reading.SentenceBuilder):
    lang = CODE

    def __init__(self, data_dir):
        super().__init__(data_dir)
        self.morph = NoForms()

    def rows(self, text, tokens):
        return [(t[1], t[1] + len(t[0]), t[0], t[0], "DET", "Case=Nom", [n]) for n, t in enumerate(tokens)]

    def readings(self, form):
        return []

    def what_it_can_be(self, w):
        w.known = True


reading.BUILDERS[CODE] = RunicSentences
checker.RULES[CODE] = []
gloss.DETERMINER[CODE] = {"": "pointer"}

tools.GIVE_MODEL[CODE] = lambda app: ([], None)
setup.STEPS.update({step: {"title": "Runes", "what": "runes", "size": "1 MB", "tool": "build_runes.py", "files": 1,
                           "build_step": 1, "sources": (), "marks": [], "args": ["--starter", CODE]}
                    for step in (("dicts", CODE), ("texts", CODE), (ENGINE, CODE))})
mnemotype.SAMPLES[CODE] = "ᚠᚢᚦ ᚨᚱᚲ"
mnemotype_page.LEGEND[CODE], mnemotype_page.KEYBOARDS[CODE] = (mnemotype.CAPITAL, mnemotype.WRONG), ()
SAID = {f: f"[runic {f}]" for f in language_ui.LanguageUI.__dataclass_fields__}
language_ui.UI[CODE] = language_ui.LanguageUI(**{
    **SAID, "style": "g", "sample": "ᚠᚢᚦ", "case_sample": (("ᚠᚢᚦ", "Nom"), ("ᚨᚱᚲ", "Acc")),
    "pos_sample": ((("ᚠᚢᚦ", "NOUN"),),), "plain_is_poor": False, "needs_dictionaries": False, "like_capitals": "ᚠ/ᚢ"})
for _d, _title in RunicDictionaries.DICTS.items():
    dictionary_page.DICT_INFO[_d] = {"lang": CODE, "title": _title, "by": "", "about": "", "credit": ""}

from scriptorium.core.reading import ReadingLog                                                           # noqa: E402
from scriptorium.core.store import Store                                                                  # noqa: E402
from scriptorium.texts.cutouts import Cutouts                                                             # noqa: E402
from scriptorium.texts.finished import Finished                                                           # noqa: E402
from scriptorium.texts.library import Library                                                             # noqa: E402
from scriptorium.texts.notes import Notes                                                                 # noqa: E402
from scriptorium.texts.quotes import Quotes                                                               # noqa: E402
from scriptorium.ui import (grammar_page, library_page, places_window, production_page, reader,            # noqa: E402
                            settings_page, setup_window)
from tests.computers import alone                                                                         # noqa: E402
from tests.test_languages import TablesTest                                                               # noqa: E402, F401

TEXT = ("ᚠᚢᚦ ᚨᚱᚲ " * 90 + STOP + " ") * 2 + "\n\n" + "ᚨᚱᚲ ᚠᚢᚦ" + STOP
URN = "urn:cts:runeLit:own.t1"


def make_dictionaries(folder: str) -> None:
    """runic.db: a word in both dictionaries."""
    with contextlib.closing(sqlite3.connect(os.path.join(folder, "runic.db"))) as db:
        db.executescript(build_lexicon.SCHEMA)
        for n, d in enumerate(("rs", "rh")):
            db.execute("INSERT INTO entries VALUES (?, ?, 'ᚠᚢᚦ', NULL, 'ᚠᚢᚦ', 'ᚠᚢᚦ', 'ᚢ|', ?, ?)",
                       (RunicDictionaries.FIRST_ID + n, d, f"a rune, in {d}",
                        zlib.compress(json.dumps([[f"ᚠᚢᚦ in {d}", ""]]).encode())))
        db.execute("INSERT INTO shortdefs VALUES ('ᚠᚢᚦ', 'ᚠᚢᚦ', 'ᚠᚢᚦ', 'a rune', 'Major', 1)")
        db.commit()


def make_library(folder: str) -> None:
    """library.db with a text of one's own in it, put there by the import tool."""
    mine = os.path.join(folder, "mine.json")
    with open(mine, "w", encoding="utf-8") as f:
        f.write(own.dump([own.OwnText(URN, "Rune-master", "Runes", TEXT, False)]))
    run_tool(folder, "--own", mine)


def run_tool(folder: str, *args: str) -> str:
    """Run the import tool on this folder with the Runic importer alone (Greek's downloads its tables first)."""
    said, opened, writer = io.StringIO(), [], build_library.LibraryWriter

    def kept(path):                             # (the tool leaves the library open: it's about to end)
        opened.append(writer(path))
        return opened[-1]

    with mock.patch.object(build_library, "IMPORTERS", {CODE: RunicImporter}), \
            mock.patch.object(build_library, "LibraryWriter", kept), \
            mock.patch.object(sys, "argv", ["build_library", *args]), \
            mock.patch.object(build_library.paths, "data_dir", lambda: folder), contextlib.redirect_stdout(said):
        build_library.main()
    opened[0].db.close()
    return said.getvalue()


class WordsTest(unittest.TestCase):
    def test_whose_a_word_a_card_and_a_text_are(self):
        self.assertEqual([languages.lang_of(w) for w in ("ᚠᚢᚦ", "λόγος", "uerbum", "12")], [CODE, "grc", "la", "la"])
        self.assertEqual([languages.lang_of_card(*c) for c in (("ᚠᚢᚦ", "rune"), ("rune", "ᚠᚢᚦ"), ("rex", "king"))],
                         [CODE, CODE, "la"])
        self.assertEqual(languages.lang_of_urn(URN), CODE)
        self.assertEqual(languages.bare("ᚠᚢᚦ!"), "ᚠᚢᚦ")

    def test_its_level(self):
        m = grade.measure([("p", TEXT, RUNES.findall(TEXT))], {"ᚠᚢᚦ"}, CODE)
        self.assertEqual((m["lang"], m["runes"], grade.level(m)), (CODE, 362, 9.5))
        self.assertEqual(grade.explain(grade.load(grade.dump(m))), "Runes, 121 to a sentence, in prose.")

    def test_its_verse_has_no_metre(self):
        cut, = sentences.cut([(0, "1", "p", "ᚠᚢᚦ. ᚱᚲ᛭ ᚷ", [[0, 3, 1, 1], [5, 7, 2, 1], [9, 10, 3, 1]])], CODE)
        self.assertEqual((cut.text, cut.end, len(cut.words)), ("ᚠᚢᚦ. ᚱᚲ᛭", (0, 8), 2))
        m = scansion.text_metres([(0, "1", "l", "ᚠᚢᚦ", [])], CODE, True, {}, (0, 1))
        self.assertEqual((bool(m), m.scan(0, "ᚠᚢᚦ"), m.describe((0, 1)), m.by_page), (False, None, "", False))

    def test_what_a_grammar_quotes(self):
        cite, = citations.find(BOOK, [["p", [["ᚠᚢᚦ ᚨᚱᚲ", "g"], [" (Rune. 1.2)", ""]]]])
        self.assertEqual((cite.urn, cite.loc, cite.quote), ("urn:cts:runeLit:rune1.rune1", "1.2", [["ᚠᚢᚦ", "ᚨᚱᚲ"]]))

    def test_a_sentence(self):
        self.assertEqual([s for _, s in reading.sentences(f"ᚠᚢᚦ. ᚨᚱᚲ{STOP} ᚠᚢᚦ", CODE)], [f"ᚠᚢᚦ. ᚨᚱᚲ{STOP}", "ᚠᚢᚦ"])
        s = reading.BUILDERS[CODE](tempfile.gettempdir()).sentence("ᚠᚢᚦ", [["ᚠᚢᚦ", 0, "DET", "root", 0, "ᚠᚢᚦ", ""]])
        self.assertEqual((checker.check(s), gloss.parse_names(s.words[0], CODE), gloss.can_be(s.words[0], CODE)),
                         ([], ("pointer", "nominative"), []))

    def test_where_its_texts_come_from(self):
        work = b"""<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn="urn:cts:runeLit:rune1.rune1" xml:lang="run">
            <ti:title xml:lang="eng">The Stone</ti:title><ti:edition urn="urn:cts:runeLit:rune1.rune1.x-run1"/></ti:work>"""
        files = {"/data/rune1/rune1/__cts__.xml": work, "/data/rune1/rune1/rune1.rune1.x-run1.xml": b"<TEI/>",
                 "/tree": json.dumps({"tree": [{"path": f"data/rune1/rune1/rune1.rune1.x-run{n}.xml", "size": 100 * n}
                                               for n in (1, 2)]}).encode()}
        greek_and_latin = {k: v for k, v in sources.TREES.items() if k != "runes"}

        def fetch(url, first=None):
            if url in greek_and_latin.values():
                return b'{"tree": []}'
            return files[url.removeprefix("https://runes.test")]

        rows = {}
        db = NS(execute=lambda *a: [], executemany=lambda sql, its: rows.update({r[0]: r for r in its}), commit=int)
        with mock.patch.object(sources, "fetch", fetch), mock.patch.object(sources, "log", lambda *_: None):
            meta, edition, source, _ = sources.from_github("urn:cts:runeLit:rune1.rune1")
            sources.build_catalog(NS(names=dict, db=db))
        self.assertEqual((meta["title"], meta["author"], edition, source),
                         ("The Stone", "Rune-master", "urn:cts:runeLit:rune1.rune1.x-run1", "runes"))
        self.assertEqual(rows["urn:cts:runeLit:rune1.rune1"][:8],
                         ("urn:cts:runeLit:rune1.rune1", "Rune-master", "The Stone", "runes", "rune1.rune1.x-run1", 100,
                          "ᛖᚱᛁᛚᚨᛉ", "ᚠᚢᚦ"))

    def test_its_starter_texts(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build_library, "from_github") as get:
            get.side_effect = LookupError("not today")
            said = run_tool(folder, *setup.STEPS["texts", CODE]["args"])
        self.assertIn("[1/1] Fetching urn:cts:runeLit:rune1.rune1", said)


class AppTest(unittest.TestCase):
    """Its dictionaries, a text in it, cards, and the windows."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        make_dictionaries(cls.tmp.name)
        make_library(cls.tmp.name)

    def setUp(self):
        folder = self.tmp.name
        self.store = Store(":memory:")
        self.lib, self.lex = Library(os.path.join(folder, "library.db")), dictionaries.Lexicon(
            os.path.join(folder, "lexicon.db"))
        self.vocab = vocab.Vocab(self.store, self.lib, self.lex)
        self.addCleanup(self.close)

    def close(self):
        for db in (self.store.db, self.lib.db, *(p.db for p in self.lex.parts.values())):
            if db is not None:
                db.close()

    def test_its_dictionaries(self):
        lex = self.lex
        self.assertEqual([lex.available_for(l) for l in LANGUAGES], [False, False, True])
        self.assertEqual((lex.gloss("ᚠᚢᚦ"), lex.known("ᚨᚱᚲ"), lex.lsj_forms("ᚠᚢᚦ"), lex.search("ᚠ")),
                         ("a rune", False, (["ᚢ"], ""), ["ᚠᚢᚦ"]))
        self.assertEqual([lex.runs(e["id"])[0][0] for e in lex.entries("ᚠᚢᚦ")], ["ᚠᚢᚦ in rs", "ᚠᚢᚦ in rh"])
        lex.part(CODE).db.close()
        lex.reload(CODE)
        self.assertEqual((type(lex.part(CODE)), lex.gloss("ᚠᚢᚦ")), (RunicDictionaries, "a rune"))

    def test_its_cards(self):
        self.assertEqual([self.vocab.card_word(*c) for c in (("ᚠᚢᚦ", "rune"), ("rune", "ᚠᚢᚦ"))], ["L:ᚠᚢᚦ"] * 2)
        self.assertEqual(self.vocab.card_text("L:ᚠᚢᚦ", "ᚠᚢᚦ", "NOUN"), (f"ᚠᚢᚦ {STOP}", "a rune"))
        self.assertEqual([self.vocab.kind(w, "NOUN") for w in ("ᚠᚢᚦ", "ᚨᚱᚲ")], ["word", "unrec"])
        self.store.add("ᚠᚢᚦ", "rune", "Runes")
        self.assertEqual([l for l, in self.store.db.execute("SELECT lang FROM cards WHERE deck='Runes'")], [CODE])

    def test_its_text(self):
        w = self.lib.work(URN)
        self.assertEqual((w["title"], w["engine"], w["n_tokens"]), ("Runes", ENGINE, 362))
        self.assertEqual(grade.level(self.lib.grade(URN)), 9.5)
        words = links.Words(CODE, self.lib.passages(URN), self.lib.lemmas(), self.lib.morphs(), NoForms())
        self.assertEqual([f.topic.title for f in links.topics(BOOK, words, 0, 0)], ["ᚠᚢᚦ"])
        topic, = links.topics_of(BOOK)
        found = list(links.find(self.lib.path, links.Search(BOOK, topic, topic.entries[0]), NoForms(), self.lib.lemmas(),
                                self.lib.morphs(), limit=None))
        self.assertEqual(found[-1], ("work", URN, 181))

    def test_the_windows(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.attributes("-alpha", 0.02)
        root.geometry("1100x700")
        errors = []
        root.report_callback_exception = lambda *e: errors.append("".join(traceback.format_exception(*e)))
        app = NS(root=root, keeper=alone(), scale=1.0, sizes=[100], size=100, dir=self.tmp.name, store=self.store,
                 library=self.lib, lexicon=self.lex,
                 vocab=self.vocab, quotes=Quotes(self.store), cutouts=Cutouts(self.store), readers={}, setup=None,
                 notes=Notes(self.store), finished=Finished(self.store), reading=ReadingLog(self.store),
                 notes_changed=lambda by=None: None, reading_changed=lambda by=None: None,
                 import_job=None, model_ok=dict.fromkeys(LANGUAGES, False), manuscript_window=None, update_said="",
                 changed=lambda: None, open_reader=lambda urn: None, log_text=lambda text: None, bindings={},
                 hotkeys_failed=[], newer=None)
        mgr = NS(app=app, s=1.0, top=root, page="", pages={}, show_page=lambda *a, **k: None,
                 showing=lambda tab: False)

        def settle(sec=0.3):
            end = time.time() + sec
            while time.time() < end:
                root.update()
                time.sleep(0.01)

        def text_of(w) -> str:
            own_text = w.get("1.0", "end") if isinstance(w, tk.Text) else ""
            with contextlib.suppress(tk.TclError):
                own_text = own_text or str(w.cget("text"))
            return "\n".join([own_text, *(text_of(c) for c in w.winfo_children())])

        faint = lambda top: top.attributes("-alpha", 0.02)                                                # noqa: E731
        for module in (reader, places_window, setup_window, import_dialog):
            for name in ("style_window", "bring_forward"):
                if hasattr(module, name):
                    p = mock.patch.object(module, name, faint if name == "style_window" else lambda *_: None)
                    p.start()
                    self.addCleanup(p.stop)

        with self.subTest("Dictionaries"):
            page = dictionary_page.DictionaryPage(mgr, root)
            page.frame.pack(fill="both", expand=True)
            page.refresh()
            settle()
            self.assertIn("Rune-Hoard", text_of(page.shelf))
            page.look_up("ᚠᚢᚦ")
            settle()
            self.assertEqual((page.dict, page.query(" lu/w ")), ("rh", "lu/w"))
            self.assertIn("ᚠᚢᚦ in rh", text_of(page.view))
            page._intro()
            self.assertIn("[runic dictionary_intro]", text_of(page.view))
            page.frame.destroy()
        with self.subTest("MnemoType"):
            self.store.set_setting("mnemotype_lang", CODE)
            page = mnemotype_page.MnemoTypePage(mgr, root)
            page.frame.pack(fill="both", expand=True)
            settle()
            self.assertEqual(page.lang(), CODE)
            self.assertIn("capital or ᚠ/ᚢ", text_of(page.legend))
            page.frame.destroy()
        with self.subTest("Production"):
            page = production_page.ProductionPage(mgr, root)
            page.frame.pack(fill="both", expand=True)
            page.set_lang(CODE)
            settle()
            self.assertIn("This page needs RuneCy", text_of(page.setup))
            page.close()
            page.frame.destroy()
        with self.subTest("Grammars"):
            page = grammar_page.GrammarPage(mgr, root)
            page.frame.pack(fill="both", expand=True)
            page.refresh()
            settle()
            self.assertIn("A Rune Grammar", text_of(page.shelf))
            page.frame.destroy()
        with self.subTest("Library"):
            page = library_page.LibraryPage(mgr, root)
            page.frame.pack(fill="both", expand=True)
            page.refresh()
            settle(0.6)
            self.assertIn("Runes", str([page.list.tree.item(i) for i in page.list.tree.get_children()]))
            page.frame.destroy()
        with self.subTest("Import texts"):
            page = import_dialog.ImportDialog(app, root)
            settle()
            self.assertIn("Runic starter set", text_of(page.top))
            page.close()
        with self.subTest("Settings"):
            page = settings_page.SettingsPage(mgr, root)
            page.frame.pack(fill="both", expand=True)
            settle()
            self.assertIn("Runic", text_of(page.frame))
            page.frame.destroy()
        with self.subTest("Welcome"):
            page = setup_window.SetupWindow(app, welcome=True)
            settle()
            self.assertIn("[runic model_choice]", text_of(page.top))
            page.top.destroy()
        with self.subTest("the reader"):
            page = reader.Reader(app, URN)
            settle()
            self.assertEqual((page.lang, bool(page.metres)), (CODE, False))
            self.assertIn("ᚠᚢᚦ ᚨᚱᚲ", text_of(page.top))
            info = page.token_info(0, *page.passages[0][4][0], page.passages[0][3])
            self.assertEqual((info["lemma"], info["kind"], info["case"]), ("ᚠᚢᚦ", "word", "Nom"))
            page.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
