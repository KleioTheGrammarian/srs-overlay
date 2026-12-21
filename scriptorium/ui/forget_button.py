"""Mark as forgotten: for a card you've studied that you find you no longer know, say while reading. It's on the
Cards page, in the Edit card window and in the reader's word panel. A click sends the card back to the pop-ups
as one you got wrong (Store.forget); then the button is Undo, until it's showing another card."""
from __future__ import annotations

import tkinter as tk

from scriptorium.core.scheduler import format_gap
from scriptorium.ui.theme import FlatButton

LABEL, UNDO = "Mark as forgotten", "Undo"


def forgot_note(store, ids: list[int]) -> str:
    """What's said once these cards are marked as forgotten: when they come back, or that one turned off won't."""
    cards = [c for c in (store.get(i) for i in ids) if c is not None]
    one = len(cards) == 1
    what = "Marked as forgotten" if one else f"Marked {len(cards)} cards as forgotten"
    paused = store.paused()
    if all(c.off or c.deck in paused for c in cards):
        it = "it" if one else "they"
        return (f"{what}, but {'it is' if one else 'they are'} turned off, so {it} won't come up until you turn "
                f"{'it' if one else 'them'} on again.")
    gap = format_gap(store.setting_int("popup_minutes") * 60)
    return f"{what}: {'it comes' if one else 'they come'} back in the pop-ups in {gap}, to be learned again."


class ForgetButton:
    """The button, for the cards it's given (show_for). `said` is told what happened after each click."""

    def __init__(self, app, parent: tk.Misc, said=lambda text: None, **look):
        self.app, self.said = app, said
        self.ids: list[int] = []
        self.undo: list | None = None       # what Store.undo_forget() needs, straight after a click
        self.button = FlatButton(parent, LABEL, self.click, kind="ghost", **look)

    def show_for(self, ids) -> bool:
        """Be the button for these cards (Undo goes when they're other cards). Says whether it has anything to
        do: whether one of them has been studied, as a new card comes up anyway."""
        ids = list(ids)
        if ids != self.ids:
            self.ids, self.undo = ids, None
        self.button.config(text=UNDO if self.undo else LABEL)
        return bool(self.undo) or any((c := self.app.store.get(i)) is not None and c.sched.state != "new"
                                      for i in ids)

    def click(self):
        """Mark the cards as forgotten, or, straight after, put them back as they were."""
        store = self.app.store
        if self.undo:
            store.undo_forget(self.undo)
            self.undo = None
            text = "Put back as it was." if len(self.ids) == 1 else "Put back as they were."
        else:
            undo = store.forget(self.ids)
            if not undo:
                return
            self.undo = undo
            text = forgot_note(store, [cid for cid, _, _ in undo])
        self.button.config(text=UNDO if self.undo else LABEL)
        self.app.changed()
        self.said(text)
