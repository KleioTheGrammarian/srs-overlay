"""How hard a Greek or Latin text is to read, as a level from 1 to 10.

What a reader meets, measured four ways:
  - new words: how many different words outside the core vocabulary (Wilfred
    Major's list of the ~1,100 commonest headwords, about 80% of most Greek)
    turn up per 100 words, counted in stretches of 1,000 words so a word that
    keeps coming back is only new once;
  - sentence length;
  - verse (poetic word order and vocabulary);
  - plain style: Koine narrative (the Gospels, the Septuagint) uses almost
    none of the particles (μέν, δή, γε, ἄν, ἄρα…) of classical Attic, and reads
    more easily than its vocabulary suggests.

The weights come from fitting about 50 well-known texts to the order they're
usually read in: the Gospel of John is level 1, Mark 2, Plato's shorter
dialogues 3 to 4, Xenophon and Lysias 4, Herodotus 5, tragedy and Homer 7 to 8,
Aeschylus and Pindar 9 and up. It sees vocabulary and sentence length but not
syntax, so a text like Thucydides comes out easier than it reads. (Counting
participles, infinitives, subjunctives and optatives doesn't cure that: he has
fewer of them per 100 words than the Anabasis. Tried on 54 parsed texts in
December 2026, it placed the ones left out of the fit no better.)

Latin is measured against the Dickinson College core list (about 1,000 words),
and graded by how many new words per 100 are uncommon ones: outside both the
core list and the words Whitaker's Words rates common (its frequency codes A to
C), which tells the hard texts from the easy ones better than the core list
alone. Sentence length and verse count too. Fitted to about 30 texts in the
order a classics course reads them: Nepos 3, Cicero's speeches 4, Caesar and
Pliny 5, Ovid 5 to 6, the Aeneid 7, Catullus, Horace and Lucretius 8, Juvenal
and Statius 9, Persius 10. Texts hard for their syntax or allusions (Tacitus,
Sallust, Propertius, Cicero's letters) come out easier than they read.

Imported texts are graded from their own lemmatized words; texts in the catalog
from a sample, lemmatized with the lookup table (tools/build_library.py
--grade-catalog).
"""
from __future__ import annotations

import json
import re

from scriptorium.lang.languages import UNSAID, match_key

# which version of all this measured a text (its "v"). Before 2 a grade didn't say, and some are from when the importer
# or the lemmatizer got more wrong: Lucan was a 3 and is a 6. Raise it when texts would get another level
VERSION = 2
WINDOW = 1000           # words per stretch
MIN_WORDS = 150         # shorter than this: no grade
HEAPS = 0.8             # different words grow as length ** HEAPS (for texts under WINDOW)
LABELS = {1: "Beginner", 2: "Beginner", 3: "Elementary", 4: "Elementary", 5: "Intermediate",
          6: "Intermediate", 7: "Advanced", 8: "Advanced", 9: "Very hard", 10: "Very hard"}
BANDS = [("1–2", "Beginner", 1, 3), ("3–4", "Elementary", 3, 5), ("5–6", "Intermediate", 5, 7),
         ("7–8", "Advanced", 7, 9), ("9–10", "Very hard", 9, 11)]


class Core(set):
    """Keys of a core vocabulary. For Latin, .common also has the words Whitaker's
    Words rates common (frequency A to C), core words included."""
    common: frozenset = frozenset()


COMMON_FREQ = 2         # Whitaker's frequency index: 0 = A (very frequent), 1 = B, 2 = C (common)


def core_keys(lexicon_db) -> set[str]:
    """Keys of the core vocabulary, from lexicon.db or latin.db (an open sqlite3 connection)."""
    if lexicon_db is None:
        return set()
    try:
        keys = {k for (k,) in lexicon_db.execute("SELECT key FROM shortdefs WHERE src='Major'")}
    except Exception:  # noqa: BLE001  (latin.db, or no dictionaries built)
        keys = set()
    if keys:
        return keys
    try:                                        # latin.db: the Dickinson College core list
        core = Core(k for (k,) in lexicon_db.execute("SELECT key FROM core"))
        common = {match_key(lemma) for (lemma,) in lexicon_db.execute(
            "SELECT lemma FROM wh_entries WHERE freq <= ?", (COMMON_FREQ,))}
        core.common = frozenset(common | core)
        return core
    except Exception:  # noqa: BLE001
        return set()


def _new_per_100(seq: list[str], known) -> float:
    """Different words outside `known` per 100 words, counted in stretches of WINDOW."""
    n = len(seq)
    if n >= WINDOW:
        wins = [seq[i:i + WINDOW] for i in range(0, n - WINDOW + 1, WINDOW)]
        if n - len(wins) * WINDOW >= WINDOW // 2:       # the last part, overlapping the one before
            wins.append(seq[-WINDOW:])
        return sum(len({k for k in w if k not in known}) for w in wins) / len(wins) / WINDOW * 100
    # different words grow slower than length: scale up to a full stretch
    return len({k for k in seq if k not in known}) / n * 100 * (WINDOW / n) ** (HEAPS - 1)


class GreekGrading:
    """What makes a Greek text hard: new words, long sentences, verse; and easy, a plain style."""
    SENTENCE_END = re.compile("[.;\u00b7\u037e\u0387?!]")      # the Greek question mark and raised point too
    PARTICLES = {match_key(w) for w in "μέν δή γε ἄν που τοι περ ἄρα μήν τοίνυν γοῦν δῆτα ἀτάρ αὖ ἦ δήπου "
                                       "μέντοι".split()}

    def also(self, words: list[str], core: set[str]) -> dict:
        """prt: particles per 100 words."""
        return {"prt": round(100 * sum(k in self.PARTICLES for k in words) / len(words), 2)}

    def level(self, m: dict) -> float:
        plain = min(1.0, max(0.0, 1.5 - m.get("prt", 2.0)))
        plain *= min(1.0, max(0.0, (30 - m["new"]) / 15))   # but not when the vocabulary is hard anyway
        return 1.25 + 0.12 * m["new"] + 0.13 * min(m["sent"], 40) + 2.5 * m["verse"] - 2.4 * plain

    def plain(self, m: dict) -> bool:
        return m.get("prt", 2.0) < 1.0

    def explain(self, m: dict, kind: str) -> str:
        return (f"About {m['new']:.0f} new words in every 100 for a reader who knows the 1,100 core words "
                f"({m['core']:.0f}% of the running text is core vocabulary); sentences average "
                f"{m['sent']:.0f} words; {kind}.")


class LatinGrading:
    """What makes a Latin text hard: uncommon words, long sentences, verse."""
    SENTENCE_END = re.compile("[.?!]+")          # a semicolon only joins clauses

    def also(self, words: list[str], core: set[str]) -> dict:
        """rare: different words that aren't common ones either, per 100."""
        common = getattr(core, "common", None)
        return {"rare": round(_new_per_100(words, common), 2)} if common else {}

    def level(self, m: dict) -> float:
        sent, verse = min(m["sent"], 40), m["verse"]
        if "rare" in m:
            return -1.24 + 0.82 * m["rare"] + 0.12 * sent + 1.12 * verse
        return -1.65 + 0.28 * m["new"] + 0.08 * sent + 1.34 * verse         # graded before uncommon words were counted

    def plain(self, m: dict) -> bool:
        return False

    def explain(self, m: dict, kind: str) -> str:
        rare = (f", {m['rare']:.0f} of them uncommon (outside the words Whitaker's Words rates common)"
                if "rare" in m else "")
        return (f"About {m['new']:.0f} new words in every 100 for a reader who knows the 1,000 core "
                f"words{rare}; {m['core']:.0f}% of the running text is core vocabulary; sentences "
                f"average {m['sent']:.0f} words; {kind}.")


# How each language's texts are graded. SENTENCE_END: where a sentence stops. also(): what's counted besides what every
# text has (measure). level(): those numbers as a level. plain(): is its style plain, which makes it easier? explain():
# why it has its level, given "verse", "prose" and so on
GRADING = {"grc": GreekGrading(), "la": LatinGrading()}


def _grading(m: dict):
    """The language of a grade that's been kept. Greek ones don't say."""
    return GRADING[m.get("lang", UNSAID)]


def measure(passages, core: set[str], lang: str = "grc") -> dict | None:
    """passages: iterable of (kind, text, keys), keys being the headword key of
    every word that counts (names already left out). Returns the numbers the
    level comes from, or None for a text too short to grade."""
    seq: list[str] = []
    sents = verse = 0
    how = GRADING[lang]
    for kind, text, keys in passages:
        if kind not in ("p", "l"):
            continue
        sents += len(how.SENTENCE_END.findall(text))
        seq.extend(keys)
        if kind == "l":
            verse += len(keys)
    n = len(seq)
    if n < MIN_WORDS or not core:
        return None
    new = _new_per_100(seq, core)
    out = {"new": round(new, 2), "core": round(100 * sum(k in core for k in seq) / n, 1),
           "sent": round(n / max(1, sents), 1), "verse": round(verse / n, 2), "words": n}
    if lang != UNSAID:
        out["lang"] = lang
    return {**out, **how.also(seq, core)}


def level(m: dict | None) -> float | None:
    """1.0 to 10.99: the whole part is the level, the rest where in it the text falls. None for a text that has
    none, or was too short to grade."""
    if not m or "new" not in m:
        return None
    return round(min(10.99, max(1.0, _grading(m).level(m))), 2)


def stale(m: dict | None) -> bool:
    """Measured by an older version, so worth measuring again."""
    return m is not None and m.get("v", 1) < VERSION


def label(lvl: float | None) -> str:
    """The word for a level: 5.4 is "Intermediate". Nothing for a text with no level."""
    return LABELS[int(lvl)] if lvl else ""


def short(lvl: float | None) -> str:
    """'4 · Elementary'"""
    return f"{int(lvl)} · {label(lvl)}" if lvl else ""


def explain(m: dict) -> str:
    """Why a text has its level, in a sentence."""
    if m["verse"] > 0.6:
        kind = "verse"
    elif _grading(m).plain(m):
        kind = "plain style (few particles, like the New Testament)"
    elif m["verse"] < 0.2:
        kind = "prose"
    else:
        kind = "prose and verse"
    return _grading(m).explain(m, kind)


def load(info: str | None) -> dict | None:
    """A grade's details as library.db keeps them (JSON), or None if there are none or they can't be read."""
    if not info:
        return None
    try:
        return json.loads(info)
    except ValueError:
        return None


def dump(m: dict | None) -> str:
    """A grade's details as JSON for library.db, with the version that measured it; load() reads them back. A text
    too short to grade (None) has the version alone, so it isn't tried again."""
    return json.dumps({**(m or {}), "v": VERSION}, separators=(",", ":"))
