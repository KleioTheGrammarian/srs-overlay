"""A note, or an outline of a graph, as a page of its own that Word opens, or a browser."""
from __future__ import annotations

import html
from collections.abc import Callable, Iterable
from pathlib import Path

from scriptorium.notebook.markdown import BOLD, BULLET, CODE, DONE, ITALIC, MARKED, STRUCK, TODO, Block, Run, parse

STYLE = """body { font-family: "Times New Roman", serif; font-size: 12pt; line-height: 150%; }
body { max-width: 42em; margin: 2em auto; }
blockquote { margin: 1em 2em; }
h1, h2, h3, h4, h5, h6 { line-height: 120%; margin: 1.2em 0 .4em; }
table { border-collapse: collapse; } td, th { border: 1px solid #999; padding: .2em .6em; text-align: left; }
p { margin: 0 0 .8em; } p.on { margin-left: 2em; } mark { background: #fff2a8; } img { max-width: 100%; }"""
TAGS = ((BOLD, "b"), (ITALIC, "i"), (STRUCK, "s"), (MARKED, "mark"), (CODE, "code"))


def as_html(title: str, markdown: str, picture: Callable[[str], str | None] = lambda target: None) -> str:
    """The whole page. `picture` says which file a picture is, by what the note calls it."""
    body = "\n".join(_blocks(parse(markdown), picture))
    return (f"<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title>\n"
            f"<style>{STYLE}</style></head>\n<body>\n{body}\n</body></html>\n")


def _blocks(blocks: Iterable[Block], picture) -> Iterable[str]:
    quoted = 0
    for b in blocks:
        while quoted < b.quote:
            quoted += 1
            yield "<blockquote>"
        while quoted > b.quote:
            quoted -= 1
            yield "</blockquote>"
        words = "".join(_run(r, picture) for r in b.runs)
        if b.kind == "head":
            n = min(6, max(1, b.level))
            yield f"<h{n}>{words}</h{n}>"
        elif b.kind == "rule":
            yield "<hr>"
        elif b.kind == "code":
            yield f"<pre>{html.escape(b.text)}</pre>"
        elif b.kind == "table":
            yield "<table>"
            for n, row in enumerate(b.rows):
                tag = "th" if n == 0 else "td"
                cells = ("".join(_run(r, picture) for r in cell) for cell in row)
                yield "<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>"
            yield "</table>"
        elif b.kind == "foot":
            yield f"<p>[{html.escape(b.label)}] {words}</p>"
        elif b.kind != "front":
            mark = {BULLET: "•", TODO: "☐", DONE: "☑"}.get(b.mark, html.escape(b.mark))
            far = f' class="on" style="margin-left: {2 * b.depth}em"' if b.depth else ""
            yield f"<p{far}>{mark + ' ' if mark else ''}{words}</p>"
    yield from ["</blockquote>"] * quoted


def _run(r: Run, picture) -> str:
    if r.link is not None and r.link.kind == "image":
        path = picture(r.link.target) if "://" not in r.link.target else None
        return f'<img src="{html.escape(Path(path).as_uri())}" alt="">' if path else html.escape(r.text)
    words = html.escape(r.text).replace("\n", "<br>")
    for style, tag in TAGS:
        if style in r.style:
            words = f"<{tag}>{words}</{tag}>"
    if r.link is not None and r.link.kind == "web" and r.link.target.lower().startswith(("http://", "https://", "mailto:")):
        words = f'<a href="{html.escape(r.link.target)}">{words}</a>'
    return words
