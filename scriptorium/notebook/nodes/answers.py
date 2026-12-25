"""What a script can ask of the app (docs/scripting: app.passage, app.meaning, …): things to know, never anything to do. The
answers are plain values; where there's no such thing it's nothing, and what can't be asked is a LookupError whose text says why.
What takes long is worked out in the background: until it's there the answer is WAITING, and it's asked again."""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

from scriptorium.core.vocab import KNOWN_FROM
from scriptorium.lang.languages import LANGUAGES, lang_of, lang_of_urn, match_key
from scriptorium.notebook.nodes.base import Failed, NotYet, Things
from scriptorium.notebook.nodes.finding import Search
from scriptorium.notebook.nodes.kin import headwords_of
from scriptorium.notebook.nodes.reading import Scanned, marks_over
from scriptorium.notebook.nodes.texts import Passage
from scriptorium.scripting.host import WAITING
from scriptorium.texts.passages import is_verse
from scriptorium.texts.search import from_text

if TYPE_CHECKING:
    from scriptorium.notebook.nodes.scripted import Given

LONGEST = 20_000                                        # letters of a dictionary's entry


def answer(things: Things, given: Given, what: str, args: list) -> object:
    """What a script asked for."""
    do = ANSWERS.get(what)
    if do is None:
        raise LookupError(f"There’s no app.{what}.")
    try:
        return do(things, given, *args)
    except NotYet:
        return WAITING
    except Failed as e:
        raise LookupError(str(e)) from e
    except TypeError as e:
        raise LookupError(f"app.{what} needs something else than it got.") from e


def _said(x, who: str) -> str:
    if not isinstance(x, str) or not x.strip():
        raise LookupError(f"app.{who} needs some text, such as {EXAMPLES[who]}.")
    return x.strip()


def _place(things: Things, ref, who: str) -> dict | None:
    its = Passage().offers(things, _said(ref, who), 1)
    return its[0].of if its else None


def _passage(things: Things, given: Given, ref=None) -> dict | None:
    of = _place(things, ref, "passage")
    parts = Passage().gives(things, of).parts if of is not None else []
    return given.passage(parts[0]) if parts else None


def _headword(things: Things, word: str) -> str | None:
    """The headword that a word is, or that it's most likely a form of."""
    if things.app.lexicon.gloss(word):
        return word
    return next(iter(headwords_of(things, word, 1)), None)


def _meaning(things: Things, _given, word=None) -> str | None:
    head = _headword(things, _said(word, "meaning"))
    return things.app.lexicon.gloss(head) or None if head else None


def _entry(things: Things, _given, word=None, which=None) -> dict | None:
    lex, word = things.app.lexicon, _said(word, "entry")
    names = lex.of(word).DICTS
    if which:
        found = next((d for d, name in names.items() if str(which).casefold() in (d.casefold(), name.casefold())), None)
        if found is None:
            raise LookupError(f"There’s no dictionary called {which}. There are {', '.join(names)}.")
        names = {found: names[found]}
    head = _headword(things, word)
    for d in names if head else ():
        e = next((e for e in lex.entries(head, d) if match_key(e["head"]) == match_key(head)), None)
        if e is not None:
            said = " ".join("".join(words for words, *_ in lex.runs(e["id"])).split())
            return {"word": e["head"], "dictionary": names[d], "text": said[:LONGEST], "meaning": e["gloss"] or ""}
    return None


def _forms(things: Things, _given, word=None, pos=None) -> dict | None:
    word = _said(word, "forms")
    lang, forms = lang_of(word), things.app.forms
    if lang not in LANGUAGES or not forms.available(lang):
        return None
    p = (forms.paradigm(lang, word, str(pos).upper()) if pos else None) or forms.paradigm(lang, word)
    if p is None and (head := _headword(things, word)) and head != word:
        p = forms.paradigm(lang, head)
    if p is None:
        return None
    tables, seen = [], {}
    for t in p.tables():
        rows = [[t.title, *t.head]]
        for name, cells in t.rows:
            its = [p.form(c) if c else "" for c in cells]
            seen |= dict.fromkeys(x for x in its if x)
            rows.append([name, *(x or "–" for x in its)])
        tables.append({"title": t.title, "rows": rows})
    return {"word": p.lemma, "kind": p.kind, "tables": tables, "all": list(seen)}


def _parse(things: Things, given: Given, form=None) -> list[dict]:
    from scriptorium.notebook.nodes.scripted import _parsed
    form = _said(form, "parse")
    lex, lang, out = things.app.lexicon, lang_of(form), []
    if not lex.available_for(lang):
        return []
    for head, pos, gloss in lex.part(lang).candidates(form)[:12]:
        out.append({"form": form, "lemma": head, "language": lang, "meaning": gloss or "", **_parsed(pos, "", lang)})
    return out


def _level(things: Things, _given, word=None) -> dict:
    level = things.level(_headword(things, _said(word, "level")) or word)
    return {"level": level, "known": level >= KNOWN_FROM}


def _search(things: Things, _given, words=None, most=None) -> list[dict]:
    words, search = _said(words, "search"), Search()
    # in any form; more than one word, not far from each other. Latin letters are Latin here, not Beta Code
    offers = [o for o in search.offers(things, words, 12) if from_text(o.of["query"]).lang == lang_of(words)]
    if not offers:
        return []
    found = search.found(things, offers[min(len(offers), len(words.split())) > 1].of)
    if isinstance(found, str):
        return []
    most = int(most) if isinstance(most, (int, float)) and not isinstance(most, bool) else 40
    return [{"title": things.called(things.work(p.urn) or {}), "cite": p.cite, "text": " ".join(p.sentence.split()),
             "language": lang_of_urn(p.urn)} for p in found[0][:max(1, min(200, most))]]


def _texts(things: Things, _given) -> list[dict]:
    return [{"title": w.get("title") or w.get("title_grc") or "", "author": w.get("author") or w.get("author_grc") or "",
             "name": things.called(w), "language": lang_of_urn(w["urn"])} for w in things.works()]


def _translation(things: Things, _given, ref=None) -> str | None:
    of = _place(things, ref, "translation")
    parts = Passage().gives(things, of).parts if of is not None else []
    if not parts:
        return None
    lined = things.translation(parts[0].urn)
    if lined is None:
        return WAITING
    if isinstance(lined, str):                          # (it isn't on this computer, or there's none)
        return None
    return "\n".join(b.text for b in Passage.english(things, parts[0]) if b.runs and b.runs[0].look != "muted") or None


def _scan(things: Things, _given, ref=None) -> list[dict] | None:
    of = _place(things, ref, "scan")
    if of is None or not is_verse(things.app.library.passages(of["urn"], (of["from"][0], of["to"][0]))):
        return None
    part = Passage().gives(things, of).parts[0]
    said, lines = Scanned.scanned(things, part)
    out = []
    for k in range(part.first[0], part.last[0] + 1):
        seq, cite, kind, words, _ = part.passages[k]
        if kind != "l":
            continue
        sc, syllables = lines.get(seq), []
        for a, b, mark in marks_over(words, sc) if sc is not None else ():
            if mark:
                syllables.append({"text": words[a:b].strip(), "long": "–" in mark, "short": "⏑" in mark,
                                  "foot": "|" in mark, "caesura": "‖" in mark})
        out.append({"cite": cite, "text": words, "scans": sc is not None, "syllables": syllables, "metre": said})
    return out


ANSWERS = {"passage": _passage, "meaning": _meaning, "entry": _entry, "forms": _forms, "parse": _parse, "level": _level,
           "search": _search, "texts": _texts, "translation": _translation, "scan": _scan,
           "today": lambda things, given: time.strftime("%Y-%m-%d")}
EXAMPLES = {"passage": "\"Il. 1.1-7\"", "meaning": "\"ira\"", "entry": "\"ira\"", "forms": "\"λόγος\"", "parse": "\"μῆνιν\"",
            "level": "\"ira\"", "search": "\"arma virum\"", "translation": "\"Il. 1.1-7\"", "scan": "\"Aen. 1.1-3\""}
