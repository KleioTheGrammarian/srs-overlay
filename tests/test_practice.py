"""The Practice page: a tab for each thing to practise with, made when it's first shown; the way there from other
pages; and what it passes on to its tabs.

Run with:  python -m unittest tests.test_practice -v
"""
import os
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace as NS

from scriptorium.core.store import Store
from scriptorium.jobs import setup
from scriptorium.ui import practice_page
from scriptorium.ui.manager import Manager


class PracticeTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("900x600")
        self.addCleanup(self.root.destroy)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = Store(os.path.join(self.dir.name, "cards.db"))
        self.addCleanup(self.store.db.close)
        self.did = did = []

        class Tab:
            """A tab that says what it's asked to do."""

            def __init__(self, mgr, parent):
                did.append(("made", self.name))
                self.frame = tk.Frame(parent)
                tk.Label(self.frame, text=self.name).pack()

            def refresh(self):
                did.append(("shown", self.name))

        class Typing(Tab):
            name = "typing"

        class Writing(Tab):
            name = "writing"

            def languages_changed(self):
                did.append(("languages", self.name))

            def let_go(self, lang):
                did.append(("let go", lang))

            def close(self):
                did.append(("closed", self.name))

        self.tabs = {"typing": ("Typing", Typing), "production": ("Writing", Writing)}
        # the manager's own way of showing pages, without its window
        self.mgr = NS(app=NS(store=self.store), s=1.0, top=self.root, nav={}, page="cards")
        for name in ("show_page", "refresh_page", "open_practice", "showing"):
            setattr(self.mgr, name, getattr(Manager, name).__get__(self.mgr))
        self.page = self.new()

    def new(self):
        page = practice_page.PracticePage(self.mgr, self.root, self.tabs)
        page.frame.pack(fill="both", expand=True)
        self.mgr.pages = {"practice": page}
        return page

    def seen(self) -> list[str]:
        """The tabs that can be seen."""
        self.root.update()
        return [k for k, p in self.page.built.items() if p.frame.winfo_ismapped()]

    def test_a_tab_is_made_when_its_first_shown(self):
        self.assertEqual(self.did, [])
        self.mgr.show_page("practice")
        self.assertEqual((self.did, self.seen()), ([("made", "typing"), ("shown", "typing")], ["typing"]))
        self.page.chips["production"].command()
        self.assertEqual((self.did[2:], self.seen()), ([("made", "writing"), ("shown", "writing")], ["production"]))
        self.page.chips["typing"].command()
        self.assertEqual((self.did[4:], self.seen()), ([("shown", "typing")], ["typing"]))
        self.assertEqual([c.on for c in self.page.chips.values()], [True, False])

    def test_the_tab_is_remembered(self):
        self.mgr.show_page("practice")
        self.page.show_tab("production")
        self.assertEqual(self.new().tab, "production")
        self.store.set_setting("practice_tab", "something later")      # a newer version's: the first there is
        self.assertEqual(self.new().tab, "typing")

    def test_going_to_a_tab_from_another_page(self):
        page = self.mgr.open_practice("production")
        self.assertIs(page, self.page.built["production"])
        self.assertEqual((self.mgr.page, self.seen(), self.did), ("practice", ["production"], [("made", "writing"),
                                                                                              ("shown", "writing")]))
        self.assertEqual((self.mgr.showing("production"), self.mgr.showing("typing")), (True, False))
        self.mgr.page = "cards"
        self.assertFalse(self.mgr.showing("production"))
        self.assertEqual(self.store.setting("practice_tab"), "", "only a tab you click is remembered")

    def test_what_it_passes_on(self):
        app = NS(manager=self.mgr)
        setup.let_go(app, "la")                         # none has been made: nothing to do
        setup.refresh_pages(app)
        self.page.close()
        self.assertEqual(self.did, [])
        self.mgr.open_practice("production")
        self.page.page("typing")
        del self.did[:]
        setup.refresh_pages(app)
        setup.let_go(app, "la")
        self.page.close()
        self.assertEqual(self.did, [("languages", "writing"), ("let go", "la"), ("closed", "writing")])

    def test_the_real_tabs(self):
        self.assertEqual(list(practice_page.TABS), ["first_weeks", "sentences", "letters", "forms", "scansion", "both", "typing",
                                                          "production"])
        for name, page in practice_page.TABS.values():
            self.assertTrue(name and callable(page.refresh) and callable(page.languages_changed))


if __name__ == "__main__":
    unittest.main()
