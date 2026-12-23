"""Copies of texts that an older version of the importer (importing/tei.py) got something wrong in, and that should
be read again. Every text says which version read it (works.parser): 1.0.0's was the first; the second, up to
Scriptorium 1.2.2, kept the sections inside paragraphs; the third, up to 1.4.0, the speeches beside a song in Greek plays,
and the numbers of what was in unusual places; the fourth reads an abbreviation and what it stands for once.

Most such copies show it: a Greek play, or lines without a number. LEFT_OUT and SPELLED_OUT have the others."""
from __future__ import annotations

import sqlite3

from scriptorium.lang.languages import lang_of_urn

PARSER = 4                      # copies read by this one are right
# what can be wrong with one
LETTERS = "letters"             # only the first section letter of each paragraph is there (Plato's 173b–d aren't)
SPEECHES = "speeches"           # some of a play's speeches aren't there
PASSAGES = "passages"           # some paragraphs or lines aren't there
NUMBERS = "numbers"             # some line or section numbers aren't there
TWICE = "twice"                 # some words are there twice: "L. Lucio Sulla", "exercituru's exerciturus es"

# works that the second version left some passages or numbers out of without its showing in the copy. They were found
# by reading the whole catalog with both versions
LEFT_OUT = frozenset("""
    phi1014.phi001 phi1014.phi002 phi1348.abo013 phi1348.abo017 phi1348.abo022 stoa0033a.tlg028 stoa0045.stoa026
    stoa0089.stoa003 stoa0089.stoa010 stoa0089.stoa013 tlg0057.tlg017 tlg0057.tlg027 tlg0057.tlg032
    tlg0057.tlg034 tlg0057.tlg036 tlg0057.tlg049 tlg0057.tlg052 tlg0057.tlg057 tlg0057.tlg059 tlg0057.tlg060
    tlg0057.tlg062 tlg0057.tlg063 tlg0057.tlg066 tlg0057.tlg075 tlg0057.tlg078 tlg0057.tlg082 tlg0057.tlg083
    tlg0057.tlg085 tlg0057.tlg089 tlg0057.tlg092 tlg0057.tlg095 tlg0057.tlg096 tlg0057.tlg100 tlg0057.tlg101
    tlg0070.tlg001 tlg0086.tlg008 tlg0086.tlg014 tlg0086.tlg030 tlg0086.tlg045 tlg0087.tlg009 tlg0087.tlg021
    tlg0087.tlg026 tlg0093.ogl001 tlg0527.tlg052 tlg0544.tlg002 tlg0551.tlg010 tlg0555.tlg005 tlg0555.tlg007
    tlg0559.tlg010 tlg0559.tlg011 tlg0559.tlg014 tlg0559.tlg015 tlg0559.tlg016 tlg0616.tlg001 tlg0627.tlg012
    tlg0643.tlg002 tlg0656.tlg001 tlg0731.tlg001 tlg1431.tlg003 tlg1486.tlg002 tlg1799.tlg016 tlg1802.tlg001
    tlg2021.tlg002 tlg2021.tlg003 tlg2032.tlg001 tlg2034.tlg014 tlg2034.tlg015 tlg2034.tlg027 tlg2040.tlg004
    tlg2042.tlg005 tlg2042.tlg019 tlg2042.tlg030 tlg2042.tlg084 tlg2048.tlg001 tlg2058.tlg001 tlg2115.tlg060
    tlg2178.tlg004 tlg2200.tlg001 tlg2200.tlg00545 tlg2200.tlg00546 tlg2200.tlg00549 tlg2371.tlg001
    tlg2768.tlg001 tlg2959.tlg001 tlg4003.tlg001 tlg4024.tlg001 tlg4102.tlg006 tlg4102.tlg046 tlg5026.tlg001
    tlg5031.tlg001 tlg5034.tlg001b tlg5034.tlg001c tlg5034.tlg001d tlg5037.tlg004 tlg7000.tlg001""".split())

# works with abbreviations or slips put right, which the third version read as well as what they stand for. They were found
# by reading the whole catalog with both versions (of the longest texts, the first part); Nepos's lives, where they're one
# word (GaiumC.), show it
SPELLED_OUT = frozenset("""
    phi0119.phi001 phi0119.phi002 phi0119.phi003 phi0119.phi004 phi0119.phi005 phi0119.phi007 phi0119.phi008
    phi0119.phi009 phi0119.phi010 phi0119.phi012 phi0119.phi013 phi0119.phi014 phi0119.phi015 phi0119.phi017
    phi0119.phi018 phi0119.phi019 phi0119.phi020 phi0474.phi002 phi0474.phi013 phi0474.phi024 phi0474.phi031
    phi1348.abo012 phi1348.abo016 phi1348.abo022 tlg4036.tlg023""".split())


def old_copies(db: sqlite3.Connection) -> dict[str, str]:
    """{urn: what's wrong} for the texts of library.db that should be read again."""
    out = {}
    for urn, parser, letters, speakers, lines, bare, digits, twice in db.execute("""
            SELECT w.urn, COALESCE(w.parser, 0), SUM(p.kind = 'p' AND p.cite GLOB '*[0-9][a-z]'),
                SUM(p.kind = 'sp'), SUM(p.kind = 'l'), SUM(p.kind IN ('p', 'l') AND COALESCE(p.cite, '') = ''),
                EXISTS (SELECT 1 FROM sections s WHERE s.urn = w.urn AND s.n NOT GLOB '*[^0-9]*'),
                COUNT(CASE WHEN p.kind = 'l' THEN NULLIF(p.cite, '') END)
                    - COUNT(DISTINCT CASE WHEN p.kind = 'l' THEN NULLIF(p.cite, '') END)
            FROM works w JOIN passages p ON p.urn = w.urn WHERE COALESCE(w.parser, 0) < 3 GROUP BY w.urn"""):
        if speakers and lines and lang_of_urn(urn) == "grc":
            out[urn] = SPEECHES
        elif letters and parser < 2:
            out[urn] = LETTERS
        elif bare or digits or twice > 20:              # (an edition can have a line or two twice)
            out[urn] = NUMBERS
        elif urn.split(":")[-1] in LEFT_OUT:
            out[urn] = PASSAGES
    for urn, joined in db.execute("""
            SELECT urn, urn LIKE '%:phi0588.%' AND EXISTS (SELECT 1 FROM passages p WHERE p.urn = w.urn
                AND (p.text GLOB '*[a-z][A-Z].*' OR p.text GLOB '*[a-z][A-Z][a-z].*'))
            FROM works w WHERE COALESCE(parser, 0) < 4"""):
        if joined or urn.split(":")[-1] in SPELLED_OUT:
            out.setdefault(urn, TWICE)
    return out
