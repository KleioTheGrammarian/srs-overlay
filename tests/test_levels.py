"""How hard a text is (lang/grade.py): levels, which version gave them, and the window that asks to work them out again.

Run with:  python -m unittest tests.test_levels -v
"""
import json
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.lang import grade
from scriptorium.texts.own import OwnTexts
from scriptorium.ui import import_dialog

GREEK, LATIN, SHORT = "urn:cts:greekLit:tlg0085.tlg001", "urn:cts:latinLit:phi0917.phi001", "urn:cts:latinLit:phi1.phi2"
OLD = '{"lang":"la","new":20.0,"rare":4.0,"core":70.0,"sent":9.0,"verse":0.1,"words":900}'
NOW = json.dumps({**json.loads(OLD), "rare": 7.0, "v": grade.VERSION})


class VersionTest(unittest.TestCase):
    def test_a_level_says_which_version_gave_it(self):
        m = {"new": 20.0, "sent": 12.0, "verse": 0.0, "prt": 2.0}
        self.assertEqual(grade.load(grade.dump(m)), {**m, "v": grade.VERSION})
        self.assertEqual(grade.level(grade.load(grade.dump(m))), grade.level(m))
        self.assertFalse(grade.stale(grade.load(grade.dump(m))))
        self.assertTrue(grade.stale(m))
        self.assertFalse(grade.stale(None), "never graded, so not out of date")

    def test_a_text_too_short_for_one(self):
        for info, old in ((grade.dump(None), False), (grade.dump({}), False), ("{}", True)):
            self.assertIsNone(grade.level(grade.load(info)))
            self.assertEqual(grade.stale(grade.load(info)), old)


class CatalogTest(unittest.TestCase):
    """What Grade the catalog… asks, without the window."""

    def setUp(self):
        self.dialog = d = object.__new__(import_dialog.ImportDialog)
        self.rows = {GREEK: None, LATIN: OLD, SHORT: "{}"}
        store = Store(":memory:")
        self.addCleanup(store.db.close)
        OwnTexts(store).save("la", "", "A text of your own", "Gallia est omnis divisa.", False)     # has no part in this
        d.app = NS(library=NS(db=True, works=lambda: [], q=self.q), lexicon=NS(available_for=lambda lang: True), store=store)
        d.langs, d.picked, d.top, d.only_picked = ["grc", "la"], set(), None, False
        d.tree = NS(exists=lambda urn: False, get_children=lambda: list(self.rows))
        d.go, d.status = NS(config=lambda **k: None), NS(config=lambda text: setattr(self, "status", text))
        d._run, d._say = mock.Mock(), mock.Mock()
        d._load()

    def q(self, sql):
        if "FROM names" in sql:
            return []
        if sql.startswith("SELECT urn, grade_info"):
            return [(u, g) for u, g in self.rows.items() if g]
        return [(u, "Author", "Title", "latinLit", 60_000_000, "", "", g) for u, g in self.rows.items()]

    def ask(self, yes=True) -> str:
        with mock.patch.object(import_dialog, "messagebox") as box:
            box.askyesno.return_value = yes
            self.dialog.grade_catalog()
        return box.askyesno.call_args.args[1] if box.askyesno.called else ""

    def test_it_says_how_many_are_out_of_date(self):
        self.dialog._count(3)
        self.assertIn("2 levels from an older version", self.status)
        asked = self.ask(yes=False)
        self.assertIn("Give the 1 work without one a level? The 2 worked out by an older version", asked)
        self.assertFalse(self.dialog._run.called)
        self.assertTrue(self.ask())
        self.dialog._run.assert_called_once_with(["--grade-catalog", "--langs", "grc,la"])

    def test_the_new_levels_come_in(self):
        before = {c["urn"]: c["level"] for c in self.dialog.catalog}
        self.rows |= {LATIN: NOW, SHORT: grade.dump(None)}
        self.dialog._update_levels()
        after = {c["urn"]: c["level"] for c in self.dialog.catalog}
        self.assertGreater(after[LATIN], before[LATIN])
        self.assertIsNone(after[SHORT])
        self.assertIn("Give the 1 work without one a level? Each", self.ask())
        self.rows[GREEK] = NOW
        self.dialog._update_levels()
        self.assertEqual(self.ask(), "")
        self.dialog._say.assert_called_with("Every work in the catalog already has a level.")


if __name__ == "__main__":
    unittest.main()
