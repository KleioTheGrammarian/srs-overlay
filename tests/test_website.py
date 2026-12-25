"""The website (website, maintenance/build_site.py): it's built in a temporary folder, and every link in it is followed. Its
colours are the app's, what can be clicked on its first page is as the app has it, and the front page on GitHub leads where
it says.

Run with:  python -m unittest tests.test_website -v
"""
import json
import os
import re
import tempfile
import time
import unittest
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from maintenance import build_site
from maintenance.make_site_lines import LEARNING, level
from scriptorium.core import scheduler
from scriptorium.jobs import updates

ROOT = build_site.ROOT


class Page(HTMLParser):
    """What a page links to, loads and can be linked to."""

    def __init__(self, text: str):
        super().__init__()
        self.links, self.loads, self.names, self.undescribed, self.videos = [], [], [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.names.append(a["id"])
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        if tag == "link" and a.get("rel") != "canonical":
            self.loads.append(a["href"])
        self.loads += [a[k] for k in ("src", "poster") if a.get(k)]
        if tag == "img" and "alt" not in a or tag == "video" and not a.get("aria-label"):
            self.undescribed.append(a)
        if tag == "video":
            self.videos.append(a)


def read(*path: str) -> str:
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.out = os.path.join(cls.tmp.name, "site")
        cls.names = build_site.build(cls.out)
        cls.pages = {}
        for name in cls.names:
            with open(os.path.join(cls.out, name), encoding="utf-8") as f:
                cls.pages[name] = Page(f.read())

    def test_every_page_is_there(self):
        self.assertLessEqual({"index.html", "tour.html", "download.html", "teachers.html", "about.html", "404.html",
                              "start.html", "credits.html", "manual/index.html", "manual/notes.html"}, set(self.names))
        its = [h.strip() for h in re.findall(r"^## (.+)$", read("docs", "manual.md"), re.M)]
        self.assertEqual(sum(n.startswith("manual/") for n in self.names), len(its) + 1, "a page for each chapter, and the list of them")

    def test_every_link_leads_somewhere(self):
        for name, page in self.pages.items():
            for to in page.links + page.loads:
                its = urlsplit(to.replace(build_site.SITE + "/", "/") if name == "404.html" else to)
                if its.scheme or its.netloc:
                    self.assertEqual(its.scheme, "https", f"{name}: {to}")
                    continue
                where = os.path.normpath(os.path.join("" if to.startswith(build_site.SITE) else os.path.dirname(name),
                                                      unquote(its.path).lstrip("/"))) if its.path.strip("/") else \
                    ("index.html" if its.path else name)
                self.assertTrue(os.path.isfile(os.path.join(self.out, where)), f"{name} leads to {to}")
                if its.fragment:
                    self.assertIn(its.fragment, self.pages[where.replace(os.sep, "/")].names, f"{name} leads to {to}")

    def test_nothing_is_loaded_from_elsewhere(self):
        """The site says that it loads nothing from anywhere else (About → Privacy)."""
        for name, page in self.pages.items():
            self.assertEqual([x for x in page.loads if urlsplit(x).netloc and not x.startswith(build_site.SITE)], [], name)
        for script in ("site.js", "reader.js", "style.css"):
            self.assertNotRegex(read("website", "assets", script), r"https?://|cookie", script)

    def test_pictures_are_described_and_names_used_once(self):
        for name, page in self.pages.items():
            self.assertEqual(page.undescribed, [], name)
            self.assertEqual(sorted(set(page.names)), sorted(page.names), name)

    def test_no_clip_plays_by_itself(self):
        """Somebody has to start it, so it has the buttons for that."""
        its = [(name, v) for name, page in self.pages.items() for v in page.videos]
        self.assertGreater(len(its), 6)
        for name, v in its:
            self.assertNotIn("autoplay", v, name)
            self.assertIn("controls", v, name)
        for script in ("site.js", "reader.js"):
            self.assertNotRegex(read("website", "assets", script), r"\.play\(|autoplay", script)

    def test_every_chapter_has_its_place(self):
        _, its = build_site.chapters()
        named = [t for _, titles in build_site.GROUPS for t in titles]
        self.assertEqual(sorted(named), sorted(c.title for c in its), "maintenance/build_site.py: GROUPS")

    def test_what_the_manuals_search_finds(self):
        with open(os.path.join(self.out, "assets", "manual.json"), encoding="utf-8") as f:
            its = json.load(f)
        backups = next(x for x in its if x["t"] == "Backups")
        self.assertEqual((backups["c"], backups["u"]), ("Where data lives", "where-data-lives.html#backups"))
        self.assertIn("The newest 10 are kept", backups["x"])

    def test_a_folder_with_something_else_is_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "mine.txt"), "w", encoding="utf-8") as f:
                f.write("mine")
            with self.assertRaises(SystemExit):
                build_site.build(folder)
            self.assertEqual(os.listdir(folder), ["mine.txt"])


class SameAsTheAppTest(unittest.TestCase):
    def test_the_colours(self):
        """(The app's from its source: some dark ones stand for two light ones.)"""
        two = r'pick\("(#\w{6})", "(#\w{6})"\)'
        app = {name.lower().replace("_", "-"): (light.upper(), dark.upper()) for name, dark, light in
               re.findall(rf"^(\w+) = {two}", read("scriptorium", "ui", "theme.py"), re.M)}
        levels = re.findall(two, re.search(r"^LEVEL_COLORS = \[(.+?)\]", read("scriptorium", "core", "vocab.py"), re.M | re.S)[1])
        app |= {f"l{n}": (light.upper(), dark.upper()) for n, (dark, light) in enumerate(levels)}
        app["select"] = app.pop("select-bg")
        css = read("website", "assets", "style.css")
        has = {name: (light.upper(), dark.upper()) for name, light, dark in
               re.findall(r"--([\w-]+):light-dark\((#\w{6}),(#\w{6})\)", css)}
        for name in ("bg", "sidebar", "surface", "surface-hi", "hover", "line", "text", "text-dim", "muted", "accent", "accent-hi",
                     "select", "gold", "warn", "l0", "l1", "l2", "l3"):
            with self.subTest(name):
                self.assertEqual(has[name], app[name])
        rating = re.search(r"^RATING_COLORS = \{(.+?)\}", read("scriptorium", "ui", "theme.py"), re.M | re.S)[1]
        self.assertEqual(re.findall(r"\['(#\w{6})', '(#\w{6})'\]", read("website", "assets", "reader.js")), re.findall(two, rating))

    def test_its_dark_until_somebody_chooses_light(self):
        """As the app is, whatever the visitor's system is set to."""
        css = read("website", "assets", "style.css")
        self.assertRegex(css, r":root\{color-scheme:dark;")
        for text in (css, read("website", "assets", "site.js"), read("maintenance", "build_site.py")):
            self.assertNotIn("prefers-color-scheme", text)

    def test_the_lines_to_click(self):
        its = json.loads(read("website", "assets", "lines.json"))
        self.assertEqual([t["id"] for t in its["texts"]], ["iliad", "john", "aeneid"])
        for t in its["texts"]:
            for line in t["lines"]:
                rest = list(line["text"])
                for w in line["words"]:
                    form = line["text"][slice(*w["at"])]
                    with self.subTest(form):
                        self.assertTrue(form.strip() == form and w["lemma"] and w["gloss"] and " · " in w["parse"] or
                                        w["parse"].split()[0] in ("conjunction", "preposition", "particle", "adverb"), w)
                        self.assertIn(w["level"], (None, 0, 1, 2, 3, 4))
                    rest[slice(*w["at"])] = " " * len(form)
                self.assertFalse(re.search(r"\w", "".join(rest)), f"every word can be clicked: {line['text']}")
        self.assertEqual({int(k): v for k, v in its["back"].items()},
                         scheduler.preview(scheduler.CardState(), time.time(), .9, 15, None),
                         "when a new card comes back: run maintenance/make_site_lines.py again")

    def test_how_well_the_words_are_known(self):
        self.assertEqual([level(n) for n in (None, 1, LEARNING, LEARNING + 1)], [0, 4, 1, 0])


class GitHubTest(unittest.TestCase):
    def test_one_address(self):
        """The app asks for new versions at the address that the site and the documents give."""
        self.assertEqual(build_site.REPO, f"https://github.com/{updates.REPO}")
        self.assertIn(build_site.REPO + ".git", read("CONTRIBUTING.md"))

    def test_the_front_page_leads_where_it_says(self):
        docs = [f"docs/{n}" for n in os.listdir(os.path.join(ROOT, "docs")) if n.endswith(".md")]
        for name in ("README.md", "CONTRIBUTING.md", *docs):
            text = re.sub(r"```.*?```|`[^`\n]*`", "", read(name), flags=re.S)
            for to in re.findall(r"\]\(([^)\s]+)\)|src(?:set)?=\"([^\"]+)\"", text):
                to = to[0] or to[1]
                if to.startswith(("http", "#", "../../")):          # (../../releases is the repository's page on GitHub)
                    continue
                where = os.path.join(ROOT, os.path.dirname(name), unquote(to.partition("#")[0]))
                self.assertTrue(os.path.exists(where), f"{name}: {to}")

    def test_the_release_notes_name_the_files_that_are_built(self):
        with open(os.path.join(ROOT, "packaging", "release-notes-2.0.0.md"), encoding="utf-8") as f:
            notes = f.read()
        for system, ending in (("mac", "arm64.dmg"), ("mac", "x86_64.dmg"), ("linux", "x86_64.tar.gz"), ("linux", "aarch64.tar.gz")):
            self.assertIn(f"`Scriptorium-2.0.0-{system}-{ending}`", notes)
            self.assertIn(ending.partition(".")[0], read(".github", "workflows", f"{system}.yml"))

    def test_it_publishes_what_is_built(self):
        workflow = read(".github", "workflows", "website.yml")
        self.assertIn("python -m maintenance.build_site website/_site", workflow)
        self.assertIn("path: website/_site", workflow)
        self.assertIn("/website/_site/", read(".gitignore"))


if __name__ == "__main__":
    unittest.main()
