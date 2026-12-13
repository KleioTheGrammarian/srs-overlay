"""Build the code reference: docs/api, a web page for every module, from the code's own docstrings.

    python -m pip install pdoc==16.*
    python -m maintenance.build_docs
    start docs/api/index.html

Only this needs pdoc; the app doesn't. pdoc imports every module to read it, so it has to run on Windows.
The pages are made from the code each time and git leaves them out: change the docstrings, not the pages.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "api"
LONGEST = 200           # characters of a constant's value shown: some are tables of thousands of words
ITEM = re.compile(r"\s*([-*]|\d+\.)\s")


def markdown(text: str) -> str:
    """A docstring as pdoc wants it. Ours are plain text, where an indented block is lined up by hand: those
    are kept as they are, and what Markdown would take for HTML or a link's address is kept as text."""
    out: list[str] = []
    block = item = False
    for line in text.split("\n"):
        if not line.strip():
            out.append("")
            continue
        if ITEM.match(line):
            item = True
        elif not line.startswith(" "):
            item = False
        was, block = block, line.startswith(" ") and not item
        if block != was and out and out[-1]:
            out.append("")
        out.append("    " + line if block else plain(line))
    return "\n".join(out)


def plain(line: str) -> str:
    parts = line.split("`")                     # every other one is code, in backticks
    parts[::2] = [p.replace("&", "&amp;").replace("<", "&lt;") for p in parts[::2]]
    return re.sub(r"^(\s*)\[(?=.*\]:)", r"\1\\[", "`".join(parts))


def shown(value: str, folders: dict[str, str]) -> str:
    """A value as the pages show it: without the folders of the computer this runs on, and cut if it's long."""
    for folder, name in folders.items():
        for path in (folder, folder.replace("\\", "\\\\")):
            value = value.replace(path, name)
    return value if len(value) <= LONGEST else value[:LONGEST] + " …"


def tidy(doc, folders: dict[str, str]) -> None:
    doc.docstring = markdown(doc.docstring)
    if doc.kind == "variable":
        doc.default_value_str = shown(doc.default_value_str, folders)
    if doc.kind == "function":
        doc.signature = doc.signature.replace(parameters=[
            p.replace(default=shown(p.default, folders)) if isinstance(p.default, str) else p
            for p in doc.signature.parameters.values()])
    if doc.kind in ("module", "class"):
        for member in doc.members.values():
            # (modules are gone through on their own, and pdoc leaves out what's private)
            if member.kind != "module" and (member.name == "__init__" or not member.name.startswith("_")):
                tidy(member, folders)


def build(out: Path, scratch: str) -> int:
    # importing the app must not touch anyone's own cards
    os.environ.update(SCRIPTORIUM_DATA=scratch, APPDATA=scratch, LOCALAPPDATA=scratch)
    import pdoc
    import pdoc.doc
    import pdoc.extract
    import pdoc.render
    from scriptorium.version import VERSION

    folders = {scratch: "<data>", str(ROOT): "<project>", str(Path.home()): "~"}
    modules = {name: pdoc.doc.Module.from_name(name) for name in pdoc.extract.walk_specs(["scriptorium"])}
    for module in modules.values():
        tidy(module, folders)
    # the front page: what's in each folder, and where to look for what
    modules["scriptorium"].docstring += "\n\n" + (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")

    pdoc.render.configure(docformat="markdown", footer_text=f"Scriptorium {VERSION}")
    if out.exists():
        shutil.rmtree(out)
    for name, module in modules.items():
        page = out / (name.replace(".", "/") + ".html")
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(pdoc.render.html_module(module, modules), encoding="utf-8")
    (out / "index.html").write_text(pdoc.render.html_index(modules), encoding="utf-8")
    (out / "search.js").write_text(pdoc.render.search_index(modules), encoding="utf-8")
    return len(modules)


def main() -> int:
    try:
        import pdoc     # noqa: F401
    except ImportError:
        print("This needs pdoc:  python -m pip install pdoc==16.*")
        return 1
    with tempfile.TemporaryDirectory() as scratch:
        pages = build(OUT, scratch)
    print(f"{pages} pages: {OUT / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
