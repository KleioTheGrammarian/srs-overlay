"""After a text was read again: what's kept in cards.db about places in it goes where those places are now."""
from __future__ import annotations

import json
import sqlite3

from scriptorium.lang.languages import match_key
from scriptorium.texts.finished import Finished
from scriptorium.texts.moves import now_at
from scriptorium.texts.notes import Now, Notes


def carry_over(store, library) -> None:
    """Move your notes, what you've finished, the headwords and parses you chose for single words, and where you stopped typing in
    MnemoType, in the texts whose passages moved when they were imported again (Library.moved). A word that's no longer
    there loses its own, as another word is there now. The ones you chose for a form everywhere stay with it
    where the texts now give that form another one (Library.rekeyed)."""
    pairs = library.rekeyed()
    if pairs:
        try:
            library.forget_rekeyed()
        except sqlite3.OperationalError:        # busy (an import saving): next time
            return
        store.rekey_lemma_fixes(pairs)
    followed: dict[str, Now] = {}
    busy = set()
    for urn, steps in library.moved().items():
        try:
            library.forget_moves(urn)
        except sqlite3.OperationalError:        # (an import saving): next time
            busy.add(urn)
            continue

        now = followed[urn] = _following(steps)
        passages = library.passages(urn)
        for fixes, move in ((store.lemma_fixes(), store.move_lemma_fixes), (store.parse_fixes(), store.move_parse_fixes)):
            moved = []
            for fix in fixes:
                if fix["urn"] == urn:
                    at = now(fix["seq"], fix["start"])
                    _, _, _, text, words = passages[at[0]] if at and at[0] < len(passages) else (0, "", "", "", [])
                    starts = [w[0] for w in words if match_key(text[w[0]:w[1]]) == fix["form_key"]]
                    moved.append((fix, (at[0], min(starts, key=lambda s: abs(s - at[1]))) if starts else None))
            move(moved)

        places = json.loads(store.setting("mnemotype_places"))
        if urn in places:
            seq, word = places.pop(urn)
            at = now(seq)
            if at:
                places[urn] = [at[0], word if at[1] == 0 else 0]
            store.set_setting("mnemotype_places", json.dumps(places))
    # (these say which copy of the text they were placed in, so they can tell without being told what moved)
    Notes(store).settle(library, followed, busy)
    Finished(store).settle(library, followed, busy)


def _following(steps: list) -> Now:
    """Where a place is after each of these times that a text was read again, or None once its passage is gone."""
    def now(seq: int, letter: int = 0) -> tuple[int, int] | None:
        at = (seq, letter)
        for runs in steps:
            at = at and now_at(runs, *at)
        return at
    return now
