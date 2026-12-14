"""Copies of texts that an older version of the importer (importing/tei.py) got something wrong in, and that should
be read again. Every text says which version read it (works.parser): 1.0.0's was the first; the second, up to
Scriptorium 1.2.2, kept the sections inside paragraphs; the third, the speeches beside a song in Greek plays, and the
numbers of what was in unusual places.

Most such copies show it: a Greek play, or lines without a number. LEFT_OUT has the others."""
from __future__ import annotations

import sqlite3

from scriptorium.lang.languages import lang_of_urn

PARSER = 3                      # copies read by this one are right
# what can be wrong with one
LETTERS = "letters"             # only the first section letter of each paragraph is there (Plato's 173b–d aren't)
SPEECHES = "speeches"           # some of a play's speeches aren't there
PASSAGES = "passages"           # some paragraphs or lines aren't there
NUMBERS = "numbers"             # some line or section numbers aren't there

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


def old_copies(db: sqlite3.Connection) -> dict[str, str]:
    """{urn: what's wrong} for the texts of library.db that should be read again."""
    out = {}
    for urn, parser, letters, speakers, lines, bare, digits, twice in db.execute("""
            SELECT w.urn, COALESCE(w.parser, 0), SUM(p.kind = 'p' AND p.cite GLOB '*[0-9][a-z]'),
                SUM(p.kind = 'sp'), SUM(p.kind = 'l'), SUM(p.kind IN ('p', 'l') AND COALESCE(p.cite, '') = ''),
                EXISTS (SELECT 1 FROM sections s WHERE s.urn = w.urn AND s.n NOT GLOB '*[^0-9]*'),
                COUNT(CASE WHEN p.kind = 'l' THEN NULLIF(p.cite, '') END)
                    - COUNT(DISTINCT CASE WHEN p.kind = 'l' THEN NULLIF(p.cite, '') END)
            FROM works w JOIN passages p ON p.urn = w.urn WHERE COALESCE(w.parser, 0) < ? GROUP BY w.urn""", (PARSER,)):
        if speakers and lines and lang_of_urn(urn) == "grc":
            out[urn] = SPEECHES
        elif letters and parser < 2:
            out[urn] = LETTERS
        elif bare or digits or twice > 20:              # (an edition can have a line or two twice)
            out[urn] = NUMBERS
        elif urn.split(":")[-1] in LEFT_OUT:
            out[urn] = PASSAGES
    return out
