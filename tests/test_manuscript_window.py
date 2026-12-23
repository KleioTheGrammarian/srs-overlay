"""The manuscript window against a fake library on this computer (127.0.0.1): no real
library is asked for anything, and nothing outside a temporary folder is written.

Run with:  python -m unittest tests.test_manuscript_window -v

The fake library makes its pictures as it's asked for them: red goes from 0 to 255 across
a page and green from top to bottom, so a pixel's colour says which point of the page is
drawn there. A small window opens while it runs, nearly see-through."""
import http.server
import io
import json
import os
import sqlite3
import tempfile
import threading
import time
import tkinter as tk
import unittest
import urllib.parse

from scriptorium.manuscripts import catalogue as manuscripts, iiif
from scriptorium.texts import schema
from scriptorium.texts.library import Library
from scriptorium.ui import manuscript_window as manuscript
from scriptorium.version import VERSION

try:
    from PIL import Image
except ImportError:
    Image = None

URN = "urn:cts:greekLit:tlg0012.tlg001"
SIZES = {n: (1000 + 100 * n, 1500 + 120 * n) for n in range(1, 9)}     # page n's picture
STATE = {"log": [], "refused": [], "busy": 0, "most": 0, "down": set(), "no_png": False}
WRONG_SIZE = 3          # the manifest gives page 3 the size of a smaller copy (as the Homer Multitext's do)
LOCK = threading.Lock()


def picture(n, region, w, fmt):
    iw, ih = SIZES[n]
    rx, ry, rw, rh = region or (0, 0, iw, ih)
    h = max(1, round(w * rh / rw))
    r = Image.new("L", (w, 1))
    r.putdata([min(255, int((rx + (x + .5) * rw / w) * 255 / iw)) for x in range(w)])
    g = Image.new("L", (1, h))
    g.putdata([min(255, int((ry + (y + .5) * rh / h) * 255 / ih)) for y in range(h)])
    im = Image.merge("RGB", (r.resize((w, h)), g.resize((w, h)), Image.new("L", (w, h), 30 * n)))
    buf = io.BytesIO()
    im.save(buf, "JPEG" if fmt == "jpg" else "PNG", quality=95)
    return buf.getvalue()


def canvas(base, n, label):
    size = {"width": 100, "height": 150} if n == WRONG_SIZE else {}
    return {"@id": f"{base}/canvas/{n}", "@type": "sc:Canvas", "label": label, "width": 100, "height": 150,
            "images": [{"resource": {"@id": f"{base}/plain/{n}.jpg", **size, "service": {
                "@context": "http://iiif.io/api/image/2/context.json", "@id": f"{base}/iiif/p{n}",
                "profile": "http://iiif.io/api/image/2/level2.json"}}}]}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        with LOCK:
            STATE["busy"] += 1
            STATE["most"] = max(STATE["most"], STATE["busy"])
            STATE["log"].append((self.path, self.headers.get("User-Agent")))
        try:
            time.sleep(0.02)
            code, body, kind = self.answer(urllib.parse.unquote(self.path))
            if code == 400:
                STATE["refused"].append(self.path)
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        finally:
            with LOCK:
                STATE["busy"] -= 1

    def answer(self, path):
        base = f"http://127.0.0.1:{self.server.server_address[1]}"
        if path == "/v2.json":                  # six pages: p1 … p6
            return 200, json.dumps({
                "@context": "http://iiif.io/api/presentation/2/context.json", "@id": base + path,
                "label": "Test MS", "attribution": "Photo: The Test Library.",
                "license": "https://creativecommons.org/licenses/by-nc/4.0/", "related": f"{base}/about",
                "sequences": [{"canvases": [canvas(base, n, f"p{n}") for n in range(1, 7)]}]}).encode(), \
                "application/json"
        if path == "/v3.json":                  # one page, version 3
            return 200, json.dumps({
                "@context": "http://iiif.io/api/presentation/3/context.json", "id": base + path, "type": "Manifest",
                "label": {"en": ["Second MS"]}, "rights": "http://creativecommons.org/publicdomain/mark/1.0/",
                "items": [{"id": f"{base}/v3/c8", "type": "Canvas", "label": {"none": ["8r"]}, "width": 1,
                           "height": 1, "items": [{"type": "AnnotationPage", "items": [{
                               "type": "Annotation", "body": {"id": f"{base}/iiif/p8/full/max/0/default.jpg",
                                                              "type": "Image", "service": [{
                                                                  "id": f"{base}/iiif/p8", "type": "ImageService3"}]}}]}]}]}
                                  ).encode(), "application/json"
        parts = path.strip("/").split("/")
        if parts[0] == "plain":                 # a page's plain picture, whole
            n = int(parts[1].split(".")[0])
            return 200, picture(n, None, SIZES[n][0], "jpg"), "image/jpeg"
        if parts[0] == "iiif" and len(parts) >= 3:
            n = int(parts[1][1:])
            if n in STATE["down"]:
                return 503, b"Service Unavailable", "text/plain"
            iw, ih = SIZES[n]
            if parts[2] == "info.json":
                return 200, json.dumps({"width": iw, "height": ih}).encode(), "application/json"
            region, size, _, name = parts[2:6]
            fmt = name.split(".")[1]
            if fmt == "png" and STATE["no_png"]:
                return 400, b"no png", "text/plain"
            reg = None if region == "full" else tuple(int(v) for v in region.split(","))
            w = int(size.rstrip(","))
            if (reg and (min(reg) < 0 or reg[0] + reg[2] > iw or reg[1] + reg[3] > ih)) or w > (reg[2] if reg else iw):
                return 400, b"outside the picture, or larger than it", "text/plain"
            return 200, picture(n, reg, w, fmt), "image/jpeg" if fmt == "jpg" else "image/png"
        return 404, b"Not Found", "text/plain"


class Store:
    def __init__(self):
        self.values = {}

    def setting(self, key):
        return self.values.get(key, "")

    def set_setting(self, key, value):
        self.values[key] = value


class App:
    """What the window uses of the app."""

    def __init__(self, root, folder):
        self.root, self.scale, self.dir = root, 1.0, folder
        self.store = Store()
        path = os.path.join(folder, "library.db")
        db = sqlite3.connect(path)
        schema.prepare(db)
        db.execute("INSERT INTO works (urn, author, title) VALUES (?, 'Homer', 'Iliad')", (URN,))
        db.commit()
        db.close()
        self.library = Library(path)
        self.readers = {}
        self.manuscript_window = None


class Reader:
    """A stand-in for the reader: the Iliad's first 900 lines, 40 letters each, 45 a page."""

    def __init__(self, app):
        self.app = app
        self.top = tk.Toplevel(app.root)
        self.top.withdraw()
        self.passages = [(i, f"{1 + i // 300}.{1 + i % 300}", "l", "x" * 40, []) for i in range(900)]
        self.pages = [(a, min(a + 45, 900)) for a in range(0, 900, 45)]
        self.labels = [f"{self.passages[a][1]}–{self.passages[b - 1][1]}" for a, b in self.pages]
        self.page = 0
        self.places = manuscripts.text_places(self.passages, {})

    def place(self):
        return self.places[0][self.pages[self.page][0]]

    def show_page(self, n):
        self.page = n
        w = self.app.manuscript_window
        if w is not None and w.urn == URN:
            w.follow()


@unittest.skipIf(Image is None, "needs Pillow (the fake library draws its pictures with it)")
class ManuscriptWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.saved = (manuscripts.usable, manuscripts._shared, manuscript.style_window, manuscript.bring_forward)
        usable = manuscripts.usable
        manuscripts.usable = lambda m: usable(m) or (isinstance(m, dict) and str(m.get("manifest", "")).startswith(
            cls.base) and m.get("covers") in manuscripts.COVERS)
        manuscript.style_window = lambda top: top.attributes("-alpha", 0.02)       # there, but barely seen
        manuscript.bring_forward = lambda *a, **k: None
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.errors = []
        cls.root.report_callback_exception = lambda *e: cls.errors.append(e)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        cls.server.shutdown()
        cls.server.server_close()
        manuscripts.usable, manuscripts._shared, manuscript.style_window, manuscript.bring_forward = cls.saved

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = App(self.root, self.dir.name)
        self.reader = self.app.readers[URN] = Reader(self.app)
        self.listing([{"name": "Test MS", "shelfmark": "Testville, MS 1", "siglum": "T", "date": "900",
                       "manifest": f"{self.base}/v2.json", "covers": "full", "range": ["p2", "p5"]},
                      {"name": "Second MS", "shelfmark": "Elsewhere, MS 2", "manifest": f"{self.base}/v3.json",
                       "covers": "fragments"}])
        STATE.update(log=[], refused=[], most=0, down=set(), no_png=False)
        self.errors.clear()
        self.w = None

    def tearDown(self):
        if self.w is not None and self.w.top.winfo_exists():
            self.w.close()
        for t in threading.enumerate():                              # downloads finish before the folder goes
            if t.name == "manuscript downloads":
                t.join(10)
        self.reader.top.destroy()
        self.app.library.db.close()
        self.root.update()
        self.assertEqual(self.errors, [], "an error in the window")
        self.dir.cleanup()

    # ------------------------------------------------------------ helpers
    def listing(self, mss, marks_files=()):
        folder = os.path.join(self.dir.name, "manuscripts")
        os.makedirs(os.path.join(folder, "marks"), exist_ok=True)
        with open(os.path.join(folder, "manuscripts.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "texts": [{"urn": URN, "checked": "2026-12", "manuscripts": mss}]}, f)
        for name, data in marks_files:
            with open(os.path.join(folder, "marks", name), "w", encoding="utf-8") as f:
                json.dump(data, f)
        manuscripts._shared = manuscripts.Manuscripts(os.path.join(folder, "manuscripts.json"))

    def wait(self, cond, timeout=15.0):
        end = time.time() + timeout
        while time.time() < end:
            self.root.update()
            if cond():
                return True
            time.sleep(0.02)
        return False

    def shown(self):
        return self.w.shown is not None and self.w.view_job is None

    def test_its_buttons_at_its_smallest(self):
        """The row under the picture says less in a narrow window, and keeps every button."""
        from tests.test_small_windows import cut_off
        self.open()
        self.w.start_btn.pack(side="left", padx=(14, 0))
        for width in (self.w.top.minsize()[0], 560, 900):
            self.w.top.geometry(f"{width}x700")
            self.wait(lambda: self.w.nav.winfo_width() == width, 3)
            self.root.update()
            self.assertEqual(cut_off(self.w.nav), [], width)
        self.assertEqual(self.w.start_btn.cget("text"), "Start of the text")

    def open(self):
        self.w = manuscript.ManuscriptWindow.show(self.app, URN)
        self.w.top.geometry("700x800+40+40")
        self.assertTrue(self.wait(self.shown), self.message())
        return self.w

    def message(self):
        box = self.w._msg_box
        return " ".join(x.cget("text") for x in box.winfo_children()) if box is not None else ""

    def asked(self, fragment):
        return [p for p, _ in STATE["log"] if fragment in p]

    def drawn_at(self, x, y):
        """The point of the page drawn at (x, y) in the window, from the picture's colours."""
        item = self.w.canvas.find_withtag("pic")[0]
        ix, iy = self.w.canvas.coords(item)
        photo = getattr(self.w.photo, "_PhotoImage__photo", self.w.photo)
        r, g, _ = photo.get(int(x - ix), int(y - iy))[:3]
        return r / 255 * self.w.page.width, g / 255 * self.w.page.height

    def should_be_at(self, x, y):
        s, (x0, y0) = self.w.page_scale(), self.w.page_origin()
        return x0 + x / s, y0 + y / s

    def assertNear(self, got, want, frac=0.03):
        p = self.w.page
        self.assertLessEqual(abs(got[0] - want[0]), frac * p.width, (got, want))
        self.assertLessEqual(abs(got[1] - want[1]), frac * p.height, (got, want))

    # ------------------------------------------------------------ tests
    def test_a_page_asked_for_at_the_windows_size(self):
        w = self.open()
        self.assertEqual(w.top.title(), "Manuscript: Homer, Iliad")
        self.assertEqual(w.page_box.get(), "p2")                     # where the text starts
        self.assertEqual((w.page.width, w.page.height), SIZES[2])    # from the image server
        self.assertTrue(self.asked("/iiif/p2/info.json"))
        want = iiif.fit_width(*SIZES[2], *w.room)
        self.assertTrue(self.asked(f"/iiif/p2/full/{want},/0/default.jpg"), STATE["log"])
        mid = (w.room[0] / 2, w.room[1] / 2)
        self.assertNear(self.drawn_at(*mid), (SIZES[2][0] / 2, SIZES[2][1] / 2))
        self.assertEqual(w.credit.cget("text"), "Photo: The Test Library.")
        self.assertEqual(w.licence.cget("text"), "Licence: CC BY-NC 4.0")
        self.assertTrue(self.wait(lambda: self.asked("/iiif/p3/full/")), "the next page is fetched ahead")
        self.assertEqual({ua for _, ua in STATE["log"]}, {f"Scriptorium/{VERSION}"})
        w.go(2)                                                      # its manifest's size is wrong
        self.assertTrue(self.wait(self.shown))
        self.assertEqual((w.page.width, w.page.height), SIZES[3])
        self.assertEqual(w.shown[2], iiif.fit_width(*SIZES[3], *w.room), "asked for at the right width")

    def test_the_whole_page_at_any_size_of_window(self):
        """Not a part of it the size of it, which a hair's error in where the view starts made at some sizes."""
        w = self.open()
        room = w.room
        for n in range(300, 1200):
            for w.room in ((700, n), (n, 700)):
                self.assertIsNone(w._region(), w.room)
        w.room = room

    def test_zoom_and_drag(self):
        w = self.open()
        self.assertTrue(self.wait(lambda: self.asked("/iiif/p3/full/")))
        time.sleep(0.2)
        STATE["most"] = 0
        pt = (w.room[0] * 0.45, w.room[1] * 0.45)                  # (near an edge the page can't slide past it)
        before = self.should_be_at(*pt)
        w.zoom_by(3, pt)
        self.assertTrue(self.wait(self.shown))
        region = w._region()
        self.assertTrue(self.asked(f"/iiif/p2/{','.join(map(str, region))}/"), "only what's in view")
        self.assertNear(self.drawn_at(*pt), before)                   # the point under the mouse stays put
        self.assertEqual(w.zoom_lbl.cget("text"), "300%")
        cx, cy = w.cx, w.cy
        ev = type("E", (), {})
        for x, y, fn in ((200, 200, w._press), (120, 150, w._motion), (120, 150, w._release)):
            e = ev()
            e.x, e.y = x, y
            fn(e)
        self.assertTrue(w.cx > cx and w.cy > cy)
        self.assertTrue(self.wait(self.shown))
        mid = (w.room[0] / 2, w.room[1] / 2)
        self.assertNear(self.drawn_at(*mid), self.should_be_at(*mid))
        for _ in range(20):
            w.zoom_by(2, mid)
        self.assertTrue(self.wait(self.shown))
        self.assertAlmostEqual(w.page_scale(), 1, places=2)              # no further than the picture's own pixels
        w.fit()
        self.assertTrue(self.wait(self.shown))
        self.assertIsNone(w._region())
        self.assertEqual(STATE["refused"], [], "a cut-out outside the picture, or larger than it")
        self.assertEqual(STATE["most"], 1, "one download at a time")

    def test_offline_then_back(self):
        w = self.open()
        self.assertTrue(self.wait(lambda: self.asked("/iiif/p3/full/")))
        port = self.server.server_address[1]
        self.server.shutdown()
        self.server.server_close()
        try:
            w.go(w.page_i + 1)                                       # fetched ahead: still there
            self.assertTrue(self.wait(self.shown))
            self.assertEqual(w.page_box.get(), "p3")
            w.zoom_by(4)                                             # never fetched: can't
            self.assertTrue(self.wait(lambda: "Can't reach 127.0.0.1" in self.message()), self.message())
            self.assertIn("Try again", self.message())
        finally:
            type(self).server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        w._request()
        self.assertTrue(self.wait(self.shown), self.message())

    def test_follows_the_reader(self):
        w = self.open()
        self.assertTrue(w.place_lbl.cget("text").startswith("About here: the reader's page (1.1–1.45)"))
        total = self.reader.places[3]
        for n in (5, 12, 19):
            self.reader.show_page(n)
            self.assertTrue(self.wait(self.shown))
            want = 1 + int(self.reader.place() * 4 / total)          # p2 … p5, evenly
            self.assertEqual(w.page_i, want, n)
        w.go(0)
        self.assertTrue(self.wait(self.shown))
        self.assertTrue(w.place_lbl.cget("text").startswith("Go to the reader's page"))
        w.place_lbl.event_generate("<ButtonRelease-1>")
        self.assertTrue(self.wait(self.shown))
        self.assertEqual(w.page_i, want)

    def test_marks(self):
        w = self.open()
        self.reader.show_page(4)                                     # 1.181–1.225
        self.assertTrue(self.wait(self.shown))
        here = w.page_i
        w.mark_box.set("1.170")
        w.save_mark()
        self.assertEqual(w.mark_msg.cget("text"), f"Saved: p{here + 1} starts at 1.170.")
        self.assertEqual(self.app.library.manuscript_marks(URN, f"{self.base}/v2.json"),
                         [(f"{self.base}/canvas/{here + 1}", "1.170")])
        w.go(here + 1)
        self.assertTrue(self.wait(self.shown))
        w.mark_box.set("1.240")
        w.save_mark()
        self.reader.show_page(4)
        self.assertTrue(self.wait(self.shown))
        self.assertEqual(w.page_i, here)
        self.assertTrue(w.place_lbl.cget("text").startswith("Exact:"), w.place_lbl.cget("text"))
        w.mark_box.set("99.1")
        w.save_mark()
        self.assertEqual(w.mark_msg.cget("text"), 'No section "99.1" in this text.')
        w.go(here - 1)
        self.assertTrue(self.wait(self.shown))
        w.mark_box.set("2.1")                                        # later in the text, on an earlier page
        w.save_mark()
        w.go(here)
        self.assertTrue(self.wait(self.shown))
        self.assertIn("disagrees", w.mark_msg.cget("text"))
        w.go(here - 1)
        self.assertTrue(self.wait(self.shown))
        w.remove_mark()
        self.assertEqual(len(self.app.library.manuscript_marks(URN, f"{self.base}/v2.json")), 2)

    def test_a_projects_marks_and_page_order(self):
        manifest = f"{self.base}/v2.json"
        order = [[f"{self.base}/canvas/{n}", f"{n}r"] for n in (6, 5, 4, 3, 2, 1)]   # the book's order: backwards
        self.listing([{"name": "Test MS", "shelfmark": "Testville, MS 1", "manifest": manifest, "covers": "full"}],
                     [("test.json", {"version": 1, "urn": URN, "manifest": manifest, "source": "A project",
                                     "url": "https://example.org/", "licence": "CC BY", "complete": True,
                                     "pages": order, "marks": [["5r", "1.1"], ["3r", "1.300"], ["2r", "2.200"]]})])
        w = self.open()
        self.assertEqual(w.page_box.cget("values"), ("6r", "5r", "4r", "3r", "2r", "1r"))
        self.assertEqual(w.page_box.get(), "5r")
        self.assertTrue(w.place_lbl.cget("text").startswith("Exact:"))
        self.assertEqual(w.marks_credit.cget("text"), "Where the text is on each page: A project (CC BY)")
        self.assertEqual(w.mark_lbl.cget("text"), "The project's mark: this page starts at")
        self.reader.show_page(7)                                     # 2.16: after 1.300 (3r), before 2.200 (2r)
        self.assertTrue(self.wait(lambda: self.shown() and w.page_box.get() == "3r"))
        self.assertTrue(w.place_lbl.cget("text").startswith("Exact:"))   # 4r: nothing begins on it

    def test_a_version_3_manuscript_and_a_server_thats_down(self):
        w = self.open()
        w.choose(1)
        self.assertTrue(self.wait(self.shown))
        self.assertEqual((w.page_box.get(), w.licence.cget("text")), ("8r", "Licence: Public domain"))
        self.assertTrue(w.place_lbl.cget("text").startswith("Mark where two pages start"))
        w.choose(0)
        self.assertTrue(self.wait(self.shown))
        STATE["down"].add(4)
        w.go(3)                                                      # p4: its plain picture instead
        self.assertTrue(self.wait(self.shown), self.message())
        self.assertIsNone(w.page.service)
        self.assertEqual((w.page.width, w.page.height), SIZES[4])
        mid = (w.room[0] / 2, w.room[1] / 2)
        self.assertNear(self.drawn_at(*mid), self.should_be_at(*mid))

    def test_without_pillow(self):
        saved = manuscript.Image, manuscript.ImageTk, manuscript.FORMAT
        manuscript.Image = manuscript.ImageTk = None
        manuscript.FORMAT = "png"
        try:
            w = self.open()
            self.assertTrue(self.asked("default.png"))
            self.assertIsInstance(w.photo, tk.PhotoImage)
            w.zoom_by(3)
            self.assertTrue(self.wait(self.shown))
            STATE["no_png"] = True
            w.go(0)
            self.assertTrue(self.wait(lambda: "only as JPEG" in self.message()), self.message())
        finally:
            manuscript.Image, manuscript.ImageTk, manuscript.FORMAT = saved

    def test_a_text_with_no_manuscript(self):
        w = self.open()
        self.assertEqual(w.mark_box.winfo_manager(), "grid")
        other = "urn:cts:greekLit:tlg9999.tlg999"
        self.assertIs(manuscript.ManuscriptWindow.show(self.app, other), w)     # one window: it switches
        self.root.update()
        self.assertEqual(self.message(), "No manuscript of this text is listed.")
        self.assertEqual((w.credit.cget("text"), w.licence.cget("text"), w.page_box.get(), w.info.cget("text")),
                         ("", "", "", ""))
        self.assertEqual([x.winfo_manager() for x in (w.mark_lbl, w.mark_box, w.mark_btn, w.unmark_btn)],
                         ["", "", "", ""])
        h = w.marks_row.winfo_height()
        manuscript.ManuscriptWindow.show(self.app, URN)
        self.assertTrue(self.wait(self.shown))
        self.assertEqual((w.mark_box.winfo_manager(), w.marks_row.winfo_height()), ("grid", h))

    def test_closing_keeps_its_place(self):
        w = self.open()
        w.close()
        self.assertIsNone(self.app.manuscript_window)
        self.assertRegex(self.app.store.setting("manuscript_window"), r"^\d+x\d+\+-?\d+\+-?\d+$")


if __name__ == "__main__":
    unittest.main()
