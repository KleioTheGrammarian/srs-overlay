"""Two computers in step: how what they each have is put together. Only the rules are here, without files or windows
(sync_tables.py reads and writes cards.db, sync.py the folder both computers can see).

What a computer has is a State: everything of yours as records, each with a kind ("cards", "notes") and a key that's the
same on every computer. Every field of a record has a stamp, which says when it was last changed and on which computer,
and joining two states takes the later of each field. A record that's been deleted is kept as only the stamp of that, so
the others hear of it; changing it after that brings it back. Joining gives the same whatever the order it's done in, and
doing it twice changes nothing, so it never matters which computer goes first, or whether one is away for a month.

Answers are different: they're never changed, only given, so joining keeps all of them, but for those that were taken
back. A card's schedule isn't joined at all: it goes with the answers it was worked out from. If one of the computers had
all of them, its schedule is the one; if each had some the other hadn't, it's worked out again from all of them.

A State is written down as buckets: pieces that change separately, so an answer doesn't mean writing down everything
again. The same contents always give the same bytes, so two computers can see from a bucket's name and checksum that they
have the same."""
from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from collections.abc import Callable, Iterable

FORMAT = 1              # of the buckets: a State written by a later one isn't read
Stamp = list            # [when, which computer]: compared as they are, so the later one is the greater
NEVER: Stamp = [-1e12, ""]
WEAK = -1e11            # when a field that only has its usual value is said to have been set, the first time
ON = {"on": 1}          # the fields of a record that has none: it's only there or not
PARTS = {"cards", "sched", "notes", "reading"}      # the kinds that are in 16 buckets, by the first letter of the key
OWN_BUCKET = {"own", "editions"}                    # and those with a bucket for each record: whole texts
# what you wrote yourself. When it was changed on two computers at once, the one that's lost is kept (Watch)
WRITTEN = {"cards": ("front", "back", "hint"), "notes": ("note",), "written": ("text",), "translations": ("mine",),
           "pages": ("text",), "cutouts": ("label",), "own": ("text",)}


def short(text: str) -> str:
    """A key made from something longer, always the same one."""
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:20]


def _text(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------- records
def make(fields: dict[str, tuple[object, Stamp]]) -> dict:
    """A record: {field: (its value, its stamp)}. The stamp most of them have is written once."""
    first = min(stamp for _, stamp in fields.values())
    its = {"f": {f: v for f, (v, _) in fields.items()}, "t": list(first)}
    later = {f: list(s) for f, (_, s) in fields.items() if s != first}
    return its | ({"w": later} if later else {})


def gone(stamp: Stamp) -> dict:
    """A record of something that was deleted then."""
    return {"x": list(stamp)}


def alive(record: dict | None) -> bool:
    """Whether there's still such a thing."""
    return record is not None and "f" in record


def fields(record: dict) -> dict[str, tuple[object, Stamp]]:
    """A record's fields with their stamps: the other way round from make()."""
    later = record.get("w", {})
    return {f: (v, later.get(f, record["t"])) for f, v in record["f"].items()} if alive(record) else {}


def value(record: dict | None, field: str):
    """What a record has in a field, or None."""
    return record["f"].get(field) if alive(record) else None


class Watch:
    """Looks out, while two states are joined, for something you'd written that was changed on both computers before
    either had heard from the other: the later one counts, and the other is put in `lost`."""

    def __init__(self, me: str, other: str, i_saw: float, it_saw: float):
        self.me, self.other, self.i_saw, self.it_saw = me, other, i_saw, it_saw
        self.lost: list[tuple[str, str, str, str, Stamp, dict, dict]] = []

    def unseen(self, stamp: Stamp) -> bool:
        """Whether a change is one the other computer hadn't heard of when it wrote its state down (or, one of its own,
        that this one hadn't)."""
        return (stamp[1] == self.me and stamp[0] > self.it_saw) or (stamp[1] == self.other and stamp[0] > self.i_saw)

    def look(self, kind: str, key: str, a: dict, b: dict, out: dict):
        """Two records were joined."""
        for field in WRITTEN.get(kind, ()):
            now = value(out, field)
            for its, by in ((a, b), (b, a)):
                was, stamp = fields(its).get(field, ("", NEVER))
                if was and was != now and stamp[0] > 0 and self.unseen(stamp) and self._by_other(by, field, stamp):
                    self.lost.append((kind, key, field, was, stamp, its, out))

    @staticmethod
    def _by_other(winner: dict, field: str, stamp: Stamp) -> bool:
        """Whether what counts now was done on another computer: not a second thought of the same one."""
        its = winner["x"] if "x" in winner else fields(winner).get(field, ("", NEVER))[1]
        return its[1] != stamp[1] and its[0] > 0


def join_records(a: dict | None, b: dict | None) -> dict:
    """Two records of the same thing as one."""
    if a is None or b is None or a == b:
        return a if b is None else b
    deleted = max(a.get("x", NEVER), b.get("x", NEVER))
    ours, theirs = fields(a), fields(b)
    out = {}
    for f in ours.keys() | theirs.keys():
        if f not in ours or f not in theirs:
            out[f] = ours.get(f) or theirs[f]
        else:
            (v, s), (v2, s2) = ours[f], theirs[f]
            out[f] = (v, s) if s > s2 or s == s2 and _text(v) >= _text(v2) else (v2, s2)
    if not out or deleted >= max(s for _, s in out.values()):
        return gone(deleted)
    return make(out)


# ---------------------------------------------------------------- cards that were made twice
def root(same: dict[str, str], uid: str) -> str:
    """The card this one is, if it turned out to be the same as another."""
    while uid in same:
        uid = same[uid]
    return uid


def tie(same: dict[str, str], a: str, b: str):
    """Two cards are the same one: the one whose id comes first."""
    a, b = root(same, a), root(same, b)
    if a != b:
        same[max(a, b)] = min(a, b)


def join_same(a: dict[str, str], b: dict[str, str]) -> dict[str, str]:
    """What's known on either side, or follows from both."""
    out: dict[str, str] = {}
    for pairs in (a, b):
        for uid, other in pairs.items():
            tie(out, uid, other)
    return {uid: root(out, uid) for uid in out}


def made_twice(a: dict[str, dict], b: dict[str, dict]) -> list[tuple[str, str]]:
    """The cards that only one side knows of, and are the same as one that only the other knows of: made on both, as the
    decks that come with Scriptorium are. Both sides, and the deck; if there's just one, the front and the deck; or both
    sides, in decks with other names."""
    left = [{u: r["f"] for u, r in mine.items() if alive(r) and u not in others} for mine, others in ((a, b), (b, a))]
    out = []
    for by, only_one in ((("deck", "front", "back", "kind"), False), (("deck", "front", "kind"), True),
                         (("front", "back", "kind"), True)):
        found = []
        for its in left:
            groups = defaultdict(list)
            for uid in sorted(its):
                groups[tuple(its[uid].get(f) for f in by)].append(uid)
            found.append(groups)
        for what, ours in found[0].items():
            theirs = found[1].get(what, [])
            if only_one and (len(ours) > 1 or len(theirs) > 1):
                continue
            for pair in zip(ours, theirs):
                out.append(pair)
                for its, uid in zip(left, pair):
                    del its[uid]
    return out


# ---------------------------------------------------------------- answers, and the schedules that come from them
def answer_key(ts: float, rating: int, marked) -> str:
    """What an answer is called: when it was given, and what it was."""
    return f"{ts!r}/{rating}" + ("m" if marked else "")


def answer_of(key: str) -> tuple[float, int, int]:
    """The other way round: when, the rating, and 1 if it was marked as forgotten, not answered."""
    ts, rating = key.split("/")
    return float(ts), int(rating.rstrip("m")), int(rating.endswith("m"))


def live(answers: Iterable[str], sched: dict) -> list[str]:
    """The answers a card's schedule comes from, the oldest first: those since it was last made new again."""
    since = sched["r"][0] if "r" in sched else 0.0
    return sorted((k for k in answers if answer_of(k)[0] > since), key=lambda k: (answer_of(k)[0], k))


def basis(its: list[str]) -> str:
    """A checksum of the answers a schedule was worked out from."""
    return hashlib.sha256(",".join(its).encode()).hexdigest()[:12] if its else ""


def join_sched(a: dict, b: dict, ours: dict[str, float], theirs: dict[str, float]) -> tuple[dict, dict[str, float]]:
    """What two computers know of a card you've studied, and its answers, as one. Its keys, each if there's something
    to say: q, its schedule, as [what's in it, the basis(), the stamp]; r, when it was last made new again, as [when,
    the stamp]; p, practice, as [when, whether you missed it]; x, the answers that were taken back, {the answer: [when,
    which computer, 0, or 1 if it came back]}; n, the answers that came after the card was made new again, once or more
    often, which its history needs. Without a q that goes with all the answers, there's none."""
    out: dict = {}
    if "r" in a or "r" in b:
        out["r"] = max((s["r"] for s in (a, b) if "r" in s), key=lambda r: (r[1], r[0]))
    if "p" in a or "p" in b:
        out["p"] = max(s["p"] for s in (a, b) if "p" in s)
    if "x" in a or "x" in b:
        back = dict(a.get("x", {}))
        for k, how in b.get("x", {}).items():
            back[k] = max(how, back.get(k, how))
        out["x"] = back
    answers = ours | theirs
    if "x" in out:
        answers = {k: v for k, v in answers.items() if k not in out["x"] or out["x"][k][2]}
    its = live(answers, out)
    # (of those since it was made new, only the first came to a new card: another may have been answered before its
    # computer knew of that one)
    anew = {*a.get("n", ()), *b.get("n", ())}.difference(its) | set(its[:1] if len(its) < len(answers) else ())
    if anew:
        out["n"] = sorted(anew)
    now = basis(its)
    right = [s["q"] for s in (a, b) if "q" in s and s["q"][1] == now]
    if right:
        out["q"] = max(right, key=lambda q: (q[2], _text(q[0])))
    return out, answers


# ---------------------------------------------------------------- everything
class State:
    """Everything of yours that a computer has. records: {kind: {key: record}}; same: the cards that turned out to be
    the same as another, {id: that one's}; sched and answers: {a card's id: what join_sched() has}."""

    def __init__(self):
        self.records: dict[str, dict[str, dict]] = defaultdict(dict)
        self.same: dict[str, str] = {}
        self.sched: dict[str, dict] = {}
        self.answers: dict[str, dict[str, float]] = {}

    def copy(self) -> State:
        """Another one with the same in it. (What's in it is never changed, only put in place of something else.)"""
        out = State()
        for kind, its in self.records.items():
            out.records[kind] = dict(its)
        out.same, out.sched, out.answers = dict(self.same), dict(self.sched), dict(self.answers)
        return out

    def latest(self, computer: str) -> float:
        """When the last change was that was made on a computer."""
        its = [when for kind in self.records.values() for r in kind.values()
               for when, who in ((s for _, s in fields(r).values()) if alive(r) else (r["x"],)) if who == computer]
        return max(its, default=0.0)

    # ------------------------------------------------------------ written down
    def pieces(self) -> dict[str, dict]:
        """It in pieces: {a bucket's name: what goes in it}."""
        out: dict[str, dict] = defaultdict(dict)
        for kind, its in self.records.items():
            for key, record in its.items():
                out[_bucket(kind, key)][key] = record
        for uid, its in self.sched.items():
            if its:
                out[_bucket("sched", uid)][uid] = its
        months: dict[int, str] = {}
        for uid, its in self.answers.items():
            for key, gap in its.items():
                day = int(answer_of(key)[0] // 86400)
                if day not in months:
                    months[day] = time.strftime("%Y-%m", time.gmtime(max(0, day) * 86400))
                out[f"answers/{months[day]}"].setdefault(uid, {})[key] = gap
        if self.same:
            out["same"] = self.same
        return dict(out)

    def take(self, name: str, its: dict):
        """Put a piece in it, one of those that pieces() gave."""
        kind = name.split("/")[0]
        if kind == "same":
            self.same |= its
        elif kind == "sched":
            self.sched |= its
        elif kind == "answers":
            for uid, answers in its.items():
                self.answers.setdefault(uid, {}).update(answers)
        else:
            self.records[kind] |= its


def _bucket(kind: str, key: str) -> str:
    if kind in PARTS:
        return f"{kind}/{key[:1].lower() if key[:1].isalnum() and key[:1].isascii() else '0'}"
    return f"{kind}/{short(key)}" if kind in OWN_BUCKET else kind


def written(piece: dict) -> bytes:
    """A piece as the bytes of a bucket: the same for the same contents."""
    return json.dumps(piece, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8", "surrogatepass")


def read(data: bytes) -> dict:
    """The other way round. A ValueError if it isn't one."""
    piece = json.loads(data.decode("utf-8", "surrogatepass"))
    if not isinstance(piece, dict) or not all(isinstance(x, (dict, str)) for x in piece.values()):
        raise ValueError("this isn't a bucket")
    return piece


def checksum(data: bytes) -> str:
    """What a bucket is called in the folder, and how it's known to be whole."""
    return hashlib.sha256(data).hexdigest()


def _renamed(its: dict, same: dict[str, str], put_together: Callable[[dict, dict], dict]) -> dict:
    """What's kept by a card's id, for cards that turned out to be the same as another: under that one's."""
    out = {}
    for uid, x in its.items():
        now = root(same, uid)
        out[now] = put_together(out[now], x) if now in out else x
    return out


def join(ours: State, theirs: State, watch: Watch | None = None) -> State:
    """What two computers have as one. A card with no "q" though it has answers needs its schedule worked out again
    (unsettled). A deleted card's answers are kept: a third computer may still say something that brings it back."""
    out = State()
    same = join_same(ours.same, theirs.same)
    for a, b in made_twice(ours.records["cards"], theirs.records["cards"]):
        tie(same, a, b)
    out.same = {uid: root(same, uid) for uid in same}
    mine, its = ours, theirs
    if out.same != ours.same or out.same != theirs.same:
        mine, its = _all_renamed(ours, out.same), _all_renamed(theirs, out.same)
    for kind in mine.records.keys() | its.records.keys():
        a, b = mine.records.get(kind, {}), its.records.get(kind, {})
        joined = out.records[kind] = dict(a)
        for key, record in b.items():
            have = a.get(key)
            if have is None:
                joined[key] = record
            elif have is not record and have != record:
                joined[key] = join_records(have, record)
                if watch is not None:
                    watch.look(kind, key, have, record, joined[key])
    out.sched, out.answers = dict(mine.sched), dict(mine.answers)
    for uid in its.sched.keys() | its.answers.keys():
        a, b = mine.sched.get(uid, {}), its.sched.get(uid, {})
        ours_, theirs_ = mine.answers.get(uid, {}), its.answers.get(uid, {})
        if a != b or theirs_ != ours_:
            out.sched[uid], out.answers[uid] = join_sched(a, b, ours_, theirs_)
    return out


def _all_renamed(state: State, same: dict[str, str]) -> State:
    """A state with the cards in it under the ids they go by now."""
    out = state.copy()
    out.records["cards"] = _renamed(state.records["cards"], same, join_records)
    for old in [u for u in same if u in state.sched or u in state.answers]:
        now = root(same, old)
        out.sched[now], out.answers[now] = join_sched(out.sched.get(now, {}), out.sched.pop(old, {}),
                                                      out.answers.get(now, {}), out.answers.pop(old, {}))
    return out


def unsettled(state: State) -> list[str]:
    """The cards whose schedule has to be worked out from their answers: nobody had one that goes with all of them."""
    return [uid for uid, answers in state.answers.items() if alive(state.records["cards"].get(uid))
            and "q" not in state.sched.get(uid, {}) and live(answers, state.sched.get(uid, {}))]
