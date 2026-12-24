"""Opening two texts beside each other, each at its place: a Latin one and the Greek it goes back to
(texts/greek_and_latin.py)."""
from __future__ import annotations

from scriptorium.texts.greek_and_latin import Model
from scriptorium.ui.dialogs import within_screen


def go_to(reader, cite: str) -> bool:
    """Turn a reader to a line or section, as its Go to line box would. False if the text has no such number."""
    found = reader.line_box.numbering.find(cite) if cite else None
    if found is None:
        return False
    reader.line_box.go(found[0])
    return True


def side_by_side(top, left: int, width: int, height: int):
    """Put a window in one half of the screen."""
    if top.state() == "zoomed":
        top.state("normal")
    least = top.minsize()
    top.geometry(f"{max(width, least[0])}x{max(height, least[1])}+{left}+0")


def open_model(app, model: Model, parent, on_done=None) -> list:
    """Open both readers, the Latin one at the left; or the window that imports what isn't in the library yet. Gives the
    readers."""
    have = {w["urn"] for w in app.library.works()}
    missing = [x for x in (model.latin, model.greek) if x not in have]
    if missing:
        from scriptorium.ui.import_dialog import ImportDialog
        ImportDialog(app, parent, on_done=on_done, urns=missing)
        return []
    readers = []
    width, height = app.root.winfo_screenwidth(), app.root.winfo_screenheight()
    width, height = within_screen(app.root, width, height)
    for n, lang in enumerate(("la", "grc")):
        urn, place = model.side(lang)
        reader = app.open_reader(urn)
        side_by_side(reader.top, n * (app.root.winfo_screenwidth() // 2), width // 2, height)
        if place:
            reader.top.update_idletasks()
            go_to(reader, place[0])
        readers.append(reader)
    return readers
