"""Settings → Shortcuts: every keyboard shortcut in its group (core/keys.py), to look up or to change. A key is changed by
clicking it and pressing another. What it can't be, and what has it already, is said in the row before anything is done."""
from __future__ import annotations

import tkinter as tk

from scriptorium.core.keys import GROUPS, MOST, Action, Group
from scriptorium.ui import keys
from scriptorium.ui.platform import CTRL, system
from scriptorium.ui.scroller import wrapped
from scriptorium.ui.theme import (ACCENT, BG, F_SMALL, F_SMALL_BOLD, F_UI, LINE, MUTED, SURFACE, SURFACE_HI, TEXT,
                                  TEXT_DIM, WARN, FlatButton, Flow, by_key, entry, placeholder, typed)

HELD = ("Shift", "Control", "Alt", "Meta", "Super", "Win", "Caps", "Num", "Command", "Option", "ISO_Level")   # by themselves
EVERYWHERE = {"anywhere.review": system.HOTKEY_REVIEW, "anywhere.add": system.HOTKEY_ADD}


class KeysPage(tk.Frame):
    """The category's page. It's filled the first time it's shown (build), as there's a lot in it."""

    def __init__(self, parent, app, scale: float, place=None):
        """place: what it scrolls in, with fit() and see() (settings_page.py)."""
        super().__init__(parent, bg=BG)
        self.app, self.s, self.place = app, scale, place
        self.rows: dict[str, Row] = {}
        self.groups: list[tuple[Group, tk.Frame]] = []
        self.asking: Row | None = None                  # the row that waits for a key

    def build(self):
        """Make the rows, if they aren't there yet."""
        if self.rows:
            return
        s = self.s
        self.columnconfigure(0, weight=1)
        wrapped(self, "Click a key to change it, and press the one you want instead. It works at once, in windows that are "
                      "open too. An action can have several keys, or none.", fg=TEXT_DIM, font=F_SMALL
                ).grid(row=0, column=0, sticky="ew")
        bar = tk.Frame(self, bg=BG)
        bar.grid(row=1, column=0, sticky="ew", pady=(int(10 * s), 0))
        self.find = entry(bar, width=26)
        self.find.pack(side="left", ipady=int(4 * s), ipadx=int(4 * s))
        placeholder(self.find, "Find a shortcut, or a key")
        self.find.bind("<KeyRelease>", lambda e: self.narrow())
        self.find.bind("<Escape>", lambda e: (self.find.delete(0, "end"), self.narrow()))
        self.usual_btn = FlatButton(bar, "Use the usual keys for all", self.all_usual, kind="ghost", font=F_SMALL)
        self.nothing = tk.Label(self, text="No shortcut is called that, or has that key.", bg=BG, fg=MUTED, font=F_SMALL)
        for n, group in enumerate(GROUPS):
            f = tk.Frame(self, bg=BG)
            f.columnconfigure(0, weight=1)
            f.grid(row=n + 3, column=0, sticky="ew")
            tk.Label(f, text=group.name.upper(), bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(row=0, column=0, sticky="w",
                                                                                          pady=(int(18 * s), int(4 * s)))
            if group.about:
                wrapped(f, group.about, fg=MUTED, font=F_SMALL).grid(row=1, column=0, sticky="ew", pady=(0, int(4 * s)))
            for k, action in enumerate(group.actions):
                row = self.rows[action.id] = Row(self, f, action)
                row.grid(row=k + 2, column=0, sticky="ew")
            self.groups.append((group, f))
        wrapped(self, "Always the same: Enter, Esc and Tab, the arrow keys in a list or a text, and copying and pasting in a "
                      f"box you write in. So is what you do with the mouse while a key is held: Shift or {CTRL} and a click "
                      f"to choose several, {CTRL} and a drag to pull a line from a word on a graph.", fg=MUTED, font=F_SMALL
                ).grid(row=len(GROUPS) + 3, column=0, sticky="ew", pady=(int(20 * s), int(10 * s)))
        self.show()

    # ------------------------------------------------------------ what there is
    def show(self):
        """Show every action's keys as they are."""
        for row in self.rows.values():
            row.show()
        if keys.mine.mine:
            self.usual_btn.pack(side="right")
        else:
            self.usual_btn.pack_forget()

    def show_everywhere(self):
        """The system has answered: which of the shortcuts from any program could be had."""
        for action in EVERYWHERE:
            if action in self.rows:
                self.rows[action].show()

    def narrow(self):
        """Show only what has the words, or the key, that's typed over the list."""
        want = typed(self.find).casefold().split()
        found = 0
        for group, f in self.groups:
            here = 0
            for a in group.actions:
                row = self.rows[a.id]
                says = f"{a.name} {a.about} {group.name} {' '.join(row.shown())}".casefold()
                if all(w in says for w in want):
                    row.grid()
                    here += 1
                else:
                    row.grid_remove()
            (f.grid if here else f.grid_remove)()
            found += here
        if found:
            self.nothing.grid_remove()
        else:
            self.nothing.grid(row=2, column=0, sticky="w", pady=(int(16 * self.s), 0))
        if self.place is not None:
            self.place.fit()

    # ------------------------------------------------------------ changing them
    def changed(self):
        """Some were changed: the windows are told, and the rows show it."""
        self.app.shortcuts_changed()
        self.show()

    def all_usual(self):
        """Every action has its usual keys again."""
        self.stop()
        keys.mine.usual()
        self.changed()

    def stop(self):
        """Whichever row was waiting for a key isn't any more."""
        if self.asking is not None:
            self.asking.stop()


class Row(tk.Frame):
    """An action: its name, its keys, and while one is being changed, what's said about that."""

    def __init__(self, page: KeysPage, parent, action: Action):
        s = page.s
        super().__init__(parent, bg=BG, padx=int(8 * s), pady=int(3 * s))
        self.page, self.action, self.app = page, action, page.app
        self.at: int | None = None                      # which of its keys is being changed; the one after the last is new
        self.columnconfigure(0, weight=1)
        name = tk.Frame(self, bg=BG)
        name.grid(row=0, column=0, sticky="ew")
        wrapped(name, action.name, fg=TEXT, font=F_UI).pack(fill="x")
        self.about = wrapped(name, action.about, fg=MUTED, font=F_SMALL)
        if action.about:
            self.about.pack(fill="x")
        self.caps = tk.Frame(self, bg=BG, takefocus=0, highlightthickness=0)
        self.caps.grid(row=0, column=1, sticky="ne", padx=(int(12 * s), 0))
        self.said = tk.Frame(self, bg=SURFACE, padx=int(10 * s), pady=int(6 * s))
        self.said.columnconfigure(0, weight=1)
        self.caps.bind("<KeyPress>", self._pressed)
        self.caps.bind("<FocusOut>", lambda e: self.after_idle(self._left))

    def shown(self) -> list[str]:
        """Its keys, as they're shown."""
        hk = EVERYWHERE.get(self.action.id)
        if hk is not None and not keys.mine.is_mine(self.action.id):
            return [k for k in [self.app.hotkey(hk)] if k]
        return keys.all_said(self.action.id)

    def show(self):
        """Its keys as they are now, with what can be done about them."""
        s, its = self.page.s, self.shown()
        for w in self.caps.winfo_children():
            w.destroy()
        hk, mine = EVERYWHERE.get(self.action.id), keys.mine.is_mine(self.action.id)
        instead = system.hotkey_fallback(hk) if hk is not None and not self.app.hotkey(hk) else ""
        if "\n" in instead:                             # (a desktop that has them itself, and says how they're set there)
            self.about.config(text=" ".join(instead.split()))
            self.about.pack(fill="x")
            return
        if mine:
            self._word("reset", self.usual)
        if instead and (its or not mine):
            self._label("another program has it" if its else instead, WARN if its else MUTED)
        new = self.at == len(its)
        for n, key in enumerate([*its, ""] if new else its):
            on = n == self.at
            cap = tk.Label(self.caps, text="…" if on else key, bg=ACCENT if on else SURFACE_HI, fg=BG if on else TEXT,
                           font=F_SMALL, padx=int(8 * s), pady=int(2 * s), cursor="hand2", highlightthickness=1,
                           highlightbackground=ACCENT if on else LINE)
            cap.pack(side="left", padx=(int(5 * s), 0))
            cap.bind("<ButtonRelease-1>", lambda e, n=n: self.ask(n))
            by_key(cap, lambda n=n: self.ask(n), TEXT)
        if len(its) < (1 if hk is not None else MOST) and not new:
            self._word("+" if its else "add one", lambda: self.ask(len(its)))

    def _label(self, text: str, color: str) -> tk.Label:
        w = tk.Label(self.caps, text=text, bg=BG, fg=color, font=F_SMALL)
        w.pack(side="left", padx=(int(6 * self.page.s), 0))
        return w

    def _word(self, text: str, do):
        """A word to click beside the keys."""
        w = self._label(text, MUTED)
        w.config(cursor="hand2")
        w.bind("<Enter>", lambda e: w.config(fg=TEXT))
        w.bind("<Leave>", lambda e: w.config(fg=MUTED))
        w.bind("<ButtonRelease-1>", lambda e: do())
        by_key(w, do)

    # ------------------------------------------------------------ a key is being changed
    def ask(self, n: int):
        """Wait for the key that's to be its n-th."""
        self.page.stop()
        self.page.asking, self.at = self, n
        self.show()
        self._say("Press the key you want.")
        self.caps.focus_set()

    def _say(self, text: str, color: str = TEXT_DIM, more: tuple = ()):
        """Say something under the row, with buttons that go with it."""
        for w in self.said.winfo_children():
            w.destroy()
        wrapped(self.said, text, bg=SURFACE, fg=color, font=F_SMALL).grid(row=0, column=0, sticky="ew")
        bar = Flow(self.said, gap=int(6 * self.page.s))
        bar.grid(row=1, column=0, sticky="ew", pady=(int(5 * self.page.s), 0))
        its = list(more)
        if self.at is not None and self.at < len(self.shown()):
            its.append(("Take it away", self.remove, "normal"))
        its.append(("Cancel", self.stop, "ghost"))
        bar.show(*(FlatButton(bar, name, do, kind=kind, font=F_SMALL, padx=int(8 * self.page.s), pady=int(2 * self.page.s))
                   for name, do, kind in its))
        self.said.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(int(5 * self.page.s), int(4 * self.page.s)))
        if self.page.place is not None:                 # (its buttons lay themselves out once it's there)
            self.page.place.see(self)
            self.after_idle(lambda: self.at is not None and self.page.place.see(self))

    def _pressed(self, e):
        """A key was pressed while it waits for one."""
        if self.at is None:
            return None
        if e.keysym.startswith(HELD):                   # (there's more to come)
            return "break"
        key = keys.of(e)
        if key == "Esc":
            self.stop()
        elif not key:
            self._say("That one can't be a shortcut. Press another.", WARN)
        else:
            self.choose(key)
        return "break"

    def choose(self, key: str):
        """This key is wanted: have it, or say why not, or what has it now."""
        why = keys.mine.why_not(self.action.id, key)
        if why:
            self._say(f"{why} Press another.", WARN)
            return
        others = keys.mine.others(self.action.id, key)
        if others:
            has = " and ".join(f"“{a.name}”" for a in others)
            self._say(f"{keys.shown(key)} is for {has} now.", TEXT,
                      (("Use it here instead", lambda: self.take(key), "primary"),))
            self.caps.focus_set()
            return
        self.take(key)

    def take(self, key: str):
        """Have it, and take it from whatever else had it."""
        its = list(keys.mine.of(self.action.id))
        n = self.at if self.at is not None else len(its)
        keys.mine.free(self.action.id, key)
        its[n:n + 1] = [key]
        keys.mine.put(self.action.id, [k for i, k in enumerate(its) if k != key or i == n])
        self._done()

    def remove(self):
        """Take the key away that's being changed."""
        its = list(keys.mine.of(self.action.id))
        if self.at is not None:
            del its[self.at:self.at + 1]
        keys.mine.put(self.action.id, its)
        self._done()

    def usual(self):
        """Back to its usual keys."""
        self.page.stop()
        keys.mine.usual(self.action.id)
        self.page.changed()

    def _done(self):
        self.stop()
        self.page.changed()

    def _left(self):
        """The keyboard is somewhere else now: it isn't waiting any more, unless it's one of the row's own buttons."""
        if self.at is None or not self.winfo_exists():
            return
        at = self.focus_displayof()
        if at is not self.caps and at is not None and not str(at).startswith(str(self)):
            self.stop()

    def stop(self):
        """Leave it as it is."""
        self.at = None
        if self.page.asking is self:
            self.page.asking = None
        self.said.grid_remove()
        self.show()
