"""An edition from the collections, to be compared with the one you have (texts/collate.py). It's downloaded once, and
kept in the data folder; it isn't put in the library."""
from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET

from scriptorium.importing.download import fetch
from scriptorium.importing.sources import REPOSITORIES, SOURCES
from scriptorium.importing.tei import OLD, as_new, parse_tei, without_names
from scriptorium.importing.translation_tei import about
from scriptorium.texts.other_editions import Listed

FOLDER = "editions"                     # in the data folder


def _path(entry: Listed, folder: str, ending: str = ".xml") -> str:
    return os.path.join(folder, entry.file + ending)


def _in_collection(entry: Listed) -> str:
    group, work = entry.file.split(".")[:2]
    return f"{group}/{work}/{entry.file}.xml"


def folder_of(data_dir: str) -> str:
    """Where the editions that were downloaded are kept."""
    return os.path.join(data_dir, FOLDER)


def page(entry: Listed) -> str:
    """The web page of its file, in its collection."""
    owner = "OpenGreekAndLatin" if entry.source == "first1k" else "PerseusDL"
    return f"https://github.com/{owner}/{REPOSITORIES[entry.source]}/blob/master/data/{_in_collection(entry)}"


def kept(entry: Listed, folder: str) -> bool:
    """Whether it has been downloaded."""
    return os.path.exists(_path(entry, folder))


def whose(entry: Listed, folder: str) -> str:
    """"Weir Smyth, 1926": its editor and year, once it's been downloaded and if its file says."""
    try:
        with open(_path(entry, folder, ".json"), encoding="utf-8") as f:
            its = json.load(f)
        return ", ".join(x for x in (its["translator"], its["year"]) if x)
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def _read(xml: bytes, lang: str) -> tuple[list[tuple[str, str, str]], dict]:
    root = ET.fromstring(without_names(xml) if OLD in xml[:5000] else xml)
    return parse_tei(xml, lang=lang), about(as_new(root) if OLD in xml[:5000] else root)


def get(entry: Listed, folder: str, lang: str) -> list[tuple[str, str, str]]:
    """Its passages, (cite, kind, text), from the folder they're kept in. It's downloaded first if it isn't there, or if the
    copy that is can't be read."""
    if kept(entry, folder):
        try:
            with open(_path(entry, folder), "rb") as f:
                return _read(f.read(), lang)[0]
        except (OSError, ET.ParseError):
            pass
    xml = fetch(f"{SOURCES[entry.source]}/{_in_collection(entry)}")
    passages, said = _read(xml, lang)
    os.makedirs(folder, exist_ok=True)
    with open(_path(entry, folder, ".json"), "w", encoding="utf-8") as f:
        json.dump(said, f, ensure_ascii=False)
    with open(_path(entry, folder, ".part"), "wb") as f:
        f.write(xml)
    os.replace(_path(entry, folder, ".part"), _path(entry, folder))
    return passages
