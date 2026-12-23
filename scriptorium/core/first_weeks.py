"""The first weeks of a language, in five steps: its letters, its commonest words, the first forms, sentences, and a page of
a real text. What's kept is only which steps you've ticked yourself; the rest is counted from what you've done.

It's for new learners, so it isn't shown to somebody who knows a good many words already, unless they ask for it
(Settings)."""
from __future__ import annotations

import json
from typing import NamedTuple

from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.lang.languages import lang_of, lang_of_urn

LETTERS, WORDS, FORMS, SENTENCES, PAGE = STEPS = ("letters", "words", "forms", "sentences", "page")
WANTED = {WORDS: 50, SENTENCES: 10}         # how many words to know, and sentences to read
LEARNER = 300                               # with fewer words than this, you're new to a language


class Step(NamedTuple):
    """A step, and how far you are with it: `have` out of `want` where there's something to count (else want is 0)."""
    key: str
    done: bool
    ticked: bool = False        # you said so yourself
    have: int = 0
    want: int = 0


def words_known(vocab, lang: str) -> int:
    """How many words of a language you know, by your cards."""
    vocab.refresh()
    return sum(level >= KNOWN_FROM and lang_of(unit[2:]) == lang for unit, level in vocab.levels.items())


class FirstWeeks:
    """How far you are."""

    def __init__(self, store):
        self.store = store

    # ------------------------------------------------------------ what's kept
    def _kept(self, setting: str) -> dict:
        try:
            its = json.loads(self.store.setting(setting) or "{}")
        except ValueError:
            its = {}
        return its if isinstance(its, dict) else {}

    def ticked(self, lang: str) -> list[str]:
        """The steps of a language you've ticked yourself."""
        its = self._kept("first_weeks_ticked").get(lang, [])
        return [s for s in STEPS if s in its]

    def tick(self, lang: str, step: str, on: bool = True):
        """You can do this step already, or you can't after all."""
        kept = self._kept("first_weeks_ticked")
        its = set(self.ticked(lang)) - {step} | ({step} if on else set())
        self.store.set_setting("first_weeks_ticked", json.dumps({**kept, lang: [s for s in STEPS if s in its]}))

    def sentences_read(self, lang: str) -> int:
        """How many sentences you've read on the Sentences tab, as far as they're counted: up to the number wanted."""
        n = self._kept("sentences_read").get(lang, 0)
        return n if isinstance(n, int) else 0

    def count_sentence(self, lang: str):
        """You've read another one."""
        n = self.sentences_read(lang)
        if n < WANTED[SENTENCES]:
            self.store.set_setting("sentences_read", json.dumps({**self._kept("sentences_read"), lang: n + 1}))

    # ------------------------------------------------------------ whether it's shown
    def shown(self, vocab) -> bool:
        """Whether to show it: what you've chosen, or else, whether you're new to a language you study."""
        chosen = self.store.setting("first_weeks")
        if chosen in ("0", "1"):
            return chosen == "1"
        return any(words_known(vocab, lang) < LEARNER for lang in self.store.languages())

    def show(self, on: bool):
        """Show it from now on, or don't."""
        self.store.set_setting("first_weeks", int(on))

    # ------------------------------------------------------------ how far you are
    def steps(self, lang: str, vocab, pages: set[str]) -> list[Step]:
        """The steps of a language, in order. pages: the texts you've read a page of, or finished something of."""
        ticked, words, read = self.ticked(lang), words_known(vocab, lang), self.sentences_read(lang)
        out = []
        for key in STEPS:
            have = {WORDS: words, SENTENCES: read}.get(key, 0)
            want = WANTED.get(key, 0)
            did = have >= want if want else key == PAGE and any(lang_of_urn(u) == lang for u in pages)
            out.append(Step(key, did or key in ticked, key in ticked and not did, min(have, want), want))
        return out
