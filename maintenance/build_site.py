"""Build the website, languagescriptorium.org, from the folder `website` and the documents: the manual, "First evening" and
the credits are the same text as on GitHub, made into pages here.

    python -m maintenance.build_site                    into website/_site, which git leaves out
    python -m maintenance.build_site some/folder
    python -m http.server -d website/_site 8000         and then look at it at http://localhost:8000

It needs nothing but Python. On GitHub .github/workflows/website.yml does it whenever something of it changes. docs/website.md says
how the site is put together and how its address is set up.
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field

from scriptorium.notebook.markdown import Block, Run, parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEBSITE = os.path.join(ROOT, "website")
SITE = "https://languagescriptorium.org"
REPO = "https://github.com/KleioTheGrammarian/language-scriptorium"
NAME = "Language Scriptorium"
MADE = "made-by-build_site.txt"                         # what says that a folder can be emptied
NAV = (("home", "index.html", "Home"), ("tour", "tour.html", "Tour"), ("download", "download.html", "Download"),
       ("teachers", "teachers.html", "For teachers"), ("manual", "manual/index.html", "Manual"), ("about", "about.html", "About"))
# the manual's chapters, as the side column has them; one that isn't named here is under the last
GROUPS = (
    ("Cards", ("Start it", "How the pop-up behaves", "Undo an answer", "How many new cards a day", "Review seen cards and practice",
               "Catching up after a break", "The 1–10 scale and how cards are scheduled", "Importing cards")),
    ("Reading", ("Reading Greek and Latin texts", "What to read next", "The first weeks", "Greek and Latin together")),
    ("Notes", ("Notes",)),
    ("Practice", ("Letters", "Sentences", "Forms", "Scansion practice", "MnemoType", "Production [EXPERIMENTAL]")),
    ("The program and your data", ("The manager window", "New versions", "Your reading log, and your week", "Two computers in step",
                                   "Class packs", "Where data lives")),
)
STYLES = {"b": "b", "i": "i", "s": "s", "h": "mark", "c": "code"}


def slug(heading: str) -> str:
    """The name GitHub gives a heading, for links to it: "The 1–10 scale" is the-110-scale."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


@dataclass
class Chapter:
    """A chapter of the manual: its heading, its file and its blocks."""
    title: str
    name: str
    blocks: list[Block] = field(default_factory=list)

    @property
    def sections(self) -> list[str]:
        """The headings in it, of the next level."""
        return [b.text for b in self.blocks if b.kind == "head" and b.level == 3]


class Pages:
    """Makes HTML of a document's blocks. `anchors`: {the name of a heading of the manual: the file it's in}; `up` leads from
    the page to the site's first folder."""

    def __init__(self, anchors: dict[str, str], up: str = "", here: str = ""):
        self.anchors, self.up, self.here = anchors, up, here

    def address(self, target: str, part: str) -> str:
        """Where a link of a document in docs/ leads on the site, or on GitHub if the site hasn't got it."""
        if target in ("", "manual.md"):
            page = self.anchors.get(part) if part else "index.html"
            if page is None:
                raise ValueError(f"the manual has no heading #{part}")
            return f"#{part}" if part and page == self.here else f"{self.up}manual/{page}" + (f"#{part}" if part else "")
        if target == "start.md":
            return f"{self.up}start.html"
        if target.endswith("README.md") and target.count("/") == 1 and part in ("install-it", "license"):
            return self.up + ("download.html" if part == "install-it" else "about.html#license")
        path = os.path.normpath(os.path.join("docs", target)).replace(os.sep, "/")
        if not os.path.exists(os.path.join(ROOT, path)):
            raise ValueError(f"there's no {path}")
        return f"{REPO}/blob/main/{path}" + (f"#{part}" if part else "")

    def runs(self, runs: list[Run]) -> str:
        """Styled text and links."""
        out = []
        for r in runs:
            said = html.escape(r.text, quote=False).replace("&lt;br&gt;", "<br>")
            for style in r.style:
                said = f"<{STYLES[style]}>{said}</{STYLES[style]}>"
            if r.link is not None and r.link.kind in ("web", "note"):
                to = r.link.target if r.link.kind == "web" else self.address(r.link.target, r.link.part)
                said = f'<a href="{html.escape(to)}">{said}</a>'
            out.append(said)
        return re.sub(r"</code><code>|</b><b>|</i><i>", "", "".join(out))

    def body(self, blocks: list[Block], top: int = 1) -> str:
        """The blocks, one after another; a heading of the document's level `top` + 1 is a second-level one here."""
        out: list[str] = []
        lists: list[str] = []
        for b in blocks:
            while len(lists) > b.depth:
                out.append(f"</li></{lists.pop()}>")
            if b.mark:
                tag = "ol" if b.mark[0].isdigit() else "ul"
                if len(lists) == b.depth and lists[-1] == tag:
                    out.append("</li><li>")
                else:
                    if len(lists) == b.depth:
                        out.append(f"</li></{lists.pop()}>")
                    while len(lists) < b.depth:
                        out.append(f"<{tag}><li>")
                        lists.append(tag)
            if b.kind == "head":
                n, name = min(6, max(2, b.level - top + 1)), slug(b.text)
                out.append(f'<h{n} id="{name}">{self.runs(b.runs)}<a class="self" href="#{name}" aria-label="A link to this">#</a></h{n}>')
            elif b.kind == "code":
                out.append(f"<pre><code>{html.escape(b.text)}</code></pre>")
            elif b.kind == "table":
                head, *rows = b.rows
                top_row = "<thead><tr>" + "".join(f"<th>{self.runs(c)}</th>" for c in head) + "</tr></thead>" if any(head) else ""
                out.append(f'<div class="scroll"><table>{top_row}<tbody>' + "".join(
                    "<tr>" + "".join(f"<td>{self.runs(c)}</td>" for c in row) + "</tr>" for row in rows) + "</tbody></table></div>")
            elif b.kind == "rule":
                out.append("<hr>")
            elif b.depth and b.mark:
                out.append(self.runs(b.runs))
            elif b.runs:
                out.append(f"<p>{self.runs(b.runs)}</p>")
        out += [f"</li></{tag}>" for tag in reversed(lists)]
        return "\n".join(out)


def read(*path: str) -> str:
    """One of the project's files."""
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def chapters() -> tuple[list[Block], list[Chapter]]:
    """The manual's first words, and its chapters."""
    first: list[Block] = []
    out: list[Chapter] = []
    for b in parse(read("docs", "manual.md")):
        if b.kind == "head" and b.level == 2:
            out.append(Chapter(b.text, slug(b.text.replace("[EXPERIMENTAL]", "")).strip("-") + ".html"))
        elif out:
            out[-1].blocks.append(b)
        elif b.kind == "para" and not b.depth:              # (its own list of contents is left out)
            first.append(b)
    return first, out


def tree(all_chapters: list[Chapter], here: str = "") -> str:
    """The manual's chapters for the side column, with the sections of the one that's open."""
    out = []
    for name, its in grouped(all_chapters):
        out.append(f'<h2>{html.escape(name)}</h2><ul class="tree">')
        for c in its:
            on = ' aria-current="page"' if c.name == here else ""
            inside = "<ul>" + "".join(f'<li><a href="#{slug(s)}">{html.escape(s)}</a></li>' for s in c.sections) + "</ul>" \
                if on and c.sections else ""
            out.append(f'<li><a href="{c.name}"{on}>{html.escape(shown(c.title))}</a>{inside}</li>')
        out.append("</ul>")
    return "".join(out)


def shown(title: str) -> str:
    """A chapter's heading, as it's listed."""
    return title.replace(" [EXPERIMENTAL]", " (experimental)")


def grouped(all_chapters: list[Chapter]) -> list[tuple[str, list[Chapter]]]:
    """The chapters under GROUPS' headings, in the order they have there."""
    named = {t for _, titles in GROUPS for t in titles}
    by = {c.title: c for c in all_chapters}
    out = [(g, [by[t] for t in titles if t in by]) for g, titles in GROUPS]
    out[-1][1].extend(c for c in all_chapters if c.title not in named)
    return out


def clip(name: str, says: str, up: str = "") -> str:
    """A short film, that plays when it's in sight (site.js), or when it's clicked."""
    return (f'<figure><video controls muted loop playsinline preload="none" width="1280" height="720" poster="{up}clips/{name}.webp" '
            f'aria-label="{html.escape(says)}"><source src="{up}clips/{name}.mp4" type="video/mp4"></video></figure>')


def page(title: str, description: str, nav: str, body: str, path: str, side: str = "", scripts: str = "") -> str:
    """A whole page, with the side column. `path`: where it is on the site."""
    up = "../" * path.count("/")
    if path == "404.html":                                  # (it's shown at whatever address isn't there)
        up = SITE + "/"
    links = "".join(f'<li><a href="{up}{to}"{" aria-current=" + chr(34) + "page" + chr(34) if key == nav else ""}>{label}</a></li>'
                    for key, to, label in NAV)
    full = f"{title} · {NAME}" if nav != "home" else f"{NAME}: read Ancient Greek and Latin"
    address = f"{SITE}/{path}".removesuffix("index.html")
    brand = f'<a class="brand" href="{up}index.html"><img src="{up}img/icon.png" width="26" height="26" alt="">{NAME}</a>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(full)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{address}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{NAME}">
<meta property="og:title" content="{html.escape(title)}"><meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{address}"><meta property="og:image" content="{SITE}/img/share.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}img/icon.png" type="image/png">
<link rel="stylesheet" href="{up}assets/style.css">
<script>{{const r=document.documentElement;let t;try{{t=localStorage.getItem('theme')}}catch{{}}if(t==='dark'||t==='light')r.dataset.theme=t;r.dataset.now=t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}}</script>
<noscript><style>.for-dark{{display:block}}.side{{display:flex!important;height:auto}}#menu{{display:none}}</style></noscript>
</head>
<body>
<a class="skip" href="#main">Skip to the text</a>
<header class="top">{brand}<button type="button" id="menu" aria-expanded="false" aria-controls="side">Menu</button></header>
<aside class="side" id="side">
{brand}
<a class="button primary" href="{up}download.html">Download</a>
<a class="button" href="{up}start.html">First evening</a>
<nav aria-label="The site"><ul class="nav">{links}<li><a href="{REPO}">Source on GitHub</a></li></ul></nav>
{side}
<footer>Free software, GNU GPL 3 or later<br><button type="button" id="theme" hidden>Light theme</button></footer>
</aside>
<main id="main">
{body}
<div class="end"><p>{NAME} · <a href="{up}credits.html">Sources and credits</a> · <a href="{up}about.html#privacy">Privacy</a> · <a href="{up}about.html#contact">Contact</a> · <a href="{REPO}">Source on GitHub</a></p></div>
</main>
<script src="{up}assets/site.js"></script>{scripts}
</body>
</html>
"""


def filled(text: str) -> str:
    """One of website/pages, with what's written between double braces put in."""
    text = re.sub(r"\{\{clip (\w+) \| (.+?)\}\}", lambda m: clip(m[1], m[2]), text)
    return text.replace("{{repo}}", REPO).replace("{{site}}", SITE)


def build(out: str) -> list[str]:
    """Make the site in this folder, afresh. The pages there are."""
    if os.path.isdir(out) and os.listdir(out) and not os.path.exists(os.path.join(out, MADE)):
        raise SystemExit(f"{out} has something else in it: choose an empty folder.")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, MADE), "w", encoding="utf-8") as f:
        f.write("Everything here is made by maintenance/build_site.py, and is deleted when it's run again.\n")
    for folder in ("assets", "img", "clips"):
        shutil.copytree(os.path.join(WEBSITE, folder), os.path.join(out, folder), ignore=shutil.ignore_patterns("lines.json"))
    pages: list[str] = []

    def write(path: str, text: str) -> None:
        os.makedirs(os.path.dirname(os.path.join(out, path)) or out, exist_ok=True)
        with open(os.path.join(out, path), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if path.endswith(".html"):
            pages.append(path)

    for name in sorted(os.listdir(os.path.join(WEBSITE, "pages"))):
        first, _, body = read("website", "pages", name).partition("\n")
        said = re.fullmatch(r"<!-- title: (.+?) \| nav: ?(\w*) \| description: (.+?) -->", first)
        if said is None:
            raise SystemExit(f"website/pages/{name} has to begin with its title, its place in the menu and what it's about.")
        lines = read("website", "assets", "lines.json").replace("</", "<\\/")
        scripts = f'\n<script type="application/json" id="lines">{lines}</script>\n<script src="assets/reader.js"></script>' \
            if 'id="reader"' in body else ""
        write(name, page(said[1], said[3], said[2], filled(body), name, scripts=scripts))

    first, its = chapters()
    anchors = {slug(c.title): c.name for c in its} | {slug(b.text): c.name for c in its for b in c.blocks if b.kind == "head"}
    in_order = [c for _, cs in grouped(its) for c in cs]
    for n, c in enumerate(in_order):
        make = Pages(anchors, "../", c.name)
        more = [f'<a class="button" href="{o.name}">{sign}</a>' for o, sign in (
            (in_order[n - 1] if n else None, f"← {html.escape(shown(in_order[n - 1].title))}"),
            (in_order[n + 1] if n + 1 < len(in_order) else None, f"{html.escape(shown(in_order[n + 1].title))} →" if n + 1 < len(in_order) else ""))
            if o is not None]
        about = " ".join(next((b.text for b in c.blocks if b.kind == "para"), "").split())
        write(f"manual/{c.name}", page(shown(c.title), about[:155], "manual", f'<h1 id="{slug(c.title)}">{html.escape(shown(c.title))}</h1>\n'
              + make.body(c.blocks, 2) + f'\n<div class="next">{"".join(more)}</div>', f"manual/{c.name}", tree(its, c.name)))
    index = Pages(anchors, "../", "index.html")
    groups = "".join(f"<section><h2>{html.escape(g)}</h2><ul>" + "".join(
        f'<li><a href="{c.name}">{html.escape(shown(c.title))}</a></li>' for c in cs) + "</ul></section>" for g, cs in grouped(its))
    write("manual/index.html", page("Manual", "Everything the program does, page by page, with a search.", "manual", f"""<h1>Manual</h1>
<p class="lead">Everything the program does, page by page. If you've just installed it, begin with <a href="../start.html">First evening with Scriptorium</a>.</p>
<p><label for="find">Search the manual</label><br><input class="find" id="find" type="search" autocomplete="off" data-index="../assets/manual.json"></p>
<ul class="found" id="found" aria-live="polite"></ul>
<div id="chapters"><div class="chapters">{groups}</div>
{index.body([b for b in first if "README" not in b.text])}</div>""", "manual/index.html", tree(its)))
    write("assets/manual.json", json.dumps(searchable(in_order), ensure_ascii=False, separators=(",", ":")))

    plain = Pages(anchors)
    for path, file, nav, description in (
            ("start.html", ("docs", "start.md"), "", "From the download to your first page of Greek or Latin, step by step."),
            ("credits.html", ("CREDITS.md",), "about", "Who made the texts, dictionaries, models and tools, and under which licenses.")):
        blocks = parse(read(*file))
        title = next(b.text for b in blocks if b.kind == "head")
        body = plain.body([b for b in blocks if not (b.kind == "head" and b.level == 1)])
        write(path, page(title, description, nav, f"<h1>{html.escape(title)}</h1>\n{body}", path))

    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
        f"<url><loc>{SITE}/{p.removesuffix('index.html')}</loc></url>\n" for p in sorted(pages) if p != "404.html") + "</urlset>\n")
    return pages


def searchable(all_chapters: list[Chapter]) -> list[dict[str, str]]:
    """What the manual's search goes through: each section's heading (t), chapter (c), address (u) and words (x)."""
    out: list[dict[str, str]] = []
    for c in all_chapters:
        out.append({"t": shown(c.title), "c": "", "u": c.name, "x": ""})
        for b in c.blocks:
            if b.kind == "head":
                out.append({"t": b.text, "c": shown(c.title), "u": f"{c.name}#{slug(b.text)}", "x": ""})
            else:
                said = " ".join([b.text, *("".join(r.text for r in cell) for row in b.rows for cell in row)])
                out[-1]["x"] = " ".join((out[-1]["x"] + " " + said).split())
    return out


if __name__ == "__main__":
    where = sys.argv[1] if len(sys.argv) > 1 else os.path.join(WEBSITE, "_site")
    print(f"{len(build(where))} pages in {where}")
