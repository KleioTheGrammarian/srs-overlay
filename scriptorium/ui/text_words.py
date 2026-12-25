"""The words of a text, and what can be done with one: what the reader's window and the Saved Quotes tab have in
common.

A WordPanel, with its Grammar tab, and the dialogs for adding a card and choosing a headword are given a
TextWords and work on the word chosen in it, so they're the same wherever the text is shown."""
from __future__ import annotations

import bisect
from typing import TYPE_CHECKING

from scriptorium.core.vocab import level_colors
from scriptorium.lang.languages import lang_of, lang_of_urn, match_key
from scriptorium.lang.parses import case_of, word_class
from scriptorium.texts import names
from scriptorium.texts.library import work_names
from scriptorium.texts.parsed import Parsed
from scriptorium.texts.passages import paginate, sentence_around, shorten
from scriptorium.ui.form_card import FormCardDialog
from scriptorium.ui.graph.send import add_send, of_word
from scriptorium.ui.parse_dialog import FixParseDialog
from scriptorium.ui.reader_dialogs import AddWordDialog, FixHeadwordDialog
from scriptorium.ui.theme import greek_family
from scriptorium.ui.word_profile import WordProfile

if TYPE_CHECKING:
    import tkinter as tk

    from scriptorium.ui.word_panel import WordPanel


def word_at(t: tk.Text, x: int, y: int, words: list) -> int | None:
    """Which word of a text box is at x, y, as its number in `words`, or None if there's none. `words` are in
    order, each a tuple that begins with where the word starts in the box and where it ends."""
    idx = t.index(f"@{x},{y}")
    bb = t.bbox(idx)
    if not bb or not (bb[0] - 1 <= x <= bb[0] + bb[2] + 1 and bb[1] <= y <= bb[1] + bb[3]):
        return None
    r = t.count("1.0", idx, "indices")          # counts the scansion strips, as "+Nc" does
    at = (r[0] if isinstance(r, tuple) else r) or 0
    k = bisect.bisect_right(words, at, key=lambda w: w[0]) - 1
    return k if k >= 0 and words[k][0] <= at < words[k][1] else None


class TextWords:
    """A text of the library with words to click: the base of Reader and of QuoteWords. Each has its window
    (`top`) and its side panel (`panel`), and shows some of the text: `spans` has every word shown, as (where it
    starts in the text box, where it ends, what's known about it). That last is a dict (its form, headword,
    parse, level and so on) that the panel and the dialogs are given; `sel` is the chosen word's."""
    PAGE, TEXT = "this page", "the text"                # what the Grammar tab calls them
    top: tk.Misc
    panel: WordPanel

    def __init__(self, app, urn: str):
        self.app, self.urn = app, urn
        self.lib, self.lex, self.vocab = app.library, app.lexicon, app.vocab
        self.s = app.scale
        self.lang = lang_of_urn(urn)                    # "grc" or "la"
        self.family = greek_family(app.root)
        self.level_colors = level_colors(app.store)     # yours, or the usual ones
        self.spans: list[tuple[int, int, dict]] = []
        self.sel: dict | None = None
        self._parsed: Parsed | None = None
        self.can_fix = True                             # can its words be given other headwords?
        self.read()

    def read(self):
        """Read the text from the library."""
        self.work = self.lib.work(self.urn) or {"author": "", "title": self.urn}
        self.author_name, self.title_name = work_names(self.work)
        self.passages = self.lib.passages(self.urn)
        self.pages = paginate(self.passages)
        self.page = 0
        self.lemmas, self.morphs = self.lib.lemmas(), self.lib.morphs()
        self.sections = self.lib.sections(self.urn)     # sections starting inside paragraphs

    # ------------------------------------------------------------ its words
    def parsed(self) -> Parsed:
        """What its words are (texts/parsed.py), with your fixes as they are now."""
        got, morph = self._parsed, self.lex.part(self.lang).morph
        if got is None or got.fixes is not self.vocab.fixed or got.lemmas is not self.lemmas or got.morph is not morph:
            got = self._parsed = Parsed(self.lang, self.lemmas, self.morphs, morph, self.vocab.fixed)
        return got

    def token_info(self, pidx: int, s0: int, e0: int, lid, mid, text: str) -> dict:
        """What's known of a word of the text: its form, headword, parse and level, with your headword and parse fixes."""
        form = text[s0:e0]
        seq = self.passages[pidx][0]
        parsed = self.parsed()
        lemma, lk, pos, _ = parsed.as_read(form, lid, mid)
        info = {"form": form, "form_key": parsed.form_key(form), "seq": seq, "orig_lemma": lemma, "orig_key": lk,
                "orig_pos": pos, "pidx": pidx, "start": s0, "end": e0, "unit": None, "level": None,
                "lid": lid, "mid": mid}
        lemma, lk, pos, feats, fixed, parse_fixed = parsed.word(form, lid, mid, self.urn, seq, s0)
        info["parse_fixed"] = parse_fixed
        kind = self.vocab.kind(lemma, pos, bool(fixed))
        if kind == "name" and not fixed and lemma[:1].islower():
            lemma = self.lex.name_of(lemma) or lemma        # (as Vocab.resolve has it: Μῆδος, not μῆδος)
        # wclass: its part of speech (a name, whatever the parse says, when it's counted as one)
        info.update(lemma=lemma, key=lk, pos=pos, feats=feats, case=case_of(pos, feats), fixed=fixed, kind=kind,
                    wclass="PROPN" if kind == "name" else word_class(pos, self.lang))
        if kind == "word" and lk:
            u = self.vocab.unit_for(lk, form)
            info["unit"], info["level"] = u, self.vocab.level(u)
            info["tag"] = f"L{info['level']}"
        else:
            info["tag"] = {"name": "name", "unrec": "unrec"}.get(kind, "unk")
        return info

    def about_name(self, info: dict) -> str:
        """Who or what a name in the text is (texts/names.py). If nothing says, what it means as an ordinary word: some
        words with a capital aren't names."""
        lemma = info["lemma"] or info["form"]
        after = self.passages[info["pidx"]][3][info["end"]:info["end"] + 40]
        said = names.who(lemma, self.lex, info["form"], self.urn or self.work.get("urn") or "", after)
        if said or not lemma[:1].isupper():
            return said or self.lex.gloss(lemma)
        word = self.lex.gloss(lemma)
        return f"as an ordinary word: {word}" if word else ""

    def find(self, pidx, start) -> int | None:
        """Which word starts at this place in this passage, as its number in `spans`, or None."""
        for k, (_, _, info) in enumerate(self.spans):
            if info["pidx"] == pidx and info["start"] == start:
                return k
        return None

    def shows(self, q) -> bool:
        """Whether a passage that the grammar quotes (a Quote of grammar/links.py) is on the page that's showing."""
        lo, hi = self.pages[self.page] if self.pages else (0, 0)
        return lo <= q.pidx < hi

    # what each does in its own way
    def select(self, k: int):
        """Choose a word, by its number in `spans`, and show it in the panel."""
        raise NotImplementedError

    def clear_selection(self):
        """Choose no word."""
        raise NotImplementedError

    def cards_changed(self):
        """Cards were added, edited or reviewed, or a headword fixed: show the words as they are now."""
        raise NotImplementedError

    def go_to(self, pidx: int, start: int):
        """Show a word of the text, by its passage and where it starts there, and choose it."""
        raise NotImplementedError

    def go_to_citation(self, cite):
        """Show what a grammar quotes from this text, or the place it names."""
        raise NotImplementedError

    # ------------------------------------------------------------ what can be done with one
    def word_menu(self, m, info: dict):
        """What can be done with a word."""
        lemma = info["lemma"] or info["form"]
        part = self.lex.part(lang_of(lemma))
        m.add_command(label=f"Look up {lemma}", command=lambda: self.panel.show_dict(lemma, part.SMALL))
        m.add_command(label=f"Open the {part.DICTS[part.BIG]} entry for {lemma}",
                      command=lambda: self.panel.show_dict(lemma, part.BIG))
        m.add_command(label=f"What {self.panel.grammar.name} has on it", command=self.panel.show_grammar)
        if info["lemma"] and info["kind"] != "unrec":
            m.add_command(label=f"How {lemma} is used: its profile", command=lambda: self.word_profile(info))
        if info["unit"]:
            m.add_separator()
            ids = self.vocab.cards.get(info["unit"], [])
            if ids and info["unit"] not in self.vocab.asleep:
                m.add_command(label="Edit its card…", command=lambda: self.edit_card(ids[0]))
                m.add_command(label="Add another card for it…", command=self.add_selected)
            else:
                m.add_command(label=f"Add {self.panel.card_word(info)} to cards…", command=self.add_selected)
            if self.form_said(info):
                m.add_command(label=f"Make a card of the form {info['form']}…", command=self.add_form)
            split = self.panel.split_label(info)
            if split:
                m.add_command(label=split, command=self.toggle_split)
        if self.can_fix and info["kind"] in ("word", "name", "unrec"):
            m.add_separator()
            m.add_command(label="Choose its headword…" if info["kind"] == "unrec"
                          else "Wrong headword? Choose another…", command=self.fix_headword)
            if info["fixed"]:
                m.add_command(label=f"Back to the lemmatizer's {info['orig_lemma'] or info['form']}",
                              command=self.unfix_headword)
            if info["kind"] != "unrec":
                m.add_command(label="Wrong parse? Choose another…", command=self.fix_parse)
        add_send(m, self.app, of_word(self.app, info, self.urn), self.top)
        m.add_separator()
        m.add_command(label="Copy word", command=lambda: self.copy(info["form"]))
        m.add_command(label="Copy sentence", command=lambda: self.copy(self.context(info)[0]))

    def word_profile(self, info: dict):
        """Open a word's profile: who uses it, in which forms and with which words."""
        WordProfile.show(self.app, info["lemma"], info["key"], self.top)

    def copy(self, text: str):
        """Put a text on the clipboard."""
        self.top.clipboard_clear()
        self.top.clipboard_append(text)

    def add_selected(self):
        """Open the window for adding the chosen word to your cards."""
        if self.sel and self.sel["unit"]:
            AddWordDialog(self, self.sel)

    def form_said(self, info: dict) -> list[str]:
        """What a word's form is here, in words, if it's worth a card of its own: the headword isn't."""
        if not info["lemma"] or match_key(info["form"]) == match_key(info["lemma"]):
            return []
        return self.app.forms.said(self.lang, info["lemma"], info["form"], info["pos"], info["feats"])

    def add_form(self):
        """Open the window for making a card of the chosen word's form."""
        info = self.sel
        said = self.form_said(info) if info else []
        if said:
            sentence, cite = self.context(info)
            FormCardDialog(self.app, self.top, self.lang, info["form"], info["lemma"], said, sentence, cite,
                           self.cards_changed, self.panel.w_dialect.said)

    def edit_card(self, card_id: int):
        """Open one of your cards to change it."""
        card = self.app.store.get(card_id)
        if card:
            self.app.open_card_dialog(card=card, on_saved=self.cards_changed)

    def fix_headword(self):
        """Open the window for choosing the chosen word's headword."""
        if self.sel and self.sel["kind"] in ("word", "name", "unrec"):
            FixHeadwordDialog(self, self.sel)

    def unfix_headword(self):
        """Take back your choice of headword for the chosen word, here or everywhere, whichever it was made
        for."""
        info = self.sel
        if not info or not info["fixed"]:
            return
        if info["fixed"] == "here":
            self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], None, urn=self.urn,
                                         seq=info["seq"], start=info["start"])
        else:
            self.app.store.set_lemma_fix(info["form_key"], info["orig_key"], None)
        self.app.changed()
        self.cards_changed()

    def fix_parse(self):
        """Open the window for choosing what form the chosen word is in."""
        if self.sel and self.sel["kind"] in ("word", "name"):
            FixParseDialog(self, self.sel)

    def fixed(self, info: dict):
        """You corrected this word's headword or parse: show it as it is now, and still chosen."""
        self.app.changed()
        self.cards_changed()
        k = self.find(info["pidx"], info["start"])
        if k is not None:
            self.select(k)

    def toggle_split(self):
        """Count the chosen form as a word of its own, or as part of its headword again."""
        info = self.sel
        if not info or not info["unit"]:
            return
        on = not self.vocab.is_split(info["key"], info["form"])
        self.vocab.set_split(info["key"], info["form"], on)
        self.app.changed()
        self.cards_changed()

    def context(self, info) -> tuple[str, str]:
        """(the sentence a word is in, its citation): the same sentence a search for the
        word shows (concordance.py)"""
        n, i = len(info["form"]), info["pidx"]
        page = next((a, b) for a, b in self.pages if a <= i < b)
        sent, at, cite, _ = sentence_around(self.passages, i, info["start"], n, page, self.sections)
        sent, _ = shorten(sent, [(at, at + n)])
        label = ", ".join(filter(None, (self.author_name, f"{self.title_name} {cite}".strip())))
        return sent, label
