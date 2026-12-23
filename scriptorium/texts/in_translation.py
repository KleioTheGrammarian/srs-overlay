"""Which part of a published translation is of one sentence. A translation is lined up with its text by chapter, section
or line (translations.py), and those have several sentences: this finds the one you're reading.

The passage is shared out among the original's sentences, in order: each gets a stretch of the English, from one full
stop, semicolon or other pause to another. A stretch fits a sentence when it's about as long for it as the whole passage
is for the original, and has English for its words: what the dictionaries say they mean, and the names in it. Every way
of sharing it out is weighed, not only the best, so it's known how likely the answer is, and find() gives none that
isn't likely enough."""
from __future__ import annotations

import bisect
import functools
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from typing import NamedTuple

from scriptorium.lang.languages import bare
from scriptorium.texts.sentences import cut
from scriptorium.texts.translations import Block, Lined, Match

LIKELY = 0.6                    # an answer less likely than this isn't given
ALIKE = 0.5                     # two stretches with this much of both in both are nearly the same answer
LONGEST = 24000                 # letters of the original: a passage with more than this isn't looked through
MOST_PIECES = 60                # of the English for one sentence
ASTRAY, SHARE = 500, 0.12       # how far from its share of the way through a sentence can be: letters, and of the whole

# ends of a stretch, and how much less likely each is to be where a sentence of the original ends (a logarithm)
_PAUSES = re.compile(r"""(?P<stop>[.?!]+)["'”’)\]]*(?=\s|$|[A-Z“‘])|(?P<half>[;:]|\s?[—–])["'”’)\]]*(?=\s|\w|$)|"""
                     r"""(?P<comma>,)["'”’)\]]*(?=\s)""")
_COST = {"stop": 0.0, "end": 0.0, "half": -2.0, "comma": -5.5}
_SHORTENED = re.compile(r"\b(?:[A-Z]|Mr|Mrs|Dr|St|viz|i\.e|e\.g|cf|sc|etc)$")
_SPEAKER = re.compile(r"[A-Z][A-Za-z]*(?: [A-Za-z]+){0,2}")
_NONE = -6.0                    # a sentence that isn't translated at all
_SPREAD = 4.5                   # how much lengths vary: letters squared, for each letter
_KNOWN = 0.45                   # of a translation's words, about how many a dictionary's meanings have

_WORD = re.compile(r"[A-Za-zÀ-ÿæœ]+(?:['’][a-z]+)?")
_STOPS = frozenset("""the a an of to and in that it is was be for on with as at by from or but not this which who whom he
she they them his her its their him we us our you your i me my so if then there have had has having are were been being
do did does will would shall should may might can could one ones thing things some any such what when where how than
s t o upon into out up no nor also very own esp usu used cf etc adj adv gen dat acc abl pass mid act subj ind inf part
imper sing pl plur fem masc neut mostly generally often sometimes hence like all""".split())
_IRREGULAR = {w: base for base, forms in {
    "say": "said says", "go": "went gone goes", "come": "came", "take": "took taken", "give": "gave given",
    "make": "made", "see": "saw seen", "know": "knew known", "think": "thought", "bring": "brought", "send": "sent",
    "tell": "told", "speak": "spoke spoken", "leave": "left", "slay": "slew slain", "fight": "fought", "hold": "held",
    "keep": "kept", "lead": "led", "find": "found", "fall": "fell fallen", "sit": "sat", "stand": "stood",
    "bear": "bore borne born", "man": "men", "woman": "women", "child": "children", "die": "died dead dying death",
    "hear": "heard", "write": "wrote written", "choose": "chose chosen", "throw": "threw thrown", "run": "ran",
    "become": "became", "begin": "began begun", "drink": "drank drunk", "eat": "ate eaten", "lose": "lost loss",
    "win": "won", "buy": "bought", "teach": "taught", "seek": "sought", "catch": "caught", "strike": "struck stricken",
    "break": "broke broken", "swear": "swore sworn", "weep": "wept", "flee": "fled flight", "feel": "felt",
    "sleep": "slept", "foot": "feet", "ox": "oxen", "wife": "wives", "life": "lives", "live": "alive", "lie": "lay lain",
    "good": "better best well", "bad": "worse worst ill evil", "old": "elder eldest older", "do": "done deed",
    "two": "second twice both", "three": "third thrice", "one": "first once", "four": "fourth", "five": "fifth",
    "ten": "tenth", "grow": "grew grown", "draw": "drew drawn", "drive": "drove driven", "rise": "rose risen",
    "ride": "rode ridden", "swim": "swam swum", "sing": "sang sung song", "build": "built", "burn": "burnt",
    "bind": "bound", "sell": "sold", "meet": "met", "mean": "meant", "wear": "wore worn", "tear": "tore torn",
    "hide": "hid hidden", "steal": "stole stolen", "beget": "begot begotten", "forget": "forgot forgotten",
    "word": "speech", "ship": "vessel", "king": "royal", "people": "folk", "many": "much more most",
    "great": "large big", "small": "little less least"}.items() for w in forms.split()}
_ENDINGS = ("fulness", "ingly", "edly", "ness", "ment", "able", "ible", "tion", "ing", "est", "ies", "ied", "ful", "ed",
            "er", "es", "ly", "al", "y", "s", "e")


@functools.lru_cache(20000)
def stem(word: str) -> str:
    """An English word without its ending, so that "soothes" and "soothing" are the same one."""
    word = re.sub(r"['’].*$", "", word.lower())
    if word in _IRREGULAR:
        return stem(_IRREGULAR[word])
    for ending in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[:-len(ending)]
            break
    if len(word) > 3 and word[-1] == word[-2]:
        word = word[:-1]
    return word[:-1] + "y" if word.endswith("i") else word


_GREEK = dict(zip("αβγδεζηθικλμνξοπρστυφχψως", "a b g d e z e t i c l m n x o p r s t i p c ps o s".split()))
_LATIN = {"th": "t", "ph": "p", "ch": "c", "rh": "r", "ae": "e", "oe": "e", "ou": "u", "ei": "i", "ai": "e", "oi": "e"}
_SPELLED = str.maketrans({"y": "i", "j": "i", "k": "c", "v": "u", "w": "u", "æ": "e", "œ": "e", "h": ""})


def sounded(name: str) -> str:
    """A name, Greek, Latin or English, by its sound: Λίβυες and Libyans both begin libi-."""
    name = bare(name).lower()
    name = "".join(_GREEK.get(c, c) for c in re.sub("(?<=[αε])υ|ου", "u", name))
    name = re.sub("|".join(_LATIN), lambda m: _LATIN[m[0]], name)
    return re.sub(r"(.)\1", r"\1", name.translate(_SPELLED))


def same_name(a: str, b: str) -> bool:
    """Whether two names, sounded, are one: they begin alike, but for their endings."""
    n = min(len(a), len(b))
    alike = next((i for i in range(n) if a[i] != b[i]), n)
    return alike >= 3 and alike >= min(max(len(a), len(b)) - 4, 5) or (alike == n and n >= 3)


class Sentence(NamedTuple):
    """A sentence of the original: how many letters it has, what its words mean, a set of stems for each, and the names
    in it, sounded."""
    size: int
    meanings: list[frozenset[str]]
    names: frozenset[str]


class Where(NamedTuple):
    """A stretch of the English, from (paragraph, letter) to (paragraph, letter), and how likely it is to be right, or
    very nearly."""
    start: tuple[int, int]
    end: tuple[int, int]
    likely: float


def meaning(gloss: str) -> frozenset[str]:
    """What a dictionary's short definition says a word means, as stems."""
    gloss = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", gloss)
    return frozenset(stem(w) for w in _WORD.findall(gloss)[:14] if w.lower() not in _STOPS and len(w) > 1)


def sentences_of(passages: list, starts: list[tuple[int, int]], first: tuple[int, int], end: tuple[int, int],
                 lemmas: dict, gloss: Callable[[str], str]) -> tuple[list[Sentence], list[tuple[int, int]]]:
    """The original's sentences from a place up to another, (which of `passages`, letter in it), and where each starts.
    starts: where every sentence of the text does, in order. gloss: what the dictionaries say a headword means. The
    first and the last may only be there in part."""
    lo, hi = bisect.bisect_right(starts, first), bisect.bisect_left(starts, end)
    here = [first, *starts[lo:hi], end]
    out = []
    for a, b in zip(here, here[1:]):
        size, meanings, names = 0, [], set()
        for k in range(a[0], min(b[0] + 1, len(passages))):
            _, _, kind, text, tokens = passages[k]
            if kind not in ("p", "l"):
                continue
            x, y = a[1] if k == a[0] else 0, b[1] if k == b[0] else len(text)
            size += sum(c.isalpha() for c in text[x:y])
            for start, stop, lid, _ in tokens:
                if x <= start and stop <= y:
                    word = lemmas.get(lid, ("",))[0]
                    if word[:1].isupper():
                        names.add(sounded(word))
                    elif its := meaning(gloss(word)):
                        meanings.append(its)
        out.append(Sentence(size, meanings, frozenset(names)))
    return out, here[:-1]


def words_of(paragraphs: Iterable[str]) -> Counter:
    """How often each word is in some English, by its stem: how surprising it is to meet one."""
    return Counter(stem(w) for text in paragraphs for w in _WORD.findall(text) if w.lower() not in _STOPS)


class _Pieces:
    """The English cut at every pause: `ends` has (paragraph, letter, what kind of pause), and piece i goes from
    ends[i] to ends[i + 1]."""

    def __init__(self, paragraphs: list[str]):
        self.paragraphs = paragraphs
        self.ends = [(0, 0, "end")]
        self.sizes, self.words = [], []
        for b, text in enumerate(paragraphs):
            at = 0
            found = [(m.end(), m.lastgroup) for m in _PAUSES.finditer(text)
                     if not (m.group() == "." and _SHORTENED.search(text[:m.start()]))]
            if not found or found[-1][0] < len(text.rstrip()):
                found.append((len(text), "line"))
            for end, kind in found:
                its = text[at:end]
                self.sizes.append(sum(c.isalpha() for c in its))
                self.words.append([w for w in _WORD.findall(its) if w.lower() not in _STOPS])
                self.ends.append((b, end, kind))
                at = end
        if self.ends[-1][2] == "line":
            self.ends[-1] = (*self.ends[-1][:2], "end")


def _log_sum(values: list[float]) -> float:
    most = max(values, default=-math.inf)
    return most if most == -math.inf else most + math.log(sum(math.exp(v - most) for v in values if v > most - 40))


def find(paragraphs: list[str], sentences: list[Sentence], which: int, common: Counter) -> Where | None:
    """The part of a passage's English that's of sentence `which` of the original. common: words_of() the translation, or
    as much of it as there is. None if the passage is too long, or no part is likely enough."""
    if not sentences or sum(s.size for s in sentences) > LONGEST:
        return None
    p = _Pieces(paragraphs)
    n, whole = len(p.sizes), max(sum(p.sizes), 1)
    ratio = whole / max(sum(s.size for s in sentences), 1)
    before = [0]
    for size in p.sizes:
        before.append(before[-1] + size)
    cost = [_COST.get(kind, -2.5) for _, _, kind in p.ends]
    total = sum(common.values()) + 1
    sounds: dict[str, str] = {}

    def fits(s: Sentence) -> list[float]:
        """How much likelier each piece's words are in this sentence's translation than anywhere, added up."""
        out, many = [0.0], max(len(s.meanings) + len(s.names), 1)
        for words in p.words:
            score = 0.0
            for w in words:
                its, share = stem(w), 0.0
                for m in s.meanings:
                    if its in m:
                        share += 1 / (1 + 0.35 * (len(m) - 1))
                if w[0].isupper() and s.names:
                    sound = sounds.get(w) or sounds.setdefault(w, sounded(w))
                    share += sum(same_name(sound, x) for x in s.names)
                usual = (common.get(its, 0) + 0.5) / total
                score += math.log(1 - _KNOWN + _KNOWN * min(share / many / usual, 400))
            out.append(out[-1] + score)
        return out

    def stretch(s: Sentence, fit: list[float], a: int, b: int) -> float:
        """How well the pieces from a up to b go with a sentence."""
        if a == b:
            return _NONE
        want = max(s.size * ratio, 4)
        off = (before[b] - before[a] - want) ** 2 / (2 * _SPREAD * (want + 12))
        return fit[b] - fit[a] - min(off, 60) - 0.5 * math.log(want)

    def reach(s: Sentence, a: int) -> int:
        """The furthest end worth trying from a."""
        return min(bisect.bisect_right(before, before[a] + 3 * s.size * ratio + 120), n, a + MOST_PIECES)

    fitting = [fits(s) for s in sentences]
    near, at = [], 0.0                                  # the ends that sentence k could start at, and one more: the end
    for s in (*sentences, None):
        room = ASTRAY + SHARE * whole
        near.append((bisect.bisect_left(before, at - room), bisect.bisect_right(before, at + room)))
        at += s.size * ratio if s else 0
    ahead = [0.0] + [-math.inf] * n                     # how likely it is to get to each end, sentence by sentence
    after = None
    for k, s in enumerate(sentences):
        if k == which:
            after = ahead
        come: list[list[float]] = [[] for _ in range(n + 1)]
        for a in range(near[k][0], min(near[k][1], n + 1)):
            so_far = ahead[a]
            if so_far > -math.inf:
                for b in range(max(a, near[k + 1][0]), min(reach(s, a) + 1, near[k + 1][1])):
                    come[b].append(so_far + stretch(s, fitting[k], a, b) + (cost[b] if b > a else 0))
        ahead = [_log_sum(c) for c in come]
    behind = [-math.inf] * n + [0.0]
    for k in range(len(sentences) - 1, which, -1):
        s = sentences[k]
        behind = [_log_sum([stretch(s, fitting[k], a, b) + (cost[b] if b > a else 0) + behind[b]
                            for b in range(a, reach(s, a) + 1) if behind[b] > -math.inf])
                  if near[k][0] <= a < near[k][1] else -math.inf for a in range(n + 1)]
    s, its = sentences[which], []
    for a, so_far in enumerate(after):
        if so_far > -math.inf:
            its += [(so_far + stretch(s, fitting[which], a, b) + (cost[b] if b > a else 0) + behind[b], a, b)
                    for b in range(a, reach(s, a) + 1) if behind[b] > -math.inf]
    if not its:
        return None
    every = _log_sum([x for x, _, _ in its])
    _, a, b = max(its)
    if a == b:
        return None
    likely = 0.0                                        # that it's this one, or one that's nearly the same
    for x, c, d in its:
        both = before[min(b, d)] - before[max(a, c)]
        if both > 0 and both >= ALIKE * (before[max(b, d)] - before[min(a, c)]):
            likely += math.exp(x - every)
    if likely < LIKELY:
        return None
    while b - a > 1 and _SPEAKER.fullmatch(p.paragraphs[p.ends[a + 1][0]].strip()):     # who says it
        a += 1
    while b - a > 1 and _SPEAKER.fullmatch(p.paragraphs[p.ends[b][0]].strip()):         # or who speaks next
        b -= 1
    (i, x, _), (j, y, _) = p.ends[a], p.ends[b]
    if x >= len(paragraphs[i].rstrip()) and i < j:
        i, x = i + 1, 0
    x += len(paragraphs[i][x:]) - len(paragraphs[i][x:].lstrip(" ,;:—–"))
    return Where((i, x), (j, y), likely)


class Found(NamedTuple):
    """Where a sentence is in a passage of a translation. where: the part of the English that's of it, or None if the
    app can't tell. about: how far into the original's passage it starts, from 0 to 1. alone: whether it's all there
    is in the passage."""
    where: Where | None
    about: float
    alone: bool


class Finder:
    """Finds a text's sentences in a translation that's lined up with it."""

    def __init__(self, lined: Lined, lang: str):
        self.lined = lined
        passages = lined.numbering.passages
        at = {p[0]: k for k, p in enumerate(passages)}
        self.starts = [(at[seq], letter) for seq, letter in (c.start for c in cut(passages, lang))]
        self.common = words_of(b.text for b in lined.translation.blocks)

    def find(self, blocks: list[Block], match: Match, at: tuple[int, int], lemmas: dict,
             gloss: Callable[[str], str]) -> Found:
        """The sentence that starts `at` (passage, letter), in what Lined.passage() gave for it."""
        passages, places = self.lined.numbering.passages, self.lined.numbering.places
        end = places[match.last + 1][1:] if match.last + 1 < len(places) else (len(passages), 0)
        its, starts = sentences_of(passages, self.starts, tuple(places[match.first][1:]), tuple(end), lemmas, gloss)
        which = max(bisect.bisect_right(starts, at) - 1, 0)
        about = sum(s.size for s in its[:which]) / max(sum(s.size for s in its), 1)
        if sum(s.size > 0 for s in its) < 2:
            return Found(None, about, True)
        return Found(find([b.text for b in blocks], its, which, self.common), about, False)
