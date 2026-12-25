"""The keyboard shortcuts: what there is to do with them, in groups, the usual keys of each, and yours.

A key is written as it's said: "Ctrl+Shift+Z", "F11", "PageUp", "B". Ctrl is a Mac's Cmd. There are no windows here: ui/keys.py
tells what was pressed and binds an Action's keys in a window, and ui/keys_page.py is where they're changed.

**To add a shortcut**, put an Action in its group here and call keys.bind(widget, "its.id", ...) where it's to work."""
from __future__ import annotations

import json
import re
from typing import NamedTuple

SETTING = "keys"                                        # yours, where they aren't the usual ones: {an action's id: [its keys]}
MOST = 4                                                # keys that one action can have
HOLD = ("Ctrl", "Alt", "Shift")                         # what's held down, in the order it's said
NAMED = ("Space", "Left", "Right", "Up", "Down", "Home", "End", "PageUp", "PageDown", "Insert", "Delete", "Backspace", "Tab",
         "Enter", "Esc")
SIGNS = "+-=,./;'[]\\`"
FUNCTION = re.compile(r"F([1-9]|1\d|2[0-4])$")
ALWAYS = {"Esc": "closes or cancels", "Enter": "says yes, or opens what's chosen", "Tab": "goes to the next box",
          "Shift+Tab": "goes back to the box before"}   # everywhere, so they can't be anything else
COPYING = {"Ctrl+C": "copies", "Ctrl+X": "cuts", "Ctrl+V": "pastes"}
MOVING = ("Left", "Right", "Up", "Down", "Home", "End", "PageUp", "PageDown")

# Where the keys of an action are listened to. Two that share a place can't have the same key. The main window's work
# wherever you are in it; the others' only there.
MAIN = "main"
IN_MAIN = {"list", "book", "note", "graph", "typing", "scan", "test"}
WHILE_TYPING = {MAIN, "note", "typing", "test", "anywhere"}     # you may be writing something there: a letter alone won't do


class Action(NamedTuple):
    """Something a shortcut does. `at` is where it's listened to."""
    id: str
    name: str
    keys: tuple[str, ...]
    at: frozenset[str]
    about: str = ""


class Group(NamedTuple):
    """Some that belong together, as Settings shows them."""
    name: str
    about: str
    actions: tuple[Action, ...]


def _its(id_: str, name: str, keys: str, at: str, about: str = "") -> Action:
    return Action(id_, name, tuple(keys.split()), frozenset(at.split()), about)


_RATED = {1: "forgot", 2: "forgot", 3: "forgot", 4: "hard", 5: "hard", 6: "good", 7: "good", 8: "good", 9: "good", 10: "easy"}
GROUPS = (
    Group("From any program", "These work while you're using something else, so they need Ctrl or Alt.", (
        _its("anywhere.review", "Review now, or answer the card with the keyboard", "", "anywhere"),
        _its("anywhere.add", "Add a card", "", "anywhere"))),
    Group("The card that pops up", "Once you've clicked it, or pressed the review shortcut. While you're typing an answer, "
          "only those with Ctrl or Alt count.", (
              _its("card.show", "Show the answer", "Space", "card", "Enter does too"),
              _its("card.meaning", "Show the meaning, on a card with a gap", "M Ctrl+M", "card"),
              _its("card.edit", "Edit the card", "E", "card"),
              _its("card.undo", "Take back your last answer", "Ctrl+Z", "card"),
              *(_its(f"card.{n}", f"Rate it {n}: {said}", str(n % 10), "card") for n, said in _RATED.items()))),
    Group("In every window", "", (
        _its("every.find", "Search", "Ctrl+F", "main reader"),
        _its("every.new", "A new card; on the Notes page, a new note or graph", "Ctrl+N", "main"),
        _its("every.save", "Save", "Ctrl+S", "note graph script typing", "a card, a note, a graph, a script, a sentence, a hint"),
        _its("every.done", "Done: save, check or compare what you've written", "Ctrl+Enter", "typing"),
        _its("every.undo", "Undo, in a note, on a graph or in a script", "Ctrl+Z", "note graph script"),
        _its("every.redo", "Do it again", "Ctrl+Y Ctrl+Shift+Z", "note graph script"),
        _its("every.all", "Choose everything", "Ctrl+A", "list note graph script"),
        _its("every.larger", "Larger text", "Ctrl++ Ctrl+=", "reader beside", "in the reader and the windows beside it"),
        _its("every.smaller", "Smaller text", "Ctrl+-", "reader beside"),
        _its("every.close", "Close the window", "Ctrl+W", "reader beside paper", "not the main one, or a question"))),
    Group("Lists", "Of cards, texts, quotes, highlights, notes and folders.", (
        _its("list.delete", "Delete or remove what's chosen", "Delete", "list"),
        _its("list.rename", "Rename a note or a folder", "F2", "list"),
        _its("list.toggle", "Tick or untick; turn cards on or off", "Space", "list"),
        _its("list.up", "Move a text or a quote up", "Alt+Up", "list"),
        _its("list.down", "Move it down", "Alt+Down", "list"))),
    Group("Dictionaries and grammars", "", (
        _its("book.back", "Back to where you were", "Alt+Left", "book"),
        _its("book.forward", "Forward again", "Alt+Right", "book"))),
    Group("The reader", "", (
        _its("reader.back", "The page before", "Left PageUp", "reader beside paper",
             "in a manuscript and in two editions as well; in a sentence's window, the sentence before"),
        _its("reader.next", "The next page", "Right PageDown", "reader beside paper"),
        _its("reader.goto", "Go to a line", "Ctrl+G", "reader"),
        _its("reader.yellow", "Highlight in yellow", "Ctrl+1", "reader"),
        _its("reader.green", "Highlight in green", "Ctrl+2", "reader"),
        _its("reader.blue", "Highlight in blue", "Ctrl+3", "reader"),
        _its("reader.pink", "Highlight in pink", "Ctrl+4", "reader"),
        _its("reader.note", "Write a note on it", "Ctrl+N", "reader"),
        _its("reader.sheet", "Make a reading sheet", "Ctrl+P", "reader"))),
    Group("Manuscripts", "Turning pages goes as in the reader.", (
        _its("paper.closer", "Closer", "+ =", "paper"),
        _its("paper.further", "Further away", "-", "paper"),
        _its("paper.fit", "The whole page", "0", "paper"),
        _its("paper.start", "Where the text starts", "Home", "paper"))),
    Group("Writing a note", "", (
        _its("note.mode", "Read or edit", "Ctrl+E", "note"),
        _its("note.bold", "Bold", "Ctrl+B", "note"),
        _its("note.italic", "Italic", "Ctrl+I", "note"),
        _its("note.lit", "Light it up", "Ctrl+H", "note"),
        _its("note.link", "Make it a link", "Ctrl+K", "note"),
        _its("note.greek", "Type Greek with English letters, on or off", "Ctrl+G", "note script"))),
    Group("Writing a script", "", (
        _its("script.offer", "Offer what goes on from what's typed", "Ctrl+Space", "script"),
        _its("script.comment", "Make lines comments, or not any more", "Ctrl+/", "script"),
        _its("script.docs", "Open the docs", "F1", "script"))),
    Group("The Notes graph", "The arrow keys move what's chosen, and Enter writes in it.", (
        _its("graph.add", "Add something, with what's chosen in Settings", "Ctrl+Space", "graph"),
        _its("graph.menu", "Add something, from a menu of categories", "A", "graph"),
        _its("graph.pen", "The pen, on or off", "B", "graph"),
        _its("graph.eraser", "The eraser, on or off", "E", "graph"),
        _its("graph.sides", "Lines keep the sides you pull them from, on or off", "S", "graph"),
        _its("graph.hand", "Pan, while you hold it and drag", "Space", "graph"),
        _its("graph.fit", "Show all of it", "Home", "graph"),
        _its("graph.closer", "Closer", "+ =", "graph"),
        _its("graph.further", "Further away", "-", "graph"),
        _its("graph.usual", "The usual size", "Ctrl+0", "graph"),
        _its("graph.full", "Full window", "F11", "graph"),
        _its("graph.write", "Write in what's chosen", "F2", "graph"),
        _its("graph.delete", "Delete what's chosen", "Delete Backspace", "graph"),
        _its("graph.copy", "Copy", "Ctrl+C", "graph"),
        _its("graph.cut", "Cut", "Ctrl+X", "graph"),
        _its("graph.paste", "Paste", "Ctrl+V", "graph"),
        _its("graph.double", "Another like it", "Ctrl+D", "graph"),
        _its("graph.frame", "Put a frame around what's chosen", "Ctrl+G", "graph"))),
    Group("Presenting a graph", "", (
        _its("present.next", "Go on", "Right Down PageDown Space", "present", "a click and Enter do too"),
        _its("present.back", "Go back", "Left Up PageUp Backspace", "present"),
        _its("present.all", "Show all of it", "Home", "present"),
        _its("present.last", "The last one", "End", "present"))),
    Group("Practice", "", (
        _its("scan.long", "Scansion: long", "Up", "scan"),
        _its("scan.short", "Scansion: short", "Down", "scan"),
        _its("scan.back", "Scansion: the syllable or foot before", "Left", "scan"),
        _its("scan.next", "Scansion: the next one", "Right", "scan"),
        _its("scan.three", "Scansion: a foot of three, – ⏑ ⏑", "3", "scan"),
        _its("scan.two", "Scansion: a foot of two, – –", "2", "scan"),
        _its("scan.clear", "Scansion: take it back", "Backspace", "scan"),
        _its("test.again", "MnemoType: the same passage again", "Tab", "test"),
        _its("test.word", "MnemoType: take back the whole word", "Ctrl+Backspace", "test"))),
)
ACTIONS = {a.id: a for g in GROUPS for a in g.actions}
GROUP_OF = {a.id: g for g in GROUPS for a in g.actions}


# ---------------------------------------------------------------- a key as it's written

def taken_apart(key: str) -> tuple[frozenset[str], str]:
    """(what's held down for a key, the key itself): "Ctrl++" is ({"Ctrl"}, "+")."""
    held, last = key[:-1], key[-1:]
    if len(key) > 1 and last != "+":
        held, _, last = key.rpartition("+")
        held += "+" if held else ""
    return frozenset(h for h in held.split("+") if h), last


def put_together(held, last: str) -> str:
    """The key as it's written, with what's held in its usual order."""
    return "+".join([h for h in HOLD if h in held] + [last])


def normal(key: str) -> str:
    """A key as it's written here, or "" if it isn't one. ("ctrl+f" is Ctrl+F; Shift says nothing of a sign or a number, as on
    some keyboards they're only had with it, or of a letter alone.)"""
    held, last = taken_apart(key.strip())
    held = {h.capitalize() for h in held}
    if held - set(HOLD):
        return ""
    if len(last) == 1:
        last = last.upper()
        if not (last.isascii() and last.isalnum() or last in SIGNS):
            return ""
        if not last.isalpha() or held <= {"Shift"}:
            held -= {"Shift"}
    else:
        last = next((n for n in NAMED if n.casefold() == last.casefold()), last.upper())
        if last not in NAMED and not FUNCTION.match(last):
            return ""
    return put_together(held, last)


def alone(key: str) -> bool:
    """Whether a key is pressed without Ctrl or Alt and isn't one of F1 to F24: pressing it can be writing something."""
    held, last = taken_apart(key)
    return not held & {"Ctrl", "Alt"} and not FUNCTION.match(last)


# ---------------------------------------------------------------- yours

class Keys:
    """The keys that each action has: the usual ones, or yours, which are kept in the setting `keys`."""

    def __init__(self, store=None):
        self.store = store
        self.mine = self._read()

    def _read(self) -> dict[str, tuple[str, ...]]:
        try:
            its = json.loads(self.store.setting(SETTING) or "{}") if self.store is not None else {}
        except ValueError:
            its = {}
        out = {}
        for i, some in (its.items() if isinstance(its, dict) else ()):      # (an older or a newer version may know others)
            if i in ACTIONS and isinstance(some, list):
                out[i] = tuple(dict.fromkeys(k for x in some[:MOST] if isinstance(x, str) and (k := normal(x))))
        # (what you chose stays yours: a newer version can have something else with that key)
        for i, keys in list(out.items()):
            for a in ACTIONS.values():
                if a.id not in out and set(a.keys) & set(keys) and (_places(ACTIONS[i]) & a.at or ACTIONS[i].at & _places(a)):
                    out[a.id] = tuple(k for k in a.keys if k not in keys)
        return out

    def _keep(self):
        if self.store is not None:
            self.store.set_setting(SETTING, json.dumps(self.mine) if self.mine else "")

    def of(self, action: str) -> tuple[str, ...]:
        """The keys an action has now, the one to name first."""
        got = self.mine.get(action)
        return ACTIONS[action].keys if got is None else got

    def is_mine(self, action: str) -> bool:
        """Whether its keys are other than the usual ones."""
        return action in self.mine

    def put(self, action: str, keys) -> None:
        """Give an action these keys, and no others."""
        self._set(action, tuple(dict.fromkeys(keys))[:MOST])
        self._keep()

    def _set(self, action: str, keys: tuple[str, ...]):
        if keys == ACTIONS[action].keys and "anywhere" not in ACTIONS[action].at:       # (those have others that are usual)
            self.mine.pop(action, None)
        else:
            self.mine[action] = keys

    def usual(self, action: str = "") -> None:
        """Back to the usual keys, for one action or for all. What has one of those now gives it up."""
        if not action:
            self.mine = {}
        else:
            self.mine.pop(action, None)
            for key in ACTIONS[action].keys:
                self.free(action, key)
        self._keep()

    def why_not(self, action: str, key: str) -> str:
        """Why an action can't have a key, to be said to somebody; "" if it can."""
        its, (held, last) = ACTIONS[action], taken_apart(key)
        if key in its.keys:
            return ""
        if key in ALWAYS:
            return f"{key} always {ALWAYS[key]}, so it can't be used."
        if key in COPYING and its.at & (WHILE_TYPING | {"reader"}):
            return f"{key} {COPYING[key]} text everywhere, so it can't be used here."
        if "anywhere" in its.at and not held & {"Ctrl", "Alt"}:
            return "This one works in every program, so it needs Ctrl or Alt."
        if its.at & WHILE_TYPING and alone(key):
            return "You may be writing something there, so it needs Ctrl or Alt, or one of F1 to F12."
        if "list" in its.at and not held and last in MOVING:
            return "That key moves you about in a list."
        return ""

    def others(self, action: str, key: str) -> list[Action]:
        """The other actions that have this key where this one would be listened to."""
        its = ACTIONS[action]
        return [a for a in ACTIONS.values() if a.id != action and key in self.of(a.id) and
                (_places(its) & a.at or its.at & _places(a))]

    def free(self, action: str, key: str) -> list[Action]:
        """Take a key away from the others that have it, so that put() can give it to this one: which those were."""
        its = self.others(action, key)
        for a in its:
            self._set(a.id, tuple(k for k in self.of(a.id) if k != key))
        return its


def _places(a: Action) -> frozenset[str]:
    """Those, and for the main window's, everything in it. What works from any program would be in the way everywhere."""
    if "anywhere" in a.at:
        return frozenset({"anywhere"}.union(*(x.at for x in ACTIONS.values())))
    return a.at | (IN_MAIN if MAIN in a.at else frozenset())
