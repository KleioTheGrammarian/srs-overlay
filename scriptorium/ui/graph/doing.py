"""What the graph's working nodes have the window do (notebook/nodes/working.py: Did.act): open the pre-read window with their
words, review their cards, copy, save or print what they've put together."""
from __future__ import annotations

import os
from tkinter import filedialog
from typing import TYPE_CHECKING

from scriptorium.core.vocab import ToLearn
from scriptorium.lang.languages import LANG_NAMES
from scriptorium.notebook import export
from scriptorium.notebook.files import FORBIDDEN, IN_LINKS, NameProblem, clean_name, parent, title
from scriptorium.notebook.nodes.base import Part
from scriptorium.texts import quote_export
from scriptorium.texts.quotes import Quote
from scriptorium.ui.reader_dialogs import Offer, PreReadDialog
from scriptorium.ui.reading_sheet import open_sheet, sheet_of

if TYPE_CHECKING:
    from scriptorium.ui.graph.sources import Sources


class Doing:
    """For the graph of a Sources."""

    def __init__(self, sources: Sources):
        self.sources, self.pane, self.app, self.mgr = sources, sources.pane, sources.app, sources.mgr

    def do(self, what: str, *its):
        """Do one of the things below."""
        getattr(self, what)(*its)

    def _wrong(self, e: OSError):
        self.pane.notes.say(f"It couldn't be saved there: {e.strerror or e}", wrong=True)

    def scripts(self):
        """A script that came from somebody else may run now."""
        self.pane.things_changed()

    def script(self, name: str):
        """Open a script where it's written."""
        self.pane.notes.open_script(name)

    def cards(self, words: ToLearn):
        """Offer cards for these words."""
        name = title(self.pane.path)
        offer = Offer(f"{LANG_NAMES[words.lang]} words on “{name}”", "what’s connected", words,
                      f"Graphs::{name.replace('::', ' ')}")
        PreReadDialog(self.app, self.mgr.top, lambda _: offer, on_done=self.pane.things_changed, page=True)

    def review(self, ids: list[int], practise: bool):
        """Have these cards come up, one after another. With `practise`, answering them doesn't change when they're due."""
        if self.app.overlay.visible:
            self.pane.notes.say("Some cards are up already. Finish those first.")
            return
        cards = [c for c in map(self.app.store.get, ids) if c is not None]
        if practise:
            for c in cards:
                c.practice = True
        if cards:
            typing = self.app.store.setting("type_answers") == "1"
            self.app.overlay.present(cards, engage=True, typing=typing)

    def copy(self, text: str):
        """Put a text on the clipboard."""
        self.pane.desk.copy(text)
        self.pane.notes.say("Copied.")

    def quotes(self, quotes: list[Quote]):
        """Save quotes with the editions they're from, as the Saved Quotes tab does."""
        kinds = [(name, f"*{ending}") for ending, (name, _) in quote_export.FORMATS.items()]
        path = filedialog.asksaveasfilename(parent=self.mgr.top, title="Save the quotes", initialfile="Quotes.html",
                                            defaultextension=".html", filetypes=kinds)
        if not path:
            return
        editions = {w["urn"]: w["edition"] or "" for w in self.app.library.works()}
        ending = os.path.splitext(path)[1].lower()
        try:
            quote_export.write(path, [("", quotes)], quote_export.sources(quotes, editions.get),
                               ending if ending in quote_export.FORMATS else ".html")
        except OSError as e:
            self._wrong(e)
            return
        self.pane.notes.say(f"Saved in {os.path.basename(path)}.")

    def save(self, name: str, markdown: str):
        """Save a document: as a page that Word opens, or as Markdown."""
        path = filedialog.asksaveasfilename(parent=self.mgr.top, title="Save the outline", defaultextension=".html",
                                            initialfile=f"{_file_name(name)}.html",
                                            filetypes=[("For Word, or a browser", "*.html"), ("Markdown", "*.md")])
        if not path:
            return
        plain = path.lower().endswith(".md")
        text = markdown if plain else export.as_html(name, markdown, lambda target: self.pane.desk.picture_path(target,
                                                                                                             self.pane.path))
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            self._wrong(e)
            return
        word = "" if plain else " Word opens it, and can save it as its own."
        self.pane.notes.say(f"Saved in {os.path.basename(path)}.{word}")

    def note(self, name: str, markdown: str):
        """Make a note of a document, beside the graph."""
        path = self.pane.notes.new_file(parent(self.pane.path), _file_name(name), markdown)
        if path:
            self.pane.notes.say(f"“{title(path)}” is among your notes now.", ("Open it", lambda: self.pane.notes.open(path)))

    def sheet(self, parts: list[Part], which: str):
        """Open passages as a sheet to print, in the browser."""
        try:
            open_sheet(sheet_of(self.app, parts, which))
        except OSError as e:
            self.pane.notes.say(f"The sheet couldn't be opened: {e.strerror or e}", wrong=True)
            return
        self.pane.notes.say("The sheet is open in your browser. Print it there, or save it as a PDF.")


def _file_name(name: str) -> str:
    """A title as the name of a file."""
    try:
        return clean_name("".join(" " if c in FORBIDDEN + IN_LINKS or ord(c) < 32 else c for c in name)[:100])
    except NameProblem:
        return "Outline"


