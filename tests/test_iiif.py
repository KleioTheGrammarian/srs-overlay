"""Run with:  python -m unittest tests.test_iiif -v"""
import json
import os
import tempfile
import time
import unittest

from scriptorium.manuscripts import iiif

V2 = {
    "@context": "http://iiif.io/api/presentation/2/context.json",
    "@id": "https://lib.example/iiif/ms1/manifest.json",
    "label": "MS 1",
    "attribution": "<span>Photo: © The Library.</span> Terms: CC BY-NC 4.0",
    "license": "https://creativecommons.org/licenses/by-nc/4.0/",
    "related": {"@id": "https://lib.example/ms1", "format": "text/html"},
    "metadata": [{"label": "Date", "value": [{"@value": "895", "@language": "en"}]}],
    "sequences": [{"canvases": [
        {"@id": "https://lib.example/canvas/1", "label": "fol. 1r", "width": 2000, "height": 3000,
         "images": [{"resource": {"@id": "https://img.example/iiif/p1/full/full/0/default.jpg",
                                  "width": 4000, "height": 6000,
                                  "service": {"@context": "http://iiif.io/api/image/2/context.json",
                                              "@id": "https://img.example/iiif/p1/",
                                              "profile": "http://iiif.io/api/image/2/level2.json"}}}]},
        [{"@id": "https://lib.example/canvas/2", "label": "fol. 1v",        # nested, as Leiden's are
          "images": [{"resource": {"@id": "https://img.example/iiif/p2/full/full/0/default.jpg",
                                   "service": {"@id": "https://img.example/iiif/p2/info.json"}}}]}],
        None,
        {"@id": "https://lib.example/canvas/3", "label": "fol. 1v", "width": 800, "height": 1200,
         "images": [{"resource": {"@type": "oa:Choice",
                                  "default": {"@id": "https://img.example/plain/p3.jpg"},
                                  "item": [{"@id": "https://img.example/plain/p3-uv.jpg"}]}}]},
        {"@id": "https://lib.example/canvas/4"},
    ]}],
    "structures": [{"@id": "https://lib.example/range/1", "@type": "sc:Range", "label": "Contents",
                    "canvases": ["https://lib.example/canvas/2"]}],
}

V3 = {
    "@context": ["http://www.w3.org/ns/anno.jsonld", "http://iiif.io/api/presentation/3/context.json"],
    "id": "https://lib.example/v3/manifest",
    "type": "Manifest",
    "label": {"de": ["Handschrift"], "en": ["Manuscript"]},
    "rights": "http://creativecommons.org/publicdomain/mark/1.0/",
    "requiredStatement": {"label": {"en": ["Attribution"]}, "value": {"en": ["University Library"]}},
    "homepage": [{"id": "https://lib.example/v3/ms", "type": "Text"}],
    "items": [
        {"id": "https://lib.example/v3/c1", "type": "Canvas", "label": {"none": ["1r"]},
         "items": [{"type": "AnnotationPage", "items": [{"type": "Annotation", "motivation": "painting",
                    "body": {"id": "https://img.example/v3/p1/full/max/0/default.jpg", "type": "Image",
                             "width": 3000, "height": 4000,
                             "service": [{"id": "https://img.example/v3/p1", "type": "ImageService3",
                                          "profile": "level2"}]}}]}]},
        {"id": "https://lib.example/v3/c2", "type": "Canvas", "label": {"none": ["1v"]},
         "items": [{"type": "AnnotationPage", "items": [{"type": "Annotation", "body": {
             "type": "Choice", "items": [{"id": "https://img.example/v3/p2.jpg", "type": "Image",
                                          "service": [{"@id": "https://img.example/v2/p2",
                                                       "@type": "ImageService2"}]}]}}]}]},
    ],
    "structures": [{"id": "https://lib.example/v3/r", "type": "Range", "label": {"en": ["Book 1"]},
                    "items": [{"id": "https://lib.example/v3/r1", "type": "Range", "label": {"en": ["Poem 1"]},
                               "items": [{"id": "https://lib.example/v3/c2", "type": "Canvas"}]}]}],
}


class ManifestTest(unittest.TestCase):
    def test_version_2(self):
        m = iiif.Manifest(json.loads(json.dumps(V2)), V2["@id"])
        self.assertEqual((m.version, m.label), (2, "MS 1"))
        self.assertEqual(m.credit, "Photo: © The Library. Terms: CC BY-NC 4.0")
        self.assertEqual(m.rights, "https://creativecommons.org/licenses/by-nc/4.0/")
        self.assertEqual(m.homepage, "https://lib.example/ms1")
        self.assertEqual(m.metadata, [("Date", "895")])
        self.assertEqual([p.label for p in m.pages], ["fol. 1r", "fol. 1v", "fol. 1v", "#4"])
        p1, p2, p3, p4 = m.pages
        # the picture's own size, not the canvas's
        self.assertEqual((p1.service, p1.version, p1.width, p1.height), ("https://img.example/iiif/p1", 2, 4000, 6000))
        # no size given, and the service written as its info.json: info.json will say
        self.assertEqual((p2.service, p2.version, p2.width), ("https://img.example/iiif/p2", 2, None))
        # no image server: the plain picture (the default of a choice), the canvas's size
        self.assertEqual((p3.service, p3.image, p3.width, p3.height), ("", "https://img.example/plain/p3.jpg", 800, 1200))
        self.assertEqual((p4.service, p4.image), ("", ""))
        self.assertEqual(m.find("fol. 1r"), (0, ""))
        self.assertEqual(m.find("#3"), (2, ""))
        self.assertIsNone(m.find("fol. 1v")[0])
        self.assertIn("2 pages", m.find("fol. 1v")[1])
        self.assertIn("no page", m.find("fol. 9r")[1])
        self.assertIsNone(m.find("#9")[0])
        self.assertEqual(m.contents(), [(0, "Contents", 1)])
        self.assertEqual(m.index_of("https://lib.example/canvas/3"), 2)

    def test_version_3(self):
        m = iiif.Manifest.from_bytes(json.dumps(V3).encode())
        self.assertEqual((m.version, m.label, m.credit), (3, "Manuscript", "University Library"))
        self.assertEqual((m.rights, m.homepage), (V3["rights"], "https://lib.example/v3/ms"))
        p1, p2 = m.pages
        self.assertEqual((p1.label, p1.service, p1.version, p1.width), ("1r", "https://img.example/v3/p1", 3, 3000))
        # a version 2 image server in a version 3 manifest, inside a choice
        self.assertEqual((p2.label, p2.service, p2.version), ("1v", "https://img.example/v2/p2", 2))
        self.assertEqual(m.contents(), [(0, "Book 1", 1), (1, "Poem 1", 1)])

    def test_arranged_in_the_books_order(self):
        m = iiif.Manifest(V3, "x")
        ids = [p.id for p in m.pages]
        self.assertTrue(m.arrange([[ids[1], "2r"], [ids[0], "1v"]]))
        self.assertEqual([p.label for p in m.pages], ["2r", "1v"])
        self.assertEqual(m.find("1v"), (1, ""))
        self.assertEqual(m.index_of(ids[0]), 1)
        m = iiif.Manifest(V3, "x")
        before = [p.label for p in m.pages]
        self.assertFalse(m.arrange([[ids[0], "a"], ["https://elsewhere/1", "b"], ["https://elsewhere/2", "c"]]))
        self.assertEqual([p.label for p in m.pages], before)        # mostly not there: left as it was

    def test_not_a_manifest(self):
        with self.assertRaises(ValueError):
            iiif.Manifest.from_bytes(b"<html>not found</html>")
        with self.assertRaises(ValueError):
            iiif.Manifest.from_bytes(b"[1, 2]")
        self.assertEqual(iiif.Manifest({}).pages, [])

    def test_image_addresses(self):
        p = iiif.Page("c", "1r")
        p.service, p.version = "https://img.example/iiif/p1", 2
        self.assertEqual(iiif.image_url(p, None, 800), "https://img.example/iiif/p1/full/800,/0/default.jpg")
        self.assertEqual(iiif.image_url(p, (10, 20, 300, 400), 150, "png"),
                         "https://img.example/iiif/p1/10,20,300,400/150,/0/default.png")
        self.assertEqual(iiif.image_url(p), "https://img.example/iiif/p1/full/full/0/default.jpg")
        p.version = 3
        self.assertEqual(iiif.image_url(p), "https://img.example/iiif/p1/full/max/0/default.jpg")
        p.version = 1
        self.assertEqual(iiif.image_url(p, None, 500), "https://img.example/iiif/p1/full/500,/0/native.jpg")

    def test_service_kinds(self):
        for svc, want in (({"@id": "https://x/a", "@context": "http://library.stanford.edu/iiif/image-api/1.1/context.json"}, 1),
                          ({"@id": "https://x/a", "profile": "http://iiif.io/api/image/2/level1.json"}, 2),
                          ({"id": "https://x/a", "type": "ImageService3"}, 3),
                          ([{"@id": "https://x/login", "profile": "http://iiif.io/api/auth/1/login"},
                            {"@id": "https://x/a"}], 2)):
            self.assertEqual(iiif._service({"service": svc}, 2), ("https://x/a", want), svc)

    def test_sizes(self):
        self.assertEqual(iiif.info_size(b'{"width": 4000, "height": 6000}'), (4000, 6000))
        with self.assertRaises(ValueError):
            iiif.info_size(b'{"width": 4000}')
        with self.assertRaises(ValueError):
            iiif.info_size(b"nope")
        self.assertEqual(iiif.fit_width(4000, 6000, 800, 600), 400)       # height decides
        self.assertEqual(iiif.fit_width(4000, 6000, 300, 6000), 300)      # width decides
        self.assertEqual(iiif.fit_width(400, 600, 3000, 3000), 400)       # never wider than it is

    def test_licence_names(self):
        n = iiif.licence_name
        self.assertEqual(n("https://creativecommons.org/licenses/by-nc/4.0/"), "CC BY-NC 4.0")
        self.assertEqual(n("http://creativecommons.org/licenses/by-sa/3.0/deed.de"), "CC BY-SA 3.0")
        self.assertEqual(n("http://creativecommons.org/publicdomain/mark/1.0/deed.de"), "Public domain")
        self.assertEqual(n("https://creativecommons.org/publicdomain/zero/1.0/"), "CC0 (public domain)")
        self.assertEqual(n("http://rightsstatements.org/vocab/InC/1.0/"), "In copyright")
        self.assertEqual(n("Public Domain in most countries, other than the UK."),
                         "Public Domain in most countries, other than the UK.")
        self.assertEqual(n(""), "")


class FetcherTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self.dir.name, "cache")
        self.sent: list[str] = []
        self.offline = False
        self.f = iiif.Fetcher(self.folder, 10_000, "Scriptorium/test")
        self.f.download = self._download

    def tearDown(self):
        self.dir.cleanup()

    def _download(self, url):
        if self.offline:
            raise iiif.FetchError("Can't reach img.example (offline)")
        self.sent.append(url)
        return url.encode() * 100           # about 2 KB each

    def test_kept_and_reused(self):
        a = self.f.get("https://img.example/a")
        self.assertEqual(self.f.get("https://img.example/a"), a)
        self.assertEqual(self.sent, ["https://img.example/a"])
        self.offline = True
        self.assertEqual(self.f.get("https://img.example/a"), a)     # offline: still there
        with self.assertRaises(iiif.FetchError):
            self.f.get("https://img.example/b")

    def test_old_manifest_fetched_again_but_kept_for_offline(self):
        old = self.f.get("https://lib.example/m", max_age=60)
        path = self.f._path("https://lib.example/m")
        os.utime(path, (time.time() - 120, time.time() - 120))
        self.f.get("https://lib.example/m", max_age=60)
        self.assertEqual(len(self.sent), 2)                          # too old: fetched again
        os.utime(path, (time.time() - 120, time.time() - 120))
        self.offline = True
        self.assertEqual(self.f.get("https://lib.example/m", max_age=60), old)

    def test_limit_drops_the_longest_unused(self):
        for i in range(4):
            self.f.get(f"https://img.example/{i}")
            os.utime(self.f._path(f"https://img.example/{i}"), (1000 + i, 1000 + i))
        self.f.get("https://img.example/0")                         # used again: newest
        self.assertGreater(self.f.size(), 6000)
        self.f.get("https://img.example/4")                         # over the limit: the oldest go
        self.assertLessEqual(self.f.size(), 8000)
        kept = {i for i in range(5) if os.path.exists(self.f._path(f"https://img.example/{i}"))}
        self.assertEqual(kept, {0, 3, 4})

    def test_clear(self):
        self.f.get("https://img.example/a")
        self.assertGreater(self.f.size(), 0)
        self.f.clear()
        self.assertEqual(self.f.size(), 0)
        self.f.get("https://img.example/a")
        self.assertEqual(len(self.sent), 2)

    def test_no_folder(self):
        f = iiif.Fetcher(None, 10, "x")
        f.download = self._download
        f.get("https://img.example/a")
        f.get("https://img.example/a")
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(f.size(), 0)

    def test_not_a_web_address(self):
        f = iiif.Fetcher(None, 10, "x")
        with self.assertRaises(iiif.FetchError):
            f.download("file:///C:/Windows/win.ini")


if __name__ == "__main__":
    unittest.main()
