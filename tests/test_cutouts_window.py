"""Cutting out part of a manuscript page in the manuscript window, against the fake library of
test_manuscript_window on this computer (127.0.0.1); the Library page's Cutouts tab; and pictures on cards, in the
windows where cards are written and answered. Everything is in a temporary folder; no real library is asked for
anything.

Run with:  python -m unittest tests.test_cutouts_window -v

Small windows open while it runs, nearly see-through; the mouse itself isn't moved."""
import io
import os
import tempfile
import time
import tkinter as tk
import traceback
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from scriptorium.core.store import Store
from scriptorium.core.vocab import Vocab
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.finished import Finished
from scriptorium.texts.library import Library
from scriptorium.texts.notes import Notes
from scriptorium.texts.quotes import Quotes
from scriptorium.ui import (card_pictures, dialogs, library_categories, library_cutouts, library_page, library_shelf,
                            manuscript_cut)
from scriptorium.ui import manuscript_window as manuscript
from tests import test_manuscript_window as mw
from tests.test_concordance import make_library
from tests.test_cutouts import MEDICEUS, SOURCE, VENETUS, png
from tests.test_library_page import TEXTS, FakeMenu

try:
    from PIL import Image
except ImportError:
    Image = None

ILIAD, GAUL = "urn:cts:greekLit:tlg0012.tlg001", "urn:cts:latinLit:phi0448.phi001"
NOON = time.mktime((2026, 12, 19, 12, 0, 0, 0, 0, -1))     # 19 Dec 2026, wherever the tests are run


def type_in(box: tk.Entry, text: str):
    """Type in a box, as if it had been clicked first (its grey hint gone)."""
    box.event_generate("<FocusIn>")
    box.delete(0, "end")
    box.insert(0, text)
    box._ph = False


def fire(widget: tk.Misc, sequence: str, where: tk.Misc | None = None):
    """Do what a key does, as the binding of it on `where` (the widget itself, if not given) says: a key pressed
    needs the keyboard's focus, which a test can't count on having."""
    script = (where or widget).bind(sequence)
    for code, value in (("%#", "0"), ("%b", "0"), ("%f", "0"), ("%h", "0"), ("%k", "0"), ("%s", "0"), ("%t", "0"),
                        ("%w", "0"), ("%x", "0"), ("%y", "0"), ("%A", "{}"), ("%E", "0"), ("%K", "{}"),
                        ("%N", "0"), ("%W", str(widget)), ("%T", "2"), ("%X", "0"), ("%Y", "0"), ("%D", "0")):
        script = script.replace(code, value)
    widget.tk.eval("for {set i 0} {$i < 1} {incr i} {" + script + "}")      # (where a "break" can be)


def near(a, b, by=4) -> bool:
    """Two boxes (or sizes) the same but for a few pixels: a drag over the window is only as exact as its pixels."""
    return len(a) == len(b) and all(abs(u - v) <= by for u, v in zip(a, b))


class App(mw.App):
    """What the manuscript window uses of the app, with your cards and cutouts."""

    def __init__(self, root, folder):
        super().__init__(root, folder)
        self.store = Store(os.path.join(folder, "cards.db"))
        self.cutouts, self.notes, self.finished = Cutouts(self.store), Notes(self.store), Finished(self.store)
        self.changes, self.dialogs = 0, []

    def cutouts_changed(self):
        self.changes += 1

    def open_card_dialog(self, **kw):
        self.dialogs.append(kw)


@unittest.skipIf(Image is None, "needs Pillow (the fake library draws its pictures with it)")
class CutTest(unittest.TestCase):
    """The Cut out button, the box and its bar, and a cutout opened where it was cut out."""
    setUpClass = classmethod(mw.ManuscriptWindowTest.setUpClass.__func__)
    tearDownClass = classmethod(mw.ManuscriptWindowTest.tearDownClass.__func__)
    listing, wait, shown = mw.ManuscriptWindowTest.listing, mw.ManuscriptWindowTest.wait, mw.ManuscriptWindowTest.shown

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.root, self.dir.name)
        self.reader = self.app.readers[mw.URN] = mw.Reader(self.app)
        self.listing([{"name": "Test MS", "shelfmark": "Testville, MS 1", "siglum": "T", "date": "900",
                       "manifest": f"{self.base}/v2.json", "covers": "full", "range": ["p2", "p5"],
                       "marks": [["p2", "1.1"]]},
                      {"name": "Second MS", "shelfmark": "Elsewhere, MS 2", "manifest": f"{self.base}/v3.json",
                       "covers": "fragments"}])
        mw.STATE.update(log=[], refused=[], most=0, down=set(), no_png=False)
        self.errors.clear()
        self.w = manuscript.ManuscriptWindow.show(self.app, mw.URN)
        self.w.top.geometry("700x800+40+40")
        self.assertTrue(self.wait(self.shown))
        self.go(1)

    def tearDown(self):
        if self.w is not None and self.w.top.winfo_exists():
            self.w.close()
        for t in __import__("threading").enumerate():
            if t.name == "manuscript downloads":
                t.join(10)
        self.reader.top.destroy()
        self.app.library.db.close()
        self.app.store.db.close()
        self.root.update()
        self.assertEqual(self.errors, [], "an error in the window")
        self.dir.cleanup()

    # ------------------------------------------------------------ helpers
    def go(self, i):
        self.w.go(i)
        self.assertTrue(self.wait(self.shown))

    def drag(self, a, b, shift=False):
        """Drag over the page from one point of the window's canvas to another."""
        c, state = self.w.canvas, 0x1 if shift else 0
        c.event_generate("<ButtonPress-1>", x=a[0], y=a[1], state=state)
        for k in (0.3, 0.7, 1):
            c.event_generate("<B1-Motion>", x=int(a[0] + (b[0] - a[0]) * k), y=int(a[1] + (b[1] - a[1]) * k),
                             state=state | 0x100)
        c.event_generate("<ButtonRelease-1>", x=b[0], y=b[1], state=state | 0x100)
        self.root.update()

    def on_page(self, x, y):
        """Where a point of the page's picture is in the window."""
        s = self.w.page_scale()
        x0, y0 = self.w.page_origin()
        return round((x - x0) * s), round((y - y0) * s)

    def cut_out(self, a=(200, 300), b=(700, 500), label="", card=False):
        """Draw a box over this part of the page (in its picture's pixels), and save it."""
        cut = self.w.cut
        if not cut.on:
            cut.toggle()
        self.drag(self.on_page(*a), self.on_page(*b))
        self.assertIsNotNone(cut.box)
        cut.say.insert(0, label)
        n = len(self.app.cutouts.all())
        cut.save(card=card)
        self.assertTrue(self.wait(lambda: len(self.app.cutouts.all()) > n and cut.saving is None))
        return self.app.cutouts.all()[0]

    # ------------------------------------------------------------ tests
    def test_cutting_out_part_of_a_page(self):
        cut = self.w.cut
        cut.toggle()
        self.root.update()
        self.assertEqual((cut.on, self.w.canvas.cget("cursor")), (True, "crosshair"))
        self.assertTrue(cut.hint.winfo_ismapped())
        self.drag(self.on_page(200, 300), self.on_page(700, 500))
        region = cut.region()
        self.assertTrue(near(region, (200, 300, 500, 200)), region)
        self.assertTrue(cut.bar.winfo_ismapped())
        self.assertFalse(cut.hint.winfo_ismapped())
        self.assertEqual(len(self.w.canvas.find_withtag("cut")), 2)      # the box, drawn twice over
        cut.say.insert(0, " μῆνιν ")
        fire(cut.say, "<Return>")
        self.assertTrue(self.wait(lambda: self.app.cutouts.all() and cut.saving is None))
        c = self.app.cutouts.all()[0]
        x, y, w, h = region
        self.assertEqual((c.urn, c.ms, c.shelfmark, c.page, c.canvas, c.region, c.place, c.label),
                         (mw.URN, "Test MS (T)", "Testville, MS 1", "p2", f"{self.base}/canvas/2", region, "1.1",
                          "μῆνιν"))
        self.assertEqual((c.credit, c.rights, c.homepage), ("Photo: The Test Library.",
                                                           "https://creativecommons.org/licenses/by-nc/4.0/",
                                                           f"{self.base}/about"))
        self.assertEqual(c.size, (w, h))                    # as sharp as the library has it
        self.assertIn(f"/iiif/p2/{x},{y},{w},{h}/{w},/0/default.jpg", [p for p, _ in mw.STATE["log"]])
        pic = Image.open(io.BytesIO(self.app.cutouts.picture(c.id)))
        red, green, _ = pic.getpixel((w // 2, h // 2))     # the fake library's colours say where a pixel is from
        iw, ih = mw.SIZES[2]
        self.assertAlmostEqual(red, (x + w / 2) * 255 / iw, delta=4)
        self.assertAlmostEqual(green, (y + h / 2) * 255 / ih, delta=4)
        self.assertIsNone(cut.box)                          # it's gone, and it said where the cutout went
        self.assertFalse(cut.bar.winfo_ismapped())
        self.assertIn("Cutouts tab", cut.toast.cget("text"))
        self.assertEqual((self.app.changes, self.app.dialogs), (1, []))

    def test_saving_and_making_a_card(self):
        c = self.cut_out(label="θεὰ", card=True)
        self.assertEqual(self.app.dialogs, [{"pictures": {"front": c.id}, "back": "θεὰ", "from_cutout": True}])

    def test_the_same_part_again(self):
        a = self.cut_out()
        self.drag(self.on_page(200, 300), self.on_page(700, 500))
        self.w.cut.save()
        self.assertTrue(self.wait(lambda: self.w.cut.saving is None and self.app.changes == 2))
        self.assertEqual([c.id for c in self.app.cutouts.all()], [a.id])

    def test_a_drag_moves_the_page_unless_shift_is_held(self):
        w = self.w
        w.zoom_by(3)
        self.assertTrue(self.wait(self.shown))
        cx = w.cx
        self.drag((300, 300), (200, 300))                   # the page moves
        self.assertIsNone(w.cut.box)
        self.assertGreater(w.cx, cx)
        self.drag((100, 100), (300, 200), shift=True)       # a box, with cutting out off
        self.assertIsNotNone(w.cut.box)
        self.assertFalse(w.cut.on)

    def test_a_box_too_small_to_be_meant(self):
        self.w.cut.toggle()
        self.drag((100, 100), (103, 140))
        self.assertIsNone(self.w.cut.box)
        self.assertFalse(self.w.cut.bar.winfo_ismapped())

    def test_esc(self):
        w = self.w
        w.cut.toggle()
        self.drag((100, 100), (300, 200))
        self.assertIsNotNone(w.cut.box)
        fire(w.canvas, "<Escape>", w.top)                   # the box goes
        self.root.update()
        self.assertIsNone(w.cut.box)
        self.assertTrue(w.cut.on)
        fire(w.canvas, "<Escape>", w.top)                   # cutting out stops
        self.root.update()
        self.assertFalse(w.cut.on)
        self.assertEqual(w.canvas.cget("cursor"), "fleur")
        self.assertTrue(w.top.winfo_exists())
        fire(w.canvas, "<Escape>", w.top)                   # the window closes
        self.root.update()
        self.assertFalse(w.top.winfo_exists())

    def test_another_page_takes_the_box_away(self):
        self.w.cut.toggle()
        self.drag((100, 100), (300, 200))
        self.go(2)
        self.assertIsNone(self.w.cut.box)
        self.assertFalse(self.w.cut.bar.winfo_ismapped())

    def test_the_library_down(self):
        cut = self.w.cut
        cut.toggle()
        self.drag((100, 100), (300, 200))
        mw.STATE["down"] = {2}
        cut.save()
        self.assertTrue(self.wait(lambda: cut.saving is None))
        self.assertEqual(self.app.cutouts.all(), [])
        self.assertIn("couldn't be saved", cut.bar_msg.cget("text"))
        self.assertIsNotNone(cut.box)                       # to try again
        mw.STATE["down"] = set()
        cut.save()
        self.assertTrue(self.wait(lambda: self.app.cutouts.all() and cut.saving is None))

    def test_a_large_part_is_asked_for_smaller(self):
        with mock.patch.object(manuscript_cut, "MAX_SIDE", 300):
            c = self.cut_out((0, 0), (1200, 600))
        w, h = c.region[2:]
        self.assertTrue(near((w, h), (1200, 600)), c.region)
        self.assertEqual(c.size, (300, round(300 * h / w)))

    def test_a_page_without_its_image_server(self):
        mw.STATE["down"] = {4}                              # page 4 is shown from its plain picture
        self.go(3)
        self.assertFalse(self.w.page.service)
        c = self.cut_out((100, 200), (400, 300))
        self.assertEqual((c.page, c.size), ("p4", c.region[2:]))      # cut out of the picture that's shown
        self.assertTrue(near(c.region, (100, 200, 300, 100)), c.region)
        self.assertFalse([p for p, _ in mw.STATE["log"] if p.startswith("/iiif/p4/") and "info.json" not in p])

    def test_opening_a_cutout_where_it_was(self):
        self.go(mw.WRONG_SIZE - 1)                          # the page whose size the manifest has wrong
        c = self.cut_out((300, 400), (500, 500))
        w = self.w
        w.choose(1)                                         # another manuscript, at another place
        self.assertTrue(self.wait(self.shown))
        w.go_to_cutout(c)
        self.assertTrue(self.wait(lambda: w.page_i == mw.WRONG_SIZE - 1 and w.zoom > 1 and self.shown()))
        self.assertEqual(w.ms_i, 0)
        x, y, rw, rh = c.region                             # zoomed to it, and it's in the middle
        sx, sy = self.on_page(x + rw / 2, y + rh / 2)
        self.assertLess(abs(sx - w.room[0] / 2), 5)
        self.assertLess(abs(sy - w.room[1] / 2), 5)
        self.assertEqual(len(w.canvas.find_withtag("cut")), 1)      # outlined
        self.go(0)
        self.assertEqual(len(w.canvas.find_withtag("cut")), 0)      # not on another page
        w.close()
        self.w = manuscript.ManuscriptWindow.show_cutout(self.app, c)       # in a window that wasn't open
        self.assertTrue(self.wait(lambda: self.w.page_i == mw.WRONG_SIZE - 1 and self.w.zoom > 1 and self.shown()))

    def test_a_cutout_whose_manuscript_has_left_the_list(self):
        c = self.cut_out()
        self.listing([{"name": "Second MS", "shelfmark": "Elsewhere, MS 2", "manifest": f"{self.base}/v3.json",
                       "covers": "fragments"}])
        self.w.open_text(mw.URN)
        self.assertTrue(self.wait(self.shown))
        self.w.go_to_cutout(c)
        self.assertIn("isn't in the list", self.w.cut.toast.cget("text"))


class PageTest(unittest.TestCase):
    """The Library page's Cutouts tab, and the windows that put cutouts on cards."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_library(os.path.join(tmp.name, "library.db"), TEXTS, [])
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.02)
        self.root.geometry("1200x700")
        self.errors = []
        self.root.report_callback_exception = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        self.store = Store(os.path.join(tmp.name, "cards.db"))
        self.lib = Library(os.path.join(tmp.name, "library.db"))
        lexicon = Lexicon(os.path.join(tmp.name, "lexicon.db"))
        self.cutouts = Cutouts(self.store)
        self.dialogs, self.changes = [], []
        self.app = NS(root=self.root, scale=1.0, dir=tmp.name, store=self.store, library=self.lib, lexicon=lexicon,
                      vocab=Vocab(self.store, self.lib, lexicon), quotes=Quotes(self.store), cutouts=self.cutouts,
                      notes=Notes(self.store), finished=Finished(self.store),
                      readers={}, setup=None, import_job=None, model_ok={"grc": False, "la": False},
                      manuscript_window=None, changed=lambda: self.changes.append("cards"), last_deck="Default",
                      open_reader=lambda urn: None, cutouts_changed=lambda: self.changes.append("cutouts"),
                      open_card_dialog=lambda **kw: self.dialogs.append(kw))
        self.asked, self.yes, self.menus = [], True, []

        def say(title, text, **_):
            self.asked.append(text)
            return self.yes

        for p in (*(mock.patch.object(m, "messagebox", NS(showinfo=say, askyesno=say))
                    for m in (library_categories, library_page, library_shelf, library_cutouts)),
                  mock.patch.object(library_categories, "menu", self.menu),
                  *(mock.patch.object(m, "style_window", lambda top: top.attributes("-alpha", 0.02))
                    for m in (dialogs, card_pictures)),
                  *(mock.patch.object(m, "bring_forward", lambda *a, **k: None) for m in (dialogs, card_pictures))):
            p.start()
            self.addCleanup(p.stop)
        self.mm = self.add(label="μῆνιν", when=NOON)
        self.th = self.add(label="", region=(5, 5, 9, 9), when=NOON + 1)
        self.ga = self.add(label="Gallia", ms=MEDICEUS, urn=GAUL, when=NOON + 2)
        mgr = NS(app=self.app, s=1.0, top=self.root, page="library", pages={}, show_page=lambda *a, **k: None)
        self.page = library_page.LibraryPage(mgr, self.root)
        self.page.frame.pack(fill="both", expand=True)
        self.page.show_tab("cutouts")
        self.tab = self.page.cutouts
        self.tree = self.tab.list.tree
        self.root.update()

    def tearDown(self):
        self.root.update()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)
        self.store.db.close()
        self.lib.db.close()
        self.root.destroy()
        self.assertFalse(self.errors, "\n".join(self.errors))

    def menu(self, *_):
        self.menus.append(FakeMenu())
        return self.menus[-1]

    def add(self, label="", region=(0, 0, 30, 8), ms=VENETUS, urn=ILIAD, when=NOON):
        work = {"urn": urn, "author": "Homer" if urn == ILIAD else "Caesar",
                "title": "Iliad" if urn == ILIAD else "Gallic War"}
        return self.cutouts.add(png(30, 8), work, ms, ("https://x/c/12r", "12r"), region, "1.1", label, SOURCE,
                                now=when)

    def choose(self, cut):
        self.tree.selection_set(cut.item)
        self.root.update()

    # ---- the tab
    def test_the_tab_lists_them_with_their_pictures(self):
        self.assertEqual(self.page.tab_chips["cutouts"].cget("text"), "Cutouts · 3")
        self.assertEqual(self.tab.sub.cget("text"), "3 cutouts from 2 manuscripts")
        self.assertEqual(list(self.tree.get_children()), [self.ga.item, self.th.item, self.mm.item])  # latest first
        self.assertEqual(self.tree.item(self.mm.item, "values"), ("μῆνιν", "Venetus A (A), 12r", "19 Dec 2026"))
        self.assertEqual(self.tree.item(self.th.item, "values")[0], "—")
        self.assertTrue(all(self.tree.item(i, "image") for i in self.tree.get_children()))
        self.assertEqual(tuple(map(str, self.tree.cget("show"))), ("tree", "headings"))
        self.assertEqual(self.store.setting("library_tab"), "cutouts")

    def test_only_the_languages_you_study(self):
        self.store.set_setting("languages", "grc")
        self.page.cutouts_changed()
        self.assertEqual(self.page.tab_chips["cutouts"].cget("text"), "Cutouts · 2")
        self.assertNotIn(self.ga.item, self.tree.get_children())

    def test_the_panel(self):
        d = self.tab.details
        self.choose(self.mm)
        self.assertEqual((d.title.cget("text"), d.place.cget("text")), ("μῆνιν", "Venetus A (A), 12r"))
        self.assertIn("Homer, Iliad: the page starts at 1.1", d.about.cget("text"))
        self.assertTrue(str(d.pic.cget("image")))
        self.assertEqual(d.credit.cget("text"), "Photo: Biblioteca Marciana")
        self.assertEqual(d.licence.cget("text"), "Licence: CC BY-NC 4.0")
        card = self.store.add("", "μῆνιν")
        self.store.set_card_pictures(card, {"front": self.mm.id})
        self.choose(self.th)
        self.choose(self.mm)
        self.assertIn("on 1 card", d.about.cget("text"))

    def test_saying_what_it_reads(self):
        d = self.tab.details
        self.choose(self.th)
        self.assertEqual(d.title.cget("text"), "What does it say?")
        type_in(d.say, "θεὰ")
        d.save_label()                                      # (Enter, or clicking away)
        self.root.update()
        self.assertEqual(self.cutouts.by_id(self.th.id).label, "θεὰ")
        self.assertEqual(self.tree.item(self.th.item, "values")[0], "θεὰ")
        self.assertEqual(d.title.cget("text"), "θεὰ")

    def test_search_and_filters(self):
        type_in(self.tab.search, "μηνιν")
        self.tab.refresh()
        self.assertEqual(list(self.tree.get_children()), [self.mm.item])
        self.assertEqual(self.tab.sub.cget("text"), "1 of 3 cutouts")
        self.tab.clear_filters()
        self.tab.ms_box.current(2)                          # Venetus A (A)
        self.tab.ms_box.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(set(self.tree.get_children()), {self.mm.item, self.th.item})
        self.assertEqual(self.tab.text_box.cget("values")[1:], ("Homer, Iliad",))
        self.tab.clear_filters()
        self.assertEqual(len(self.tree.get_children()), 3)

    def test_a_cutout_s_menu(self):
        self.choose(self.mm)
        x, y = self.tree.bbox(self.mm.item, "label")[:2]
        self.menus.clear()
        self.tree.event_generate("<Button-3>", x=x + 5, y=y + 5)
        self.root.update()
        m = self.menus[0]                                   # (the next is the one for its category)
        self.assertTrue(m.shown)
        self.assertEqual(list(m.items)[:4], ["Open in manuscript", "Compare with the text…", "Make a card…", "Add to a card…"])
        self.assertIn("Remove cutout…", m.items)
        m.items["Make a card…"]()
        self.assertEqual(self.dialogs[-1]["pictures"], {"front": self.mm.id})

    def test_categories(self):
        cid = self.cutouts.add_category("Letters")
        self.cutouts.set_category([self.mm.item], cid)
        self.tab.refresh()
        self.assertEqual(self.tree.parent(self.mm.item), f"cat:{cid}")
        self.assertTrue(self.tree.item(self.mm.item, "image"))
        self.assertGreater(self.tree.column("#0", "width"), 96)

    def test_making_a_card(self):
        self.choose(self.mm)
        self.tab.make_card()
        self.assertEqual(self.dialogs, [{"pictures": {"front": self.mm.id}, "back": "μῆνιν", "from_cutout": True}])

    def test_removing_one(self):
        only = self.store.add("", "μῆνιν")                   # nothing but the picture on its front
        both = self.store.add("λόγος", "word")
        self.store.set_card_pictures(only, {"front": self.mm.id})
        self.store.set_card_pictures(both, {"back": self.mm.id})
        self.choose(self.mm)
        self.yes = False
        self.tab.remove()
        self.assertIn("1 of them has nothing but this picture on a side, so it will be deleted too",
                      self.asked[-1])
        self.assertIsNotNone(self.cutouts.by_id(self.mm.id))
        self.yes = True
        self.tab.remove()
        self.assertIsNone(self.cutouts.by_id(self.mm.id))
        self.assertIsNone(self.store.get(only))
        self.assertEqual((self.store.get(both).back, self.store.card_pictures(both)), ("word", {}))
        self.assertEqual(self.page.tab_chips["cutouts"].cget("text"), "Cutouts · 2")

    def test_removing_one_no_card_shows(self):
        self.choose(self.th)
        self.tab.remove()
        self.assertNotIn("card", self.asked[-1])
        self.assertIsNone(self.cutouts.by_id(self.th.id))

    # ---- cards
    def test_adding_it_to_a_card(self):
        card = self.store.add("λόγος", "word", "Greek")
        self.store.add("ἀγαθός", "good", "Greek")
        done = []
        ch = card_pictures.CardChooser(self.app, self.root, self.mm.id, done.append)
        type_in(ch.search, "λόγος")
        ch.fill()
        self.assertEqual(ch.tree.get_children(), (str(card),))
        ch.set_side("back")
        ch.add()
        self.assertEqual((self.store.card_pictures(card), done), ({"back": self.mm.id}, [card]))
        ch = card_pictures.CardChooser(self.app, self.root, self.th.id)
        type_in(ch.search, "λόγος")
        ch.fill()
        ch.set_side("back")
        self.assertIn("takes its place", ch.note.cget("text"))
        self.assertEqual(ch.tree.item(str(card), "values")[1], "[cutout] word")
        self.store.set_card_images(card, {"front": png(3, 3)})
        ch.fill()
        self.assertEqual(ch.tree.item(str(card), "values")[:2], ("[image] λόγος", "[cutout] word"))
        ch.top.destroy()

    def test_a_card_made_from_a_cutout(self):
        d = dialogs.CardDialog(self.app, pictures={"front": self.th.id}, back="ἄειδε", from_cutout=True)
        self.assertEqual((d.top.title(), d.deck.get()), ("Make a card from a cutout", "Manuscripts"))
        self.assertEqual(d.slots["front"].cutout, self.th.id)
        self.assertIsNone(d.slots["back"].cutout)
        d.reverse.set(True)
        d.save()
        made = self.store.search("", "Manuscripts", sort="added")
        self.assertEqual([(c.front, c.back) for c in made], [("", "ἄειδε"), ("ἄειδε", "")])
        self.assertEqual([self.store.card_pictures(c.id) for c in made], [{"front": self.th.id},
                                                                          {"back": self.th.id}])
        self.assertEqual(self.cutouts.by_id(self.th.id).label, "ἄειδε")      # what it says, from the card
        self.assertEqual((self.store.setting("cutout_deck"), self.store.setting("cutout_reverse")),
                         ("Manuscripts", "1"))
        self.assertIn("cutouts", self.changes)

    def test_each_side_needs_text_or_a_picture(self):
        d = dialogs.CardDialog(self.app)
        d.back.insert("1.0", "word")
        d.save()
        self.assertIn("text, or a picture", d.status.cget("text"))
        self.assertTrue(d.top.winfo_exists())
        d.slots["front"].set(self.mm.id, changed=True)
        d.save()
        self.assertFalse(d.top.winfo_exists())
        card = self.store.search("", None)[0]
        self.assertEqual((card.front, card.back, self.store.card_pictures(card.id)), ("", "word",
                                                                                      {"front": self.mm.id}))

    def test_editing_a_card_s_pictures(self):
        card = self.store.add("λόγος", "word")
        self.store.set_card_pictures(card, {"back": self.mm.id})
        d = dialogs.CardDialog(self.app, self.store.get(card))
        self.root.update()
        self.assertEqual(d.slots["back"].cutout, self.mm.id)
        self.assertTrue(d.slots["back"].frame.winfo_ismapped())
        self.assertFalse(d.slots["back"].add_btn.winfo_ismapped())
        self.assertTrue(d.slots["front"].add_btn.winfo_ismapped())      # you have cutouts to choose from
        d.slots["back"].set(None, changed=True)
        d.slots["front"].set(self.ga.id, changed=True)
        d.save()
        self.assertEqual(self.store.card_pictures(card), {"front": self.ga.id})

    def test_no_cutouts_no_button(self):
        for c in self.cutouts.all():
            self.cutouts.remove(c.item)
        d = dialogs.CardDialog(self.app)
        self.root.update()
        self.assertFalse(d.slots["front"].add_btn.winfo_ismapped())
        self.assertFalse(d.slots["front"].frame.winfo_ismapped())
        d.close()

    def test_choosing_a_picture(self):
        changed = []
        slot = card_pictures.PictureSlot(self.app, self.root, "#000000", lambda: changed.append(1))
        made, real = [], card_pictures.CutoutChooser
        with mock.patch.object(card_pictures, "CutoutChooser", lambda *a: made.append(real(*a)) or made[-1]):
            slot.choose()
        chooser = made[0]
        self.assertEqual(len(chooser.tree.get_children()), 3)
        type_in(chooser.search, "μηνιν")
        chooser.fill()
        self.assertEqual(chooser.tree.get_children(), (str(self.mm.id),))
        type_in(chooser.search, "")
        chooser.fill()
        chooser.tree.selection_set(str(self.th.id))
        chooser.pick()
        self.root.update()
        self.assertEqual((slot.cutout, changed), (self.th.id, [1]))
        self.assertFalse(chooser.top.winfo_exists())

    def test_a_side_where_a_card_is_answered(self):
        lbl = tk.Label(self.root)
        side = card_pictures.SideView(self.app, self.root, lbl, "#000000", 300, 100)
        side.frame.pack()
        side.show("λόγος", self.mm.id)
        self.root.update()
        self.assertTrue(side.pic.winfo_ismapped() and lbl.winfo_ismapped())
        self.assertEqual(side.cap.cget("text"), "Venetus A (A), 12r (the page starts at 1.1) · Photo: Biblioteca "
                                                "Marciana")
        side.show("", self.mm.id)
        self.root.update()
        self.assertFalse(lbl.winfo_ismapped())
        side.show("word", None)
        self.root.update()
        self.assertFalse(side.pic.winfo_ismapped())
        self.assertEqual(lbl.cget("text"), "word")

    def test_a_list_says_a_side_has_a_picture(self):
        self.assertEqual(card_pictures.side_line("word", True), "[cutout] word")
        self.assertEqual(card_pictures.side_line("", True), "[cutout]")
        self.assertEqual(card_pictures.side_line("word", False), "word")
        self.assertEqual(card_pictures.side_line("", True, True), "[cutout] [image]")
        self.assertEqual(card_pictures.side_line("horse", False, True), "[image] horse")

    # ---- images of your own
    def picture_file(self, w=60, h=40) -> str:
        path = os.path.join(self.app.dir, f"picture-{w}x{h}.png")
        with open(path, "wb") as f:
            f.write(png(w, h))
        return path

    def test_an_image_from_a_file(self):
        d = dialogs.CardDialog(self.app)
        self.root.update()
        self.assertTrue(d.images["back"].add_btn.winfo_ismapped())
        self.assertFalse(d.images["back"].frame.winfo_ismapped())
        with mock.patch.object(card_pictures.filedialog, "askopenfilename", return_value=self.picture_file()):
            self.assertTrue(d.images["back"].from_file())
        self.root.update()
        self.assertTrue(d.images["back"].frame.winfo_ismapped())
        self.assertFalse(d.images["back"].add_btn.winfo_ismapped())
        self.assertTrue(str(d.images["back"].pic.cget("image")))
        d.front.insert("1.0", "ἵππος")
        d.save()                                            # an image is enough for a side
        card = self.store.search("ἵππος", None)[0]
        self.assertEqual((card.back, list(self.store.card_images(card.id))), ("", ["back"]))
        self.assertEqual(self.store.card_pictures(card.id), {})

    def test_a_file_that_isn_t_a_picture(self):
        d = dialogs.CardDialog(self.app)
        path = os.path.join(self.app.dir, "notes.png")
        with open(path, "w", encoding="utf-8") as f:
            f.write("words")
        with mock.patch.object(card_pictures.filedialog, "askopenfilename", return_value=path), \
                mock.patch.object(card_pictures, "messagebox", NS(showinfo=lambda t, text, **k: self.asked.append(text))):
            self.assertFalse(d.images["front"].from_file())
        self.assertIsNone(d.images["front"].image)
        self.assertTrue(self.asked)
        with mock.patch.object(card_pictures.filedialog, "askopenfilename", return_value=""):
            self.assertFalse(d.images["front"].from_file())        # chose none
        d.close()

    def test_pasting_an_image(self):
        d = dialogs.CardDialog(self.app)
        self.root.update()                                  # (shown: events reach it)
        box = d.front
        box.bindtags((str(box), str(d.top), "all"))         # without the box's own paste, which reads what you copied
        copied = {"text": None, "image": png(30, 20)}

        def text(*_, **__):
            if copied["text"] is None:
                raise tk.TclError("nothing")
            return copied["text"]
        box.clipboard_get = text
        with mock.patch.object(card_pictures, "clipboard_image", lambda: copied["image"]), \
                mock.patch.object(card_pictures, "messagebox", NS(showinfo=lambda t, text, **k: self.asked.append(text))):
            copied["text"] = "ἵππος"                        # text copied: pasted as text, no image
            box.event_generate("<<Paste>>")
            self.assertIsNone(d.images["front"].image)
            copied["text"] = None                           # an image copied: Ctrl+V puts it on
            box.event_generate("<<Paste>>")
            self.assertEqual(d.images["front"].image, png(30, 20))
            copied["image"] = None                          # nothing: the menu's Paste says so; Ctrl+V doesn't
            box.event_generate("<<Paste>>")
            self.assertEqual(self.asked, [])
            self.assertFalse(d.images["back"].paste())
            self.assertIn("no image copied", self.asked[-1])
        d.close()

    def test_editing_a_card_s_images(self):
        card = self.store.add("ἵππος", "horse")
        self.store.set_card_images(card, {"back": png(30, 20)})
        d = dialogs.CardDialog(self.app, self.store.get(card))
        self.root.update()
        self.assertEqual(d.images["back"].image, png(30, 20))
        self.assertTrue(d.images["back"].frame.winfo_ismapped())
        d.images["back"].set(None, changed=True)
        d.images["front"].set(png(10, 10), changed=True)
        d.save()
        self.assertEqual(self.store.card_images(card), {"front": png(10, 10)})

    def test_the_other_way_round_takes_the_images_too(self):
        d = dialogs.CardDialog(self.app, pictures={"front": self.mm.id}, back="μῆνιν", from_cutout=True)
        d.images["back"].set(png(30, 20), changed=True)
        d.reverse.set(True)
        d.save()
        one, two = self.store.search("", "Manuscripts", sort="added")
        self.assertEqual((self.store.card_images(one.id), self.store.card_images(two.id)),
                         ({"back": png(30, 20)}, {"front": png(30, 20)}))
        self.assertEqual(self.store.card_pictures(two.id), {"back": self.mm.id})

    def test_a_side_with_a_cutout_and_an_image(self):
        top = tk.Toplevel(self.root)
        lbl = tk.Label(top)
        side = card_pictures.SideView(self.app, top, lbl, "#000000", 300, 150)
        side.frame.pack()
        side.show("ἵππος", self.mm.id, png(300, 300))
        self.root.update()
        self.assertTrue(side.pic.winfo_ismapped() and side.img.winfo_ismapped() and lbl.winfo_ismapped())
        self.assertEqual(side.img.image.height(), 100)                  # two-thirds of the room, sharing it
        side.show("", None, png(300, 300))
        self.root.update()
        self.assertEqual((side.pic.winfo_ismapped(), side.img.winfo_ismapped(), lbl.winfo_ismapped()), (0, 1, 0))
        self.assertEqual(side.img.image.height(), 150)                  # all of it

    def test_removing_a_cutout_from_a_side_with_an_image(self):
        card = self.store.add("", "μῆνιν")
        self.store.set_card_pictures(card, {"front": self.mm.id})
        self.store.set_card_images(card, {"front": png(3, 3)})
        self.choose(self.mm)
        self.tab.remove()
        self.assertNotIn("deleted", self.asked[-1])
        self.assertEqual((self.store.card_pictures(card), list(self.store.card_images(card))), ({}, ["front"]))


if __name__ == "__main__":
    unittest.main()
