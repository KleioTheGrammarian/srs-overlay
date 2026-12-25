"""Putting something on a graph, and the graph's buttons (ui/graph: listed, adding, add_menus, node_panel, toolbar,
chosen_bar): everything that can be added can be found, by its name now and what it used to be called; each of the ways to
add puts it there, at the pointer, at the end of a line or beside what's chosen; the tools work wherever Settings has
them, and wherever there's room; and the bar over what's chosen has what goes with that.

Run with:  python -m unittest tests.test_graph_adding -v

Small windows open while it runs, nearly see-through."""
import tkinter as tk
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.notebook.graph import APP, FRAME, HEADING, NOTE, TEXT
from scriptorium.notebook.nodes import CATEGORIES, CATEGORY_OF, KINDS
from scriptorium.ui import icons
from scriptorium.ui.graph.add_menus import AllMenu, CategoryList, CategoryMenu, SearchMenu, WheelMenu
from scriptorium.ui.graph.choices import CHOICES, TICKS
from scriptorium.ui.graph.colors import CATEGORY_COLORS
from scriptorium.ui.graph.listed import LISTED, THINGS, ranked
from scriptorium.ui.graph_settings import GraphSettings
from scriptorium.ui.theme import retype
from tests.test_graph_things import ThingsTest

LAYOUTS = [(tools, nodes) for tools in CHOICES[0][2] for nodes in CHOICES[1][2]]


class ListedTest(unittest.TestCase):
    def test_every_kind_is_in_one_category(self):
        its = [k for c in CATEGORIES.values() for k in c.kinds]
        self.assertEqual((len(its), set(its)), (len(set(its)), set(KINDS)))
        self.assertEqual(len(THINGS), sum(len(x[2]) for x in LISTED.values()))
        self.assertEqual(set(LISTED), set(CATEGORY_COLORS))
        self.assertEqual({CATEGORY_OF[k] for k in KINDS}, set(CATEGORIES))

    def test_no_two_have_one_name_and_each_says_what_it_is(self):
        names = [t.name for t in THINGS.values()]
        self.assertEqual(len(names), len(set(names)))
        for t in THINGS.values():
            self.assertTrue(t.about and len(t.name) <= 20 and len(t.about) <= 48, t)
            self.assertIn(t.icon, icons.ICONS)

    def test_found_by_name_and_by_what_it_was_called(self):
        def first(text):
            return ranked(text)[0].name if ranked(text) else ""
        for text, name in (("pass", "Passage"), ("syno", "Synonyms"), ("words of like", "Synonyms"), ("scanned", "Scansion"),
                           ("taken apart", "Sentence diagram"), ("mix up", "Lookalikes"), ("person", "Name"),
                           ("lsj", "Dictionary entry"),
                           ("PARADIGM", "Forms table"), ("references", "Bibliography"), ("handwriting", "Sketchpad"),
                           ("qqq", ""),
                           ("", "")):
            self.assertEqual(first(text), name, text)


class AddingTest(ThingsTest):
    def rows(self) -> list[str]:
        return [r.name for r in self.g.adder.menu.list.rows if not r.head]

    def choose(self, name: str, among=None):
        next(r for r in (among or self.g.adder.menu.list).rows if r.name == name).do()
        self.root.update()

    def names(self) -> list[str]:
        return [n.of.get("kind") or n.kind for n in self.g.graph.nodes.values()]

    def type(self, text: str):
        w = self.g.adder.menu
        w.box.delete(0, "end")
        w.box.insert(0, text)
        w.look()
        self.root.update()

    # ------------------------------------------------------------ the search
    def test_searching(self):
        g = self.draw()
        g.adder.open()
        self.assertIsInstance(g.adder.menu, SearchMenu)
        self.assertEqual(set(self.rows()), {t.name for t in THINGS.values()})
        self.type("head")
        self.assertEqual(self.rows()[0], "Heading")
        self.choose("Heading")
        self.assertIsNone(g.adder.menu)
        self.write("Anger")
        g.writer.finish()
        self.assertEqual([(n.kind, n.text) for n in g.graph.nodes.values()], [(HEADING, "Anger")])
        self.assertEqual([t.kind for t in g.adder.recent], ["heading"])
        self.b.choose(())
        g.adder.open()
        self.assertEqual(self.rows()[0], "Heading")         # (used last, so first)

    def test_it_stays_where_it_was_opened(self):
        """Also when it's typed in at once, and when what's found makes it higher."""
        self.root.geometry("1100x800")
        g = self.draw()
        at = g.adder.spot(200, 90)
        g.adder.open("search", spot=at)
        self.type("λόγος")
        f = g.adder.menu.f
        self.assertEqual((f.winfo_x(), f.winfo_y()), at)
        self.type("")
        self.assertEqual((f.winfo_x(), f.winfo_y()), at)

    def test_a_word_or_a_line_is_offered_itself(self):
        g = self.draw()
        g.adder.open()
        self.type("λόγος")
        rows = {r.right: r for r in g.adder.menu.list.rows}
        self.assertLessEqual({"Word", "Dictionary entry"}, set(rows))
        rows["Dictionary entry"].do()
        g.adder.open()
        self.type("Il. 1.1-2")
        next(r for r in g.adder.menu.list.rows if r.right == "Passage").do()
        self.assertEqual(self.names(), ["entry", "passage"])

    def test_a_note_new_or_not(self):
        g = self.draw()
        g.adder.open()
        self.choose("Note")
        self.assertEqual(self.rows()[0], "A new note")
        self.choose("A new note")
        g.writer.finish()
        [n] = g.graph.nodes.values()
        self.assertTrue(n.kind == NOTE and self.book.exists(n.text))
        g.adder.ask("note")
        self.type(self.rows()[1])
        self.assertEqual(len(self.rows()), 1)
        g.adder.menu.list.go()
        self.assertEqual(self.names(), [NOTE, NOTE])
        g.adder.ask("graph")
        self.assertIn("no other graph", g.adder.menu.said.cget("text"))

    def test_the_keys(self):
        """Ctrl+Space opens it where the pointer is, A the categories, and Escape puts it away."""
        g = self.draw()
        at = self.c.winfo_rootx() + 150, self.c.winfo_rooty() + 120
        with mock.patch.object(type(self.c), "winfo_pointerx", lambda c: at[0]), \
                mock.patch.object(type(self.c), "winfo_pointery", lambda c: at[1]):
            self.press(self.c, "<Control-space>")
            self.assertIsInstance(g.adder.menu, SearchMenu)
            ox, oy = self.b.camera.origin
            self.assertEqual(g.adder.menu.at, self.b.camera.into(150 + ox, 120 + oy))
            self.assertFalse(g.mouse.space)
            g.adder.menu.leave()
            self.assertIsNone(g.adder.menu)
            self.press(self.c, "<a>")
            self.assertIsInstance(g.adder.menu, CategoryMenu)

    def test_clicking_elsewhere_closes_it(self):
        g = self.draw()
        for where in (self.c, self.page.slot):
            g.adder.open()
            w = g.adder.menu
            where.event_generate("<ButtonPress-1>", x=3, y=3)
            self.root.update()
            self.assertIsNone(g.adder.menu)
            self.assertFalse(w.f.winfo_exists())
        g.adder.open()
        g.adder.menu.box.event_generate("<ButtonPress-1>", x=3, y=3)
        self.assertIsNotNone(g.adder.menu)
        g.leave()
        self.assertIsNone(g.adder.menu)

    # ------------------------------------------------------------ the others
    def test_the_categories(self):
        g = self.draw()
        g.adder.open("menu", at=(100, 100))
        w = g.adder.menu
        self.assertEqual([r.name for r in w.list.rows], [x[0] for x in LISTED.values()])
        for n, key in enumerate(LISTED):
            w.list.light(n)
            self.assertEqual([r.name for r in w.sub.rows if not r.head], [t.name for t in LISTED[key][2]])
        w.list.light(0)
        self.choose("Frame", w.sub)
        g.writer.finish()
        self.assertEqual(self.names(), [FRAME])
        g.adder.open("menu")
        g.adder.menu._key(NS(char="p"))                     # typing goes over to the search
        self.assertIsInstance(g.adder.menu, SearchMenu)
        self.assertEqual((g.adder.menu.box.get(), self.rows()[0]), ("p", "Passage"))

    def test_everything_at_once(self):
        g = self.draw()
        g.adder.open("all")
        w = g.adder.menu
        self.assertEqual(set(w.buttons), set(THINGS))
        w.light("clauses")
        self.assertIn("Sentence diagram:", w.about.cget("text"))
        self.assertEqual((w._step(1, 0), w.lit in {t.kind for t in LISTED["words"][2]}), ("break", True))
        w._go("term")
        self.assertIsInstance(g.adder.menu, SearchMenu)
        self.assertEqual(g.adder.menu.asked.kind, "term")

    def test_the_wheel(self):
        self.root.geometry("1100x800")
        g = self.draw()
        g.adder.open("wheel")
        w = g.adder.menu
        self.assertIsInstance(w, WheelMenu)
        self.assertTrue(self.c.find_withtag("wheel"))
        for key in LISTED:
            w.light(key)
            self.assertEqual(len(w.sub.rows), len(LISTED[key][2]))
        w.light("basics")
        self.choose("Sketchpad", w.sub)
        self.assertEqual((self.names(), self.c.find_withtag("wheel")), (["pad"], ()))
        g.pen.turn("pen")
        with mock.patch.object(type(self.c), "winfo_width", lambda c: 200):         # (there's no room for one)
            g.adder.open("wheel")
        self.assertIsInstance(g.adder.menu, CategoryMenu)

    def test_the_setting_says_which(self):
        g = self.draw()
        self.root.geometry("1100x800")
        self.root.update()
        for way, cls in (("search", SearchMenu), ("menu", CategoryMenu), ("all", AllMenu), ("wheel", WheelMenu),
                         ("?", SearchMenu)):
            self.app.store.set_setting("graph_add", way)
            g.toolbar.add()
            self.assertIsInstance(g.adder.menu, cls)

    # ------------------------------------------------------------ where it goes
    def test_at_the_end_of_a_line(self):
        g = self.draw(("a", TEXT, (0, 0, 100, 60), "one"))
        for way in ("search", "menu", "all"):
            g.adder.open(way, at=(300, 30), connect=("a", "right"))
            its = {"search": lambda: self.rows(), "menu": lambda: [r.name for r in g.adder.menu.sub.rows],
                   "all": lambda: [THINGS[k].name for k in g.adder.menu.buttons]}[way]()
            self.assertIn("Heading", its)
            self.assertNotIn("Frame", its)                  # (a line can't have one at its end)
        g.adder.put("count", at=(300, 30), connect=("a", "right"))
        self.assertEqual([(e.a, g.graph.nodes[e.b].of["kind"]) for e in g.graph.edges.values()], [("a", "count")])

    def test_an_action_for_what_is_chosen(self):
        g = self.draw(("a", TEXT, (0, 0, 100, 60), "ὁ λόγος"), ("b", TEXT, (0, 100, 100, 60), "one"))
        g.adder.put("quiz")
        self.assertEqual(len(g.graph.edges), 0)
        self.b.choose({"a", "b"})
        g.adder.open()
        self.assertEqual(self.rows()[:3], ["Make flashcards", "Quiz", "Compare words"])
        self.choose("Quiz")
        self.assertEqual({e.a for e in g.graph.edges.values()}, {"a", "b"})
        self.b.choose({"a"})
        g.adder.put("quiz", at=(500, 500), here=True)       # (dragged there by itself)
        self.assertEqual(len(g.graph.edges), 2)

    def test_the_right_button_has_the_categories(self):
        self.draw()
        m = self.right(300, 300)
        self.assertLessEqual({x[0] for x in LISTED.values()} | {"Search for something to add…"}, set(m.items))
        m.items["Basics"].click("Heading")
        self.write("Here")
        self.g.writer.finish()
        self.assertEqual(self.names(), [HEADING])


class ButtonsTest(ThingsTest):
    def lay_out(self, **its):
        for k, v in its.items():
            self.app.store.set_setting(f"graph_{k}", v)
        self.g.lay_out()
        self.root.update()
        self.root.update()

    def click(self, b):
        b.event_generate("<ButtonRelease-1>", x=2, y=2)
        self.root.update()

    def over_the_side(self) -> list[str]:
        """The buttons that aren't wholly on what they're on, or that nothing is left of."""
        t, out = self.g.toolbar, []
        for name, b in {**t.tools, **t.view, **t.menus, "add": t.add_btn}.items():
            box = self.c if str(b).startswith(str(self.c)) else t.bar
            x, y = b.winfo_rootx() - box.winfo_rootx(), b.winfo_rooty() - box.winfo_rooty()
            if not b.winfo_ismapped() or x < 0 or y < 0 or x + b.winfo_width() > box.winfo_width() or y + b.winfo_height() > \
                    box.winfo_height():
                out.append(name)
        return out

    def test_every_layout_works(self):
        self.root.geometry("1100x760")
        g = self.draw(("a", TEXT, (0, 0, 100, 60), "one"))
        for tools, nodes in LAYOUTS:
            with self.subTest(tools=tools, nodes=nodes):
                self.lay_out(tools=tools, nodes=nodes)
                t = g.toolbar
                self.assertEqual(self.over_the_side(), [])
                self.assertEqual((len(t.menus), t.has_bar, bool(g.bar.winfo_manager())),
                                 (8 if nodes == "menus" else 0, nodes == "menus" or tools == "top",
                                  nodes == "menus" or tools == "top"))
                self.click(t.tools["pen"])
                self.assertEqual((g.pen.tool, t.tools["pen"].on, t.tools["select"].on, t.options.winfo_ismapped()),
                                 ("pen", True, False, 1))
                self.click(t.tools["select"])
                self.assertEqual((g.pen.tool, t.tools["select"].on, t.options.winfo_ismapped()), ("", True, 0))
                self.assertTrue(t.undo_btn.off)
                g.adder.put("term")
                g.adder.menu.list.go()
                self.assertFalse(t.undo_btn.off)
                self.click(t.undo_btn)
                self.assertEqual((len(g.graph.nodes), t.redo_btn.off), (1, False))
                self.click(t.add_btn)
                self.assertIsInstance(g.adder.menu, SearchMenu)
                g.adder.close()

    def test_where_there_is_little_room(self):
        g = self.draw()
        g.app.store.set_setting("graph_list", "0")
        for wide in (1000, 760, 600, 430):
            self.root.geometry(f"{wide}x560")
            for tools, nodes in LAYOUTS:
                with self.subTest(wide=wide, tools=tools, nodes=nodes):
                    self.lay_out(tools=tools, nodes=nodes)
                    self.assertEqual(self.over_the_side(), [])

    def test_the_editor_has_the_bar_and_the_graph_stays_where_it_is(self):
        self.root.geometry("1000x700")
        g = self.draw(("a", TEXT, (0, 0, 200, 100), "one"))
        for tools, nodes in LAYOUTS:
            with self.subTest(tools=tools, nodes=nodes):
                self.lay_out(tools=tools, nodes=nodes)
                y = self.c.winfo_rooty()
                g.write("a")
                self.root.update()
                self.assertTrue(g.writer.editor.bar.winfo_ismapped())
                self.assertEqual((self.c.winfo_rooty(), bool(g.bar.winfo_ismapped())), (y, False))
                g.writer.finish()
                self.root.update()
                self.assertEqual((g.writer.editor.bar.winfo_ismapped(), self.c.winfo_rooty(), bool(g.bar.winfo_ismapped())),
                                 (0, y, g.toolbar.has_bar))

    def test_a_category_s_list(self):
        g = self.draw()
        self.lay_out(tools="side", nodes="menus")
        t = g.toolbar
        self.click(t.menus["grammar"])
        self.assertIsInstance(g.adder.menu, CategoryList)
        self.assertEqual([r.name for r in g.adder.menu.list.rows], [x.name for x in LISTED["grammar"][2]])
        t.menus["study"].event_generate("<Enter>")          # the next one opens as the pointer goes over it
        self.assertEqual((g.adder.menu.category, t.menus["grammar"].on, t.menus["study"].on), ("study", False, "soft"))
        self.click(t.menus["study"])
        self.assertEqual((g.adder.menu, t.open_menu), (None, ""))
        t.menus["texts"].event_generate("<Enter>")
        self.assertIsNone(g.adder.menu)

    def test_the_panel(self):
        self.app.store.set_setting("graph_list", "1")
        g = self.draw()
        self.app.store.set_setting("graph_list", "1")
        self.page.show_list(True)
        self.lay_out(nodes="panel")
        p = self.page.panel
        self.assertTrue(p.winfo_ismapped() and not self.page.tree.frame.winfo_ismapped())
        self.assertEqual(set(p.tiles), {t.kind for t in LISTED["texts"][2]})
        p.turn("basics")
        self.root.update()
        c = p.tiles["heading"]
        c.event_generate("<ButtonPress-1>", x=5, y=5)
        c.event_generate("<ButtonRelease-1>", x=5, y=5)
        g.writer.finish()
        retype(p.box, "count")
        p.fill()
        self.assertEqual(next(iter(p.tiles)), "count")
        # dragged over: it's put where it's let go of
        c, (x, y) = p.tiles["count"], self.spot(220, 140)
        x, y = self.c.winfo_rootx() + x, self.c.winfo_rooty() + y
        p._press(NS(x_root=c.winfo_rootx(), y_root=c.winfo_rooty()), THINGS["count"])
        p._motion(NS(x_root=x, y_root=y))
        self.assertIsNotNone(p._drag["ghost"])
        p._release(NS(x_root=x, y_root=y))
        n = next(n for n in g.graph.nodes.values() if n.kind == APP)
        self.assertAlmostEqual(n.x + n.w / 2, 220, delta=2)
        self.page.show_side("files")
        self.assertTrue(self.page.tree.frame.winfo_manager() and not p.winfo_manager())
        self.lay_out(nodes="menus")
        self.assertFalse(self.page.sides.winfo_manager())

    def test_the_top_row(self):
        """The open graph's name and what's done with it, only on its own tab; else what makes something new."""
        g, p = self.draw(), self.page
        self.assertTrue(p.ends.winfo_manager() and g.name.box.winfo_manager() and p.plus.winfo_manager())
        self.assertFalse(p.page_ends.winfo_manager())
        g.name.box.delete(0, "end")
        g.name.box.insert(0, "Another name")
        g.name.typed()
        self.assertEqual(g.path, "Another name.canvas")
        for tab in ("notes", "links"):
            p.show_tab(tab)
            self.assertTrue(p.page_ends.winfo_manager())
            self.assertFalse(p.ends.winfo_manager() or p.slot.winfo_manager() or p.plus.winfo_manager())
        p.show_tab("graph")
        self.assertTrue(p.ends.winfo_manager())

    def test_the_menu_can_change_it_too(self):
        g = self.draw()
        self.mgr.pages = {"settings": mock.Mock()}
        m = self.menu()
        g.fill_layout(m, self.menu)
        m.items["Where the tools are"].click("     Along the bottom")
        self.assertEqual((self.app.store.setting("graph_tools"), g.toolbar.where), ("bottom", "bottom"))
        self.mgr.pages["settings"].graph_changed.assert_called_once()

    def test_a_key_is_shown_with_the_name(self):
        g = self.draw()
        b = g.toolbar.tools["pen"]
        b.show_tip()
        self.assertEqual([w.cget("text") for w in b._tip.winfo_children()], ["Pen", "B"])
        b._click(NS(x_root=0, y_root=0))
        self.assertIsNone(b._tip)

    def test_without_pillow(self):
        g = self.draw()
        with mock.patch.object(icons, "Image", None):
            self.root.__dict__.pop("_icons", None)
            for tools, nodes in LAYOUTS:
                self.lay_out(tools=tools, nodes=nodes)
                self.assertEqual(g.toolbar.tools["pen"].lbl.cget("text"), "Pen")
                self.assertTrue(g.toolbar.tools["pen"].lbl.winfo_manager())
            for way in ("search", "menu", "all", "wheel"):
                g.adder.open(way)
                self.root.update()
            g.adder.close()


class ChosenTest(ThingsTest):
    def bar(self) -> list[str]:
        """What the bar has, [] while it's away."""
        self.root.update()
        f = self.g.chosen_bar.f
        return list(self.g.chosen_bar.buttons) if f is not None and f.winfo_ismapped() else []

    def test_what_it_has(self):
        g = self.draw(("a", TEXT, (0, 100, 100, 60), "one"), ("b", TEXT, (200, 100, 100, 60), "two"),
                      ("f", FRAME, (0, 300, 90, 60), ""),
                      edges=[("e", "a", "b")])
        for its, has in (((), []), (("a",), ["color", "connect", "related", "use", "copy", "delete", "more"]),
                         (("a", "b"), ["color", "line_up", "use", "copy", "delete", "more"]),
                         (("e",), ["color", "write", "kind", "delete", "more"]), (("f",), ["color", "connect", "copy",
                                                                                           "delete", "more"])):
            self.b.choose(its)
            g.chosen_changed()
            self.assertEqual(self.bar(), has, its)
        self.app.store.set_setting("graph_bar", "0")
        self.b.choose({"a"})
        g.chosen_changed()
        self.assertEqual(self.bar(), [])

    def test_what_it_does(self):
        g = self.draw(("a", TEXT, (0, 100, 100, 60), "one"), ("b", TEXT, (200, 100, 100, 60), "two"))
        self.b.choose({"a"})
        g.chosen_changed()
        self.bar()
        b = g.chosen_bar.buttons
        b["color"].do()
        self.menus[-1].click("    Red")
        self.assertEqual(g.graph.nodes["a"].color, "1")
        self.bar()
        g.chosen_bar.buttons["connect"].do()
        self.assertEqual(self.bar(), [])                    # (a line follows the pointer)
        self.tap(250, 130)
        self.assertEqual([(e.a, e.b) for e in g.graph.edges.values()], [("a", "b")])
        self.b.choose({"a"})
        g.chosen_changed()
        self.bar()
        g.chosen_bar.buttons["use"].do()
        self.assertLessEqual({KINDS[k].name for k in CATEGORIES["actions"].kinds}, set(self.menus[-1].items))
        g.chosen_bar.buttons["more"].do()
        self.assertTrue(any("Copy" in m.items for m in self.menus[-20:]))
        g.chosen_bar.buttons["delete"].do()
        self.assertNotIn("a", g.graph.nodes)

    def test_it_is_away_while_something_else_goes_on(self):
        g = self.draw(("a", TEXT, (100, 100, 100, 60), "one"))
        self.b.choose({"a"})
        g.chosen_changed()
        self.assertTrue(self.bar())
        self.drag(150, 130, 170, 160, hold=True)
        self.assertEqual(self.bar(), [])
        x, y = self.spot(170, 160)
        self.c.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.assertTrue(self.bar())
        g.write("a")
        self.assertEqual(self.bar(), [])
        g.writer.finish()
        self.assertTrue(self.bar())
        self.look_at(9000, 9000)
        self.assertEqual(self.bar(), [])

    def test_it_is_wholly_in_view(self):
        g = self.draw(("a", TEXT, (0, 0, 100, 60), "one"))
        self.b.choose({"a"})
        g.chosen_changed()
        for at in ((200, 150), (50, 160), (-150, -100), (190, 0), (0, 200)):
            self.look_at(*at)
            self.assertTrue(self.bar(), at)
            f, (wide, high) = g.chosen_bar.f, self.b.camera.size
            self.assertTrue(f.winfo_x() >= 0 and f.winfo_y() >= 0 and f.winfo_x() + f.winfo_width() <= wide
                            and f.winfo_y() + f.winfo_height() <= high, at)


class TintTest(ThingsTest):
    def fills(self) -> set[str]:
        return {self.c.itemcget(i, "fill") for i in self.c.find_all() if self.c.type(i) == "rectangle"}

    def test_a_title_has_its_category_s_colour(self):
        from scriptorium.ui.graph.colors import CARD
        from scriptorium.ui.graph.painter import TINT
        from scriptorium.ui.theme import mix
        g = self.draw()
        self.put(self.passage(), 0, 0)
        self.settle()
        self.b.draw()
        blue = mix(CARD, CATEGORY_COLORS["texts"], TINT)
        self.assertIn(blue, self.fills())
        self.app.store.set_setting("graph_tints", "0")
        g.lay_out()
        self.assertNotIn(blue, self.fills())


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.its = {k: next(iter(x)) for k, _, x in CHOICES} | {k: "1" for k, _, _ in TICKS}
        self.told = []
        store = NS(setting=self.its.get, set_setting=self.its.__setitem__)
        self.page = GraphSettings(self.root, store, 1.0, lambda: self.told.append(dict(self.its)))
        self.page.pack(fill="both", expand=True)
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def test_choosing(self):
        for key, _, its in CHOICES:
            for value in its:
                self.page.cards[key][value].c.event_generate("<ButtonRelease-1>")
                self.assertEqual([v for v, card in self.page.cards[key].items() if card.on], [value])
                self.assertEqual((self.its[key], self.told[-1][key]), (value, value))
                self.assertIn(its[value].name, self.page.abouts[key].cget("text"))
        self.page.ticks["graph_bar"].set(False)
        self.page.choose("graph_bar", "0")
        self.assertEqual(self.its["graph_bar"], "0")

    def test_something_unknown_is_the_usual(self):
        self.its["graph_tools"] = "upside down"
        self.page.show()
        self.assertTrue(self.page.cards["graph_tools"]["side"].on)

    def test_the_usual_ones_are_the_first(self):
        from scriptorium.core.store import DEFAULT_SETTINGS
        self.assertEqual({k: DEFAULT_SETTINGS[k] for k in self.its}, self.its | {k: next(iter(x)) for k, _, x in CHOICES})


if __name__ == "__main__":
    unittest.main()
