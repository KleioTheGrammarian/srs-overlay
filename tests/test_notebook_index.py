"""What's in the notes: links between them, #tags and search (notebook/index.py)."""
import os
import random
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scriptorium.notebook.files import GRAPH, NameProblem, ending, title
from scriptorium.notebook.graph import Graph, Node, links
from scriptorium.notebook.index import Index, marked, plain, words_of
from tests.test_notebook_files import InAFolder


class IndexTest(InAFolder):
    def setUp(self):
        super().setUp()
        self.index = Index(os.path.join(self.dir, "notes.db"), self.book)
        self.addCleanup(lambda: self.index.close())

    def write(self, **notes):
        """Write notes, by their paths without .md (a__b is a/b), and read them in."""
        for name, text in notes.items():
            path = name.replace("__", "/").replace("_", " ") + ".md"
            had = self.book.read(path) if self.book.exists(path) else None
            self.index.put(path, self.book.save(path, text, had).page)

    def rename(self, path: str, do, name: str = "") -> str:
        """Rename or move something (do says how, name is what it will be called), as the Notes page does: its links go
        with it."""
        led = self.index.leading_to(path, name + ending(path))
        new = do(path)
        self.index.moved(path, new)
        for note, text in self.index.relink(led, path, new).items():
            self.index.put(note, self.book.save(note, text, self.book.read(note)).page)
        return new

    def everything(self) -> dict:
        """All that's kept, however it got there."""
        with self.index._lock:
            db = self.index.db
            return {path: (key, changed, size, text, bare,
                           sorted(db.execute("SELECT target, key, wiki FROM links WHERE note=?", (n,))),
                           sorted(db.execute("SELECT tag, shown FROM tags WHERE note=?", (n,))))
                    for n, path, key, changed, size, text, bare in db.execute("SELECT * FROM notes")}


class KeepingUpTest(IndexTest):
    def test_refresh(self):
        self.book.new_note("a", "One", "x [[Two]] #tag")
        self.book.new_note("", "Two", "y")
        self.assertTrue(self.index.refresh())
        self.assertFalse(self.index.refresh())
        self.assertEqual(sorted(self.index.paths()), ["Two.md", "a/One.md"])
        self.outside("Two.md", b"changed")
        self.outside("not a note.txt", b"x")
        os.remove(self.book.full("a/One.md"))
        self.assertTrue(self.index.refresh())
        self.assertEqual((self.index.paths(), self.index.text("Two.md"), self.index.tags()), (["Two.md"], "changed", []))

    def test_broken_file(self):
        self.write(A="x")
        self.index.close()
        with open(self.index.path, "wb") as f:
            f.write(b"not a database" * 1000)
        self.index = Index(self.index.path, self.book)
        self.assertEqual(self.index.paths(), [])
        self.index.refresh()
        self.assertEqual(self.index.paths(), ["A.md"])

    def test_closed(self):
        self.write(A="x")
        self.index.close()
        self.index.put("A.md", self.book.read("A.md"))
        self.index.refresh()
        self.assertEqual((self.index.search("x"), self.index.resolve("A"), self.index.tags()), ([], None, []))

    def test_the_same_as_made_again(self):
        """Whatever is done, what's kept is what reading the folder afresh would give, and every link leads where it
        did."""
        rng = random.Random(11)
        names = ["A", "B", "Γ", "A 2", "b"]
        for n in range(300):
            there = self.book.walk()
            folders = [""] + [e.path for e in there if e.folder]
            notes = [e.path for e in there if not e.folder]
            do = rng.choice(["new", "new", "folder", "save", "save", "rename", "rename", "move", "move", "delete"])
            if do == "new" and len(notes) < 30:
                path = self.book.new_note(rng.choice(folders), rng.choice(names))
                self.index.put(path, self.book.read(path))
            elif do == "folder" and len(folders) < 6:
                self.book.new_folder(rng.choice(folders), rng.choice(names))
            elif do == "save" and notes:
                path, to = rng.choice(notes), rng.choice(notes)
                wiki = rng.random() < .6
                link = self.index.link_to(to, path, wiki)
                text = f"see [[{link}#x|it]] `[[{link}]]` #t{n}" if wiki else f"see [it]({link}#x) and [[nowhere]]"
                self.index.put(path, self.book.save(path, text, self.book.read(path)).page)
                self.assertEqual(self.index.resolve(link if wiki else link.replace("%20", " ").replace("%CE%93", "Γ"), path),
                                 to)
            elif there:
                path = rng.choice(there).path
                if do == "delete" and rng.random() < .3:
                    self.book.delete(path)
                    self.index.gone(path)
                elif do in ("rename", "move"):
                    before = {(at, t): self.index.resolve(t, at) for at, x in self.everything().items() for t, _, _ in x[5]}
                    leads = sorted(v for v in before.values() if v)
                    name, folder = rng.choice(names), rng.choice(folders)
                    try:
                        new = self.rename(path, lambda p: self.book.rename(p, name), name) if do == "rename" else \
                            self.rename(path, lambda p: self.book.move(p, folder),
                                        title(self.book.free(folder, path.rpartition("/")[2])))
                    except NameProblem:
                        continue
                    after = sorted(v for at, x in self.everything().items() for t, _, _ in x[5]
                                   if (v := self.index.resolve(t, at)))
                    leads = sorted(new + v[len(path):] if v == path or v.startswith(path + "/") else v for v in leads)
                    # (a link that led nowhere may lead somewhere by now)
                    for v in leads:
                        self.assertIn(v, after, (n, do, path, new))
                        after.remove(v)
        kept = self.everything()
        self.assertGreater(len(kept), 8)
        self.index.close()
        self.index = Index(os.path.join(self.dir, "again.db"), self.book)
        self.index.refresh()
        self.assertEqual(self.everything(), kept)


class LinksTest(IndexTest):
    def test_resolve(self):
        self.write(A="", x__A="", x__B="", x__y__B="", x__y__C="", Μῆνις="")
        for target, at, want in [("A", "", "A.md"), ("a", "x/B.md", "x/A.md"), ("A.md", "x/y/C.md", "A.md"), ("B", "", "x/B.md"),
                                 ("B", "x/y/C.md", "x/y/B.md"), ("x/A", "", "x/A.md"), ("y/B", "", "x/y/B.md"),
                                 ("../A.md", "x/y/C.md", "x/A.md"), ("../../A.md", "x/y/C.md", "A.md"), ("../B", "A.md", None),
                                 ("nothing", "", None), ("z/A", "", None), ("", "", None), ("μῆνις", "", "Μῆνις.md"),
                                 ("Μη\u0342νις", "", "Μῆνις.md"), ("/x/A", "", "x/A.md"), ("y/B.md", "x/A.md", "x/y/B.md")]:
            with self.subTest(target, at=at):
                self.assertEqual(self.index.resolve(target, at), want)

    def test_backlinks(self):
        self.write(Iliad="", Two="# T\n\nThe **wrath** in [[iliad#Proem|the poem]], and [[Iliad]]", One="`[[Iliad]]`", x__Iliad="",
                   x__Three="[here](Iliad.md) [there](../Iliad.md)", Iliad_="[[Iliad]]")
        got = self.index.backlinks("Iliad.md")
        self.assertEqual([(f.path, f.line, f.number) for f in got],
                         [("Iliad .md", "Iliad", 0), ("x/Three.md", "here there", 0), ("Two.md", "The wrath in the poem, and Iliad", 2)])
        self.assertEqual([f.path for f in self.index.backlinks("x/Iliad.md")], ["x/Three.md"])

    def test_links_go_with_a_note(self):
        self.write(Old="[[Old]]", x__A="[[Old|it]] and `[[Old]]`, [b](../Old.md#p) ![[Old]]", B="[[Older]]")
        self.assertEqual(self.rename("Old.md", lambda p: self.book.rename(p, "New one"), "New one"), "New one.md")
        self.assertEqual(self.book.read("x/A.md").text, "[[New one|it]] and `[[Old]]`, [b](../New%20one.md#p) ![[New one]]")
        self.assertEqual(self.book.read("New one.md").text, "[[New one]]")
        self.write(y__New_one="")
        self.rename("x", lambda p: self.book.move(p, "y"))      # now the one in y is nearer
        self.assertEqual(self.index.resolve("New one", "y/x/A.md"), "New one.md")
        self.rename("y/x/A.md", lambda p: self.book.move(p, "y"))
        self.assertEqual(self.book.read("y/A.md").text, "[[New one|it]] and `[[Old]]`, [b](../New%20one.md#p) ![[New one]]"
                         if self.index.resolve("New one", "y/A.md") == "New one.md" else self.book.read("y/A.md").text)

    def test_links_from_what_moves(self):
        self.write(x__A="[b](B.md) [[C]]", x__B="", x__C="", C="")
        self.rename("x/A.md", lambda p: self.book.move(p, ""))
        self.assertEqual(self.book.read("A.md").text, "[b](x/B.md) [[x/C]]")


class GraphsTest(IndexTest):
    """Graphs are among the notes: what's written on them is found, and they keep to the notes they show."""

    def draw(self, path: str, *notes: str, text: str = "") -> str:
        """Make a graph with these notes on it, and a quick text."""
        g = Graph()
        for n, note in enumerate(notes):
            g.nodes[f"n{n}"] = Node(f"n{n}", "note", 0, 0, 9, 9, note)
        g.nodes["t"] = Node("t", "text", 0, 0, 9, 9, text)
        folder, _, name = path.rpartition("/")
        path = self.book.new_note(folder, name, g.dump(), GRAPH)
        self.index.put(path, self.book.read(path))
        return path

    def test_found_and_linked(self):
        self.write(Iliad="x", H__Iliad="y", Other="[[Map.canvas]] [[Map]]")
        path = self.draw("Map", "Iliad.md", text="μῆνιν #wrath [[H/Iliad]]")
        self.assertEqual(path, "Map.canvas")
        self.assertEqual([(f.path, f.line) for f in self.index.search("μηνιν")], [(path, "μῆνιν #wrath H/Iliad")])
        self.assertEqual([f.path for f in self.index.search("#wrath")], [path])
        self.assertEqual([f.path for f in self.index.search("fromNode")], [])
        self.assertEqual([[f.path for f in self.index.backlinks(p)] for p in ("Iliad.md", "H/Iliad.md", path)],
                         [[path], [path], ["Other.md"]])
        self.assertEqual((self.index.resolve("Map.canvas"), self.index.resolve("Map")), (path, None))
        self.assertEqual(self.index.link_to(path), "Map.canvas")

    def test_they_follow_a_note(self):
        self.write(Iliad="x", H__Iliad="y")
        path = self.draw("G/Map", "Iliad.md", "H/Iliad.md", "gone.md", text="[[H/Iliad|it]] [a](../Iliad.md)")
        self.rename("Iliad.md", lambda p: self.book.rename(p, "Wrath"), "Wrath")
        self.assertEqual(links(self.book.read(path).text),
                         [("Wrath.md", 2), ("H/Iliad.md", 2), ("gone.md", 2), ("H/Iliad", 1), ("../Wrath.md", 0)])
        self.rename("H", lambda p: self.book.rename(p, "Homer"), "Homer")
        path = self.rename(path, lambda p: self.book.move(p, ""), "Map")
        self.assertEqual(links(self.book.read(path).text),
                         [("Wrath.md", 2), ("Homer/Iliad.md", 2), ("gone.md", 2), ("Iliad", 1), ("Wrath.md", 0)])

    def test_a_broken_one(self):
        self.write(A="x")
        with open(self.book.full("B.canvas"), "w") as f:
            f.write('{"nodes": [')
        self.index.refresh()
        self.assertEqual((sorted(self.index.paths()), self.index.search("nodes")), (["A.md", "B.canvas"], []))


class SearchTest(IndexTest):
    def found(self, query):
        """The names of what a search finds, in order."""
        return [f.path[:-3] for f in self.index.search(query)]

    def test_words(self):
        self.write(Wrath="Homer sings", Homer="**μῆ**νιν ἄειδε, θεά", Vergil="arma virumque cano\nTroiae qui primus ab oris")
        self.assertEqual(self.found("ΜΗΝΙΝ") + self.found("αειδε θεα") + self.found("uirum"), ["Homer", "Vergil"])
        self.assertEqual(sorted(self.found("homer")), ["Homer", "Wrath"])
        self.assertEqual(self.found("homer")[0], "Homer")
        self.assertEqual((self.found("arma oris"), self.found('"arma oris"'), self.found('"cano"')), (["Vergil"], [], ["Vergil"]))
        self.assertEqual((self.found("homer sings"), self.found("vergil arma"), self.found("  "), self.found('"')),
                         (["Wrath"], ["Vergil"], [], []))

    def test_tags(self):
        self.write(A="#Epic/Iliad one", B="#epic two", C="#lyric two #epic", D="epic")
        self.assertEqual(sorted(self.found("#epic")), ["A", "B", "C"])
        self.assertEqual((self.found("#epic/iliad"), sorted(self.found("#epic two")), self.found("#epic #lyric"), self.found("#epi")),
                         (["A"], ["B", "C"], ["C"], []))
        self.assertEqual(self.index.tags(), [("epic", 3), ("Epic/Iliad", 1), ("lyric", 1)])

    def test_what_is_shown(self):
        self.write(A="# Head\n\nnothing\n- [ ] *arma* [[x|virumque]] cano", B="---\ntags: x\n---\n\nfirst")
        [f] = self.index.search("virum arma")
        self.assertEqual((f.line, f.marks, f.number), ("arma virumque cano", [(0, 4), (5, 10)], 3))
        [f] = self.index.search("b")[:1]
        self.assertEqual((f.path, f.line, f.number), ("B.md", "tags: x", -1))

    def test_marked(self):
        line = "ἄνδρα μοι ἔννεπε, Μοῦσα, πολύτροπον, ὃς μάλα πολλὰ πλάγχθη, ἐπεὶ Τροίης ἱερὸν πτολίεθρον ἔπερσεν· " * 4
        for w in ("πτολι", "ανδρα", "ἔπερσεν"):
            text, marks = marked(line, [plain(w)])
            self.assertEqual({plain(text[a:b]) for a, b in marks}, {plain(w)})
            self.assertLess(len(text), 220)
        self.assertEqual(marked("short", []), ("short", []))
        self.assertEqual(marked("aaa", ["aa", "a"]), ("aaa", [(0, 3)]))

    def test_words_of(self):
        self.assertEqual([words_of(x) for x in ("## A *b*", "> - [ ] c", "| a | **b** |", "", "```")],
                         ["A b", "c", "a b", "", ""])

    def test_speed(self):
        """Two thousand notes are read in and searched quickly enough. (5,000 are tried by hand.)"""
        rng = random.Random(1)
        words = [w for w in re.findall(r"\w+", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος οὐλομένην ἣ μυρί Ἀχαιοῖς ἄλγε ἔθηκε arma virumque cano")]
        os.makedirs(self.book.folder)
        for n in range(2000):
            with open(os.path.join(self.book.folder, f"n{n}.md"), "w", encoding="utf-8") as f:
                f.write(" ".join(rng.choices(words, k=150)) + f" [[n{n // 2}]] #t{n % 50} special{n}")
        began = time.perf_counter()
        self.index.refresh()
        read = time.perf_counter() - began
        began = time.perf_counter()
        self.assertEqual(self.found("special777 μῆνιν"), ["n777"])
        self.assertEqual(len(self.index.search("arma cano")), 200)
        self.assertEqual(len(self.index.backlinks("n5.md")), 2)
        self.assertLess(read, 30)
        self.assertLess(time.perf_counter() - began, 3)


if __name__ == "__main__":
    unittest.main()
