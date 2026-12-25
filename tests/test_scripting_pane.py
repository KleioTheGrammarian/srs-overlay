"""The Notes page's Scripting tab (ui/scripting_pane.py): writing scripts, what's offered and set in, the preview, saving, renaming
and deleting, and the docs' window. On a small made-up library in a temporary folder.

Run with:  python -m unittest tests.test_scripting_pane -v
"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.nodes import KINDS
from scriptorium.scripting import reference
from scriptorium.ui import lua as ui_lua, script_docs, scripting_pane
from scriptorium.ui.graph.listed import LISTED, THINGS
from tests.lua import FOLDER, needs_lua
from tests.test_graph_things import ThingsTest

SHOW = 'function show(input)\n  return "words: " .. #input.words\nend\n'


@needs_lua
class ScriptingTest(ThingsTest):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(scripting_pane, "menu", self.menu), mock.patch.object(ui_lua, "lua_folder", lambda: FOLDER),
                  mock.patch.object(script_docs, "bring_forward", lambda w: None),
                  mock.patch.object(script_docs, "style_window", lambda w: w.attributes("-alpha", 0.02))):
            p.start()
            self.addCleanup(p.stop)
        self.app.import_job = None

    def tearDown(self):
        w = script_docs.ScriptDocs.now
        if w is not None and w.top.winfo_exists():
            w.top.destroy()
        script_docs.ScriptDocs.now = None
        if self.page is not None:
            self.page.close()
        ui_lua.close_lua(self.app)
        super().tearDown()

    def tab(self, **scripts):
        """The tab, with these scripts: a_b is called "a b"."""
        self.root.geometry("1200x700")
        self.app.store.set_setting("notes_tab", "scripts")
        self.app.store.set_setting("script_try", "Il. 1.1")
        for name, text in scripts.items():
            self.book.write(f"Scripts/{name.replace('_', ' ')}.lua", text.encode("utf-8"))
        p = self.show()
        self.s, self.e, self.t, self.v = p.scripts, p.scripts.editor, p.scripts.editor.t, p.scripts.preview
        self.ran()
        return self.s

    def ran(self, wait: float = 15):
        """Until everything that was to be run has been."""
        end = time.monotonic() + wait
        while time.monotonic() < end:
            self.root.update()
            if self.s._run_job is None and not self.v.helpers.busy:
                break
            time.sleep(.005)
        self.root.update()

    def type(self, text: str):
        """Type this in the script, a key at a time."""
        self.t.focus_force()
        self.root.update()
        names = {"\n": "Return", " ": "space", "(": "parenleft", ")": "parenright", "=": "equal", ".": "period", '"': "quotedbl", "{": "braceleft",
                 "}": "braceright", "_": "underscore", ",": "comma", "-": "minus", "\b": "BackSpace", "\t": "Tab"}
        for c in text:
            self.t.event_generate(f"<KeyPress-{names.get(c, c)}>")
            self.t.event_generate(f"<KeyRelease-{names.get(c, c)}>")
            self.root.update()

    def showing(self) -> str:
        """The words of the node in the preview."""
        c = self.v.board.c
        return " ".join(c.itemcget(k, "text") for k in c.find_all() if c.type(k) == "text")

    def said(self) -> str:
        return self.v.said.get("1.0", "end-1c")

    # ------------------------------------------------------------ the scripts
    def test_there_are_none(self):
        s = self.tab()
        self.assertTrue(s.empty.winfo_ismapped() and not s.left.winfo_ismapped())
        self.assertFalse(self.page.left.winfo_ismapped(), "the folders have no place here")
        self.assertEqual(self.page.new_btn.cget("text"), "New script")
        s.new("My node", scripting_pane.EMPTY)
        self.ran()
        self.assertEqual((s.script, s.name.box.get(), s.name.box.selection_present()), ("My node", "My node", True))
        self.assertFalse(s.empty.winfo_ismapped())
        self.assertIn("There are 5 words here.", self.showing())
        self.assertIn("It took", self.said())

    def test_what_a_new_one_begins_with(self):
        s = self.tab(One=SHOW)
        self.page.new()
        its = self.menus[-1].items
        self.assertEqual(list(its), ["Empty", *(name for name, _, _ in reference.examples()), "From a file…"])
        its["First letters"]()
        self.ran()
        self.assertEqual((s.script, self.e.text), ("First letters", reference.examples()[1][2]))
        self.assertIn("Mostly", self.showing())
        its["First letters"]()
        self.assertEqual(s.script, "First letters 2")
        self.assertEqual(s.tree.get_children(), ("First letters", "First letters 2", "One"))

    def test_from_a_file(self):
        s = self.tab()
        path = os.path.join(self.dir, "Somewhere else.lua")
        with open(path, "wb") as f:
            f.write("\ufeff-- μῆνις\r\nx = 1".encode("utf-8"))
        with mock.patch.object(scripting_pane.filedialog, "askopenfilename", return_value=path):
            s.from_file()
        self.assertEqual((s.script, self.e.text), ("Somewhere else", "-- μῆνις\nx = 1"))
        with open(path, "wb") as f:
            f.write(b"\xff\xfe\x00")
        with mock.patch.object(scripting_pane.filedialog, "askopenfilename", return_value=path):
            s.from_file()
        self.assertIn("isn't a script", self.page.said.cget("text"))

    def test_saved_and_run_as_you_type(self):
        s = self.tab(One=SHOW)
        self.assertIn("words: 5", self.showing())
        self.t.delete("2.0", "2.end")
        self.t.insert("2.0", '  print("here", 1)\n  return "n " .. #input.words + 1')
        self.root.update()
        self.ran()
        self.assertIn("n 6", self.showing())
        self.assertIn("here\t1", self.said())
        self.settle(1.2)
        self.assertFalse(s.dirty)
        self.assertIn('return "n "', self.book.read("Scripts/One.lua").text)
        self.t.insert("end", "\n-- more")
        self.root.update()
        self.assertTrue(self.page.show_tab("notes"))    # (going elsewhere saves it)
        self.assertTrue(self.book.read("Scripts/One.lua").text.endswith("-- more"))

    def test_a_mistake(self):
        s = self.tab(One='function show(input)\n  print("before")\n  return headng("x")\nend\n')
        self.assertEqual(self.said(), "before\nLine 3: attempt to call a nil value (global 'headng'). Did you mean heading?")
        self.assertEqual((self.e.wrong, self.t.tag_ranges("wrong")[0].string), (3, "3.0"))
        self.assertIn("Line 3:", self.showing())
        s.preview.pane.editor.go_to(3)
        self.assertEqual(self.t.index("insert"), "3.2")
        self.t.delete("3.9", "3.15")
        self.t.insert("3.9", "heading")
        self.root.update()
        self.ran()
        self.assertEqual((self.e.wrong, self.t.tag_ranges("wrong")), (0, ()))

    def test_renaming(self):
        """The graphs that use it know its new name."""
        s = self.tab(One=SHOW, Two=SHOW)
        self.page.show_tab("graph")
        self.page.new_graph("", "Uses it")
        g = self.page.graph
        g.sources.put(KINDS["script"].of(script="One"))
        g.save()
        self.page.show_tab("scripts")
        s.open("One")
        s.name.box.delete(0, "end")
        s.name.box.insert(0, "Two")
        s.name.typed()
        self.assertIn("a script of that name", self.page.said.cget("text"))
        s.name.box.delete(0, "end")
        s.name.box.insert(0, "The first")
        s.name.typed()
        self.assertEqual((s.script, s.tree.get_children(), s.tree.selection()), ("The first", ("The first", "Two"), ("The first",)))
        self.assertIn('"script":"The first"', self.book.read("Uses it.canvas").text.replace(": ", ":"))
        self.assertIn("1 graph uses it", self.page.said.cget("text"))
        self.assertEqual([n.of["script"] for n in g.graph.nodes.values()], ["The first"])

    def test_deleting(self):
        s = self.tab(One=SHOW, Two=SHOW)
        s.open("Two")
        s.delete()
        self.assertEqual((s.script, s.tree.get_children()), ("One", ("One",)))
        self.root.update()
        undo = self.page.actions.winfo_children()[0]
        undo.event_generate("<ButtonRelease-1>")
        self.root.update()
        self.assertEqual((s.script, s.tree.get_children()), ("Two", ("One", "Two")))
        s.delete()
        s.delete()
        self.root.update()
        self.assertTrue(s.empty.winfo_ismapped())

    def test_another_program_changes_it(self):
        s = self.tab(One=SHOW)
        time.sleep(.02)
        self.book.write("Scripts/One.lua", b'function show() return "from outside, and longer than it was" end')
        self.page.desk.look(now=True)
        self.settle()
        self.ran()
        self.assertIn("from outside", self.showing())
        os.remove(self.book.full("Scripts/One.lua"))
        self.page.desk.look(now=True)
        self.settle()
        self.assertEqual(s.script, "")

    def test_somebody_elses(self):
        self.book.write("Scripts/Theirs.lua-off", b'function show() return "ran" end')
        s = self.tab()
        self.assertEqual(s.tree.item("Theirs", "tags"), ("off",))
        self.assertIn("until you say so", self.showing())
        s.menu(0, 0)
        self.menus[-1].items["Let it run"]()
        self.ran()
        self.assertIn("ran", self.showing())
        self.assertTrue(self.book.exists("Scripts/Theirs.lua"))

    # ------------------------------------------------------------ typing
    def test_blocks_are_set_in_and_closed(self):
        self.tab(One="")
        self.type("function show(input)\n")
        self.assertEqual(self.e.text, "function show(input)\n  \nend")
        self.assertEqual(self.t.index("insert"), "2.2")
        self.type("if x then\n")
        self.assertEqual(self.e.text, "function show(input)\n  if x then\n    \n  end\nend")
        self.type("a()\nelse")
        self.assertEqual(self.e.text.split("\n")[3], "  else", "it stands under its if")
        self.type("\n")
        self.assertEqual((self.e.text.count("end"), self.t.index("insert")), (2, "5.4"), "there's an end for it already")
        self.type("\b")
        self.assertEqual(self.t.index("insert"), "5.2")

    def test_a_function_in_brackets(self):
        self.tab(One="")
        self.type("keep(x, function(w)\n")
        self.assertEqual(self.e.text, "keep(x, function(w)\n  \nend)")

    def test_whats_offered(self):
        self.tab(One="")
        self.type("text.fi")
        offer = self.e.offer
        self.assertTrue(offer.is_open)
        self.assertEqual([r.name for r in offer.list.rows], ["text.first(text, n)"])
        self.type("\t")
        self.assertEqual((self.e.text, self.t.index("insert"), offer.is_open), ("text.first()", "1.11", False))
        self.assertIn("text.first(text, n):  The first letter", self.e.hint.cget("text"))
        self.t.delete("1.0", "end")
        self.type("w.")
        self.assertIn("w.lemma", [r.name for r in offer.list.rows])
        self.type("le")
        self.assertEqual([r.name for r in offer.list.rows], ["w.lemma", "w.level"])
        self.t.event_generate("<KeyPress-Down>")
        self.t.event_generate("<KeyPress-Return>")
        self.assertEqual(self.e.text, "w.level")
        self.t.delete("1.0", "end")
        self.type('"he')
        self.assertFalse(offer.is_open, "not in a text")

    def test_greek_only_in_texts(self):
        self.tab(One="")
        self.e.set_greek(True)
        self.type('x = "mh=nis')
        self.assertEqual(self.e.text, 'x = "μῆνις')
        self.type('" a')
        self.assertEqual(self.e.text, 'x = "μῆνις" a')

    def test_comments_and_setting_in(self):
        self.tab(One="a\nb\nc")
        self.t.tag_add("sel", "1.0", "2.end")
        self.press(self.t, "<Control-slash>")
        self.assertEqual(self.e.text, "-- a\n-- b\nc")
        self.press(self.t, "<Control-slash>")
        self.press(self.t, "<Tab>")
        self.assertEqual(self.e.text, "  a\n  b\nc")
        self.press(self.t, "<Shift-Tab>")
        self.assertEqual(self.e.text, "a\nb\nc")
        self.press(self.t, "<Control-z>")
        self.assertEqual(self.e.text, "  a\n  b\nc")

    def test_colours(self):
        """Also after letters that Tk counts as two, before Tk 9."""
        self.tab(One='local 𐆊 = "𐆊𐆊" -- 𐆊 x\nreturn text.first("a")')
        for tag, says in (("keyword", ["local", "return"]), ("string", ['"𐆊𐆊"', '"a"']), ("comment", ["-- 𐆊 x"]), ("ours", ["text.first"])):
            its = self.t.tag_ranges(tag)
            self.assertEqual([self.t.get(a, b) for a, b in zip(its[::2], its[1::2])], says, tag)

    # ------------------------------------------------------------ the preview
    def test_what_can_be_connected(self):
        s = self.tab(One='function show(input) local out = {} for _, i in ipairs(input.items) do out[#out + 1] = i.kind .. "=" .. #i.words '
                         'end return table.concat(out, ",") end')
        for typed, says in (("Il. 1.1; Il. 1.2", "passage=5,passage="), ("λόγος", "meaning=1"), ("some words of mine", "text=0"), ("", ""),
                            ("Aen. 1.1-7", "passage=52")):
            with self.subTest(typed):
                self.v.box.delete(0, "end")
                self.v.box.insert(0, typed)
                self.v._tried()
                self.ran()
                self.assertIn(says, self.showing())
        self.assertEqual(self.app.store.setting("script_try"), "Aen. 1.1-7")
        self.assertEqual(s.script, "One")

    def test_its_buttons(self):
        self.tab(One='function show() return { "n is " .. (state.n or 0), button("More") } end\nfunction click() state.n = (state.n or 0) + 1 end')
        for n in (1, 2):
            b = self.v.board
            item, _ = next((k, p) for k, (_, p, _) in b.painter.pieces.items() if p.text == "More" and b.c.type(k))
            x0, y0, x1, y1 = b.c.bbox(item)
            ox, oy = b.camera.origin
            b.c.event_generate("<ButtonRelease-1>", x=(x0 + x1) // 2 - ox, y=(y0 + y1) // 2 - oy)
            self.ran()
            self.assertIn(f"n is {n}", self.showing())

    def test_without_lua(self):
        s = self.tab(One=SHOW)
        with mock.patch.object(self.app.lua, "missing", True):
            s.preview.changed()
            self.root.update()
            self.assertIn("Scripts need Lua", self.showing())
            made = []
            with mock.patch.object(scripting_pane, "ToolJob", lambda *a: made.append(a)), \
                    mock.patch.object(scripting_pane.messagebox, "askyesno", return_value=True):
                s.get_lua()
            _, tool, args, on_line, done = made[0]
            self.assertEqual((tool, args), ("install_lua.py", [scripting_pane.lua_folder()]))
            on_line("no network")
            done(1)
            self.assertIn("no network", self.page.said.cget("text"))
            s.installing = False
            done(0)
        self.ran()
        self.assertIn("words: 5", self.showing())

    # ------------------------------------------------------------ on a graph, and the docs
    def test_on_a_graph(self):
        self.tab(First_letters=reference.examples()[1][2])
        self.assertEqual([t.name for t in LISTED["mine"][2]], ["First letters", "Write one…"])
        self.assertIn("script:First letters", THINGS)
        self.s.put_on_graph()
        g = self.page.graph
        self.assertEqual((self.page.tab, g.path, [n.of["script"] for n in g.graph.nodes.values()]),
                         ("graph", "First letters.canvas", ["First letters"]))
        i = g.sources.put(self.passage())
        g.board.choose({i})
        g.adder.put("script:First letters")
        n = next(n for k, n in g.graph.nodes.items() if k in g.board.chosen)
        self.assertEqual([(e.a, e.b) for e in g.graph.edges.values()], [(i, n.id)])
        end = time.monotonic() + 10
        while time.monotonic() < end and "Mostly" not in g.graph.nodes[n.id].text:
            self.root.update()
            time.sleep(.01)
        self.assertIn("## Mostly", g.graph.nodes[n.id].text)
        g.sources.open_node(g.graph.nodes[n.id])
        self.assertEqual((self.page.tab, self.s.script), ("scripts", "First letters"))
        self.page.open_script("")
        self.assertIn("Empty", self.menus[-1].items)

    def test_settings_on_a_graph(self):
        self.tab(One='node { settings = { n = setting.number("How many", 3, 1, 9), up = setting.yesno("Up") } }\n'
                     'function show() return "n=" .. settings.n .. tostring(settings.up) end')
        self.s.put_on_graph()
        g = self.page.graph
        i, = g.graph.nodes
        for _ in range(300):
            self.root.update()
            if g.graph.nodes[i].text:
                break
            time.sleep(.01)
        from scriptorium.ui.graph import menus
        m = self.menu()
        with mock.patch.object(menus, "ask_text", return_value="7") as ask:
            g.menus._thing(m, g.graph.nodes[i], None)
            m.items["How many: 3…"]()
        self.assertEqual(ask.call_args.args[2:], ("One", "How many", "3"))
        self.assertEqual(g.graph.nodes[i].of["set"], {"n": 7})

    def test_the_docs(self):
        s = self.tab(One="x = ranked(")
        self.t.mark_set("insert", "1.6")
        s.open_docs()
        w = script_docs.ScriptDocs.now
        self.assertEqual((w.page, w.tree.selection()), ("Lists and counting", ("page Lists and counting",)))
        self.assertIn("ranked(counts, most)", w.view.t.get("1.0", "end"))
        for p in reference.pages():
            w.open(p.name)
            self.root.update()
            self.assertGreaterEqual(w.view.t.xview()[1], .99, f"{p.name} is as wide as the window")
        w.search.delete(0, "end")
        w.search.insert(0, "beta")
        w.search._ph = False
        w.look()
        self.assertEqual(w.tree.get_children()[0], "function text.beta")
        w.go_to("text.beta")
        self.assertEqual(w.page, "Letters and words")
        w.copy()
        self.assertIn("text.beta(text)", self.copied[-1])
        w.search.delete(0, "end")
        w.search.insert(0, "zzzz")
        w.look()
        self.assertEqual(w.tree.item(w.tree.get_children()[0], "text"), "Nothing has that.")


if __name__ == "__main__":
    unittest.main()
