"""Makes resources/families/greek.tsv and latin.tsv: what each word comes from, so that the word panel's Family tab can
show the words that belong together (texts/families.py; resources/families/README.md).

    python -m maintenance.make_families [--look N]

It reads the notes on origins in Middle Liddell and in Lewis's dictionary, which are those of the data folder
(SCRIPTORIUM_DATA). Both mark most compounds too, with a hyphen (ad-mīror, χειρ-ῶναξ); compounds of a verb and a
preposition are known by their letters. A dictionary leaves the note out where the word stands right after the one it comes
from, so there an ending that makes new words is enough. Of the roots Lewis gives, only those in latin_roots.tsv are used.
What all that gets wrong is put right in family_fixes.tsv, which is written by hand and has the last word. --look prints N
words of each language at random, to be read through."""
from __future__ import annotations

import argparse
import os
import random
import re
import unicodedata
from typing import Iterator

from scriptorium import paths
from scriptorium.lang.languages import LANG_NAMES, bare, match_key
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.families import FOLDER
from scriptorium.texts.principal_parts import PREVERBS, joined
from scriptorium.texts.profiles import Profiles

HERE = os.path.dirname(os.path.abspath(__file__))
FIXES, ROOTS = os.path.join(HERE, "family_fixes.tsv"), os.path.join(HERE, "latin_roots.tsv")
RARE = 2                    # a word in fewer of the catalog's texts isn't worth showing, unless others come from it
GREEK = re.compile(r"[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f]+")
# what a note may say besides the words themselves
SAID = re.compile(r"\b(?:[Ff]rom|deriv\. from|[Dd]im\. of|[Vv]erb\. ?[Aa]dj\. ?(?:of|from)|adv\. of|adverb of|fem\. of|prob\. from|"
                  r"properly|part\. of|(?:fut|aor|aor\d|perf|pf|pres)\.? ?(?:of|pass\. of)?|and|II?I?|IV|ibo|A|B|sum|"
                  r"Root|causal of|Causal of|Frequentat\. of|Frequent\. of|Desiderat\. of|Desiderative of|collat\. form of|"
                  r"lengthd\. form of|lengthd\. from|redupl\. from|the same root as)(?=\W|$)")
SAME = re.compile(r"^\s*=|\b(?:[Pp]oet(?:ic|\.)?|Ionic|Epic|Attic|Doric|Aeolic|later|old)\s(?:form\s)?(?:for|of|=)|^\s*for\b")
BY = re.compile(r"[A-Z][a-z]*\.|\betc\.")               # whose word it is: Anth., Soph.
A_NOT, A_WITH = "a_privat", ("a_copul", "a_euphon", "a_intens")
AFTER = 14                  # how far back the word that a word comes from can be, where there's no note
# endings that make a word from another: (how much of the other must be left, what's left out of it, what's put there)
GREEK_ENDINGS = (
    (2, ("εω", "αω", "ομαι", "αομαι", "εομαι"), ("ησισ", "ημα", "ητησ", "ητηρ", "ητικοσ", "ητοσ", "ητεοσ", "ητεον", "ηθμοσ")),
    (3, ("αω", "αομαι"), ("ασισ", "αμα", "ατησ", "ατικοσ", "ατοσ", "ατεοσ")),
    (3, ("οω",), ("ωσισ", "ωμα", "ωτησ", "ωτικοσ", "ωτοσ")),
    (3, ("ω", "ομαι", "μι"), ("σισ", "μα", "τησ", "τηρ", "τικοσ", "τοσ", "τεοσ", "τεον")),
    (3, ("ευω",), ("ευμα", "ευσισ", "ευτησ", "ευτικοσ")),
    (3, ("ιζω",), ("ισμα", "ισμοσ", "ιστησ", "ιστικοσ", "ισισ", "ιστεοσ")),
    (3, ("αζω",), ("ασμα", "ασμοσ", "αστησ", "αστικοσ", "αστεοσ")),
    (4, ("οσ", "ον", "η", "α", "ησ", "ισ", "υσ", "ευσ"), (
        "ιοσ", "ικοσ", "ειοσ", "ειον", "ια", "εια", "ινοσ", "ιδιον", "ιον", "ισκοσ", "ισκη", "ωδησ", "ευω", "εω", "οω", "αζω",
        "ιζω", "ιαζω", "οτησ", "ηδον", "αιοσ", "ιασ", "ιτησ", "ιτισ", "ωτησ", "ιωτησ", "ιωτισ", "ισ", "ιδησ", "αδησ", "υνω", "αινω", "οθεν",
        "ησιοσ", "ακοσ", "ευσ")),
    (4, ("ησ",), ("εια", "ωσ", "ια")), (3, ("ων",), ("ονια", "οσυνη", "ονικοσ")), (3, ("μα",), ("ματιον", "ματικοσ", "ματοω", "ματιζω")),
)
LATIN_ENDINGS = (
    (4, ("us", "a", "um", "is", "er"), ("itas", "itia", "itudo", "aris", "alis", "arius", "arium", "osus", "eus", "inus", "atus", "icus",
                                        "olus", "ola", "iculus", "icula", "ulus", "ula", "ellus", "ella", "anus", "iter", "ter")),
    (4, ("us", "er"), ("e",)), (4, ("ns",), ("nter", "ntia")), (4, ("a", "us", "um"), ("ulum", "ellum", "olum")),
    (3, ("o", "eo", "io", "or"), ("atio", "ator", "itio", "itor", "tio", "tor", "abilis", "ibilis", "amen", "amentum", "imentum", "mentum")),
    (4, ("eo",), ("or", "idus")),
)
# nouns from a verb that don't look like it, by themselves or after a preposition: ἀπόστασις, from ἀφίστημι
GOING = ("εἰμί", "εἶμι")       # which of the two an entry says; ἔρχομαι's compounds only name the second
GREEK_NOUNS = {ending: verb for verb, endings in {
    "ἵστημι": "στασισ στατησ στατοσ στημα", "τίθημι": "θεσισ θετησ θετοσ θημα θηκη", "δίδωμι": "δοσισ δοτησ δοτοσ", "βαίνω": "βασισ βατησ βατοσ",
    "ἵημι": "εσισ ετοσ", "γιγνώσκω": "γνωσισ γνωστοσ", "λαμβάνω": "ληψισ ληπτοσ ληπτησ λημμα", "τάσσω": "ταξισ τακτοσ ταγμα", "πράσσω": "πραξισ πραγμα",
    "δείκνυμι": "δειξισ δεικτοσ δειγμα", "βάλλω": "βολη βλητοσ βλημα", "τέμνω": "τομη τμημα τμησισ", "φέρω": "φορα", "στρέφω": "στροφη στρεπτοσ",
    "τρέπω": "τροπη τρεπτοσ", "γράφω": "γραφη γραμμα γραπτοσ", "ἔχω": "σχεσισ σχημα", "μείγνυμι": "μιξισ μικτοσ", "πίπτω": "πτωσισ πτωμα",
    "ἄγω": "αγωγη", "δέχομαι": "δοχη δεξισ", "μένω": "μονη", "στέλλω": "στολη", "τείνω": "τασισ", "κλίνω": "κλισισ", "φθείρω": "φθορα", "χέω": "χυσισ",
    "λέγω": "λεξισ λογη λεκτοσ", "ὁράω": "οψισ", "κόπτω": "κοπη κομμα", "τρέφω": "τροφη", "φεύγω": "φυγη", "λείπω": "λειψισ λειμμα",
    "αἱρέω": "αιρεσισ αιρετοσ", "ῥήγνυμι": "ρηξισ ρηγμα", "ζεύγνυμι": "ζευξισ ζευγμα", "πλέκω": "πλοκη", "φαίνω": "φασισ", "κρίνω": "κρισισ κριμα",
    "ἄρχω": "αρχη", "ἀλλάσσω": "αλλαγη αλλαγμα", "ἀγγέλλω": "αγγελια αγγελμα", "ἐλαύνω": "ελασισ", "καλέω": "κλησισ κλητοσ", "ἀκούω": "ακοη",
    "τρίβω": "τριβη", "χωρέω": "χωρησισ", "σπάω": "σπασμα σπασμοσ", "κεράννυμι": "κρασισ", "πήγνυμι": "πηξισ πηγμα",
    "μιμνήσκω": "μνησισ"}.items() for ending in endings.split()}
LATIN_PREFIXES = {"ab", "abs", "a", "ad", "ante", "circum", "com", "con", "cum", "contra", "de", "dis", "di", "e", "ex", "in",
                  "inter", "intro", "ne", "ob", "per", "post", "prae", "praeter", "pro", "re", "red", "retro", "se", "sed", "semi",
                  "sub", "subs", "super", "supra", "trans", "tra", "ve", "bi", "bis", "tri", "ali", "ambi", "amb", "an"}


# words in the notes that aren't headwords, or are another word's
MEANT = {"πᾶν": "πᾶς", "παν": "πᾶς", "μέγα": "μέγας", "ὄνυμα": "ὄνομα", "πλέον": "πλείων", "ἅμα": "ἅμα", "εἰδέναι": "οἶδα"}


class Words:
    """A dictionary's headwords, in its order, with the start of each entry."""

    def __init__(self, lexicon: Lexicon, lang: str):
        self.lang, part = lang, lexicon.part(lang)
        rows = part.db.execute("SELECT id, head FROM entries WHERE dict=? ORDER BY id", (part.SMALL,)).fetchall()
        self.entries = [(clean(head), "".join(t for t, _ in lexicon.runs(i))[:400]) for i, head in rows]
        self.by_key: dict[str, str] = {}
        self.by_bare: dict[str, list[str]] = {}
        for head, _ in self.entries:
            k = match_key(head)
            if k in self.by_key and self.by_key[k][:1].isupper() and head[:1].islower():     # χῶρος, not the wind Χῶρος
                self.by_bare[bare(head)].remove(self.by_key.pop(k))
            if k not in self.by_key:
                self.by_bare.setdefault(bare(head), []).append(head)
                self.by_key[k] = head
            elif self.by_key[k] != head and lang == "la":       # legō and lēgō: which is meant isn't known
                self.by_bare[bare(head)] = [h for h in self.by_bare[bare(head)] if h != self.by_key[k]] + [unmarked(head)]
                self.by_key[k] = unmarked(head)
        with_counts = Profiles(lang)
        self.texts = {match_key(unit[2:].partition("|")[0]): n for unit, n in with_counts.db.execute(
            "SELECT unit, texts FROM words ORDER BY texts") if unit.startswith("L:")}

    def common(self, word: str) -> int:
        """In how many of the catalog's texts a word is."""
        return self.texts.get(match_key(word), 0)

    def find(self, word: str) -> str:
        """The headword a word is, or "". Without its accents, only if there's one that's much the commonest."""
        word = word.strip("*-,.;: ")
        word = MEANT.get(word, word)
        if match_key(word) in self.by_key:
            return self.by_key[match_key(word)]
        its = sorted(self.by_bare.get(bare(word), ()), key=self.common, reverse=True)
        return its[0] if its and (len(its) == 1 or self.common(its[0]) > 5 * self.common(its[1])) else ""


def clean(head: str) -> str:
    """A headword as it's written in a text: without hyphens, brackets and its number."""
    return re.sub(r"[-()\d]|\s.*", "", head.strip())


def unmarked(word: str) -> str:
    """A Latin word without the marks for its long vowels."""
    letters = unicodedata.normalize("NFD", word)
    return unicodedata.normalize("NFC", letters.replace("\u0304", "").replace("\u0306", ""))


# ---------------------------------------------------------------- Greek

def greek(words: Words) -> dict[str, list[str]]:
    """{a word: what it comes from}, as the file has it."""
    out: dict[str, list[str]] = {}
    verbs = [h for h in words.by_key.values() if re.search(r"(?:ω|μι|μαι)$", bare(h))]
    compounds: dict[str, tuple[str, str]] = {}
    for preverb in PREVERBS:
        for verb in verbs:
            made = bare(joined(preverb, verb))
            if made not in compounds or words.common(verb) > words.common(compounds[made][1]):
                compounds[made] = (preverb[0] + "-", verb)
    for n, (head, text) in enumerate(words.entries):
        if head in out:
            continue
        its = _greek_note(head, text, words)
        if len(its) == 1 and bare(its[0]) in _PREFIXES:
            its = []                                    # it only names the preposition
        whole = compounds.get(bare(head))
        if whole and len(its) == 1 and (its[0] == whole[1] or its[0] in GOING):
            its = [whole[0], its[0] if not bare(head).endswith("ερχομαι") else whole[1]]
        its = _greek_whole(head, text, its, words) if its else _greek_hyphen(head, text, words)
        if not its and bare(head) in compounds:
            its = list(compounds[bare(head)])
        if not its:
            its = _greek_noun(head, words, compounds)
        out[head] = its or _after(head, words, n, GREEK_ENDINGS)
    return out


def _greek_note(head: str, text: str, words: Words) -> list[str]:
    """What the note in square brackets says a word comes from."""
    for note in re.findall(r"\[([^\]]{1,90})\]", text):
        if "cf." in note or "v. " in note or "akin" in note or "uncertain" in note or "unknown" in note:
            note = re.split(r"[;,:]?\s*(?:cf\.|v\. |akin|deriv\. un)", note)[0]
        same = SAME.search(note)
        rest = BY.sub("", SAME.sub("", SAID.sub("", note.replace("(", "").replace(")", ""))))
        first = [t for t in (A_NOT, *A_WITH) if t in rest]
        for t in first:
            rest = rest.replace(t, "")
        if "!" in note:                                 # only a root
            return []
        if re.search(r"[A-Za-z]{2}", rest):             # it says something else in words
            continue
        found = [words.find(g) for g in GREEK.findall(rest)]
        its = [w for w in dict.fromkeys(found) if w and w != head][:3]
        if same and len(its) == 1 and not GREEK.search(note[:same.start()]):    # the same word, or only the same sense?
            alike = bare(its[0])[:1] == bare(head)[:1] if "=" not in same[0] else bare(its[0])[:2] == bare(head)[:2]
            return ["~" + its[0]] if alike else []
        if its:
            return (["ἀ-"] if A_NOT in first else []) + its
    return []


def _greek_noun(head: str, words: Words, compounds: dict[str, tuple[str, str]]) -> list[str]:
    """The verb a noun in GREEK_NOUNS comes from, with its preposition: ἀπόστασις, from ἀφίστημι."""
    b = bare(head)
    for k in range(len(b) - 2):
        verb, first = GREEK_NOUNS.get(b[k:]), b[:k]
        if verb and not first:
            return [verb]
        preverb = _PREFIXES.get(first) if verb else None
        if preverb:
            made = next((c for c, its in compounds.items() if its == (preverb, verb)), "")
            return [words.find(made)] if words.find(made) else [preverb, verb]
    return []


def _greek_whole(head: str, text: str, its: list[str], words: Words) -> list[str]:
    """What the note says, with the first part of the compound if it only gives the last: καρποφόρος, from φέρω."""
    b, last = bare(head), bare(its[0])
    if re.search(r"(?:ωδησ|ειδησ|οειδησ)$", b) and its[-1] == "εἶδος":
        base = _greek_first(re.sub(r"(?:ωδησ|οειδησ|ειδησ)$", "", b), words)       # like mud, and no kin of "form"
        return [base] if base else []
    if len(its) > 1 or its[0][0] == "~":
        return its
    if re.search(r"(?:οσ|ησ|ων|ισ|υσ|ουσ|ωρ|ωσ)$", b) and any(
            b.startswith(a) and b[len(a):len(a) + 2] == last[:2] for a in ("α", "αν")) and last[:2] != b[:2]:
        return ["ἀ-", *its]
    parts = _greek_parts(head, text)
    first = _greek_first(parts[0], words) if parts else next(
        (p for a, p in _PREFIXES.items() if len(a) > 1 and b.startswith(a) and b[len(a):len(a) + 2] == last[:2] != b[:2]), "")
    return [first, *its] if first and first != its[0] and bare(first.strip("-"))[:3] != last[:3] else its


def _greek_parts(head: str, text: str) -> list[str]:
    """The two parts of a compound, where the entry writes it with a hyphen."""
    for token in re.findall(r"[\w\u0300-\u036f]+-[\w\u0300-\u036f]+", text[:120]):
        if bare(token.replace("-", "")) == bare(head):
            return token.split("-", 1)
    return []


def _greek_hyphen(head: str, text: str, words: Words) -> list[str]:
    """The parts of a compound that's written with a hyphen: δί-κροτος."""
    parts = _greek_parts(head, text)
    last = (words.find(parts[1]) or _greek_last(parts[1], words)) if parts else ""
    first = _greek_first(parts[0], words) if last else ""
    return ([first] if first else []) + [last] if last else []


_PREFIXES = {bare(w): p[0] + "-" for p in PREVERBS for w in p} | {"α": "ἀ-", "αν": "ἀ-", "δυσ": "δυσ-", "ευ": "εὖ", "συγ": "συν-",
                                                                  "συμ": "συν-", "συλ": "συν-", "συ": "συν-", "εγ": "ἐν-", "εμ": "ἐν-"}
_FIRST = {"ανδρ": "ἀνήρ", "παιδ": "παῖς", "γυναικ": "γυνή", "πατρ": "πατήρ", "μητρ": "μήτηρ", "πυρ": "πῦρ", "χειρ": "χείρ", "ποδ": "πούς",
          "αιμ": "αἷμα", "αιματ": "αἷμα", "σωματ": "σῶμα", "ναυ": "ναῦς", "νε": "νέος", "ταχυ": "ταχύς", "πολυ": "πολύς", "παν": "πᾶς",
          "παντ": "πᾶς", "παμ": "πᾶς", "παγ": "πᾶς", "μεγαλ": "μέγας", "μεγα": "μέγας", "οφθαλμ": "ὀφθαλμός", "ιππ": "ἵππος", "δι": "δίς",
          "τρι": "τρεῖς", "τετρα": "τέσσαρες", "μον": "μόνος", "ημι": "ἡμι-", "αυτ": "αὐτός", "ισ": "ἴσος", "ορθ": "ὀρθός", "χρυσ": "χρυσός",
          "οιν": "οἶνος", "ξεν": "ξένος", "φιλ": "φίλος", "θε": "θεός", "κακ": "κακός", "δημ": "δῆμος", "νομ": "νόμος", "λογ": "λόγος"}


def _greek_first(left: str, words: Words) -> str:
    """What the first part of a compound is: πηλό- is πηλός."""
    b = bare(left)
    if b in _PREFIXES and b not in ("δι",):
        return _PREFIXES[b]
    stem = re.sub(r"[οι]$", "", b)
    if b in _FIRST or stem in _FIRST:
        return _FIRST.get(b) or _FIRST[stem]
    its = [w for end in ("οσ", "ον", "η", "α", "ησ", "ισ", "υσ", "μα") for w in words.by_bare.get(stem + end, ())]
    its.sort(key=words.common, reverse=True)
    return its[0] if its and len(stem) > 2 and words.common(its[0]) >= RARE else ""


# the last part of a compound that isn't a word by itself, and the word it's from
_LAST = (("φοροσ|φορεω|φορια|φερω", "φέρω"), ("αρχησ|αρχοσ|αρχια|αρχεω", "ἄρχω"), ("λογοσ|λογια|λογεω", "λέγω"), ("ποιοσ|ποιεω|ποιια", "ποιέω"),
         ("εργοσ|ουργοσ|ουργεω|ουργια|εργεω|εργια", "ἔργον"), ("γενησ|γονοσ|γονεω|γονια", "γίγνομαι"), ("κτονοσ|κτονεω|κτονια", "κτείνω"),
         ("γραφοσ|γραφεω|γραφια", "γράφω"), ("τροφοσ|τροφεω|τροφια", "τρέφω"), ("πορφυροσ", "πορφύρα"), ("μαχοσ|μαχεω|μαχια", "μάχομαι"),
         ("νομοσ|νομια|νομεω", "νέμω"), ("ειδησ", "εἶδος"), ("τεχνοσ|τεχνια", "τέχνη"), ("θυμοσ|θυμια|θυμεω", "θυμός"), ("πουσ|ποδησ", "πούς"),
         ("κομοσ", "κόμη"), ("χειρ|χειρια", "χείρ"), ("μητισ|μητησ", "μῆτις"), ("στομοσ", "στόμα"), ("φρων|φρονεω|φροσυνη", "φρήν"),
         ("παθησ|παθεω|παθεια", "πάσχω"), ("τυχησ|τυχεω|τυχια", "τύχη"), ("μαθησ|μαθια", "μανθάνω"), ("ετησ|ετια", "ἔτος"),
         ("τελησ|τελεια", "τέλος"), ("μερησ|μερια", "μέρος"), ("μηκησ", "μῆκος"), ("βαρησ", "βάρος"), ("χροοσ|χρουσ|χρωσ", "χρώς"),
         ("πλοοσ|πλουσ|πλοια|πλοεω", "πλέω"), ("ροοσ|ρουσ|ροια", "ῥέω"), ("νοοσ|νουσ|νοια|νοεω", "νοῦς"), ("χυτοσ|χοοσ|χοεω", "χέω"),
         ("βοτοσ|βοτησ|βοσκοσ", "βόσκω"), ("σκοποσ|σκοπεω|σκοπια", "σκοπέω"), ("πωλησ|πωλεω|πωλια", "πωλέω"), ("τομοσ|τομεω|τομια", "τέμνω"))


def _greek_last(right: str, words: Words) -> str:
    b = bare(right)
    return next((word for ends, word in _LAST if re.fullmatch(ends, b)), "")


# ---------------------------------------------------------------- Latin

def latin(words: Words) -> dict[str, list[str]]:
    """{a word: what it comes from}, as the file has it."""
    out: dict[str, list[str]] = {}
    heads = [re.sub(r"\s.*", "", text) for _, text in words.entries]
    for n, (head, text) in enumerate(words.entries):
        if head in out:
            continue
        about = text[len(heads[n]):]
        if re.match(r"\s*(?:\(.*?\)\s*)?see\b", about):
            out[head] = []
            continue
        its = _latin_note(head, text, words) or _latin_hyphen(head, text, words)
        if not its and re.match(r"\s*P\. of ", about):
            its = []                                    # a form of a verb, and no more
        elif not its:
            its = _after(head, words, n, LATIN_ENDINGS)
        out[head] = its
    roots = _roots()
    for head, its in out.items():
        if any(part[0] == "√" for part in its):
            out[head] = _without_roots(head, its, roots)
    nouns = {head for head, text in words.entries if re.search(r"(?:ōnis|ōris|,| )\s*[mfn]\b", text[:60])}
    verbs = {tuple(its): head for head, its in out.items()
             if len(its) == 2 and re.search(r"(?:o|or)$", bare(head)) and head not in nouns}
    for head, its in out.items():                       # adventus, from adveniō rather than from ad- and veniō
        if len(its) == 2 and tuple(its) in verbs and (head in nouns or not re.search(r"(?:o|or)$", bare(head))):
            out[head] = [verbs[tuple(its)]]
    return out


def _roots() -> dict[str, tuple[str, list[str], list[str]]]:
    """{a root of Lewis's: (the word for it, what comes from that, what's akin to it)}, by hand."""
    out = {}
    with open(ROOTS, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                names, word, *rest = line.rstrip("\n").split("\t")
                made, akin = (r.split() for r in (*rest, "", "")[:2])
                for name in names.split():
                    out.setdefault(name, (word, [], []))
                    out[name][1].extend(made)
                    out[name][2].extend(akin)
    return out


def _without_roots(head: str, its: list[str], roots: dict) -> list[str]:
    """What a word comes from, with words in the place of the roots."""
    if all(part[0] == "√" for part in its):             # AG-, and no more
        for word, made, akin in (roots[r[1:]] for r in its if r[1:] in roots):
            if head in made or head in akin:
                return [word if head in made else "~" + word]
        return []
    words = [roots[p[1:]][0] if p[0] == "√" and p[1:] in roots else p for p in its if p[0] != "√" or p[1:] in roots]
    return list(dict.fromkeys(words)) if not all(w.endswith("-") for w in words) and head not in words else []


def _latin_note(head: str, text: str, words: Words) -> list[str]:
    for note in re.findall(r"\[([^\]]{1,80})\]", text):
        if re.match(r"\s*(?:cf|uncertain|unknown|perh|see)\b", note):
            continue
        note = re.split(r";|\bcf\.", note)[0]
        note = re.sub(r"\b(?:P\. ?(?:n\. ?|pr\. ?|pass\. ?|plur\. ?)*(?:of)?|(?:neut|fem|masc|abl|acc|dat|gen|plur|sing|dim|Dim|freq|Freq|inch|"
                      r"intens|desid|adv|comp|sup|old|loc|locat|Sc)\.?(?: of)?|for|from|of|and|old|the)(?=\s|$)", " ", note)
        its = []
        for piece in re.split(r"[+,]", note):
            piece = re.sub(r"\*", "", piece).strip()
            number, word = re.match(r"(\d?)\s*(.*)", piece).groups()
            if re.fullmatch(r"[A-Z]{1,5}-", word):
                its.append(f"√{word[:-1]}{number}")
            elif re.fullmatch(r"[a-zāēīōūȳăĕĭŏŭëï]+-?", word, re.I):
                prefix = bare(word.strip("-"))
                if prefix in LATIN_PREFIXES and "+" in note and piece is not note.split("+")[-1].strip():
                    its.append({"cum": "com", "con": "com", "a": "ab", "abs": "ab", "e": "ex", "di": "dis", "red": "re", "sed": "se"}.get(prefix, prefix) + "-")
                elif not word.endswith("-") and words.find(word) and words.find(word) != head:
                    its.append(words.find(word))
        real = [w for w in its if not w.endswith("-")]
        if real:
            return list(dict.fromkeys(its))[:3]
    return []


def _latin_hyphen(head: str, text: str, words: Words) -> list[str]:
    """The parts of a compound that's written with a hyphen, or whose first part is given in brackets: (in-m-)."""
    first = re.match(r"(\w+)-(\w+)", text)
    if first and bare(first[1]) in LATIN_PREFIXES and words.find(first[2]):
        prefix = bare(first[1])
        prefix = {"a": "ab", "abs": "ab", "e": "ex", "con": "com", "di": "dis", "red": "re", "sed": "se"}.get(prefix, prefix)
        return [prefix + "-", words.find(first[2])]
    given = re.match(r"\w+ \((in|ad|con|ob|sub|dis|ex|com)-\w", text)
    if given:
        for cut in (len(given[1]), len(given[1]) - 1, len(given[1]) + 1):
            rest = words.find(head[cut:])
            if rest and len(rest) > 3:
                return [given[1].replace("con", "com") + "-", rest]
    return []


# ---------------------------------------------------------------- both

def _after(head: str, words: Words, n: int, endings) -> list[str]:
    """The word that one without a note comes from, if it stands a little before it and the ending is one that makes
    words."""
    b, found = bare(head), []
    for other, _ in words.entries[max(0, n - AFTER):n]:
        o = bare(other)
        if o == b or not other[:1].islower() == head[:1].islower():
            continue
        for least, left_out, put in endings:
            for end in left_out:
                stem = o[:-len(end)] if o.endswith(end) else ""
                if len(stem) >= least and b.startswith(stem) and b[len(stem):] in put:
                    found.append(other)
    return [max(found, key=words.common)] if found else []


def fixes() -> dict[str, dict[str, list[str]]]:
    """{a language: {a word: what it comes from}}, by hand."""
    out: dict[str, dict[str, list[str]]] = {"grc": {}, "la": {}}
    with open(FIXES, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                word, its = line.rstrip("\n").split("\t")
                out["grc" if GREEK.search(word) else "la"][word] = its.split() if its != "-" else []
    return out


def together(made: dict[str, list[str]], words: Words, by_hand: dict[str, list[str]]) -> dict[str, list[str]]:
    """The list, with one line for words that only differ in the length of a vowel (legō, lēgō): a text doesn't say which it
    is. Such a line only says where they come from if that was written by hand."""
    out: dict[str, list[str]] = {}
    for head, its in made.items():
        word = words.by_key.get(match_key(head), head)
        parts = [("~" if p[0] == "~" else "") + _as_listed(p.lstrip("~"), words) for p in its]
        if word != head and word not in by_hand:
            out.setdefault(word, [])
        elif word not in out or word == head:
            out[word] = [p for p in parts if p.lstrip("~") != word]
    return out


def _as_listed(part: str, words: Words) -> str:
    return part if part.endswith("-") else words.by_key.get(match_key(part), part)


def lines(made: dict[str, list[str]], words: Words) -> Iterator[str]:
    """The file's lines, the commonest words first."""
    wanted = {w for w, its in made.items() if its and words.common(w) >= RARE}
    more = list(wanted)
    while more:                                         # and what those come from
        for part in made.get(more.pop(), ()):
            part = part.lstrip("~")
            if part in made and part not in wanted:
                wanted.add(part)
                more.append(part)
    for w in sorted(wanted, key=lambda w: (-words.common(w), bare(w), w)):
        yield f"{w}\t{' '.join(made[w])}".rstrip() + "\n"


def main():
    """Write both files."""
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--look", type=int, default=0, help="print so many words of each at random")
    asked = ask.parse_args()
    lexicon = Lexicon(os.path.join(paths.data_dir(), "lexicon.db"))
    by_hand = fixes()
    os.makedirs(FOLDER, exist_ok=True)
    for lang, make in (("grc", greek), ("la", latin)):
        words = Words(lexicon, lang)
        made = together(make(words) | by_hand[lang], words, by_hand[lang])
        its = list(lines(made, words))
        with open(os.path.join(FOLDER, f"{LANG_NAMES[lang].lower()}.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.writelines(its)
        print(f"{LANG_NAMES[lang]}: {len(its)} words, {sum(len(x.split()) > 1 for x in its)} with what they come from")
        for line in random.Random(asked.look).sample(its, asked.look):
            print("  ", line.rstrip())


if __name__ == "__main__":
    main()
