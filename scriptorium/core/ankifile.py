"""Anki deck files: read Anki packages (.apkg, .colpkg) and Anki's plain-text
exports, and write .apkg packages that Anki, AnkiDroid and AnkiMobile import.

Only the words travel, and going out, the pictures cut out of manuscripts that
cards show. Cards come in as new and go out as new: no progress either way.
Pictures and sound in an Anki deck are left out when it comes in.
Decks that come from Anki are marked with "[anki-" on their top-level name,
so they're easy to tell from your own.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re
import sqlite3
import tempfile
import time
import zipfile
from dataclasses import dataclass, field

from scriptorium.core import unzstd


class AnkiError(Exception):
    """An Anki file that can't be read. Its message is written to be shown to the user."""
    pass


@dataclass
class AnkiCard:
    """One card from an Anki file, as plain text."""
    front: str
    back: str
    deck: str                   # already marked: "[anki-Greek]::Ch 1"
    suspended: bool = False


@dataclass
class AnkiDeckFile:
    """What was in an Anki file: its cards, and how much was left out, so the app can say so."""
    cards: list[AnkiCard] = field(default_factory=list)
    media: int = 0              # pictures and sounds left out
    empty: int = 0              # cards with nothing on the front, skipped


def mark_deck(name: str) -> str:
    """'Greek::Ch 1' -> '[anki-Greek]::Ch 1'. Names already marked stay as they are."""
    parts = [p.strip() for p in (name or "").split("::") if p.strip()] or ["Default"]
    if not parts[0].startswith("[anki-"):
        parts[0] = f"[anki-{parts[0]}]"
    return "::".join(parts)


# ---------------------------------------------------------------- text
_MEDIA = re.compile(r"\[sound:[^\]]*\]|<img\b[^>]*>|<audio\b[^>]*>.*?</audio>|<video\b[^>]*>.*?</video>",
                    re.I | re.S)


def count_media(s: str) -> int:
    """How many pictures and sounds a field has. They aren't imported, only counted."""
    return len(_MEDIA.findall(s or ""))


def to_text(s: str, is_html: bool = True) -> str:
    """Anki field HTML -> plain text, one line per line break or block."""
    s = _MEDIA.sub("", s or "")
    if is_html:                     # as a browser shows it: line breaks come from tags, not newlines
        s = re.sub(r"(?s)<!--.*?-->", "", s)
        s = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", "", s)
        s = re.sub(r"\s+", " ", s)
        s = re.sub(r"(?i)<br\s*/?>|<hr\b[^>]*>", "\n", s)
        s = re.sub(r"(?i)</?(div|p|li|tr|h[1-6]|ul|ol|table|tbody|thead|blockquote|center)\b[^>]*>", "\n", s)
        s = re.sub(r"(?i)<t[dh]\b[^>]*>", " ", s)
        s = re.sub(r"(?s)<[^>]*>", "", s)
        s = html.unescape(s)
    s = s.replace("\xa0", " ").replace("\r", "")
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in s.split("\n"))
    return "\n".join(line for line in lines if line)


def to_html(s: str) -> str:
    """Plain text as an Anki field, which is HTML: <, > and & escaped, and line breaks kept."""
    return html.escape(s or "", quote=False).replace("\n", "<br>")


@dataclass
class Picture:
    """A picture on a side of a card going out to Anki: the name of its file in the package, the picture, and
    the line said under it (where it's from, for a cutout from a manuscript; none for an image of your own)."""
    name: str
    data: bytes
    caption: str = ""


def picture_html(text: str, pictures: Picture | list[Picture] | None) -> str:
    """A side of a card as an Anki field: its pictures, one under the other, each with its line under it in small
    grey letters, above its text."""
    pictures = [pictures] if isinstance(pictures, Picture) else list(pictures or [])
    if not pictures:
        return to_html(text)
    out = ""
    for picture in pictures:
        out += f'<div><img src="{html.escape(picture.name)}"></div>'
        if picture.caption:
            out += f'<div style="font-size:11px;color:#888">{to_html(picture.caption)}</div>'
    return out + (f"<div>{to_html(text)}</div>" if text else "")


# ---------------------------------------------------------------- templates
_SECTION = re.compile(r"\{\{([#^])\s*([^}]+?)\s*\}\}(.*?)\{\{/\s*\2\s*\}\}", re.S)
_TAG = re.compile(r"\{\{\s*([^}#^/][^}]*?)\s*\}\}")
_CLOZE = re.compile(r"\{\{c(\d+)::(.*?)(?:::(.*?))?\}\}", re.S)
_ANSWER_LINE = re.compile(r"(?i)<hr[^>]*id\s*=\s*[\"']?answer[\"']?[^>]*>")


def _cloze(text: str, n: int, question: bool) -> str:
    def sub(m):
        if int(m.group(1)) != n:
            return m.group(2)
        if question:
            return f"[{m.group(3)}]" if m.group(3) else "[...]"
        return m.group(2)
    return _CLOZE.sub(sub, text)


def render(template: str, fields: dict[str, str], question: bool, cloze: int = 0,
           front_side: str = "", special: dict[str, str] | None = None) -> str:
    """A simplified Anki template renderer: fields, {{#Field}} / {{^Field}}
    sections, cloze, type-in and FrontSide. Text-to-speech tags are dropped."""
    def filled(name):
        return bool(to_text(fields.get(name, "")).strip())

    out, last = template, None
    while out != last:                       # innermost sections first, until none are left
        last = out
        out = _SECTION.sub(lambda m: m.group(3) if (m.group(1) == "#") == filled(m.group(2)) else "", out)

    def tag(m):
        spec = m.group(1).strip()
        if spec == "FrontSide":
            return front_side
        if spec.startswith("tts") or spec.startswith("!"):
            return ""
        *filters, name = [p.strip() for p in spec.split(":")]
        value = fields.get(name, (special or {}).get(name, ""))
        if "type" in filters:
            return "" if question else value
        if "cloze" in filters:
            return _cloze(value, cloze, question)
        return value
    return _TAG.sub(tag, out)


# ---------------------------------------------------------------- reading packages
def _varint(b: bytes, i: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return n, i


def _proto(b: bytes | None, number: int):
    """The first value of field `number` in a protobuf message (None if absent)."""
    i, b = 0, b or b""
    while i < len(b):
        key, i = _varint(b, i)
        num, wire = key >> 3, key & 7
        if wire == 0:
            val, i = _varint(b, i)
        elif wire == 1:
            val, i = b[i:i + 8], i + 8
        elif wire == 2:
            size, i = _varint(b, i)
            val, i = b[i:i + size], i + size
        elif wire == 5:
            val, i = b[i:i + 4], i + 4
        else:
            return None
        if num == number:
            return val
    return None


def read_package(path: str) -> AnkiDeckFile:
    """Cards from an .apkg or .colpkg file (any Anki version's format)."""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "collection.anki21b" in names:
                raw = unzstd.decompress(z.read("collection.anki21b"))
            elif "collection.anki21" in names:
                raw = z.read("collection.anki21")
            elif "collection.anki2" in names:
                raw = z.read("collection.anki2")
            else:
                raise AnkiError("There's no Anki collection in this file.")
    except zipfile.BadZipFile:
        raise AnkiError("This isn't an Anki deck package.") from None
    fd, tmp = tempfile.mkstemp(suffix=".anki2")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        db = sqlite3.connect(tmp)
        try:
            return _read_collection(db)
        finally:
            db.close()
    except sqlite3.DatabaseError as e:
        raise AnkiError(f"Couldn't read the Anki collection: {e}") from None
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _read_collection(db: sqlite3.Connection) -> AnkiDeckFile:
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    models: dict[int, dict] = {}
    if "notetypes" in tables:                       # Anki 2.1.28+ (schema 18)
        for ntid, name, config in db.execute("SELECT id, name, config FROM notetypes"):
            models[ntid] = {"name": name, "cloze": _proto(config, 1) == 1, "fields": [], "tmpls": {}}
        for ntid, _, name in db.execute("SELECT ntid, ord, name FROM fields ORDER BY ntid, ord"):
            if ntid in models:
                models[ntid]["fields"].append(name)
        for ntid, ord_, name, config in db.execute("SELECT ntid, ord, name, config FROM templates"):
            if ntid in models:
                q, a = _proto(config, 1) or b"", _proto(config, 2) or b""
                models[ntid]["tmpls"][ord_] = (name, q.decode("utf-8", "replace"), a.decode("utf-8", "replace"))
        decks = {did: name.replace("\x1f", "::") for did, name in db.execute("SELECT id, name FROM decks")}
    else:                                           # older: JSON in the col table
        models_json, decks_json = db.execute("SELECT models, decks FROM col").fetchone()
        for mid, m in json.loads(models_json).items():
            models[int(mid)] = {
                "name": m.get("name", ""), "cloze": m.get("type") == 1,
                "fields": [f["name"] for f in sorted(m.get("flds", []), key=lambda f: f["ord"])],
                "tmpls": {t["ord"]: (t.get("name", ""), t.get("qfmt", ""), t.get("afmt", ""))
                          for t in m.get("tmpls", [])}}
        decks = {int(did): d.get("name", "Default") for did, d in json.loads(decks_json).items()}

    notes = {nid: (mid, flds.split("\x1f"), tags)
             for nid, mid, flds, tags in db.execute("SELECT id, mid, flds, tags FROM notes")}
    result = AnkiDeckFile()
    for nid, did, ord_, queue, odid in db.execute(
            "SELECT nid, did, ord, queue, odid FROM cards ORDER BY nid, ord"):
        if nid not in notes or notes[nid][0] not in models:
            continue
        mid, values, tags = notes[nid]
        m = models[mid]
        fields = dict(zip(m["fields"], values))
        deck = decks.get(odid or did) or decks.get(did) or "Default"
        tmpl = m["tmpls"].get(0 if m["cloze"] else ord_)
        if tmpl is None:
            continue
        tname, qfmt, afmt = tmpl
        special = {"Tags": tags.strip(), "Deck": deck, "Subdeck": deck.split("::")[-1],
                   "Type": m["name"], "Card": tname}
        cloze = ord_ + 1 if m["cloze"] else 0
        q = render(qfmt, fields, True, cloze, special=special)
        a = render(afmt, fields, False, cloze, front_side="", special=special)
        parts = _ANSWER_LINE.split(a, maxsplit=1)
        a = parts[1] if len(parts) > 1 else a
        result.media += count_media(q) + count_media(a)
        front, back = to_text(q), to_text(a)
        if not front:
            result.empty += 1
            continue
        result.cards.append(AnkiCard(front, back, mark_deck(deck), queue == -1))
    return result


# ---------------------------------------------------------------- reading text exports
_SEPARATORS = {"tab": "\t", "comma": ",", "semicolon": ";", "space": " ", "pipe": "|", "colon": ":"}


def read_text_export(text: str, file_deck: str) -> AnkiDeckFile:
    """Cards from Anki's 'Notes in Plain Text' export. The first field is the
    front; the other fields, one per line, are the back. Decks come from the
    deck column when there is one, else from the file's name."""
    meta, lines = {}, text.lstrip("\ufeff").splitlines(keepends=True)
    while lines and lines[0].startswith("#") and ":" in lines[0]:
        key, _, value = lines.pop(0)[1:].strip().partition(":")
        meta[key.strip().lower()] = value.strip()
    sep = meta.get("separator", "")
    delim = _SEPARATORS.get(sep.lower(), sep[:1]) if sep else ("\t" if "\t" in "".join(lines[:20]) else ",")
    is_html = meta.get("html", "true").lower() != "false"
    skip, deck_col = set(), None
    for key in ("guid column", "notetype column", "deck column", "tags column"):
        if meta.get(key, "").isdigit():
            skip.add(int(meta[key]) - 1)
    if meta.get("deck column", "").isdigit():
        deck_col = int(meta["deck column"]) - 1
    result = AnkiDeckFile()
    for row in csv.reader(io.StringIO("".join(lines)), delimiter=delim):
        if not row or not any(c.strip() for c in row):
            continue
        values = [c for i, c in enumerate(row) if i not in skip]
        deck = row[deck_col] if deck_col is not None and deck_col < len(row) else file_deck
        result.media += count_media(" ".join(values))
        first = values[0] if values else ""
        rest = [to_text(v, is_html) for v in values[1:]]
        if _CLOZE.search(first):                # a cloze note: blanks on the front, all of it on the back
            front = to_text(_CLOZE.sub(lambda m: f"[{m.group(3)}]" if m.group(3) else "[...]", first), is_html)
            rest.insert(0, to_text(_CLOZE.sub(lambda m: m.group(2), first), is_html))
        else:
            front = to_text(first, is_html)
        back = "\n".join(t for t in rest if t)
        if not front:
            result.empty += 1
            continue
        result.cards.append(AnkiCard(front, back, mark_deck(deck)))
    return result


def read_file(path: str) -> AnkiDeckFile:
    """An .apkg / .colpkg package or a plain-text export, by its contents."""
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith(b"PK"):
        return read_package(path)
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return read_text_export(text, os.path.splitext(os.path.basename(path))[0])


# ---------------------------------------------------------------- writing packages
MODEL_ID = 1733700000123            # fixed, so every export uses the same note type in Anki
_SCHEMA = """
CREATE TABLE col (id integer primary key, crt integer not null, mod integer not null,
    scm integer not null, ver integer not null, dty integer not null, usn integer not null,
    ls integer not null, conf text not null, models text not null, decks text not null,
    dconf text not null, tags text not null);
CREATE TABLE notes (id integer primary key, guid text not null, mid integer not null,
    mod integer not null, usn integer not null, tags text not null, flds text not null,
    sfld integer not null, csum integer not null, flags integer not null, data text not null);
CREATE TABLE cards (id integer primary key, nid integer not null, did integer not null,
    ord integer not null, mod integer not null, usn integer not null, type integer not null,
    queue integer not null, due integer not null, ivl integer not null, factor integer not null,
    reps integer not null, lapses integer not null, left integer not null, odue integer not null,
    odid integer not null, flags integer not null, data text not null);
CREATE TABLE revlog (id integer primary key, cid integer not null, usn integer not null,
    ease integer not null, ivl integer not null, lastIvl integer not null, factor integer not null,
    time integer not null, type integer not null);
CREATE TABLE graves (usn integer not null, oid integer not null, type integer not null);
CREATE INDEX ix_notes_usn on notes (usn);
CREATE INDEX ix_cards_usn on cards (usn);
CREATE INDEX ix_revlog_usn on revlog (usn);
CREATE INDEX ix_cards_nid on cards (nid);
CREATE INDEX ix_cards_sched on cards (did, queue, due);
CREATE INDEX ix_revlog_cid on revlog (cid);
CREATE INDEX ix_notes_csum on notes (csum);
"""
_CSS = (".card {\n font-family: arial;\n font-size: 22px;\n text-align: center;\n"
        " color: black;\n background-color: white;\n}\n")
_B62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _guid(*parts: str) -> str:
    """A stable note id: Anki recognises a card it already has when a deck is exported again."""
    n = int.from_bytes(hashlib.sha256("\x1f".join(parts).encode("utf-8")).digest()[:8], "big")
    out = ""
    while n:
        n, r = divmod(n, 62)
        out += _B62[r]
    return out or "0"


def _deck_id(name: str) -> int:
    return 1_500_000_000_000 + int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest()[:5], "big")


def write_package(path: str, cards: list[tuple[str, str, str]],
                  pictures: dict[int, dict[str, Picture | list[Picture]]] | None = None) -> int:
    """Write [(front, back, deck)] as an .apkg of Basic cards, all new. Decks keep
    their names and nesting ('::' means the same in Anki). `pictures` has the pictures
    on cards, by their place in `cards`: {"front": Picture, or [Picture, …], "back": …};
    they go in the package once each. Returns the card count."""
    pictures = pictures or {}
    now = int(time.time())
    now_ms = now * 1000
    names = set()
    for _, _, deck in cards:
        parts = deck.split("::")
        names.update("::".join(parts[:i]) for i in range(1, len(parts) + 1))
    decks = {"1": {"id": 1, "name": "Default", "conf": 1, "desc": "", "dyn": 0, "collapsed": False,
                   "browserCollapsed": False, "extendNew": 0, "extendRev": 0, "mod": now, "usn": -1,
                   "lrnToday": [0, 0], "revToday": [0, 0], "newToday": [0, 0], "timeToday": [0, 0]}}
    ids = {}
    for name in sorted(names):
        ids[name] = _deck_id(name)
        decks[str(ids[name])] = dict(decks["1"], id=ids[name], name=name)
    field_def = {"name": "", "ord": 0, "sticky": False, "rtl": False, "font": "Arial", "size": 20,
                 "media": []}
    model = {
        "id": MODEL_ID, "name": "Basic (Scriptorium)", "type": 0, "mod": now, "usn": -1, "sortf": 0,
        "did": None, "tags": [], "vers": [], "css": _CSS, "req": [[0, "any", [0]]],
        "flds": [dict(field_def, name="Front", ord=0), dict(field_def, name="Back", ord=1)],
        "tmpls": [{"name": "Card 1", "ord": 0, "qfmt": "{{Front}}",
                   "afmt": "{{FrontSide}}\n\n<hr id=answer>\n\n{{Back}}", "bqfmt": "", "bafmt": "",
                   "did": None, "bfont": "", "bsize": 0}],
        "latexPre": "\\documentclass[12pt]{article}\n\\special{papersize=3in,5in}\n"
                    "\\usepackage[utf8]{inputenc}\n\\usepackage{amssymb,amsmath}\n\\pagestyle{empty}\n"
                    "\\setlength{\\parindent}{0in}\n\\begin{document}\n",
        "latexPost": "\\end{document}", "latexsvg": False,
    }
    conf = {"activeDecks": [1], "curDeck": 1, "newSpread": 0, "collapseTime": 1200, "timeLim": 0,
            "estTimes": True, "dueCounts": True, "curModel": str(MODEL_ID), "nextPos": len(cards) + 1,
            "sortType": "noteFld", "sortBackwards": False, "addToCur": True}
    dconf = {"1": {"id": 1, "name": "Default", "mod": 0, "usn": 0, "maxTaken": 60, "autoplay": True,
                   "timer": 0, "replayq": True, "dyn": False,
                   "new": {"delays": [1, 10], "ints": [1, 4, 0], "initialFactor": 2500, "order": 1,
                           "perDay": 20, "bury": False},
                   "rev": {"perDay": 200, "ease4": 1.3, "ivlFct": 1, "maxIvl": 36500, "bury": False,
                           "hardFactor": 1.2},
                   "lapse": {"delays": [10], "mult": 0, "minInt": 1, "leechFails": 8, "leechAction": 1}}}
    fd, tmp = tempfile.mkstemp(suffix=".anki2")
    os.close(fd)
    os.remove(tmp)
    try:
        db = sqlite3.connect(tmp)
        db.executescript(_SCHEMA)
        db.execute("INSERT INTO col VALUES (1, ?, ?, ?, 11, 0, 0, 0, ?, ?, ?, ?, '{}')",
                   (now - now % 86400, now_ms, now_ms, json.dumps(conf), json.dumps({str(MODEL_ID): model}),
                    json.dumps(decks), json.dumps(dconf)))
        seen = set()
        files: dict[str, bytes] = {}
        for i, (front, back, deck) in enumerate(cards):
            pics = {side: [p] if isinstance(p, Picture) else list(p) for side, p in pictures.get(i, {}).items()}
            names = [" ".join(p.name for p in pics.get(side, [])) for side in ("front", "back")]
            guid = _guid(front, back, deck, *names) if any(names) else _guid(front, back, deck)
            if guid in seen:
                continue
            seen.add(guid)
            for side_pics in pics.values():
                for pic in side_pics:
                    files[pic.name] = pic.data
            nid, cid = now_ms + i, now_ms + len(cards) + i
            f_html = picture_html(front, pics.get("front"))
            csum = int(hashlib.sha1(front.encode("utf-8")).hexdigest()[:8], 16)
            db.execute("INSERT INTO notes VALUES (?, ?, ?, ?, -1, '', ?, ?, ?, 0, '')",
                       (nid, guid, MODEL_ID, now, f_html + "\x1f" + picture_html(back, pics.get("back")), front,
                        csum))
            db.execute("INSERT INTO cards VALUES (?, ?, ?, 0, ?, -1, 0, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, '')",
                       (cid, nid, ids.get(deck, 1), now, i + 1))
        db.commit()
        db.close()
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tmp, "collection.anki2")
            z.writestr("media", json.dumps({str(n): name for n, name in enumerate(files)}) if files else "{}")
            for n, data in enumerate(files.values()):
                z.writestr(str(n), data)
        return len(seen)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
