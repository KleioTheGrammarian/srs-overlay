"""A class pack: one file with cards, texts, notes, graphs and reading sets, to hand to your students (ui/pack_windows.py).

It's a zip file with pack.json in it, which says what there is, and the pictures on the cards. Texts from the collections
are only named, as anyone can download them; a text of your own goes in whole. What's yours alone stays out: your answers
and when cards come back, your hints, what you've finished and what you've paused.

A pack comes from somebody else, so nothing in it is taken on trust: read() makes sure that everything is what it should
be, and nothing in it is ever run, or written anywhere but in cards.db and, as notes, graphs and pictures, in the notes folder
(notebook/packing.py does that part). bring_in() only adds. What's there already stays as
it is, so opening the same pack twice does nothing the second time."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import zipfile
from collections.abc import Collection
from dataclasses import dataclass, field

from scriptorium.core.store import KINDS, SIDES, clean_deck
from scriptorium.lang.languages import LANGUAGES, lang_of_urn
from scriptorium.texts import own, quotes
from scriptorium.texts.cutouts import Cutouts, picture_kind, picture_size
from scriptorium.texts.notes import COLORS, Notes
from scriptorium.texts.own import OwnText, OwnTexts
from scriptorium.texts.reading_sets import MySets, ReadingSet, SetText

ENDING = ".scriptorium"
FORMAT = 1
INDEX = "pack.json"
NAMES = ("author", "title", "author_grc", "title_grc")
SAME_NOTE = ("urn", "raw", "before", "after", "color", "note")
PLACE = ("seq", "start", "end_seq", "stop")             # where a note is, in the copy of whoever made the pack
CUT_TEXTS = ("urn", *NAMES, "ms", "shelfmark", "manifest", "canvas", "page", "place", "label", "credit", "rights", "homepage")
CUT_NUMBERS = ("x", "y", "w", "h")

# how much there can be of anything: far more than anyone would put in, and nothing a computer can't take
MOST_INDEX, MOST_PICTURE, MOST_PICTURES = 100 * 2 ** 20, 12 * 2 ** 20, 600 * 2 ** 20
MOST_SIDE = 8000                    # pixels
MOST = {"cards": 100_000, "cutouts": 5_000, "own": 1_000, "texts": 5_000, "notes": 100_000, "sets": 1_000, "papers": 5_000,
        "shown": 5_000, "scripts": 500}
LONG_PAPER = 8 * 2 ** 20            # letters in a note or a graph
LONG_SCRIPT = 400_000               # and in a script
PAPERS = (".md", ".canvas")         # what a note's file and a graph's end in
SHOWN = (".png", ".jpg", ".jpeg")   # and the pictures in them
NO_NAME = re.compile(r'[\\:*?"<>|\x00-\x1f]|(^|/)(\.|\s|(con|prn|aux|nul|com\d|lpt\d)(\.|/|$)|/|$)|[. ](/|$)', re.IGNORECASE)
LONG, SHORT = 200_000, 2_000        # letters in a text on a card or a note; and in a name
URN = re.compile(rf"urn:cts:({'|'.join(x.namespace for x in LANGUAGES.values())}):[A-Za-z0-9_.-]{{1,120}}")
SET_ID = re.compile(r"my-[0-9a-f]{8}")
PICTURE = re.compile(r"[0-9a-f]{64}\.(png|jpg)")


class BadPack(Exception):
    """It can't be opened. What it says is for the user."""


@dataclass(frozen=True)
class PackCard:
    """A card, without anything about how you know it. images and cutouts: {side: a picture's name, or a cutout's place in
    Pack.cutouts}."""
    front: str
    back: str
    deck: str
    kind: str = "word"
    gap: bool = False
    word: str | None = None         # the word it teaches, if that was said (core/vocab.py)
    images: dict[str, str] = field(default_factory=dict)
    cutouts: dict[str, int] = field(default_factory=dict)

    @property
    def uid(self) -> str:
        """The id it gets wherever the pack is opened."""
        return _uid("card", self.deck, self.front, self.back, self.kind)


@dataclass(frozen=True)
class Paper:
    """A note, or a graph with its handwriting: its path among the notes of whoever made the pack, and what's in it."""
    path: str
    text: str
    ink: str = ""


@dataclass
class Pack:
    """What's in one."""
    name: str
    by: str = ""
    about: str = ""
    cards: list[PackCard] = field(default_factory=list)
    cutouts: list[dict] = field(default_factory=list)       # CUT_TEXTS, CUT_NUMBERS and "picture", its name
    own: list[OwnText] = field(default_factory=list)
    texts: list[dict] = field(default_factory=list)         # those to download: "urn" and NAMES
    notes: list[dict] = field(default_factory=list)         # as the table has them
    sets: list[ReadingSet] = field(default_factory=list)
    pictures: dict[str, bytes] = field(default_factory=dict)
    papers: list[Paper] = field(default_factory=list)       # notes and graphs
    shown: dict[str, str] = field(default_factory=dict)     # and the pictures in them: {a path: its name in pictures}
    scripts: dict[str, str] = field(default_factory=dict)   # and what their own nodes are written in: {a name: a script}

    def decks(self) -> dict[str, int]:
        """How many cards each deck has."""
        out: dict[str, int] = {}
        for c in self.cards:
            out[c.deck] = out.get(c.deck, 0) + 1
        return out


@dataclass(frozen=True)
class Chosen:
    """What to put in one: decks by their names (each for itself), texts and the texts whose notes, by their urns, and
    reading sets by their ids. The texts that notes and sets are about go with them."""
    name: str
    by: str = ""
    about: str = ""
    decks: Collection[str] = ()
    texts: Collection[str] = ()
    notes: Collection[str] = ()
    sets: Collection[str] = ()


@dataclass
class Brought:
    """What came of opening one: how many were new, and how many you had."""
    cards: int = 0
    cards_had: int = 0
    notes: int = 0
    notes_had: int = 0
    own: int = 0
    sets: int = 0
    papers: int = 0                                         # notes and graphs (notebook/packing.py brings them in),
    papers_had: int = 0                                     # and those you've had from it before
    scripts: int = 0
    to_get: list[str] = field(default_factory=list)         # the texts that have to be imported now, by their urns


def _uid(*parts: str) -> str:
    return hashlib.sha256("|".join(("pack", *parts)).encode()).hexdigest()[:20]


# ---------------------------------------------------------------- making one
def gather(store, library, chosen: Chosen) -> Pack:
    """Put together what was chosen."""
    out = Pack(chosen.name.strip(), chosen.by.strip(), chosen.about.strip())
    sets = [x for x in MySets(store).all() if x.id in chosen.sets]
    out.sets = sets
    _cards(store, set(chosen.decks), out)
    names = (*(k for k in quotes.COLUMNS if k != "created"), "color", "note", "raw", "before", "after")
    for r in store.q(f"SELECT {', '.join(names)} FROM notes ORDER BY urn, seq, start, id"):
        if r["urn"] in chosen.notes:
            out.notes.append({k: r[k] for k in names} | {"words": json.loads(r["words"]), "verse": bool(r["verse"])})
    wanted = {*chosen.texts, *(n["urn"] for n in out.notes), *(u for x in sets for u in x.urns())}
    mine = {t.urn: t for t in OwnTexts(store).all()}
    works = {w["urn"]: w for w in library.works()}
    noted = {n["urn"]: n for n in out.notes}
    for urn in sorted(wanted):
        if urn in mine:
            out.own.append(mine[urn])
        elif not own.is_own(urn):
            its = works.get(urn) or noted.get(urn) or {}
            out.texts.append({"urn": urn, **{k: its.get(k) or "" for k in NAMES}})
    return out


def _cards(store, decks: set[str], out: Pack) -> None:
    images, cutouts, at = store.all_card_image_sides(), store.all_card_pictures(), {}
    mine = Cutouts(store)

    def keep(picture: bytes) -> str:
        name = f"{hashlib.sha256(picture).hexdigest()}.{picture_kind(picture)}"
        out.pictures[name] = picture
        return name

    for r in store.q("SELECT id, front, back, deck, kind, gap, word FROM cards ORDER BY deck, created, id"):
        if r["deck"] not in decks:
            continue
        shown = {}
        for side, its_id in cutouts.get(r["id"], {}).items():
            cut = mine.by_id(its_id)
            if cut is None:
                continue
            if its_id not in at:
                x, y, w, h = cut.region
                at[its_id] = len(out.cutouts)
                out.cutouts.append({"urn": cut.urn, **cut.work, "ms": cut.ms, "shelfmark": cut.shelfmark, "x": x, "y": y,
                                    "w": w, "h": h, **{k: getattr(cut, k) for k in CUT_TEXTS[7:]},
                                    "picture": keep(mine.picture(its_id))})
            shown[side] = at[its_id]
        its_images = {side: keep(p) for side, p in store.card_images(r["id"]).items()} if r["id"] in images else {}
        out.cards.append(PackCard(r["front"], r["back"], r["deck"], r["kind"], bool(r["gap"]), r["word"], its_images, shown))


def save(pack: Pack, path: str) -> None:
    """Write it to a file, which is never there half. An OSError if it can't be."""
    index = {
        "format": FORMAT, "name": pack.name, "by": pack.by, "about": pack.about, "made": time.strftime("%Y-%m-%d"),
        "cards": [{"front": c.front, "back": c.back, "deck": c.deck} | {k: v for k, v in (
            ("kind", c.kind if c.kind != "word" else None), ("gap", c.gap or None), ("word", c.word),
            ("images", c.images or None), ("cutouts", c.cutouts or None)) if v is not None} for c in pack.cards],
        "cutouts": pack.cutouts, "texts": pack.texts, "notes": pack.notes,
        "own": [{"urn": t.urn, "author": t.author, "title": t.title, "text": t.text, "verse": t.verse} for t in pack.own],
        "sets": [{"id": x.id, **x.as_dict()} for x in pack.sets],
        "papers": [{"path": p.path, "text": p.text} | ({"ink": p.ink} if p.ink else {}) for p in pack.papers],
        "shown": [{"path": path, "picture": name} for path, name in pack.shown.items()],
        "scripts": [{"path": f"{name}.lua", "text": text} for name, text in pack.scripts.items()]}
    part = path + ".part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(INDEX, json.dumps(index, ensure_ascii=False, separators=(",", ":")))
            for name, picture in pack.pictures.items():
                z.writestr(zipfile.ZipInfo(f"pictures/{name}"), picture)        # (they're as small as they get)
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


# ---------------------------------------------------------------- opening one
def read(path: str) -> Pack:
    """What's in a file, once all of it has been looked at. A BadPack if it's anything else than a sound pack."""
    try:
        with zipfile.ZipFile(path) as z:
            try:
                its = json.loads(_part(z, INDEX, MOST_INDEX).decode("utf-8"))
            except KeyError:
                raise BadPack("That isn't a class pack.") from None
            if not isinstance(its, dict) or not isinstance(its.get("format"), int):
                raise BadPack("That isn't a class pack.")
            if its["format"] > FORMAT:
                raise BadPack("That pack was made with a newer Scriptorium. Get the newest version, and then open it again.")
            return _look_at(its, z)
    except BadPack:
        raise
    except zipfile.BadZipFile:
        raise BadPack("That isn't a class pack, or not all of it was downloaded.") from None
    except OSError as e:
        raise BadPack(f"It couldn't be read: {e.strerror or e}.") from None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, NotImplementedError, RuntimeError, EOFError,
            IndexError) as e:
        raise BadPack("That pack is damaged, so nothing was taken from it.") from e


def _part(z: zipfile.ZipFile, name: str, most: int) -> bytes:
    with z.open(name) as f:                 # (whatever the file says of its size)
        data = f.read(most + 1)
    if len(data) > most:
        raise ValueError(f"{name} is too large")
    return data


def _text(its: dict, key: str, most: int = SHORT, least: int = 0) -> str:
    text = its.get(key, "")
    if not isinstance(text, str) or not least <= len(text) <= most:
        raise ValueError(f"{key}: {text!r:.80}")
    text.encode("utf-8")                    # (a UnicodeEncodeError is a ValueError)
    return text.replace("\0", "")


def _number(v, most: int = 2 ** 31) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < most:
        raise ValueError(f"no number: {v!r:.80}")
    return v


def _urn(its: dict) -> str:
    urn = _text(its, "urn")
    if not URN.fullmatch(urn):
        raise ValueError(f"no text is called {urn[:80]!r}")
    return urn


def _list(its: dict, key: str) -> list[dict]:
    rows = its.get(key, [])
    if not isinstance(rows, list) or len(rows) > MOST[key] or not all(isinstance(r, dict) for r in rows):
        raise ValueError(key)
    return rows


def _look_at(its: dict, z: zipfile.ZipFile) -> Pack:
    out = Pack(_text(its, "name"), _text(its, "by"), _text(its, "about", LONG))
    room = MOST_PICTURES

    def picture(name) -> str:
        nonlocal room
        if not isinstance(name, str) or not PICTURE.fullmatch(name):
            raise ValueError(f"no picture is called {name!r:.80}")
        if name not in out.pictures:
            data = _part(z, f"pictures/{name}", min(room, MOST_PICTURE))
            if hashlib.sha256(data).hexdigest() != name[:64] or not all(0 < n <= MOST_SIDE for n in picture_size(data)):
                raise ValueError(f"{name} isn't what it says")
            room -= len(data)
            out.pictures[name] = data
        return name

    for r in _list(its, "cutouts"):
        cut = {k: _text(r, k) for k in CUT_TEXTS} | {k: _number(r[k]) for k in CUT_NUMBERS}
        cut["urn"], cut["picture"] = _urn(r), picture(r["picture"])
        for k in ("manifest", "homepage"):              # (what's opened or downloaded later)
            if cut[k] and not cut[k].startswith(("https://", "http://")):
                raise ValueError(f"{k}: {cut[k][:80]!r}")
        out.cutouts.append(cut)
    for r in _list(its, "cards"):
        images, cutouts = r.get("images", {}), r.get("cutouts", {})
        if {*images, *cutouts} - set(SIDES) or r.get("kind", "word") not in KINDS:
            raise ValueError("a card")
        out.cards.append(PackCard(
            _text(r, "front", LONG).strip(), _text(r, "back", LONG).strip(), clean_deck(_text(r, "deck")),
            r.get("kind", "word"), r.get("gap") is True, None if r.get("word") is None else _text(r, "word"),
            {side: picture(name) for side, name in images.items()},
            {side: _number(n, len(out.cutouts)) for side, n in cutouts.items()}))
    for r in _list(its, "own"):
        urn = _urn(r)
        if not own.is_own(urn):
            raise ValueError(f"{urn} isn't anyone's own")
        out.own.append(OwnText(urn, _text(r, "author"), _text(r, "title"), _text(r, "text", MOST_INDEX, 1),
                               r.get("verse") is True))
    for r in _list(its, "texts"):
        out.texts.append({"urn": _urn(r), **{k: _text(r, k) for k in NAMES}})
    for r in _list(its, "notes"):
        out.notes.append(_note(r))
    for r in _list(its, "sets"):
        if not SET_ID.fullmatch(_text(r, "id")) or r["lang"] not in LANGUAGES or not isinstance(r["texts"], list):
            raise ValueError("a reading set")
        out.sets.append(ReadingSet(r["id"], r["lang"], _text(r, "name"), _text(r, "about", LONG), tuple(
            SetText(_urn(t), _text(t, "part"), _text(t, "why", LONG)) for t in r["texts"][:1000])))
    paths = set()
    for r in _list(its, "papers"):
        out.papers.append(Paper(_path(r, PAPERS, paths), _text(r, "text", LONG_PAPER), _text(r, "ink", LONG_PAPER)))
    for r in _list(its, "shown"):
        out.shown[_path(r, SHOWN, paths)] = picture(r["picture"])
    paths = set()
    for r in _list(its, "scripts"):
        name = _path(r, (".lua",), paths)
        if "/" in name:
            raise ValueError(name)
        out.scripts[name[:-4]] = _text(r, "text", LONG_SCRIPT)
    return out


def can_go(path: str, endings: tuple[str, ...] = PAPERS) -> bool:
    """Whether a note or a picture of that path can be in a pack: it can be in any computer's folder, and only in it."""
    return 0 < len(path) <= 600 and not NO_NAME.search(path) and path.lower().endswith(endings) and \
        all(len(part) <= 150 for part in path.split("/"))


def _path(r: dict, endings: tuple[str, ...], paths: set[str]) -> str:
    path = _text(r, "path", 600, 1)
    if not can_go(path, endings) or path.casefold() in paths:
        raise ValueError(f"no note is called {path[:80]!r}")
    paths.add(path.casefold())
    return path


def _note(r: dict) -> dict:
    out = {"urn": _urn(r), **{k: _text(r, k) for k in (*NAMES, "cite", "color")}}
    out |= {k: _text(r, k, LONG) for k in ("text", "opening", "note", "raw", "before", "after")}
    out |= {k: _number(r[k]) for k in PLACE}
    if out["color"] not in COLORS or not out["raw"].strip():
        raise ValueError("a note")
    words, end = [], 0
    for start, stop, word in r["words"]:                # in the order of the text
        if not end <= _number(start) < _number(stop) <= len(out["text"]) or not isinstance(word, str):
            raise ValueError("a note's words")
        words.append([start, stop, _text({"word": word}, "word")])
        end = stop
    return out | {"words": words, "verse": r.get("verse") is True}


def names_of(pack: Pack) -> dict[str, str]:
    """What its texts are called: {urn: "Homer, Iliad"}."""
    out = {t["urn"]: (t["author"] or t["author_grc"], t["title"] or t["title_grc"]) for t in pack.texts}
    out |= {t.urn: (t.author, t.title) for t in pack.own}
    return {urn: ", ".join(filter(None, its)) or urn for urn, its in out.items()}


def _have_cards(store) -> tuple[set[str], set[tuple[str, str, str]]]:
    rows = store.q("SELECT uid, front, back, deck FROM cards").fetchall()
    return {r[0] for r in rows}, {(r[1], r[2], r[3]) for r in rows}


def _have_notes(store) -> tuple[set[str], set[tuple]]:
    rows = [tuple(r) for r in store.q(f"SELECT uid, {', '.join(SAME_NOTE)} FROM notes")]
    return {r[0] for r in rows}, {r[1:] for r in rows}


def look(pack: Pack, store, library) -> Brought:
    """What bringing it in would come to; nothing is changed."""
    return _go_through(pack, store, library, None)


def bring_in(pack: Pack, store, library, now: float | None = None) -> Brought:
    """Add what's in a pack to what you have. The notes in texts you have are put in their places in your copy of them; the
    rest wait till the text is there."""
    try:
        return _go_through(pack, store, library, time.time() if now is None else now)
    except BaseException:
        store.db.rollback()
        raise


def _go_through(pack: Pack, store, library, now: float | None) -> Brought:
    """now: None only to count what it would come to."""
    out, called = Brought(), {}                 # {a text's urn in the pack: what it's called here}
    mine = OwnTexts(store)
    have = {t.urn: t for t in mine.all()}
    for t in pack.own:
        same = have.get(t.urn)
        if same is None or same.text != t.text:         # (one that was opened before may have got another name)
            same = next((h for h in have.values() if (h.text, h.verse, h.title) == (t.text, t.verse, t.title)
                         and h.lang == t.lang), None)
        if same is None:
            out.own += 1
            same = t
            if now is not None:
                urn = own.new_urn(t.lang, have) if t.urn in have else t.urn
                same = mine.save(t.lang, t.author, t.title, t.text, t.verse, urn)
            have[same.urn] = same
        called[t.urn] = same.urn
    here = {w["urn"] for w in library.works()}
    out.to_get = [u for u in dict.fromkeys([*called.values(), *(t["urn"] for t in pack.texts)]) if u not in here]
    if now is not None:
        shown = [_cutout(c, pack, store) for c in pack.cutouts]
    uids, texts = _have_cards(store)
    for i, c in enumerate(pack.cards):
        if c.uid in uids or (c.front, c.back, c.deck) in texts:
            out.cards_had += 1
            continue
        uids.add(c.uid)
        out.cards += 1
        if now is not None:
            new = store.add(c.front, c.back, c.deck, now=now + i * 1e-3, commit=False, word=c.word, kind=c.kind, uid=c.uid)
            if c.gap:
                store.q("UPDATE cards SET gap = 1 WHERE id = ?", (new,))
            for side, name in c.images.items():
                store.q("INSERT INTO card_images VALUES (?, ?, ?)", (new, side, pack.pictures[name]))
            for side, k in c.cutouts.items():
                store.q("INSERT INTO card_pictures VALUES (?, ?, ?)", (new, side, shown[k]))
    uids, noted = _have_notes(store)
    for i, n in enumerate(pack.notes):
        row = n | {"urn": called.get(n["urn"], n["urn"])}
        its = tuple(row[k] for k in SAME_NOTE)
        uid = _uid("note", *its)
        if uid in uids or its in noted:
            out.notes_had += 1
            continue
        uids.add(uid)
        out.notes += 1
        if now is not None:
            row |= {"uid": uid, "words": json.dumps(n["words"], ensure_ascii=False, separators=(",", ":")),
                    "verse": int(n["verse"]), "created": now + i * 1e-3, "changed": now + i * 1e-3, "copy": 0.0}
            store.q(f"INSERT INTO notes ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
    if now is not None:
        store.save()
        Notes(store).settle(library)
    sets = MySets(store)
    for x in pack.sets:
        x = x._replace(texts=tuple(t._replace(urn=called.get(t.urn, t.urn)) for t in x.texts))
        if x not in sets.all():
            out.sets += 1
            if now is not None:
                sets.save(x)
    return out


def _cutout(c: dict, pack: Pack, store) -> int:
    """The cutout in your own list that's the same part of the same page, or a new one; its id."""
    mine, page, region = Cutouts(store), (c["canvas"], c["page"]), tuple(c[k] for k in CUT_NUMBERS)
    have = mine.find(c["manifest"], page[0], region) or mine.add(
        pack.pictures[c["picture"]], c, {"name": c["ms"], "shelfmark": c["shelfmark"], "manifest": c["manifest"]}, page, region,
        c["place"], c["label"], (c["credit"], c["rights"], c["homepage"]))
    return have.id


def lang_names(pack: Pack) -> list[str]:
    """The languages of its texts, by their codes."""
    return sorted({lang_of_urn(u) for u in names_of(pack)})
