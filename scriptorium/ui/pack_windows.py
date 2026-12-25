"""Class packs (core/pack.py): the window that makes one, and the one that shows what's in a file and asks before anything of
it is added."""
from __future__ import annotations

import json
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox

from scriptorium.core import pack
from scriptorium.core.pack import ENDING, BadPack, Brought, Chosen, Pack
from scriptorium.core.store import deck_order
from scriptorium.lang.languages import LANG_NAMES, lang_of_urn
from scriptorium.notebook import graph, packing
from scriptorium.notebook.files import Notebook, inside, is_graph, parent, title
from scriptorium.texts import own
from scriptorium.texts.reading_sets import MySets
from scriptorium.ui.dialogs import bring_forward, place_center, style_window, within_screen
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.theme import (BG, F_SMALL, F_UI, MUTED, TEXT, TEXT_DIM, FlatButton, entry, text_box, ui_font, ui_semibold)
from scriptorium.ui.tick_tree import Row, TickTree

TITLE = "Class pack"
FILES = [("Class packs", f"*{ENDING}"), ("All files", "*.*")]
SECTIONS = {"deck": "Decks", "paper": "Your notes and graphs", "text": "Texts", "note": "Your highlights and their notes",
            "set": "Your reading sets"}
LISTED = 8                      # how many of a kind the window names, before "and 12 more"


def things(n: int, one: str, more: str = "") -> str:
    """"1 card", "1,200 cards"."""
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def notebook(app) -> Notebook:
    """Your notes and graphs."""
    return Notebook(os.path.join(app.dir, "notes"))


def name_of(work: dict) -> str:
    """"Homer, Iliad"."""
    return ", ".join(filter(None, (work["author"] or work["author_grc"], work["title"] or work["title_grc"]))) or work["urn"]


class MakePack:
    """Choose what goes in, and save it. What you chose is remembered for the next time."""

    def __init__(self, app, parent):
        self.app, self.book = app, notebook(app)
        self._on_it: dict[str, list[str]] = {}          # {a note or graph: the notes that are on it}
        s = self.s = app.scale
        try:
            last = json.loads(app.store.setting("pack_last") or "{}")
        except ValueError:
            last = {}
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title("Make a class pack")
        top.columnconfigure(1, weight=1)
        top.rowconfigure(5, weight=1)
        top.minsize(int(520 * s), int(540 * s))
        tk.Label(top, text="Make a class pack", bg=BG, fg=TEXT, font=ui_semibold(15), anchor="w"
                 ).grid(row=0, column=0, columnspan=2, sticky="ew")
        wrapped(top, "One file to hand to your students, who open it in Scriptorium. Your answers, when your cards come back, "
                "your hints and what you've read are never in it. A note or a graph goes in as you wrote it.",
                fg=TEXT_DIM, font=F_UI).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(2 * s), int(12 * s)))
        self.fields = {}
        for i, (key, label) in enumerate((("name", "Name"), ("by", "Made by")), 2):
            tk.Label(top, text=label, bg=BG, fg=TEXT, font=F_UI).grid(row=i, column=0, sticky="w", padx=(0, int(14 * s)))
            box = self.fields[key] = entry(top)
            box.insert(0, last.get(key, ""))
            box.grid(row=i, column=1, sticky="ew", ipady=3, pady=(0, int(6 * s)))
        self.fields["name"].bind("<KeyRelease>", lambda e: self.show())
        tk.Label(top, text="About it", bg=BG, fg=TEXT, font=F_UI).grid(row=4, column=0, sticky="nw", padx=(0, int(14 * s)))
        self.about = text_box(top, 2)
        self.about.insert("1.0", last.get("about", ""))
        self.about.grid(row=4, column=1, sticky="ew", pady=(0, int(12 * s)))
        self.tree = TickTree(top, s, self.show)
        self.tree.grid(row=5, column=0, columnspan=2, sticky="nsew")
        self.said = wrapped(top, "", fg=TEXT_DIM, font=F_UI)
        self.said.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(int(12 * s), 0))
        wrapped(top, "Texts from the collections aren't in the file: each student's Scriptorium downloads them. A text of your "
                "own goes in whole, so make sure that you may pass it on.", fg=MUTED, font=F_SMALL
                ).grid(row=7, column=0, columnspan=2, sticky="ew", pady=(int(4 * s), int(12 * s)))
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=8, column=0, columnspan=2, sticky="ew")
        FlatButton(foot, "Save the pack…", self.save, kind="primary").pack(side="right")
        FlatButton(foot, "Cancel", self.close, kind="ghost").pack(side="right", padx=(0, int(8 * s)))
        top.bind("<Escape>", lambda e: self.close())
        rows = self.rows()
        on = {f"{kind}:{x}" for kind in SECTIONS for x in last.get(kind, ())}
        self.tree.fill(rows, on, [f"{kind}:" for kind in SECTIONS if kind != "deck"] + ["deck:"])
        self.show()
        place_center(top, *within_screen(top, int(640 * s), int(740 * s)), parent)
        style_window(top)
        bring_forward(top, self.fields["name"])

    def rows(self) -> list[Row]:
        """What there is to choose from."""
        store, out = self.app.store, []
        counts = {deck: total for deck, (_, _, total, _) in store.deck_counts(0).items()}
        out.append(Row("deck:", "", SECTIONS["deck"], real=False))
        nodes = {"::".join(deck.split("::")[:i + 1]) for deck in counts for i in range(deck.count("::") + 1)}
        for node in sorted(nodes, key=deck_order):
            up, _, name = node.rpartition("::")
            n = sum(c for deck, c in counts.items() if deck == node or deck.startswith(node + "::"))
            out.append(Row(f"deck:{node}", f"deck:{up}", name, f"{n:,}", node in counts))
        its = self.book.walk()
        if any(not e.folder for e in its):
            out.append(Row("paper:", "", SECTIONS["paper"], real=False))
            full = {e.path for e in its if not e.folder}
            out += [Row(f"paper:{e.path}", f"paper:{parent(e.path)}", e.name, "graph" if e.graph else "", not e.folder)
                    for e in its if not e.folder or any(inside(p, e.path) for p in full)]
        works = sorted(self.app.library.works(), key=lambda w: name_of(w).casefold())
        here = {w["urn"]: name_of(w) for w in works}
        if works:
            out.append(Row("text:", "", SECTIONS["text"], real=False))
            out += [Row(f"text:{u}", "text:", name, "your own" if own.is_own(u) else "") for u, name in here.items()]
        noted = store.q("SELECT urn, author, title, author_grc, title_grc, COUNT(*) AS n FROM notes GROUP BY urn").fetchall()
        if noted:
            out.append(Row("note:", "", SECTIONS["note"], real=False))
            named = sorted((here.get(r["urn"]) or name_of(r), r["urn"], r["n"]) for r in noted)
            out += [Row(f"note:{u}", "note:", name, f"{n:,}") for name, u, n in named]
        sets = MySets(store).all()
        if sets:
            out.append(Row("set:", "", SECTIONS["set"], real=False))
            out += [Row(f"set:{x.id}", "set:", x.name, things(len(x.urns()), "text")) for x in sets]
        self.cards, self.noted, self.sets = counts, {r["urn"]: r["n"] for r in noted}, {x.id: x for x in sets}
        return out

    def ticked(self, kind: str) -> list[str]:
        """What's ticked of a kind, by its own name."""
        return sorted(i.partition(":")[2] for i in self.tree.on if i.startswith(f"{kind}:"))

    def chosen(self) -> Chosen:
        """All of it."""
        return Chosen(self.fields["name"].get().strip(), self.fields["by"].get().strip(), self.about.get("1.0", "end").strip(),
                      self.ticked("deck"), self.ticked("text"), self.ticked("note"), self.ticked("set"))

    def show(self):
        """Say what the pack comes to."""
        its = self.chosen()
        texts = {*its.texts, *its.notes, *(u for i in its.sets for u in self.sets[i].urns())}
        mine = sum(own.is_own(u) for u in texts)
        parts = ((sum(self.cards[d] for d in its.decks), "card"), (len(texts) - mine, "text to download", "texts to download"),
                 (mine, "text of your own", "texts of your own"), (len(self.ticked("paper")), "note or graph", "notes and graphs"),
                 (sum(self.noted[u] for u in its.notes), "highlight"), (len(its.sets), "reading set"))
        said = [things(*p) for p in parts if p[0]]
        without = self.without()
        self.said.config(text=(f"In the pack: {', '.join(said)}." if said else "Tick what goes in.") + (
            f" Your graphs show {things(len(without), 'note')} that {'is' if len(without) == 1 else 'are'}n't ticked: "
            f"{', '.join(title(p) for p in without[:3])}{' and others' if len(without) > 3 else ''}." if without else ""))

    def without(self) -> list[str]:
        """The notes that are on a graph that's ticked, and aren't ticked themselves: your students would miss them."""
        ticked, out = set(self.ticked("paper")), {}
        for path in ticked:
            if path not in self._on_it:
                try:
                    its = graph.links(self.book.read(path).text) if is_graph(path) else []
                except OSError:
                    its = []
                self._on_it[path] = [target for target, kind in its if kind == 2 and f"paper:{target}" in self.tree.real]
            out |= dict.fromkeys(p for p in self._on_it[path] if p not in ticked)
        return sorted(out)

    def save(self):
        """Ask where, and write the file."""
        its = self.chosen()
        if not its.name:
            messagebox.showinfo(TITLE, "Give the pack a name first: it's what your students see.", parent=self.top)
            self.fields["name"].focus_set()
            return
        if not self.tree.on:
            messagebox.showinfo(TITLE, "Tick what goes in the pack first.", parent=self.top)
            return
        file = re.sub(r'[\\/:*?"<>|\n]', " ", its.name).strip()[:80] + ENDING
        path = filedialog.asksaveasfilename(parent=self.top, title="Save the class pack", defaultextension=ENDING,
                                            filetypes=FILES, initialfile=file)
        if not path:
            return
        self._remember()
        self.top.config(cursor="watch")
        self.top.update_idletasks()
        try:
            made = pack.gather(self.app.store, self.app.library, its)
            left = packing.gather(self.book, self.ticked("paper"), made)
            pack.save(made, path)
        except OSError as e:
            messagebox.showerror(TITLE, f"It couldn't be saved there: {e.strerror or e}", parent=self.top)
            return
        finally:
            self.top.config(cursor="")
        size = os.path.getsize(path) / 1024
        size = f"{size / 1024:,.1f} MB" if size > 900 else f"{size:,.0f} KB"
        more = f" and {len(left) - 5} more" if len(left) > 5 else ""
        without = ("" if not left else "\n\nThis couldn't go in, as it's too large, or no PNG or JPG picture: "
                   + ", ".join(x.rpartition("/")[2] for x in left[:5]) + more + ".")
        messagebox.showinfo(TITLE, f"Saved {os.path.basename(path)} ({size}).{without}\n\nYour students open it with Settings, "
                            "Class packs, or with + Import above the decks.", parent=self.top)
        self.top.destroy()

    def _remember(self):
        its = self.chosen()
        self.app.store.set_setting("pack_last", json.dumps(
            {"name": its.name, "by": its.by, "about": its.about, **{kind: self.ticked(kind) for kind in SECTIONS}},
            ensure_ascii=False))

    def close(self):
        """Close it, and remember what was chosen."""
        self._remember()
        self.top.destroy()


def open_pack(app, parent, get_texts) -> OpenPack | None:
    """Choose a file, and show what's in it. get_texts: opens the import window with these texts' urns ticked."""
    path = filedialog.askopenfilename(parent=parent, title="Open a class pack", filetypes=FILES)
    if not path:
        return None
    try:
        its = pack.read(path)
    except BadPack as e:
        messagebox.showerror(TITLE, str(e), parent=parent)
        return None
    return OpenPack(app, parent, its, os.path.basename(path), get_texts)


class OpenPack:
    """What's in a pack, and what of it is new to you. Nothing's added till you say so."""

    def __init__(self, app, parent, its: Pack, file: str, get_texts):
        self.app, self.pack, self.get_texts = app, its, get_texts
        s = self.s = app.scale
        found = pack.look(its, app.store, app.library)
        found.papers, found.papers_had = packing.look(its, notebook(app), app.store)
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(22 * s), pady=int(18 * s))
        top.title(TITLE)
        top.transient(parent)
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=1)
        wrapped(top, its.name or file, fg=TEXT, font=ui_semibold(15)).grid(row=0, column=0, sticky="ew")
        wrapped(top, " · ".join(filter(None, (its.by and f"By {its.by}", file))), fg=MUTED, font=F_SMALL
                ).grid(row=1, column=0, sticky="ew", pady=(int(2 * s), int(10 * s)))
        self.body = body = Scroller(top)
        body.grid(row=2, column=0, sticky="nsew")
        if its.about:
            wrapped(body.body, its.about, fg=TEXT_DIM, font=ui_font(10)).pack(fill="x", pady=(0, int(10 * s)))
        for head, lines in self.parts(found):
            wrapped(body.body, head, fg=TEXT, font=ui_semibold(10)).pack(fill="x", pady=(int(6 * s), 0))
            wrapped(body.body, "\n".join(lines), fg=TEXT_DIM, font=ui_font(10)).pack(fill="x")
        self.said = wrapped(top, "It's all added to what you have. Cards come in as new, and your own cards, notes and progress "
                            "stay as they are.", fg=MUTED, font=F_SMALL)
        self.said.grid(row=3, column=0, sticky="ew", pady=(int(12 * s), int(14 * s)))
        self.bar = tk.Frame(top, bg=BG)
        self.bar.grid(row=4, column=0, sticky="ew")
        nothing = found == Brought(cards_had=found.cards_had, notes_had=found.notes_had, to_get=found.to_get,
                                   papers_had=found.papers_had)
        if nothing and not found.to_get:
            self.said.config(text="You have everything in it already.")
            self._buttons(("Close", top.destroy, "primary"))
        else:
            self._buttons(("Not now", top.destroy, "ghost"), ("Add it", self.add, "primary"))
        top.bind("<Escape>", lambda e: top.destroy())
        place_center(top, *within_screen(top, int(560 * s), int(480 * s)), parent)
        style_window(top)
        bring_forward(top)
        top.after(50, self._fit)                # (once its lines are as long as the window is wide)

    def _fit(self):
        """Make it as high as what's in it, if there's room."""
        top, view = self.top, self.body.view
        if top.winfo_exists():
            high = top.winfo_height() - view.winfo_height() + self.body.body.winfo_reqheight()
            w, h = within_screen(top, top.winfo_width(), max(int(300 * self.s), min(high, int(720 * self.s))))
            y = max(0, min(top.winfo_y(), top.winfo_screenheight() - h - int(80 * self.s)))
            top.geometry(f"{w}x{h}+{top.winfo_x()}+{y}")

    def parts(self, found: Brought) -> list[tuple[str, list[str]]]:
        """What there is: [(a heading, what's under it)]."""
        its, out = self.pack, []

        def some(lines: list[str]) -> list[str]:
            return lines if len(lines) <= LISTED + 1 else [*lines[:LISTED], f"and {len(lines) - LISTED:,} more"]

        def had(new: int) -> str:
            return f" ({new:,} of them new to you)" if new else " (you have them all)"

        if its.cards:
            decks = its.decks()
            out.append((f"{things(len(its.cards), 'card')}{had(found.cards) if found.cards_had else ''}",
                        some([f"{d.replace('::', ' › ')}: {decks[d]:,}" for d in sorted(decks, key=deck_order)])))
        if its.papers:
            n = sum(p.path.lower().endswith(".canvas") for p in its.papers)
            both = " and ".join(things(*x) for x in ((len(its.papers) - n, "note"), (n, "graph")) if x[0])
            out.append((f"{both}, for the folder “{packing.folder_of(its)}” on the Notes page"
                        f"{had(found.papers) if found.papers_had else ''}", some([title(p.path) for p in its.papers])))
        if its.scripts:
            out.append((f"{things(len(its.scripts), 'script')} for the graphs", [
                *some(list(its.scripts)), "They don't run until you say so, on their nodes or on the Scripting tab."]))
        names, mine = pack.names_of(its), {t.urn for t in its.own}
        def there(new: int, n: int) -> str:
            return "" if new else " (you have it)" if n == 1 else " (you have them all)"

        if mine:
            out.append((f"{things(len(mine), 'text')}, in the pack itself{there(found.own, len(mine))}",
                        some(sorted(names[u] for u in mine))))
        if its.texts:
            out.append((f"{things(len(its.texts), 'text')} from the collections", some(sorted(
                names[t["urn"]] + ("" if t["urn"] in found.to_get else " (you have it)") for t in its.texts))))
        if its.notes:
            count: dict[str, int] = {}
            for n in its.notes:
                count[n["urn"]] = count.get(n["urn"], 0) + 1
            out.append((f"{things(len(its.notes), 'highlight')} in texts"
                        f"{had(found.notes) if found.notes_had else ''}",
                        some(sorted(f"{names.get(u, u)}: {n:,}" for u, n in count.items()))))
        if its.sets:
            out.append((f"{things(len(its.sets), 'reading set')}{there(found.sets, len(its.sets))}",
                        some([x.name for x in its.sets])))
        langs = {lang_of_urn(u) for u in names} - set(self.app.store.languages())
        if langs:
            its_name = " and ".join(sorted(LANG_NAMES[x] for x in langs))
            out.append((f"Some of its texts are in {its_name}",
                        [f"Tick {its_name} in Settings, under General, to see them."]))
        return out

    def _buttons(self, *those: tuple):
        for w in self.bar.winfo_children():
            w.destroy()
        for i, (label, command, kind) in enumerate(reversed(those)):
            FlatButton(self.bar, label, command, kind=kind).pack(side="right", padx=(0, int(8 * self.s) if i else 0))

    def add(self):
        """Add it, and say what came of it."""
        app = self.app
        try:
            papers = packing.bring_in(self.pack, notebook(app), app.store)
        except OSError as e:
            messagebox.showerror(TITLE, f"Its notes couldn't be written: {e.strerror or e}. Nothing else was added.",
                                 parent=self.top)
            return
        got = pack.bring_in(self.pack, app.store, app.library)
        page = app.manager.pages.get("notes") if getattr(app, "manager", None) is not None else None
        if papers and page is not None:
            page.came([])
        app.cutouts.read_again()
        app.changed()
        app.notes_changed()
        app.cutouts_changed()
        app.reading_changed()
        said = [things(n, *what) for n, *what in ((got.cards, "card"), (len(papers), "note or graph", "notes and graphs"),
                                                  (got.notes, "highlight"), (got.own, "text"),
                                                  (got.sets, "reading set")) if n]
        text = f"Added {', '.join(said)}." if said else "You had all of it already."
        if papers:
            text += f" The notes are in the folder “{packing.folder_of(self.pack)}” on the Notes page."
        if got.sets:
            text += " Reading sets are in the Library, under Recommended."
        if got.to_get:
            n = len(got.to_get)
            text += (f" {things(n, 'text')} {'has' if n == 1 else 'have'} to be imported now, and then the highlights in "
                     f"{'it' if n == 1 else 'them'} find their places.")
            self._buttons(("Later", self.top.destroy, "ghost"),
                          ("Import it…" if n == 1 else "Import them…", self._get, "primary"))
        else:
            self._buttons(("Done", self.top.destroy, "primary"))
        self.got = got
        self.said.config(text=text, fg=TEXT, font=F_UI)

    def _get(self):
        self.top.destroy()
        self.get_texts(self.got.to_get)
