"""The Link map tab of the Notes page: every note and graph as a dot, with lines for the links between them
(notebook/link_map.py lays them out, in a thread, and it's drawn while that goes on)."""
from __future__ import annotations

import math
import threading
import time
import tkinter as tk
from types import SimpleNamespace
from typing import TYPE_CHECKING

from scriptorium.notebook.arrange import free_place
from scriptorium.notebook.files import NOTE, title
from scriptorium.notebook.graph import FILE, NOTE as NOTE_NODE, Edge, Graph, Node, new_id
from scriptorium.notebook.link_map import APART, Dot, LinkMap
from scriptorium.ui.graph.camera import Camera
from scriptorium.ui.graph.colors import BOARD, COLORS
from scriptorium.ui.theme import (ACCENT_HI, BG, F_SMALL, GOLD, LINE, MUTED, TEXT, TEXT_DIM, Chip, FlatButton, Flow, menu,
                                  mix, ui_font, ui_semibold)

if TYPE_CHECKING:
    from scriptorium.ui.notes_page import NotesPage

LOOKS = {"note": ACCENT_HI, "graph": COLORS["5"], "tag": GOLD}
NAMES = {"note": "Notes", "graph": "Graphs", "tag": "Tags"}
MOST_ON_GRAPH = 200                                     # notes that can be put on a graph at once
CARD = (260.0, 130.0)                                   # units: a note there
TWICE = 900                                             # thousandths of a second between the clicks of a double one


class LinkMapPane:
    """The tab. `map` is what's laid out, `chosen` the dot that's chosen, and `about` the one that only the notes round it
    are shown of ("" for all of them)."""
    path = ""                                           # (no note is open here: the page asks its tabs)
    page = None

    def __init__(self, notes: NotesPage, parent_frame):
        self.notes, self.desk, self.app, self.mgr = notes, notes.desk, notes.app, notes.mgr
        s = self.s = notes.s
        self.name = SimpleNamespace(quiet=False, focus=lambda: None)
        self.map: LinkMap | None = None
        self.chosen = self.hovered = self.about = ""
        self._what: tuple | None = None                 # the links it was made of
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._version = self._drawn = 0
        self._took = self._poll_job = None
        self._seen_all = False                          # whether the view has been moved: then it's left as it is
        self._press: tuple | None = None
        self._last_click = (0, "")
        r = self.frame = tk.Frame(parent_frame, bg=BG)
        r.columnconfigure(0, weight=1)
        r.rowconfigure(1, weight=1)
        bar = self.bar = Flow(r, gap=int(4 * s))
        bar.grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        small = {"font": F_SMALL, "padx": int(9 * s), "pady": int(3 * s)}
        store = self.app.store
        self.shows = {key: store.setting(f"links_{key}") == "1" for key in ("tags", "alone")}
        self.chips = {"tags": Chip(bar, "Tags", lambda: self.toggle("tags"), BG, **small),
                      "alone": Chip(bar, "Notes without links", lambda: self.toggle("alone"), BG, **small)}
        self.round_btn = FlatButton(bar, "Only what's round it", lambda: self.only(self.chosen), kind="ghost", **small)
        self.all_btn = FlatButton(bar, "Show everything again", lambda: self.only(""), kind="ghost", **small)
        self.graph_btn = FlatButton(bar, "Put these on a graph", self.to_graph, kind="ghost", **small)
        c = self.c = tk.Canvas(r, bg=BOARD, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE, takefocus=1,
                               width=200, height=120)
        c.grid(row=1, column=0, sticky="nsew")
        self.camera = Camera(s)
        self.hint = tk.Label(c, bg=BOARD, fg=MUTED, font=ui_font(10), justify="center")
        c.bind("<Configure>", self._sized)
        c.bind("<Motion>", self._point)
        c.bind("<Leave>", lambda e: self._hover(""))
        c.bind("<ButtonPress-1>", self._down)
        c.bind("<ButtonPress-3>", self._down)
        c.bind("<B1-Motion>", self._drag)
        c.bind("<B3-Motion>", self._drag)
        c.bind("<ButtonRelease-1>", self._up)
        c.bind("<ButtonRelease-3>", self._up)
        for key in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            c.bind(key, self._wheel)
        self._show_bar()

    # ------------------------------------------------------------ as the page wants its tabs
    def refresh(self):
        """Called when the tab is shown."""
        self.look(True)

    def look(self, changed: bool):
        """The folder has been looked through: lay it out again if there are other links."""
        if self.notes.tab == "links" and self.desk.thread is None:
            self._gather()

    def show_empty(self):
        """There's nothing to say here while no note is open."""

    def leave(self) -> bool:
        """You're going elsewhere: there's nothing to save."""
        self._stop.set()
        return True

    def save(self) -> bool:
        """Nothing is written here."""
        return True

    def shut(self):
        """No note is open here."""

    def moved(self, *_):
        """A note has another path: it's looked at again."""
        self._what = None
        self.look(True)

    def close(self):
        """The app is ending."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(2)

    # ------------------------------------------------------------ laying it out
    def _gather(self):
        """See which links there are, and lay them out if they aren't what they were."""
        index = self.desk.index
        paths, links, tags = index.paths(), index.links_between(), index.tagged() if self.shows["tags"] else []
        what = (tuple(sorted(paths)), tuple(sorted(links)), tuple(sorted(tags)))
        if what == self._what:
            return
        self._what = what
        dots = [Dot(p, "note" if p.lower().endswith(NOTE) else "graph", title(p)) for p in paths]
        dots += [Dot(t, "tag", t) for t in dict.fromkeys(t for _, t in tags)]
        was = self.map.places() if self.map is not None else {}
        its = LinkMap(dots, [*links, *tags])
        for i in ("chosen", "about", "hovered"):
            if getattr(self, i) not in its.dots:
                setattr(self, i, "")
        its.begin(was)
        self._lay_out(its, .35 if was and sum(d in was for d in its.dots) > .8 * len(its.dots) else 1.0)

    def _lay_out(self, its: LinkMap, warm: float):
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self.map, self._stop = its, threading.Event()
        self._version += 1
        stop = self._stop

        def after():
            self._version += 1

        def work():
            its.settle(stop.is_set, after=after, warm=warm)
            its.place_alone()
            self._version += 1
        self._thread = threading.Thread(target=work, name="link map", daemon=True)
        self._thread.start()
        self._show_bar()
        if self._poll_job is None:
            self._poll()

    def _poll(self):
        """Draw it while it's being laid out: as often as there's time for."""
        self._poll_job = None
        if self._version != self._drawn:
            self._drawn = self._version
            if not self._seen_all:
                self.fit(draw=False)
            began = time.perf_counter()
            self.draw()
            self._took = time.perf_counter() - began
        if self._thread is not None and (self._thread.is_alive() or self._version != self._drawn):
            self._poll_job = self.c.after(max(30, int(3000 * (self._took or 0))), self._poll)

    @property
    def busy(self) -> bool:
        """Whether it's still being laid out."""
        return self._poll_job is not None

    # ------------------------------------------------------------ what's shown
    def shown(self) -> list[Dot]:
        """The dots there are to see."""
        if self.map is None:
            return []
        if self.about:
            near = self.map.around(self.about)
            return [d for d in self.map.dots.values() if d.id in near]
        return [d for d in self.map.dots.values() if d.near or self.shows["alone"]]

    def toggle(self, key: str):
        """Show the tags too, or the notes without links, or not."""
        self.shows[key] = not self.shows[key]
        self.app.store.set_setting(f"links_{key}", "1" if self.shows[key] else "0")
        self._seen_all = False
        if key == "tags":
            self._gather()
        self._show_bar()
        self.fit()

    def only(self, its_id: str):
        """Show only what's no more than two links from a note, or everything again."""
        self.about, self._seen_all = its_id, False
        self._show_bar()
        self.fit()

    def go_to(self, path: str):
        """A note was clicked in the list: choose its dot, and have it in the middle."""
        d = self.map.dots.get(path) if self.map is not None else None
        if d is None:
            return
        if self.about and d not in self.shown():
            self.about = ""
        if not d.near and not self.shows["alone"]:
            self.notes.say(f"“{d.name}” has no links yet.", ("Open it", lambda: self.notes.open(path)))
            return
        self._seen_all = True
        self.camera.look_at((d.x, d.y), max(.8, min(1.6, self.camera.zoom)))
        self.choose(path)

    def choose(self, its_id: str):
        """Choose a dot: its links are lit up, and its name is said."""
        self.chosen = its_id
        d = self.map.dots.get(its_id) if self.map is not None else None
        if d is not None and d.kind != "tag":
            self.notes.tree.choose(d.id)
        self._show_bar()
        self.draw()

    def _show_bar(self):
        its = [self.chips["tags"], self.chips["alone"]]
        for key, on in self.shows.items():
            self.chips[key].set(on)
        if self.chosen and not self.about:
            its.append(self.round_btn)
        if self.about:
            its.append(self.all_btn)
        if self.map is not None and self.map.lines:
            its.append(self.graph_btn)
        self.bar.show(*its)
        n = self.map
        if n is not None and not n.lines and not self.shows["alone"]:
            self.hint.config(text="No note links to another yet.\n\nType [[ in a note and choose one, or put notes on a graph:\n"
                             "each link becomes a line here.")
            self.hint.place(relx=.5, rely=.45, anchor="center")
        else:
            self.hint.place_forget()

    # ------------------------------------------------------------ drawing
    def fit(self, draw: bool = True):
        """Show all of it."""
        its = self.shown()
        if its:
            across, down = [d.x for d in its], [d.y for d in its]
            self.camera.fit((min(across) - APART, min(down) - APART, max(across) + APART, max(down) + APART), 1.6, 20)
        if draw:
            self.draw()

    def _size(self, d: Dot) -> float:
        """How large a dot is, in pixels: by how many links it has."""
        return (3.2 + 1.5 * math.sqrt(len(d.near))) * self.s * max(.35, min(1.8, self.camera.zoom ** .5))

    def draw(self):
        """Draw what's shown."""
        c, its = self.c, {d.id: d for d in self.shown()}
        c.delete("all")
        if self.map is None:
            return
        out, (w, h) = self.camera.out, self.camera.size
        self.at: dict[str, tuple[float, float]] = {i: out((d.x, d.y)) for i, d in its.items()}
        faint = mix(BOARD, MUTED, .45)
        for a, b in self.map.lines:
            if a in self.at and b in self.at:
                p, q = self.at[a], self.at[b]
                if max(p[0], q[0]) > 0 and min(p[0], q[0]) < w and max(p[1], q[1]) > 0 and min(p[1], q[1]) < h:
                    c.create_line(*p, *q, fill=faint, tags="dots")
        seen = []
        for i, (x, y) in self.at.items():
            if -20 < x < w + 20 and -20 < y < h + 20:
                r = self._size(its[i])
                c.create_oval(x - r, y - r, x + r, y + r, fill=LOOKS[its[i].kind], outline=BOARD, tags="dots")
                seen.append((its[i], x, y, r))
        self._names(seen)
        self._light()
        kinds = {d.kind for d in its.values()}
        if len(kinds) > 1:
            self._draw_legend(kinds)
        self.count()

    def _draw_legend(self, kinds: set[str]):
        x, y = 14 * self.s, self.camera.size[1] - 16 * self.s
        for k in (k for k in NAMES if k in kinds):
            r = 4 * self.s
            self.c.create_oval(x, y - r, x + 2 * r, y + r, fill=LOOKS[k], outline="", tags="legend")
            item = self.c.create_text(x + 3 * r, y, text=NAMES[k], font=F_SMALL, fill=MUTED, anchor="w", tags="legend")
            x = self.c.bbox(item)[2] + 14 * self.s

    def _names(self, seen: list[tuple[Dot, float, float, float]]):
        """Write as many names as there's room for, those with the most links first."""
        size = 9 if self.camera.zoom < 1.3 else 10
        px = size * 1.5 * self.s
        taken: set[tuple[int, int]] = set()
        for d, x, y, r in sorted(seen, key=lambda q: -len(q[0].near)):
            name = d.name if len(d.name) <= 34 else d.name[:33] + "…"
            half = len(name) * px * .27
            cells = {(int(a // (px * 2)), int(b // px)) for a in _steps(x - half, x + half, px * 2) for b in (y + r + 2,
                                                                                                              y + r + 2 + px)}
            if cells & taken:
                continue
            taken |= cells
            self.c.create_text(x, y + r + 2, text=name, font=ui_font(size), fill=TEXT_DIM, anchor="n", tags=("dots", "name"))

    def _light(self):
        """Light up the links of the dot that the pointer is on, or that's chosen."""
        c = self.c
        c.delete("lit")
        i = self.hovered or self.chosen
        d = self.map.dots.get(i) if self.map is not None else None
        if d is None or i not in self.at:
            return
        x, y = self.at[i]
        for other in d.near:
            if other in self.at:
                c.create_line(x, y, *self.at[other], fill=ACCENT_HI, width=max(1.5, 1.6 * self.s), tags="lit")
        for k in [*(n for n in d.near if n in self.at), i]:
            its, (px, py) = self.map.dots[k], self.at[k]
            r = self._size(its) + (2 * self.s if k == i else 0)
            c.create_oval(px - r, py - r, px + r, py + r, fill=LOOKS[its.kind], outline=TEXT,
                          width=max(1, self.s) * (2 if k == i else 1),
                          tags="lit")
            if k == i or len(d.near) <= 30:
                item = c.create_text(px, py + r + 2, text=its.name[:60], font=ui_semibold(10) if k == i else ui_font(9),
                                     fill=TEXT, anchor="n", tags="lit")
                b = c.bbox(item)
                c.tag_lower(c.create_rectangle(b[0] - 3, b[1], b[2] + 3, b[3], fill=BOARD, outline="", tags="lit"), item)

    def count(self):
        """Say how much there is."""
        if self.notes.tab != "links":
            return
        i = self.hovered or self.chosen
        d = self.map.dots.get(i) if self.map is not None else None
        if d is not None:
            n = len(d.near)
            self.notes.say_count(f"{d.name}: {n} link{'s' * (n != 1)}")
            return
        n, lines = len(self.shown()), len(self.map.lines) if self.map is not None else 0
        self.notes.say_count(f"{n:,} dot{'s' * (n != 1)}, {lines:,} link{'s' * (lines != 1)}")

    # ------------------------------------------------------------ the mouse
    def _under(self, x: float, y: float) -> str:
        """The dot at a pixel, or ""."""
        best, near = "", (10 * self.s) ** 2
        for i, (px, py) in getattr(self, "at", {}).items():
            far = (px - x) ** 2 + (py - y) ** 2
            if far < max(near, (self._size(self.map.dots[i]) + 3) ** 2) and (not best or far < closest):
                best, closest = i, far
        return best

    def _hover(self, i: str):
        if i != self.hovered:
            self.hovered = i
            self.c.config(cursor="hand2" if i else "")
            self._light()
            self.count()

    def _point(self, e):
        self._hover(self._under(e.x, e.y))

    def _down(self, e):
        self.c.focus_set()
        self._press = (e.num, e.x, e.y, self._under(e.x, e.y), False)

    def _drag(self, e):
        """Drag a dot, or the whole of it."""
        if self._press is None or self.map is None:
            return
        button, x, y, i, moved = self._press
        if not moved and math.hypot(e.x - x, e.y - y) < 5 * self.s:
            return
        self._seen_all = True
        if i and button == 1:
            d = self.map.dots[i]
            d.x, d.y = self.camera.into(e.x, e.y)
            self.draw()
        else:
            self.c.move("dots", e.x - x, e.y - y)
            self.c.move("lit", e.x - x, e.y - y)
            cam = self.camera
            cam.x, cam.y = cam.x - (e.x - x) / cam.k, cam.y - (e.y - y) / cam.k
        self._press = button, e.x, e.y, i, True

    def _up(self, e):
        was, self._press = self._press, None
        if was is None:
            return
        button, _, _, i, moved = was
        if moved:
            self.draw()
        elif button == 3:
            self._menu(e, i)
        elif i and self._last_click[1] == i and e.time - self._last_click[0] < TWICE:
            self._last_click = (0, "")
            self.open(i)
        else:
            self._last_click = (e.time, i)
            self.choose(i)

    def _wheel(self, e):
        up = e.num == 4 or getattr(e, "delta", 0) > 0
        self._seen_all = True
        self.camera.zoom_at(e.x, e.y, 1.2 if up else 1 / 1.2)
        self.draw()

    def _sized(self, e):
        self.camera.size = max(50, e.width), max(50, e.height)
        if self.map is not None:
            self.draw() if self._seen_all else self.fit()

    def _menu(self, e, i: str):
        """The menu of a dot, or of the map."""
        m = menu(self.c)
        if i:
            self.choose(i)
            m.add_command(label=f"Search for {i}" if i.startswith("#") else "Open it", command=lambda: self.open(i))
            m.add_command(label="Only what's round it", command=lambda: self.only(i))
            m.add_separator()
        if self.about:
            m.add_command(label="Show everything again", command=lambda: self.only(""))
        m.add_command(label="Show all of it at once", command=lambda: (setattr(self, "_seen_all", False), self.fit()))
        if self.map is not None and self.map.lines:
            m.add_command(label="Put these on a graph", command=self.to_graph)
        m.tk_popup(e.x_root, e.y_root)

    def open(self, i: str):
        """Open a note or a graph, or search for a tag."""
        if i.startswith("#"):
            self.notes.search_for(i)
        else:
            self.notes.open(i, "read")

    # ------------------------------------------------------------ onto a graph
    def to_graph(self):
        """Make a graph of what's shown: the notes themselves, where they are here, with their links as lines."""
        its = [d for d in self.shown() if d.kind != "tag"]
        if not its:
            return
        if len(its) > MOST_ON_GRAPH:
            self.notes.say(f"That's {len(its):,} notes, too many for one graph. Click one, and then “Only what's round it”.")
            return
        k = 1.15 * CARD[0] / APART
        g, ids = Graph(), {}
        for d in its:                                   # (each where it is here, or as near as there's room)
            x, y = float(round(d.x * k)), float(round(d.y * k * .75))
            x, y = free_place((x, y, x + CARD[0], y + CARD[1]), (n.box for n in g.nodes.values()), 40.0)
            ids[d.id] = n = Node(new_id(), NOTE_NODE if d.kind == "note" else FILE, float(round(x)), float(round(y)),
                                 *CARD, d.id)
            g.nodes[n.id] = n
        for a, b in self.map.lines:
            if a in ids and b in ids:
                e = Edge(new_id(), ids[a].id, ids[b].id)
                g.edges[e.id] = e
        name = f"Round {title(self.about)}" if self.about else "Link map"
        if self.notes.show_tab("graph"):
            self.notes.new_graph("", name, g.dump())


def _steps(a: float, b: float, step: float) -> list[float]:
    out = []
    while a < b:
        out.append(a)
        a += step
    return [*out, b]
