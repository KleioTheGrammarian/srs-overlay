"""The keyboard shortcuts in the app's windows: core/keys.py says which keys each thing has, and here they're bound.

    keys.bind(top, "reader.sheet", lambda e: self.reading_sheet())      # its keys, also after they're changed
    keys.of(event)                                                      # what was pressed: "Ctrl+P"
    keys.is_for(event, "graph.pen")                                     # and whether that's for this
    keys.said("reader.sheet")                                           # "Ctrl+P", to be shown (a Mac: "Cmd+P")
    keys.follow(label, lambda: label.config(text=...))                  # say it again when they're changed

A letter counts on a Greek keyboard too: Ctrl and the key that writes φ is Ctrl+F. The app has one set of keys for all its
windows: use() says whose."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from scriptorium.core.keys import ACTIONS, Keys, alone, normal, put_together, taken_apart
from scriptorium.ui.platform import MAC, alt_held, mac_sequence, shortcut_held
from scriptorium.ui.theme import placeholder

SHIFT_STATE = 0x1
GREEK = {"A": "alpha", "B": "beta", "C": "psi", "D": "delta", "E": "epsilon", "F": "phi", "G": "gamma", "H": "eta",
         "I": "iota", "J": "xi", "K": "kappa", "L": "lamda", "M": "mu", "N": "nu", "O": "omicron", "P": "pi", "R": "rho",
         "S": "sigma", "T": "tau", "U": "theta", "V": "omega", "W": "finalsmallsigma", "X": "chi", "Y": "upsilon", "Z": "zeta"}
ONES = {x for name in GREEK.values() for x in (name, name.upper())} - {"FINALSMALLSIGMA"}      # (ς has no capital)
SIGNS = {"+": "plus", "-": "minus", "=": "equal", ",": "comma", ".": "period", "/": "slash", ";": "semicolon", 
         "'": "apostrophe", "[": "bracketleft", "]": "bracketright", "\\": "backslash", "`": "grave"}
NAMES = {"Space": "space", "PageUp": "Prior", "PageDown": "Next", "Backspace": "BackSpace", "Enter": "Return", "Esc": "Escape"}
KEYPAD = {"+": "KP_Add", "-": "KP_Subtract", "Enter": "KP_Enter", **{str(n): f"KP_{n}" for n in range(10)}}
SHOWN = {"Left": "←", "Right": "→", "Up": "↑", "Down": "↓", "PageUp": "PgUp", "PageDown": "PgDn", "Delete": "Del", "-": "−"}
WRITTEN_IN = ("Entry", "TEntry", "Spinbox", "TSpinbox", "TCombobox")    # and a Text, if it can be written in

_LATIN = {f"Greek_{x}": k for k, name in GREEK.items() for x in (name, name.upper())} | {
    "Greek_lambda": "L", "Greek_LAMBDA": "L", "ISO_Left_Tab": "Tab"}
_KEYS = {v: k for table in (KEYPAD, NAMES, SIGNS) for k, v in table.items()} | {"quoteright": "'", "quoteleft": "`"}


# ---------------------------------------------------------------- what's pressed

def of(e) -> str:
    """The key that an event is of, as core/keys.py writes it; "" for one that can't be a shortcut (Shift by itself, a letter
    with an accent)."""
    key = _KEYS.get(e.keysym) or _LATIN.get(e.keysym) or e.keysym
    if key.startswith("KP_"):                           # (the arrows on the number pad, and the like)
        key = _KEYS.get(key[3:], key[3:])
    held = [name for name, on in (("Ctrl", shortcut_held(e)), ("Alt", alt_held(e)), ("Shift", e.state & SHIFT_STATE)) if on]
    return normal(put_together(held, key))


def _meant(e, key: str, widget: tk.Misc) -> bool:
    """Whether an event that Tk took for a key of this widget's is that key. (Tk doesn't mind what else is held: to it Ctrl+B
    is B too.) A letter that's being written in a box of the window isn't."""
    held, last = taken_apart(key)
    if shortcut_held(e) != ("Ctrl" in held) or alt_held(e) != ("Alt" in held):
        return False
    either = len(last) == 1 and (not last.isalpha() or key == last)     # (Shift makes it a capital, or is how the sign is had)
    if not either and bool(e.state & SHIFT_STATE) != ("Shift" in held):
        return False
    return e.widget is widget or not (alone(key) and writing(e.widget))


def writing(widget) -> bool:
    """Whether what's pressed there is written there."""
    if not isinstance(widget, tk.Misc):
        return False
    kind = widget.winfo_class()
    return kind in WRITTEN_IN or kind == "Text" and str(widget.cget("state")) == "normal"


def sequences(key: str) -> list[str]:
    """How Tk calls a key: a letter in all the ways it can come."""
    held, last = taken_apart(key)
    if len(last) == 1 and last.isalpha():
        greek = GREEK.get(last, "")
        names = [last.lower(), last, *(f"Greek_{x}" for x in dict.fromkeys((greek, greek.upper())) if x in ONES)]
    else:
        names = [NAMES.get(last) or SIGNS.get(last) or last, *([KEYPAD[last]] if last in KEYPAD else [])]
        if key == "Shift+Tab":
            names.append("ISO_Left_Tab")
    before = "".join(f"{x}-" for x, y in (("Control", "Ctrl"), ("Alt", "Alt"), ("Shift", "Shift")) if y in held)
    out = [f"<{before}Key-{name}>" for name in names]
    if MAC:                                             # (Cmd, and Ctrl still does it too)
        out += [mac_sequence(s.replace("Key-", "") if "BackSpace" in s else s) for s in out if "Control-" in s]
    return out


# ---------------------------------------------------------------- yours, and the windows that listen

class _Bound:
    """A widget that does something when an action's keys are pressed in it."""

    def __init__(self, widget: tk.Misc, action: str, do: Callable):
        self.widget, self.action, self.do, self.now = widget, action, do, []

    def on(self):
        """Bind the keys it has now."""
        window = isinstance(self.widget, (tk.Tk, tk.Toplevel))
        for key in mine.of(self.action):
            for s in sequences(key):
                try:
                    if window and "Control-" in s and len(taken_apart(key)[1]) == 1 and not MAC:
                        # (in a box, Tk's own Ctrl+K cuts the rest of the line, and Ctrl+D the next letter)
                        for kind in ("Text", "Entry", "TEntry"):
                            self.widget.unbind_class(kind, s)
                    self.widget.bind(s, lambda e, key=key: self.do(e) if _meant(e, key, self.widget) else None)
                    self.now.append(s)
                except tk.TclError:                     # (a key this Tk doesn't know)
                    continue

    def off(self):
        """And let go of those it had."""
        for s in self.now:
            self.widget.unbind(s)
        self.now = []


mine = Keys()
_bound: list[_Bound] = []
_following: list[tuple[tk.Misc, Callable]] = []
TAG = "ScriptoriumKeys"


def _there(widget: tk.Misc) -> bool:
    try:
        return bool(widget.winfo_exists())
    except (tk.TclError, RuntimeError):
        return False


def _sweep():
    """Forget the widgets that are gone."""
    _bound[:] = [b for b in _bound if _there(b.widget)]
    _following[:] = [f for f in _following if _there(f[0])]


def _gone(e):
    """One of them is going: its window needn't be kept for its keys."""
    _bound[:] = [b for b in _bound if b.widget is not e.widget]
    _following[:] = [f for f in _following if f[0] is not e.widget]


def _watch(widget: tk.Misc):
    """Have _gone() called when a widget goes. (By a tag of its own, as other code may bind its <Destroy>.)"""
    root = widget._root()
    if not hasattr(root, "_keys_gone"):
        root._keys_gone = widget.bind_class(TAG, "<Destroy>", _gone)
    if TAG not in widget.bindtags():
        widget.bindtags((*widget.bindtags(), TAG))


def use(store) -> Keys:
    """The app's cards are open: the keys are the ones kept with them."""
    global mine
    mine = Keys(store)
    changed()
    return mine


def changed():
    """Yours were changed: every window that's open listens to the new ones, and says them."""
    _sweep()
    for b in _bound:                                    # (all let go first: two may have changed places)
        b.off()
    for b in _bound:
        b.on()
    for _, say in list(_following):
        say()


def bind(widget: tk.Misc, action: str, do: Callable) -> None:
    """Call do(event) when one of an action's keys is pressed in a widget, or in a window. What it gives back goes to Tk
    ("break")."""
    assert action in ACTIONS, action
    _watch(widget)
    its = _Bound(widget, action, do)
    its.on()
    _bound.append(its)


def is_for(e, *actions: str) -> bool:
    """Whether an event is one of the keys of one of these."""
    key = of(e)
    return bool(key) and any(key in mine.of(a) for a in actions)


def follow(widget: tk.Misc, say: Callable[[], None]) -> None:
    """Call say() now, and again whenever keys are changed, for as long as the widget is there."""
    _watch(widget)
    _following.append((widget, say))
    say()


# ---------------------------------------------------------------- what's said of them

def shown(key: str, everywhere: bool = False) -> str:
    """A key as it's shown. (everywhere: one that works from any program, which on a Mac has Ctrl itself and not Cmd.)"""
    held, last = taken_apart(key)
    names = {"Ctrl": "Ctrl" if everywhere or not MAC else "Cmd", "Alt": "Option" if MAC else "Alt", "Shift": "Shift"}
    return "+".join([names[h] for h in ("Ctrl", "Alt", "Shift") if h in held] + [SHOWN.get(last, last)])


def said(action: str, before: str = "", after: str = "") -> str:
    """The first key of an action, as it's shown, between `before` and `after`; "" if it has none now."""
    its = mine.of(action)
    return f"{before}{shown(its[0], action.startswith('anywhere.'))}{after}" if its else ""


def pair(one: str, other: str) -> str:
    """The first keys of two actions that belong together: "←/→", "Ctrl +/−"; the one there is, or "", if they've none."""
    its = [(shown(k), taken_apart(k)) for a in (one, other) for k in mine.of(a)[:1]]
    if len(its) == 2 and its[0][1][0] == its[1][1][0] != frozenset() and all(len(last) == 1 for _, (_, last) in its):
        before, last = its[0][0][:-2], [s[-1] for s, _ in its]          # (held the same: said once)
        return f"{before} {'/'.join(last)}"
    return "/".join(s for s, _ in its)


def search_hint(box: tk.Entry) -> None:
    """A page's search box says what it is, and the key that goes to it."""
    follow(box, lambda: placeholder(box, "Search" + said("every.find", "  (", ")")))


def all_said(action: str) -> list[str]:
    """All of its keys, as they're shown."""
    return [shown(k, action.startswith("anywhere.")) for k in mine.of(action)]
