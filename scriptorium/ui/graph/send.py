"""Send to graph: what's in the menus of the reader, the Library and the other pages to put something on a graph
(notebook/nodes).

It goes to the graph that was used last, or another chosen in the menu, and a line at the bottom of the window says so,
with a way there."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from scriptorium.notebook.files import title
from scriptorium.ui.theme import ACCENT_HI, F_SMALL, F_SMALL_BOLD, LINE, SURFACE, TEXT, Clickable, FlatButton, menu

if TYPE_CHECKING:
    from scriptorium.ui.notes_page import NotesPage

MOST = 14                                               # graphs in the menu
STAYS = 7000                                            # thousandths of a second that the line at the bottom stays
LABEL = "Send to graph"
Thing = "dict | Callable[[], dict | None]"              # what a node of it is of, or what gives that when it's sent


def notes_page(app) -> NotesPage | None:
    """The Notes page, or None if there isn't one: the main window hasn't been opened yet."""
    mgr = getattr(app, "manager", None)
    return getattr(mgr, "pages", {}).get("notes") if mgr is not None else None


def add_send(m, app, its: Thing | Sequence[tuple[str, Thing]], near: tk.Misc):
    """Put Send to graph in a menu: for one thing, with the graphs to choose from; or for several, each (what the menu
    calls it, the thing), which go to the graph that's ticked. `near` is in the window that it's sent from."""
    page = notes_page(app)
    if page is None or not its:
        return
    graphs = page.graphs_by_use()

    def send(of: Thing, path: str):
        of = of() if callable(of) else of
        if of:
            say(near, app, *page.send(of, path))
    sub = menu(m)
    if isinstance(its, (list, tuple)):
        target = graphs[0] if graphs else ""
        for name, of in its:
            sub.add_command(label=name, command=lambda of=of: send(of, target))
        sub.add_separator()
        where = menu(sub)
        for path in graphs[:MOST]:
            where.add_command(label=("✓ " if path == target else "    ") + title(path),
                              command=lambda path=path: page.send_to(path))
        where.add_command(label="A new graph" if graphs else "✓ A new graph", command=lambda: page.send_to(""))
        sub.add_cascade(label="To which graph", menu=where)
    else:
        for path in graphs[:MOST]:
            sub.add_command(label=title(path), command=lambda path=path: send(its, path))
        if graphs:
            sub.add_separator()
        sub.add_command(label="A new graph", command=lambda: send(its, ""))
    m.add_cascade(label=LABEL, menu=sub)


def send_button(parent, app, its: Callable[[], Thing | Sequence[tuple[str, Thing]] | None], **look) -> FlatButton:
    """A button that opens the menu of Send to graph for what's showing just now."""
    def open_menu():
        now = its()
        if now:
            m = menu(btn)
            add_send(m, app, now, btn)
            inner = m.nametowidget(m.entrycget(0, "menu")) if m.index("end") is not None else None
            if inner is not None:                       # (there's nothing else in it: its own menu is what's wanted)
                inner.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
    btn = FlatButton(parent, LABEL, open_menu, kind="ghost", **look)
    return btn


def say(near: tk.Misc, app, said: str, path: str = ""):
    """Say at the bottom of a window that something has gone to a graph, for a few seconds, with a way there."""
    top = near.winfo_toplevel()
    for w in top.winfo_children():
        if getattr(w, "says_sent", False):
            w.destroy()
    s = app.scale
    f = tk.Frame(top, bg=SURFACE, padx=int(14 * s), pady=int(8 * s), highlightthickness=1, highlightbackground=LINE)
    f.says_sent = True
    tk.Label(f, text=said, bg=SURFACE, fg=TEXT, font=F_SMALL, justify="left", wraplength=int(420 * s)).pack(side="left")
    if path:
        go = Clickable(f, text="Go there", bg=SURFACE, fg=ACCENT_HI, font=F_SMALL_BOLD, cursor="hand2")
        go.pack(side="left", padx=(int(12 * s), 0))
        go.bind("<ButtonRelease-1>", lambda e: (f.destroy(), show(app, path)))
    f.place(relx=.5, rely=1.0, y=-int(22 * s), anchor="s")
    f.lift()
    f.after(STAYS, f.destroy)


def show(app, path: str):
    """Go to a graph, in the main window."""
    app.open_manager()
    app.manager.show_page("notes")
    app.manager.pages["notes"].open(path)


# ---------------------------------------------------------------- what a word can be sent as

def of_headword(app, word: str) -> list[tuple[str, dict]]:
    """What there is of a headword among others: its principal parts, its family, who uses it, and words of like meaning."""
    from scriptorium.lang.languages import lang_of
    from scriptorium.notebook.nodes import KINDS, Things
    from scriptorium.texts.families import families
    if word[:1].isupper():
        return []
    out, parts = [], KINDS["parts"].shown(Things(app), KINDS["parts"].of(word))
    if parts is not None:
        out.append(("Its principal parts", KINDS["parts"].of(word)))
    if families(lang_of(word)).of(word):
        out.append(("Its family", KINDS["family"].of(word)))
    return [*out, ("Its profile", KINDS["profile"].of(word))]


def of_word(app, info: dict, urn: str) -> list[tuple[str, dict]]:
    """What there is to send of a word (TextWords.token_info() says what's known of it) of a text: [(what the menu calls
    it, what a node of it is of)]. With no text, only what's of the word itself."""
    from scriptorium.lang.languages import lang_of
    from scriptorium.notebook.nodes import KINDS
    out, lemma, form = [], info["lemma"] or "", info["form"]
    if urn and app.library.work(urn) is not None:
        out.append(("The word in its line", KINDS["word"].of(urn, info["seq"], info["start"], form)))
    if lemma:
        lang = lang_of(lemma)
        part = app.lexicon.part(lang)
        for name in (part.SMALL, part.BIG):
            entry = next((e for e in part.entries(lemma, name)), None)
            if entry is not None:
                out.append((f"Its entry in {part.DICTS[name]}", KINDS["entry"].of(entry)))
        if part.gloss(lemma):
            out.append(("Its meaning", KINDS["meaning"].of(lemma)))
        if info.get("kind") == "word" and app.forms.available(lang) and app.forms.letters(lang, lemma):
            out.append(("Its forms", KINDS["forms"].of(lang, lemma, info["pos"], form)))
        out += of_headword(app, lemma)
        if lemma[:1].isupper():
            out.append(("Who or what it is", KINDS["name"].of(lemma, form, urn)))
    ids = app.vocab.cards.get(info.get("unit"), []) if info.get("unit") else []
    card = app.store.get(ids[0]) if ids else None
    if card is not None:
        out.append(("Its card", KINDS["card"].of(card)))
    return out
