"""What the graph's nodes of the app's own things (notebook/nodes) need of its windows: their colours, a text's translation, a
cutout's picture among the notes, and the way to where each one is."""
from __future__ import annotations

import os
import queue
import re
import threading
import time
import urllib.error
from collections.abc import Iterable
from dataclasses import replace
from typing import TYPE_CHECKING

from scriptorium.importing import translation_tei
from scriptorium.notebook.arrange import around, fine, free_place, within
from scriptorium.notebook.graph import APP, FRAME, NOTE, TEXT, Graph, Node, new_id
from scriptorium.notebook.layout import line_height
from scriptorium.notebook.markdown import parse
from scriptorium.notebook.nodes import KINDS, Things, did_of
from scriptorium.notebook.nodes.base import NOT_HERE
from scriptorium.notebook.nodes.growing import Growth, growths
from scriptorium.notebook.nodes.working import works
from scriptorium.texts import search, translations
from scriptorium.texts.cutouts import picture_kind
from scriptorium.ui.compare_window import CompareWindow
from scriptorium.ui.graph.doing import Doing
from scriptorium.ui.graph.helpers import Background
from scriptorium.ui.graph.mouse import new_edge
from scriptorium.ui.lua import lua_of
from scriptorium.ui.manuscript_window import ManuscriptWindow
from scriptorium.ui.note_parts import PAINT, STRONG
from scriptorium.ui.notes_desk import PICTURES
from scriptorium.ui.places_window import PlacesWindow, SearchResults
from scriptorium.ui.rare_words import RareWordsWindow
from scriptorium.ui.sentence_view import SentenceView
from scriptorium.ui.terms_window import TermsWindow
from scriptorium.ui.translation_window import FOLDER, picked
from scriptorium.ui.word_profile import WordProfile

if TYPE_CHECKING:
    from scriptorium.ui.graph.pane import GraphPane

AT_ONCE = .05                                           # seconds that finding out how high nodes must be takes at a time
MOST_HIGH = 520.0                                       # units: a node is no higher than this at first
# what the menu calls the way to where something is
WAYS = {"text": "Open it in the reader", "entry": "Open it in Dictionaries", "section": "Open it in Grammars",
        "card": "Edit the card…",
        "quote": "Show it in Saved Quotes", "highlight": "Show it in Highlights", "cutout": "Show it in Cutouts",
        "deck": "Show the deck", "term": "Open the list of terms", "written": "Open it in Production",
        "translation": "Open it in Sentences", "stats": "Open Statistics", "clauses": "Open it in its own window",
        "editions": "Open the two side by side", "search": "Show every place", "highlights": "Show them in Highlights",
        "rare": "Open the whole list", "page": "Open it in the manuscript window", "profile": "Open its profile",
        "letter": "Open it in Letters", "recommended": "Open it in Recommended", "script": "Open the script"}


class Sources:
    """The app's things for one graph pane: `things`, which its nodes are made of."""

    def __init__(self, pane: GraphPane):
        self.pane, self.app, self.mgr = pane, pane.app, pane.mgr
        self.helpers = Background(pane, self._come)
        self.things = Things(self.app, PAINT, STRONG, self.translation, pane.desk.find, self.helpers, pane.desk.is_latin)
        self.things.scripts, self.things.lua = pane.desk.scripts, lua_of(self.app)
        self.doing = Doing(self)
        # {a text: (the library's stamp, its translation lined up, or what's wrong)}
        self._lined: dict[str, tuple[float, object]] = {}
        self._asked: set[str] = set()
        # nodes that are to be as high as they must once what they show has been worked out, or their English has come
        self._waiting: set[str] = set()
        self._room_job = None
        self._results: queue.Queue = queue.Queue()
        self._job = None

    # ------------------------------------------------------------ translations
    def translation(self, urn: str):
        """A text's translation lined up with it, None while it's being read, or why there isn't one."""
        stamp = self.app.library.stamp
        got = self._lined.get(urn)
        if got is not None and got[0] == stamp:
            return got[1]
        entry = self._entry(urn)
        if entry is None:
            return "None of the translations the app can get is of this text."
        if urn in self._asked:
            return None
        if not translation_tei.kept(entry, self._folder):
            return NOT_HERE
        self.get(urn)
        return None

    @property
    def _folder(self) -> str:
        return os.path.join(self.app.dir, FOLDER)

    def _entry(self, urn: str):
        """The translation of a text that was open last, or the first there is."""
        its = translations.shared().of(urn)
        last = picked(self.app.store).get(urn)
        return next((e for e in its if e.file == last), its[0] if its else None)

    def get(self, urn: str):
        """Read a text's translation in the background; it's downloaded first if it isn't here."""
        entry = self._entry(urn)
        if entry is None or urn in self._asked:
            return
        self._asked.add(urn)
        stamp, numbering, folder = self.app.library.stamp, self.things.numbering(urn), self._folder

        def go():
            try:
                its = translations.Lined(numbering, translation_tei.get(entry, folder), entry.levels, entry.numbers)
            except Exception as e:                      # no network, or a file that can't be read
                why = e.reason if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError) else e
                its = f"Couldn't get the translation: {why}"
            self._results.put((urn, stamp, its))
        threading.Thread(target=go, daemon=True, name="translation").start()
        if self._job is None:
            self._job = self.pane.frame.after(60, self._poll)

    def _poll(self):
        self._job = None
        new = False
        while not self._results.empty():
            urn, stamp, its = self._results.get()
            self._asked.discard(urn)
            self._lined[urn] = stamp, its
            new = True
        if new:
            self.pane.things_changed()
            self._make_room()
        if self._asked:
            self._job = self.pane.frame.after(60, self._poll)

    def _make_room(self):
        """What these show has come: have them be as high as they must be for it."""
        g, contents, its, until = self.pane.graph, self.pane.contents, [], time.perf_counter() + AT_ONCE
        if self._room_job is not None:
            self.pane.frame.after_cancel(self._room_job)
            self._room_job = None
        for i in list(self._waiting):
            if time.perf_counter() > until:             # (a great many came at once: the window mustn't wait for them)
                self._room_job = self.pane.frame.after(5, self._make_room)
                break
            n = g.nodes.get(i)
            if n is None or n.kind != APP:
                self._waiting.discard(i)
            elif n.of.get("urn") not in self._asked and not contents.waiting(n):
                self._waiting.discard(i)
                n = self._as_shown(n)
                its_wide = contents.shown(n).wide if contents.shown(n) is not None else 0
                if its_wide and abs(n.w - KINDS[n.of["kind"]].size[0] * n.scale) < 1:       # (it hasn't been made another width)
                    n = replace(n, w=its_wide * n.scale)
                high = min(KINDS[n.of["kind"]].highest * n.scale, self.pane.board.full_height(n))
                its.append(replace(n, h=max(high, KINDS[n.of["kind"]].lowest * n.scale)))
        if its:
            self.pane.settle(*its)

    def wait_for(self, ids: Iterable[str]):
        """These have just been put on the graph: they're to be as high as they must once what they show is known."""
        self._waiting |= set(ids)
        self.pane.frame.after_idle(self._make_room)

    def _as_shown(self, n: Node) -> Node:
        """A node with a copy of what it shows now, and with what was found out for it."""
        its = self.pane.contents.shown(n)
        if its is None or its.waiting:
            return n
        title, text = self.pane.contents.copy_of(n)
        return replace(n, title=title, text=text, of={**n.of, **its.keep} if its.keep else n.of)

    # ------------------------------------------------------------ the nodes that use what's connected to them
    def follow(self, every: bool = False) -> set[str]:
        """What's connected has changed, or with `every`, what's known of it may have: the working nodes that show
        something else now. One that was just as high as it had to be will be so again."""
        contents, out = self.pane.contents, set()
        for i, n in self.pane.graph.nodes.items():
            if not works(n) or not (every or contents.stale(n)):
                continue
            last = contents.last(n)
            if last is not None:
                out.add(i)
                high = self.pane.board.height_for(n, *last)
                if abs(high - n.h) < 14 * n.scale or high < n.h <= KINDS[n.of["kind"]].lowest * n.scale + 1:
                    self._waiting.add(i)
        if self._waiting and self._room_job is None:
            self._room_job = self.pane.frame.after_idle(self._make_room)
        return out

    def do(self, n: Node, what: str):
        """Something in a working node was clicked."""
        contents = self.pane.contents
        did = did_of(self.things, contents.of(n), what)
        if did is None:
            return
        if did.now is not None:
            contents.state[n.id] = did.now
            high = min(MOST_HIGH * n.scale, self.pane.board.full_height(n))
            if high > n.h:
                self.pane.settle(replace(n, h=high))
            else:
                self.pane.board.redraw([n.id])
        if did.act:
            self.doing.do(*did.act)

    def use(self, kind: str, of: dict | None = None):
        """Put a working node beside what's chosen, with a line to it from each."""
        pane = self.pane
        chosen = [n for n in pane.graph.nodes.values() if n.id in pane.board.chosen]
        if not chosen or not pane.ready():
            return
        n = self.made(of or KINDS[kind].of(), pane.scale())
        box = around([c.box for c in chosen])
        gap = 70 * n.scale
        spot = free_place((box[2] + gap, (box[1] + box[3] - n.h) / 2, box[2] + gap + n.w, (box[1] + box[3] + n.h) / 2),
                          [x.box for x in pane.graph.nodes.values() if x.kind != FRAME], 24 * n.scale)
        n = replace(n, x=spot[0], y=spot[1])
        self._waiting.add(n.id)
        pane.change([n, *(new_edge(c.id, n.id) for c in chosen)], name=f"write {n.id}")
        pane.board.choose({n.id})
        self._make_room()
        n = pane.graph.nodes[n.id]
        if not within(pane.board.camera.box(n.box), pane.board.camera.view):
            pane.board.show_node(n)
        pane.chosen_changed()

    # ------------------------------------------------------------ what's related to a node
    def growths(self, n: Node) -> list[Growth]:
        """What's related to a node, that can be put beside it."""
        entry = {"kind": n.kind, "text": self.pane.contents.said(n), "title": n.title, "path": n.text}
        if n.kind == APP:
            entry["of"] = n.of
            if works(n):
                entry["with"] = self.pane.contents.connected(n)
        return growths(self.things, entry, self._linked)

    def _linked(self, path: str) -> tuple[list[str], list[str]]:
        """(the notes that a note links to, the notes that link to it), each by its path."""
        index, note = self.pane.desk.index, self.pane.contents.note(path)
        to = [index.resolve(r.link.target, path) for b in parse(note.text) for r in b.runs
              if r.link is not None and r.link.kind == "note" and r.link.target] if note is not None else []
        return [p for p in dict.fromkeys(to) if p and p != path and p.lower().endswith(".md")], \
            [f.path for f in index.backlinks(path) if f.path != path and f.path.lower().endswith(".md")]

    def grow(self, n: Node, what: Growth):
        """Put these beside a node, each with a line from it; to one that's on the graph already, only the line."""
        pane, g = self.pane, self.pane.graph
        if not pane.ready():
            return
        there = {(x.kind, x.text) if x.kind == NOTE else (APP, repr(sorted(x.of.items(), key=str))): x.id
                 for x in g.nodes.values() if x.kind in (NOTE, APP)}
        tied = {(e.a, e.b) for e in g.edges.values()} | {(e.b, e.a) for e in g.edges.values()}
        new, lines = [], []
        for its in what.its:
            key = (NOTE, its) if isinstance(its, str) else (APP, repr(sorted(its.items(), key=str)))
            i = there.get(key)
            if i is None:
                x = Node(new_id(), NOTE, 0.0, 0.0, 300.0 * n.scale, 200.0 * n.scale, its,
                         scale=n.scale) if isinstance(its, str) else \
                    self.made(its, n.scale)
                new.append(x)
                there[key] = i = x.id
            if i != n.id and (n.id, i) not in tied:
                lines.append(new_edge(n.id, i))
        new = self._beside(n, new)
        if not new and not lines:
            pane.notes.say("That’s on the graph already.")
            return
        pane.change([*new, *lines], name="grow")
        pane.board.choose({x.id for x in new} or {e.b for e in lines})
        pane.chosen_changed()
        if new:
            box = around([n.box, *(x.box for x in new)])
            if not within(pane.board.camera.box(box), pane.board.camera.view):
                pane.board.fit(box, max(.3, min(1.0, pane.board.camera.zoom)))

    def _beside(self, n: Node, its: list[Node]) -> list[Node]:
        """These, one under another to the right of a node, in as many columns as it takes, where there's room."""
        if not its:
            return []
        gap, most = 24 * n.scale, max(n.h, 900 * n.scale)
        columns: list[list[Node]] = [[]]
        for x in its:
            if columns[-1] and sum(y.h + gap for y in columns[-1]) + x.h > most:
                columns.append([])
            columns[-1].append(x)
        wide = sum(max(x.w for x in c) + gap for c in columns) - gap
        high = max(sum(x.h + gap for x in c) - gap for c in columns)
        left, top = n.x + n.w + 90 * n.scale, n.y + n.h / 2 - high / 2
        left, top = free_place((left, top, left + wide, top + high), [x.box for x in self.pane.graph.nodes.values()
                                                                    if x.kind != FRAME], gap)
        out, zoom = [], self.pane.board.camera.zoom
        for c in columns:
            y = top + (high - sum(x.h + gap for x in c) + gap) / 2
            for x in c:
                out.append(replace(x, x=fine(left, zoom), y=fine(y, zoom)))
                y += x.h + gap
            left += max(x.w for x in c) + gap
        return out

    def _come(self):
        """Something has been worked out in the background: show it."""
        self.follow(every=True)
        self.pane.contents.worked_out()
        self._make_room()
        if self.pane.path:
            self.pane.board.draw_soon()
        self.pane.adder.come()

    def taken(self, graph: Graph):
        """Another graph is open. What was sent to it while it wasn't, and hadn't been worked out, has no copy yet."""
        self.helpers.forget()
        self._waiting = {i for i, n in graph.nodes.items() if n.kind == APP and not n.text and n.of.get("kind") in KINDS}

    def get_for(self, n: Node):
        """What a node needs from the web was asked for."""
        if n.of.get("kind") == "passage":
            self.get(n.of["urn"])
        else:
            self.helpers.allow(n.of)
            self._waiting.add(n.id)
        self.pane.things_changed()

    def close(self):
        """The app is ending."""
        self.helpers.close()
        if self._room_job is not None:
            self.pane.frame.after_cancel(self._room_job)
            self._room_job = None
        if self._job is not None:
            self.pane.frame.after_cancel(self._job)
            self._job = None

    # ------------------------------------------------------------ putting one on
    def made(self, of: dict, scale: float = 1.0) -> Node:
        """A node of something, as large as it needs; where it goes is for others to say."""
        of = self.ready(of)
        source, contents, board = KINDS[of["kind"]], self.pane.contents, self.pane.board
        self.helpers.allow(of)                          # (choosing a page or an edition is asking for it)
        n = Node(new_id(), APP, 0.0, 0.0, source.size[0] * scale, source.size[1] * scale, scale=scale, of=of)
        its = contents.shown(n)
        if its is not None and its.waiting:
            self._waiting.add(n.id)
            return replace(n, title=its.title)          # (about as high as such a one usually is)
        n = self._as_shown(n)
        its = contents.shown(n)
        if its is not None and its.blocks and all(b.kind == "table" for b in its.blocks[1:]) and len(its.blocks) > 1:
            wide = max((len(b.rows[0]) for b in its.blocks if b.kind == "table"), default=2)
            n = replace(n, w=max(source.size[0], 110.0 * wide) * scale)
        return replace(n, h=min(source.highest * scale, max(board.full_height(n), source.lowest * scale)))

    def put(self, of: dict, at: tuple[float, float] | None = None, connect: tuple[str, str] | None = None) -> str:
        """Put something of the app's on the graph that's open: its id."""
        if not self.pane.ready():
            return ""
        n = self.made(of, self.pane.scale())
        return self.pane.put_node(n, at, connect)

    # ------------------------------------------------------------ what's done with one
    def writes(self, n: Node) -> str:
        """Which part of what a node is of is what's written in it by you: "" for most, which can't be written in."""
        its = self.pane.contents.shown(n) if n.kind == APP else None
        return KINDS[n.of["kind"]].writes if its is not None else ""

    def written(self, n: Node):
        """You've finished writing in a node: it shows what there is to say of that, and is as high as it needs to be."""
        new = self._as_shown(n)
        self.pane.change([replace(new, h=max(n.h, min(MOST_HIGH * n.scale, self.pane.board.full_height(new))))],
                         name=f"answer {n.id}", joined=True)

    def missing(self, n: Node):
        """Say why there's nothing to open for a node that shows its copy, and offer to get the text or the dictionary that
        it's from, if that's why."""
        contents, notes = self.pane.contents, self.pane.notes
        urn = contents.lacks_text(n)
        if urn:
            notes.say("The text this is from isn't in your library, so you see the copy the graph kept.",
                      ("Get it…", lambda: notes.mgr.pages["library"].open_import(urns=[urn])))
        elif contents.lacks_dictionary(n):
            notes.say("The dictionaries this is from aren't here yet, so you see the copy the graph kept.",
                      ("Get them…", lambda: notes.mgr.show_page("dicts")))
        else:
            notes.say("This isn't in Scriptorium, so you see the copy the graph kept.")

    def open_node(self, n: Node) -> bool:
        """Go to where what a node is of is in the app; a card is turned over. False, as nothing's written in it."""
        its = self.pane.contents.shown(n)
        if its is None:
            self.missing(n)
        elif not self.open(its.opens):
            self.pane.notes.say("There's nothing to open: this is only on the graph.")
        return False

    def turn(self, n: Node):
        """Turn a card over, or show a question's answer or hide it again."""
        contents, board = self.pane.contents, self.pane.board
        if n.kind == APP and contents.shown(n) is None:
            return
        contents.turn(n)
        high = board.full_height(n)
        if n.id in contents.turned and high > n.h:      # (there's more on its back: room for it, as part of putting it there)
            self.pane.settle(replace(n, h=min(high, MOST_HIGH * n.scale)))
        else:
            board.redraw([n.id])

    def set_of(self, n: Node, of: dict):
        """Have a node show something else of what it's of, and be as high as it needs, if it had just the room it needed."""
        if of.get("english") and self.translation(of["urn"]) == NOT_HERE:       # (choosing it is asking for it)
            self.get(of["urn"])
        board, contents = self.pane.board, self.pane.contents
        fitted = abs(board.full_height(n) - n.h) < 14 * n.scale
        new = replace(n, of=of)
        self.helpers.allow(of)
        if of.get("english") == "beside" and n.of.get("english") != "beside" and n.w < 640 * n.scale:
            new = replace(new, w=min(1.9 * n.w, 920 * n.scale))
        elif n.of.get("english") == "beside" and of.get("english") != "beside":
            new = replace(new, w=max(n.w / 1.9, KINDS["passage"].size[0] * .8 * n.scale))
        if contents.waiting(new):
            self.pane.change([new], name="of")          # (what it showed stays till there's something new)
            self._waiting.add(n.id)
            return
        new = self._as_shown(new)
        high = board.full_height(new)
        if fitted or high < n.h:
            new = replace(new, h=min(KINDS[of["kind"]].highest * n.scale, max(high, 44 * n.scale)))
        self.pane.change([new], name="of")
        if of.get("english") and of["urn"] in self._asked and fitted:
            self._waiting.add(n.id)

    def fill_up(self, n: Node):
        """A passage was pulled higher than it needs to be: as many more lines as there's room for."""
        if n.kind != APP or n.of.get("kind") != "passage" or self.pane.contents.shown(n) is None:
            return
        board, source, of = self.pane.board, KINDS["passage"], n.of
        line = line_height(0) * n.scale
        for _ in range(4):
            room = n.h - board.full_height(replace(n, of=of))
            more = source.longer(self.things, of, int(room / line)) if room >= line else None
            if more is None:
                break
            while more is not None and board.full_height(replace(n, of=more)) > n.h:        # (paragraphs aren't lines)
                more = source.longer(self.things, more, -1)
                if more is not None and more["to"] <= of["to"]:
                    more = None
            if more is None:
                break
            of = more
        if of != n.of:
            title, text = self.pane.contents.copy_of(replace(n, of=of))
            self.pane.change([replace(n, of=of, title=title, text=text)], name="size", joined=True)
        else:
            board.redraw([n.id])

    def to_text(self, n: Node):
        """Make a quick text of what a node shows, that can be written in and stays as it is."""
        title, text = self.pane.contents.copy_of(n)
        self.pane.change([replace(n, kind=TEXT, of={}, title="", text=(f"**{title}**\n\n" if title else "") + text)],
                         name="text")

    def keep_copies(self):
        """Have the nodes keep copies of what they show now, which is no step to undo. (Only of those that have been
        looked at.)"""
        g, contents = self.pane.graph, self.pane.contents
        for i, n in g.nodes.items():
            if n.kind == APP and (contents.looked_at(n) or i in contents.state):
                new = self._as_shown(n) if i not in contents.state else contents.unbegun(n)
                if new != n:
                    g.nodes[i] = new

    def ready(self, of: dict) -> dict:
        """What a node is of, once what it needs is among the notes: a cutout's picture, as a file."""
        if of.get("kind") != "cutout" or of.get("file"):
            return of
        c = KINDS["cutout"].get(self.things, of)
        data = self.app.cutouts.picture(c.id) if c is not None else None
        if data is None:
            return of
        return {**of, "file": self.keep_picture(f"{c.source} {c.id}", data)}

    def keep_picture(self, name: str, data: bytes) -> str:
        """Put a picture among the notes' own, if it isn't there already: what its file is called."""
        name = re.sub(r'[\\/:*?"<>|\[\]#^]+', " ", name).strip(" .")[:80]
        book, file = self.pane.desk.book, f"{name}.{picture_kind(data)}"
        path = f"{PICTURES}/{file}"
        try:
            with open(book.full(path), "rb") as f:
                same = f.read() == data
        except OSError:
            same = False
        if not same:
            file = book.add_file(PICTURES, file, data).rpartition("/")[2]
            self.pane.desk.pictures_changed()
        return file

    # ------------------------------------------------------------ going to one
    def open(self, opens: tuple) -> bool:
        """Go to where something is in the app. Whether it could be."""
        what, *its = opens or ("",)
        go = getattr(self, f"_open_{what}", None)
        if go is None:
            return False
        go(*its)
        return True

    def _open_text(self, urn: str, seq: int | None = None, letter: int = 0):
        reader = self.app.open_reader(urn)
        if seq is not None:
            k = next((k for k, p in enumerate(reader.passages) if p[0] == seq), None)
            if k is not None:
                start = max((t[0] for t in reader.passages[k][4] if t[0] <= letter), default=0)
                reader.go_to(k, start)

    def _open_script(self, name: str):
        self.pane.notes.open_script(name)

    def _open_entry(self, word: str, name: str | None):
        self.mgr.show_page("dicts")
        self.mgr.pages["dicts"].look_up(word, name)

    def _open_section(self, lang: str, n: str):
        self.mgr.open_grammar(lang, n)

    def _open_card(self, card_id: int):
        card = self.app.store.get(card_id)
        if card is not None:
            self.app.open_card_dialog(card=card, on_saved=self.pane.things_changed)

    def _library(self, tab: str):
        self.mgr.show_page("library")
        page = self.mgr.pages["library"]
        page.show_tab(tab)
        its = getattr(page, tab)
        if hasattr(its, "clear_filters"):
            its.clear_filters()
        return its

    def _open_quote(self, item: str):
        self._library("quotes").list.show_item(item)

    def _open_cutout(self, item: str):
        self._library("cutouts").list.show_item(item)

    def _open_highlight(self, its_id: int):
        self._library("notes").show_note(its_id)

    def _open_deck(self, deck: str):
        self.mgr.show_deck(deck)

    def _open_term(self, term: str):
        TermsWindow.show(self.app, self.mgr.top, term)

    def _open_written(self, comp_id: int):
        self.mgr.open_practice("production").open_saved(comp_id)

    def _open_translation(self, its_id: int):
        m = next((m for m in self.app.my_translations.all() if m.id == its_id), None)
        if m is not None:
            self.mgr.open_practice("sentences").show_mine(m)

    def _open_stats(self, tab: str):
        self.mgr.show_page("stats")
        self.mgr.pages["stats"].show_tab(tab)

    def _open_clauses(self, urn: str, seq: int, letter: int):
        rows = self.app.library.passages(urn)
        k = next((k for k, r in enumerate(rows) if r[0] == seq), None)
        if k is not None:
            SentenceView.show(self.app, urn, k, letter, self.mgr.top)

    def _open_editions(self, urn: str):
        CompareWindow.show(self.app, urn, self.mgr.top)

    def _open_search(self, query: str):
        q = search.from_text(query)
        if q is not None:
            PlacesWindow.show(self.app, SearchResults(self.app, q, "your texts"), self.mgr.top)

    def _open_highlights(self, color: str, urn: str):
        self._library("notes").narrow_to(color, urn)

    def _open_rare(self, urn: str):
        RareWordsWindow(self.app, urn, self.mgr.top)

    def _open_page(self, urn: str, manifest: str, canvas: str):
        if self.app.library.work(urn) is None:
            self.pane.notes.say("The text it's a manuscript of isn't in your library any more.")
            return
        ManuscriptWindow.show(self.app, urn, self.mgr.top).go_to_page(manifest, canvas)

    def _open_profile(self, word: str, key: str):
        WordProfile.show(self.app, word, key, self.mgr.top)

    def _open_letter(self, lang: str, key: str):
        self.mgr.open_practice("letters").open_letter(lang, key)

    def _open_recommended(self, lang: str):
        self.mgr.show_page("library")
        page = self.mgr.pages["library"]
        page.show_tab("recommended")
        page.recommended.choose_lang(lang)
