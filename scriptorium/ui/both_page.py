"""The Practice page's Greek and Latin tab, for those who study both: pairs of words to match, a verse of the Bible to put
into the other language, the words your one language gives you in the other, the forms of two words side by side, texts
that have a model in the other language, and words that only look related.

A part is a class made with (the page, the frame it goes in): it has a `frame` and a `refresh()`, called when it's shown.
Each is made the first time (PARTS)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont, ttk

from scriptorium.forms.beside import SUGGESTED, Beside, beside
from scriptorium.importing import vulgate
from scriptorium.lang.greek import nfc
from scriptorium.lang.languages import LANG_NAMES, lang_of, match_key
from scriptorium.notebook.nodes import KINDS as NODES
from scriptorium.texts import greek_and_latin
from scriptorium.texts.across import SIDES, Across
from scriptorium.texts.greek_and_latin import HalfKnown, Model
from scriptorium.texts.pair_drill import Pair, Round, compare, pick_verse, usual_pairs
from scriptorium.ui import keys
from scriptorium.ui.across_line import to_other
from scriptorium.ui.bookview import LinkText, to_greek
from scriptorium.ui.both_bibles import BothBibles
from scriptorium.ui.form_questions import FormTable
from scriptorium.ui.graph.send import send_button
from scriptorium.ui.half_known import offer_cards
from scriptorium.ui.models_open import open_model
from scriptorium.ui.scroller import Scroller, wrapped
from scriptorium.ui.table import Column, Table
from scriptorium.ui.theme import (ACCENT, ACCENT_HI, BG, F_SMALL, F_UI, GOLD, GOOD, MUTED, ON_ACCENT, SURFACE,
                                  SURFACE_HI, TEXT, TEXT_DIM, WARN, Chip, Clickable, FlatButton, Flow, entry,
                                  greek_family, text_box, ui_font, ui_semibold)

TITLE = "Greek and Latin"
DECK = "Greek and Latin"
ANY = "Any book"


class BothPage:
    """The tab. `part` is the key of the part that's shown, and `built` has those made so far."""

    @staticmethod
    def wanted(app) -> bool:
        """Whether there's anybody to show it to: somebody who studies both."""
        return to_other(app, next(iter(SIDES))) is not None

    def __init__(self, mgr, parent):
        self.mgr, self.app, self.s = mgr, mgr.app, mgr.s
        self.family = greek_family(self.app.root)
        self.across: Across = next(iter(self.app.lexicon.across.values())).across
        s = self.s
        f = self.frame = tk.Frame(parent, bg=BG, padx=int(6 * s), pady=int(8 * s))
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        self.bar = Flow(f)
        self.bar.grid(row=0, column=0, sticky="ew", pady=(0, int(8 * s)))
        self.chips = {key: Chip(self.bar, name, lambda k=key: self.show(k), BG, font=F_SMALL, padx=int(10 * s),
                                pady=int(5 * s))
                      for key, (name, _) in PARTS.items()}
        self.bar.show(*self.chips.values())
        self.built: dict[str, object] = {}
        self.part = self.app.store.setting("both_part")
        self.part = self.part if self.part in PARTS else next(iter(PARTS))

    def page(self, key: str):
        """A part, made now if it hasn't been."""
        if key not in self.built:
            self.built[key] = PARTS[key][1](self, self.frame)
        return self.built[key]

    def show(self, key: str):
        """Show a part. It's remembered. Returns it."""
        self.part = key
        self.app.store.set_setting("both_part", key)
        self.refresh()
        return self.page(key)

    def refresh(self):
        """Called when the tab is shown."""
        its = self.page(self.part)
        for key, chip in self.chips.items():
            chip.set(key == self.part)
        for other in self.built.values():
            if other is not its:
                other.frame.grid_remove()
        its.frame.grid(row=1, column=0, sticky="nsew")
        its.refresh()

    def languages_changed(self):
        """Settings changed the languages you study, or setup installed or removed something: there may be other forms."""
        if "forms" in self.built:
            self.built["forms"].its = []

    def look_up(self, word: str, dictionary: str | None = None):
        """Open a word on the Dictionaries page."""
        self.mgr.show_page("dicts")
        self.mgr.pages["dicts"].look_up(word, dictionary)

    def level(self, key: str) -> int:
        """How well you know a word, by its headword's key."""
        return self.app.vocab.level("L:" + key)


class MatchPairs:
    """Greek words at the left, Latin ones at the right: click one and then the one it goes with."""

    def __init__(self, page: BothPage, parent):
        self.page, self.app, s = page, page.app, page.s
        self.known_only, self.round, self.chosen = False, None, ("", "")
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        wrapped(f, "Click a word, and then the one in the other language that goes with it. The pairs are of the commonest words "
                   "of both languages.", fg=TEXT_DIM, font=F_UI).grid(row=0, column=0, sticky="ew")
        row = tk.Frame(f, bg=BG)
        row.grid(row=1, column=0, sticky="ew", pady=(int(8 * s), int(6 * s)))
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(4 * s)}
        self.which = {False: Chip(row, "Common words", lambda: self.choose(False), BG, **small),
                      True: Chip(row, "Words in my cards", lambda: self.choose(True), BG, **small)}
        for c in self.which.values():
            c.pack(side="left", padx=(0, int(4 * s)))
        self.said = tk.Label(row, bg=BG, fg=MUTED, font=F_SMALL)
        self.said.pack(side="left", padx=(int(10 * s), 0))
        self.scroller = Scroller(f)
        self.scroller.grid(row=2, column=0, sticky="nsew")
        self.board = self.scroller.body
        foot = self.foot = Flow(f)
        foot.grid(row=3, column=0, sticky="ew", pady=(int(10 * s), 0))
        self.again = FlatButton(foot, "Another round", self.start, kind="primary", font=F_SMALL, pady=4)
        self.to_latin = FlatButton(foot, "Cards: Greek → Latin", lambda: self.make_cards("grc"), font=F_SMALL, pady=4)
        self.to_greek = FlatButton(foot, "Cards: Latin → Greek", lambda: self.make_cards("la"), font=F_SMALL, pady=4)

    def refresh(self):
        """Called when it's shown."""
        if self.round is None:
            self.start()

    def choose(self, known_only: bool):
        """Pairs of all the commonest words, or only of those you have a card for in either language."""
        self.known_only = known_only
        self.start()

    def pairs(self) -> list[Pair]:
        """The pairs there are to choose from."""
        its = usual_pairs(self.page.across)
        if self.known_only:
            self.app.vocab.refresh()
            its = [p for p in its if self.page.level(match_key(p.greek)) or self.page.level(match_key(p.latin))]
        return its

    def start(self):
        """A new round."""
        for known, chip in self.which.items():
            chip.set(known == self.known_only)
        self.round, self.chosen = Round(self.page.across, self.pairs()), ("", "")
        for w in self.board.winfo_children():
            w.destroy()
        s, self.tiles = self.page.s, {}
        self.board.columnconfigure((0, 1), weight=1, uniform="pairs")
        for col, words in enumerate((self.round.left, self.round.right)):
            for r, word in enumerate(words):
                t = self.tiles[col, word] = Clickable(self.board, text=word, bg=SURFACE, fg=TEXT, font=(self.page.family, 15),
                                                     cursor="hand2", pady=int(7 * s))
                t.grid(row=r, column=col, sticky="ew", padx=(0, int(10 * s)), pady=(0, int(6 * s)))
                t.bind("<ButtonRelease-1>", lambda e, c=col, w=word: self.click(c, w))
        if not self.round.pairs:
            wrapped(self.board, "None of the commonest words is in your cards yet.", fg=MUTED, font=F_UI).grid(row=0, column=0)
        self.foot.show(*([self.again] if self.round.pairs else []))
        self._say()

    def _say(self):
        r = self.round
        wrong = f" · {len(r.wrong)} wrong" if r.wrong else ""
        self.said.config(text=f"{len(r.done)} of {len(r.pairs)}{wrong}" if r.pairs else "")

    def click(self, col: int, word: str):
        """Choose a word; with one chosen on each side, see whether they go together."""
        r = self.round
        if word in (r.done if col == 0 else r.done.values()):
            return
        now = list(self.chosen)
        now[col] = "" if now[col] == word else word
        self.chosen = tuple(now)
        if all(self.chosen):
            greek, latin = self.chosen
            right = r.match(greek, latin)
            self.chosen = ("", "")
            self._paint()
            for c, w in enumerate((greek, latin)):
                self.tiles[c, w].config(fg=GOOD if right else WARN)
            if not right:
                self.frame.after(900, self._paint)
            elif r.over:
                self._finish()
        else:
            self._paint()
        self._say()

    def _paint(self):
        if not self.frame.winfo_exists():
            return
        for (col, word), t in self.tiles.items():
            if not t.winfo_exists():
                continue
            done = word in (self.round.done if col == 0 else self.round.done.values())
            on = self.chosen[col] == word
            t.config(bg=ACCENT if on else SURFACE_HI if done else SURFACE, fg=ON_ACCENT if on else GOOD if done else TEXT)

    def _finish(self):
        missed = self.round.missed()
        s = self.page.s
        r = len(self.round.left)
        for p in self.round.pairs:
            line = tk.Frame(self.board, bg=BG)
            line.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(int(8 * s) if r == len(self.round.left) else 0, 0))
            tk.Label(line, text=f"{p.greek}  {p.latin}", bg=BG, fg=WARN if p in missed else TEXT, font=(self.page.family, 12)
                     ).pack(side="left")
            wrapped(line, p.gloss or (self.page.across.word(p.greek).gloss if self.page.across.word(p.greek) else ""),
                    fg=MUTED,
                    font=F_SMALL).pack(side="left", fill="x", expand=True, padx=(int(10 * s), 0))
            r += 1
        self.foot.show(self.again, self.to_latin, self.to_greek)

    def make_cards(self, front: str):
        """Make cards of the pairs you had wrong, or of all of them if you had none wrong: this language on the front."""
        pairs = self.round.missed() or self.round.pairs
        n = sum(cross_card(self.app, {"grc": p.greek, "la": p.latin}[front]) for p in pairs)
        self.app.changed()
        self.said.config(text=f"{n} card{'' if n == 1 else 's'} in the deck {DECK}." if n else
                         f"They're in the deck {DECK} already.")


def cross_card(app, word: str) -> bool:
    """Make a card with a word on the front and its translation on the back, in the deck for that. False if there is one."""
    its = to_other(app, lang_of(word))
    found = its.across.word(word) if its is not None else None
    said = its.across.said_of(found, 4) if found else []
    if not said:
        return False
    back = f"{SIDES[found.lang].name}: {', '.join(said)}" + (f"\n{found.gloss}" if found.gloss else "")
    if app.store.db.execute("SELECT 1 FROM cards WHERE deck=? AND front=?", (DECK, found.head)).fetchone():
        return False
    app.store.add(found.head, back, DECK)
    return True


class PutVerse:
    """A verse of the New Testament or the Psalms to put into the other language, and then to compare with the Bible's."""
    LOOKS = {"same": ("as it is there", GOOD), "form": ("another form", GOLD), "sense": ("another word for it", ACCENT_HI)}

    def __init__(self, page: BothPage, parent):
        self.page, self.app, s, fam = page, page.app, page.s, page.family
        self.to, self.verse = "la", None
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(4, weight=1)
        self.about = wrapped(f, "Put the verse into the other language, and see what the Bible has. Yours may be as good: a program "
                                "compares the words, and knows nothing of their order.", fg=TEXT_DIM, font=F_UI)
        self.about.grid(row=0, column=0, sticky="ew")
        row = tk.Frame(f, bg=BG)
        row.grid(row=1, column=0, sticky="ew", pady=(int(8 * s), int(6 * s)))
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(4 * s)}
        self.ways = {lang: Chip(row, f"Into {LANG_NAMES[lang]}", lambda x=lang: self.choose(x), BG,
                                **small) for lang in reversed(SIDES)}
        for c in self.ways.values():
            c.pack(side="left", padx=(0, int(4 * s)))
        books = [b for b in vulgate.books().values() if b.by and b.code in page.across.codes()]
        self.codes = {b.title: b.code for b in books}
        self.book = ttk.Combobox(row, state="readonly", values=[ANY, *self.codes], width=18, font=F_UI)
        self.book.current(0)
        self.book.pack(side="left", padx=(int(8 * s), 0))
        self.book.bind("<<ComboboxSelected>>", lambda e: self.next())
        styles = {"": {"font": F_UI, "foreground": TEXT_DIM}, "g": {"font": (fam, 16), "foreground": TEXT},
                  "la": {"font": (fam, 16), "foreground": TEXT}, "b": {"font": ui_semibold(10), "foreground": TEXT_DIM},
                  "note": {"font": F_SMALL, "foreground": MUTED}}
        self.shown = LinkText(f, styles, s, bg=SURFACE, on_word=lambda w, e: page.look_up(w), padx=16, pady=10)
        self.shown.t.config(height=3)
        self.shown.t.bind("<Configure>", lambda e: self._fit(), add="+")
        self.shown.frame.grid(row=2, column=0, sticky="ew")
        self.box = text_box(f, 2)
        self.box.config(font=(fam, 14))
        self.box.grid(row=3, column=0, sticky="ew", pady=(int(8 * s), 0))
        keys.bind(self.box, "every.done", lambda e: (self.compare(), "break")[1])
        self.answer = LinkText(f, styles, s, bg=BG, on_word=lambda w, e: page.look_up(w), padx=4, pady=8)
        for how, (_, colour) in self.LOOKS.items():
            self.answer.t.tag_configure("how_" + how, foreground=colour)
        self.answer.frame.grid(row=4, column=0, sticky="nsew")
        foot = Flow(f)
        foot.grid(row=5, column=0, sticky="ew", pady=(int(8 * s), 0))
        foot.show(FlatButton(foot, "Compare", self.compare, kind="primary", font=F_SMALL, pady=4),
                  FlatButton(foot, "Another verse", self.next, font=F_SMALL, pady=4),
                  FlatButton(foot, "The whole chapter", self.chapter, kind="ghost", font=F_SMALL, pady=4))

    def refresh(self):
        """Called when it's shown."""
        if self.verse is None:
            self.next()

    def choose(self, to: str):
        """Put it into this language."""
        self.to = to
        self.next()

    def next(self):
        """Another verse."""
        import random
        code = self.codes.get(self.book.get())
        self.show(pick_verse(self.page.across, random.Random(), (code,) if code else ()))

    def show(self, verse):
        """Show a verse to be put into the other language."""
        self.verse = verse
        for lang, chip in self.ways.items():
            chip.set(lang == self.to)
        self.shown.clear()
        self.answer.clear()
        self.box.delete("1.0", "end")
        if verse is None:
            self.shown.write("There's no verse of a good length here. Choose another book.", "s_")
        else:
            self.shown.write(name_of(verse) + "\n", "s_b")
            style, text = {"la": ("g", verse.greek), "grc": ("la", verse.latin)}[self.to]
            self.shown.runs([[text, style]])
        self.shown.done()
        self.answer.done()
        self.about.grid()
        self._fit()

    def _fit(self):
        """Make the verse's part as high as the verse."""
        t = self.shown.t
        high = t.count("1.0", "end", "ypixels")
        high = high[0] if isinstance(high, tuple) else high or 0
        lines = min(8, -(-high // tkfont.Font(font=t.cget("font")).metrics("linespace")))       # (of the box's own font)
        if lines and int(t.cget("height")) != lines:
            t.config(height=lines)

    def compare(self):
        """Show the Bible's beside yours, with the words they share."""
        if self.verse is None:
            return
        typed = nfc(self.box.get("1.0", "end").strip())
        typed = {"grc": to_greek, "la": str}[self.to](typed)
        lex = self.app.lexicon

        def heads(form: str) -> set[str]:
            return {match_key(lemma) for lemma,
                    _ in lex.of(form).morph.headwords(form)} if lex.of(form).morph.available else set()
        its = compare(typed, self.verse, self.to, heads, self.page.across)
        self.about.grid_remove()                        # (it has been read by now, and the answer needs the room)
        lt = self.answer
        lt.clear()
        style, theirs = {"la": ("la", self.verse.latin), "grc": ("g", self.verse.greek)}[self.to]
        for label, text, words in (("The Bible", theirs, its.theirs), ("Yours", typed, its.yours)):
            if not text:
                continue
            lt.write(label + "\n", "s_b")
            done = 0
            for w in words:
                lt.runs([[text[done:w.start], style]])
                lt.runs([[text[w.start:w.end], style]], ("how_" + w.how,) if w.how else ())
                done = w.end
            lt.runs([[text[done:] + "\n", style]])
        if typed:
            lt.write(f"\nYou have {its.right} of its {len(its.theirs)} words.  ", "s_note")
            for how, (says, _) in self.LOOKS.items():
                lt.write(says, "s_note", "how_" + how)
                lt.write("   ", "s_note")
        lt.done()
        lt.t.yview_moveto(0)

    def chapter(self):
        """Open the chapter in both languages, at this verse."""
        if self.verse is not None:
            BothBibles.show(self.app, self.verse.book, self.verse.cite, self.page.mgr.top)


def name_of(verse) -> str:
    """"John 1:1"."""
    title = next((b.title for b in vulgate.books().values() if b.code == verse.book), verse.book)
    return f"{title} {verse.cite.replace('.', ':')}"


class HalfKnownWords:
    """The words you haven't got yet that a word you know in the other language gives you a start on."""

    def __init__(self, page: BothPage, parent):
        self.page, self.app, s = page, page.app, page.s
        self.lang, self.rows = "la", []
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)
        row = tk.Frame(f, bg=BG)
        row.grid(row=0, column=0, sticky="ew")
        small = {"font": F_SMALL, "padx": int(10 * s), "pady": int(4 * s)}
        self.ways = {lang: Chip(row, f"{LANG_NAMES[lang]}, from your {side.name}", lambda x=lang: self.choose(x), BG, **small)
                     for lang, side in reversed(SIDES.items())}
        for c in self.ways.values():
            c.pack(side="left", padx=(0, int(4 * s)))
        self.said = wrapped(f, "", fg=TEXT_DIM, font=F_UI)
        self.said.grid(row=1, column=0, sticky="ew", pady=(int(8 * s), int(6 * s)))
        self.table = Table(f, [Column("Word", 130), Column("Meaning", 200, wide=True), Column("You know", 120),
                               Column("How", 160)], s, page.family, self.open_word)
        self.table.grid(row=3, column=0, sticky="nsew")
        foot = Flow(f)
        foot.grid(row=4, column=0, sticky="ew", pady=(int(8 * s), 0))
        foot.show(FlatButton(foot, "Make cards of them…", self.make_cards, kind="primary", font=F_SMALL, pady=4),
                  FlatButton(foot, "Dictionary entry", self.open_word, font=F_SMALL, pady=4))

    def refresh(self):
        """Called when it's shown: your cards may have changed."""
        self.choose(self.lang)

    def choose(self, lang: str):
        """List this language's."""
        self.lang = lang
        for x, chip in self.ways.items():
            chip.set(x == lang)
        self.app.vocab.refresh()
        self.rows: list[HalfKnown] = greek_and_latin.half_known(self.page.across, lang, self.page.level)
        self.table.fill((h.word, h.gloss, h.by, h.how) for h in self.rows)
        name, other, n = LANG_NAMES[lang], SIDES[lang].name, len(self.rows)
        self.said.config(text=f"{n:,} {name} word{'' if n == 1 else 's'} you haven't got {'is' if n == 1 else 'are'} kin to {other} words "
                              f"you know, or went from one language to the other. The commonest come first." if n else
                         f"Nothing here yet: it lists the {name} words that the {other} words you know give you a start on, so it "
                         f"fills up as you learn {other}.")

    def open_word(self):
        """Open the entry of the word chosen."""
        i = self.table.chosen()
        if i is not None:
            self.page.look_up(self.rows[i].word, SIDES[self.lang].dictionary)

    def make_cards(self):
        """Open the window that makes cards of them."""
        if self.rows:
            offer_cards(self.app, self.page.mgr.top, self.lang, self.rows, self.refresh)


class FormsBeside:
    """The forms of a Greek and a Latin word side by side, with the endings that are the same lit up."""

    def __init__(self, page: BothPage, parent):
        self.page, self.app, s, fam = page, page.app, page.s, page.family
        self.words, self.name, self.its = SUGGESTED[0], "", []
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)
        row = tk.Frame(f, bg=BG)
        row.grid(row=0, column=0, sticky="ew")
        self.boxes = []
        for lang in SIDES:
            box = entry(row, width=14)
            box.config(font=(fam, 13))
            box.pack(side="left", ipady=3, ipadx=5, padx=(0, int(8 * s)))
            box.bind("<Return>", lambda e: self.typed())
            self.boxes.append(box)
        FlatButton(row, "Show", self.typed, kind="primary", font=F_SMALL, pady=4).pack(side="left")
        self.suggest = ttk.Combobox(row, state="readonly", values=[f"{a}, {b}" for a, b in SUGGESTED], width=18,
                                    font=(fam, 11))
        self.suggest.set("Some to begin with")
        self.suggest.pack(side="left", padx=(int(12 * s), 0))
        self.suggest.bind("<<ComboboxSelected>>", lambda e: self.show(*SUGGESTED[self.suggest.current()]))
        send_button(row, self.app, self._to_send, font=F_SMALL, pady=4).pack(side="right")
        self.tables = Flow(f, gap=4)
        self.tables.grid(row=1, column=0, sticky="ew", pady=(int(8 * s), 0))
        self.note = wrapped(f, "", fg=TEXT_DIM, font=F_UI)
        self.note.grid(row=2, column=0, sticky="ew", pady=(int(8 * s), int(8 * s)))
        self.scroller = Scroller(f)
        self.scroller.grid(row=3, column=0, sticky="nsew")

    def refresh(self):
        """Called when it's shown."""
        if not self.its:
            self.show(*self.words)

    def typed(self):
        """Show the words in the boxes. One left empty is the other's usual translation."""
        greek, latin = (b.get().strip() for b in self.boxes)
        greek = to_greek(greek)
        if greek and not latin:
            latin = self._usual(greek)
        elif latin and not greek:
            greek = self._usual(latin)
        self.show(greek, latin)

    def _usual(self, word: str) -> str:
        found = self.page.across.word(word)
        return next(iter(self.page.across.said_of(found, 1)), "") if found else ""

    def show(self, greek: str, latin: str):
        """Put two words' forms side by side."""
        for box, word in zip(self.boxes, (greek, latin)):
            box.delete(0, "end")
            box.insert(0, word)
        forms, found = self.app.forms, []
        for lang, word in zip(SIDES, (greek, latin)):
            found.append(forms.paradigm(lang, word) if word and forms.available(lang) else None)
        self.words, self.found = (greek, latin), found
        self.its = beside(*found) if all(found) else []
        self.name = ""
        for w in self.tables.winfo_children():
            w.destroy()
        s = self.page.s
        names = list(dict.fromkeys(x.name for x in self.its))
        self.chips = {n: Chip(self.tables, n, lambda n=n: self.choose(n), BG, font=F_SMALL, padx=int(8 * s),
                              pady=int(4 * s)) for n in names}
        self.tables.show(*(self.chips.values() if len(names) > 1 else ()))
        if self.its:
            self.choose(names[0])
            return
        self._clear()
        missing = next((w for w, p in zip((greek, latin), found) if p is None), "")
        self.note.config(text=f"I have no table of the forms of {missing}." if missing and all((greek, latin)) else
                         "One of them is a verb and the other isn't." if all(found) else
                         "Type a Greek word, a Latin one, or both, and press Enter.")

    def _clear(self):
        for w in self.scroller.body.winfo_children():
            w.destroy()

    def choose(self, name: str):
        """Show one pair of tables."""
        self.name = name
        for n, chip in self.chips.items():
            chip.set(n == name)
        self._clear()
        x: Beside = next(b for b in self.its if b.name == name)
        s, body = self.page.s, self.scroller.body
        self.note.config(text=" ".join(t for t in (x.note, ("Lit up: " + x.why) if x.why else "") if t))
        body.columnconfigure((0, 1), weight=1, uniform="beside")
        for col, (p, table, same) in enumerate(zip(self.found, (x.greek, x.latin), x.same)):
            side = tk.Frame(body, bg=SURFACE, padx=int(14 * s), pady=int(12 * s))
            side.grid(row=0, column=col, sticky="nsew", padx=(0, int(10 * s)))
            side.columnconfigure(0, weight=1)
            tk.Label(side, text=p.lemma, bg=SURFACE, fg=TEXT, font=(self.page.family, 16, "bold"), anchor="w"
                     ).grid(row=0, sticky="ew")
            wrapped(side, table.title if table else f"{LANG_NAMES[p.lang]} has no such form.", fg=MUTED, font=F_SMALL
                    ).grid(row=1, sticky="ew", pady=(0, int(6 * s)))
            if table:
                FormTable(side, p, table, self.page.family, same).grid(row=2, sticky="ew")
        self.scroller.to_top()

    def _to_send(self):
        return [(w, NODES["forms"].of(lang, w)) for lang, w, p in zip(SIDES, self.words,
                                                                      self.found) if p] if self.its else None


class SideBySide:
    """The Bible in both languages, and texts whose model is in the other language, to open together."""

    def __init__(self, page: BothPage, parent):
        self.page, self.app, s = page, page.app, page.s
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        head = tk.Frame(f, bg=SURFACE, padx=int(16 * s), pady=int(12 * s))
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        tk.Label(head, text="The Bible in Greek and Latin", bg=SURFACE, fg=TEXT, font=ui_semibold(12),
                 anchor="w").grid(row=0, sticky="ew")
        wrapped(head, "Verse by verse, with the words that go together lit as you point. It comes with Scriptorium, so there's "
                      "nothing to download.", fg=TEXT_DIM, font=F_SMALL).grid(row=1, sticky="ew")
        FlatButton(head, "Open", lambda: BothBibles.show(self.app, parent=page.mgr.top), kind="primary", font=F_SMALL, pady=4
                   ).grid(row=0, column=1, rowspan=2, padx=(int(12 * s), 0))
        wrapped(f, "Latin that has a Greek text behind it. Open the two beside each other, at the same place.",
                fg=TEXT_DIM, font=F_UI
                ).grid(row=1, column=0, sticky="ew", pady=(int(12 * s), int(6 * s)))
        self.models = greek_and_latin.models()
        self.table = Table(f, [Column("What it is", 250, wide=True), Column("Latin", 180), Column("Greek", 180)], s,
                           page.family, self.open)
        self.table.grid(row=2, column=0, sticky="nsew")
        self.table.tree.bind("<<TreeviewSelect>>", lambda e: self._note())
        self.note = wrapped(f, "", fg=TEXT_DIM, font=F_UI)
        self.note.grid(row=3, column=0, sticky="ew", pady=(int(8 * s), 0))
        foot = Flow(f)
        foot.grid(row=4, column=0, sticky="ew", pady=(int(8 * s), 0))
        self.btn = FlatButton(foot, "Open both", self.open, kind="primary", font=F_SMALL, pady=4)
        foot.show(self.btn)
        self.table.fill((m.title, place_name(self.app, *m.side("la")), place_name(self.app,
                                                                                  *m.side("grc"))) for m in self.models)

    def refresh(self):
        """Called when it's shown: the library may have changed."""
        self._note()

    def choose(self, urn: str):
        """Choose the first one that a text has a part in."""
        i = next((i for i, m in enumerate(self.models) if urn in (m.latin, m.greek)), None)
        if i is not None:
            self.table.choose(i)
            self._note()

    def chosen(self) -> Model | None:
        """The one that's chosen."""
        i = self.table.chosen()
        return self.models[i] if i is not None else None

    def _note(self):
        m = self.chosen()
        have = {w["urn"] for w in self.app.library.works()}
        missing = [x for x in (m.latin, m.greek) if x not in have] if m else []
        self.note.config(text=m.note if m else "")
        self.btn.config(text="Open both" if not missing else "Import both…" if len(missing) > 1 else
                          f"Import the {LANG_NAMES['la' if missing[0] == m.latin else 'grc']} one…")

    def open(self):
        """Open the two beside each other, or get what's missing first."""
        if (m := self.chosen()) is not None:
            open_model(self.app, m, self.page.mgr.top, self.refresh)


def place_name(app, urn: str, place: tuple[str, ...]) -> str:
    """"Aeneid 1.1–1.7", as the library, the catalog or the lists name the text."""
    from scriptorium.texts import profiles
    w = app.library.work(urn) or profiles.names_of(urn)
    title = (w or {}).get("title") or urn.split(":")[-1]
    return f"{title} {'–'.join(place)}".strip()


class Lookalikes:
    """Words that look related and aren't."""

    def __init__(self, page: BothPage, parent):
        self.page, s, fam = page, page.s, page.family
        f = self.frame = tk.Frame(parent, bg=BG)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        wrapped(f, "These look like one word in two languages. They aren't, whatever the ancients thought.", fg=TEXT_DIM,
                font=F_UI
                ).grid(row=0, column=0, sticky="ew", pady=(0, int(6 * s)))
        styles = {"": {"font": ui_font(11), "foreground": TEXT_DIM}, "gb": {"font": (fam, 14, "bold"), "foreground": TEXT},
                  "g": {"font": (fam, 12), "foreground": TEXT}, "lab": {"font": (fam, 14, "bold"), "foreground": TEXT}}
        self.text = LinkText(f, styles, s, bg=BG, on_word=lambda w, e: page.look_up(w), padx=4, pady=4)
        self.text.frame.grid(row=1, column=0, sticky="nsew")
        self.text.t.tag_configure("gap", spacing3=int(10 * s))
        for x in greek_and_latin.lookalikes():
            self.text.runs([[x.greek, "gb"], ["   ", ""], [x.latin, "lab"], [f"\n{x.why}", ""]])
            self.text.write("\n", "s_", "gap")
        self.text.done()

    def refresh(self):
        """Called when it's shown. There's nothing to bring up to date."""


# {its key: (its name, its class)}, in the order they're shown
PARTS = {"match": ("Match pairs", MatchPairs), "verse": ("Translate a verse", PutVerse), "half": ("Words you half know",
                                                                                            HalfKnownWords),
         "forms": ("Forms side by side", FormsBeside), "texts": ("Texts side by side", SideBySide),
         "alike": ("Lookalikes", Lookalikes)}
