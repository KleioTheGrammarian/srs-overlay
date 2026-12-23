"""The letters of Greek and Latin, and how each was said, in plain words: what the Practice page's Letters tab shows.

Greek is as Athens spoke it about 400 BC, and Latin as educated Romans did in Cicero's day, after W. S. Allen's Vox Graeca
and Vox Latina (sounds.py has the same Greek for a computer to say). Many classes say some letters otherwise, and church
Latin does: `often` has that, as you'll hear it.

There's no recording of any of this yet. Each letter has a `key`, which is what a recording of it is to be called
(recording())."""
from __future__ import annotations

import os
import random
from typing import NamedTuple

from scriptorium import paths

RECORDINGS = os.path.join(paths.RESOURCES, "sounds")


class Letter(NamedTuple):
    """A letter, a pair of them or a mark. like: the sound, as short as it can be said; more: what else there is to know;
    often: how many people say it today; trap: what it looks like to somebody who only knows English."""
    key: str
    shown: str
    name: str
    ipa: str
    like: str
    more: str = ""
    often: str = ""
    example: str = ""
    meaning: str = ""
    trap: str = ""


class Group(NamedTuple):
    """Letters that belong together. quiz: whether they can be asked."""
    key: str
    name: str
    about: str
    letters: tuple[Letter, ...]
    quiz: bool = True


class Alphabet(NamedTuple):
    """What there is of a language. often: what to call the other way of saying them. first: the group to learn before
    anything else."""
    about: str
    often: str
    first: str
    groups: tuple[Group, ...]

    def letters(self) -> list[Letter]:
        """All of them, in order."""
        return [x for g in self.groups for x in g.letters]


GREEK = Alphabet(
    "As Athens said them about 400 BC, as far as it can be worked out. Many classes say a few of them otherwise, and that's "
    "fine too: choose one way and keep to it.",
    "In many classes", "alphabet",
    (Group("alphabet", "The alphabet", "Twenty-four letters. Most texts are in small letters, so learn those first.", (
        Letter("alpha", "Α α", "ἄλφα, alpha", "a, aː", "the a in father",
               "Long or short: the long one is held about twice as long, and both are written the same.",
               example="ἀγορά", meaning="marketplace"),
        Letter("beta", "Β β", "βῆτα, beta", "b", "the b in bad", example="βίος", meaning="life"),
        Letter("gamma", "Γ γ", "γάμμα, gamma", "ɡ, ŋ", "the g in got",
               "Before γ, κ, χ or ξ it's the ng in sing: ἄγγελος is said ang-gelos.", example="γυνή", meaning="woman",
               trap="the y in yes"),
        Letter("delta", "Δ δ", "δέλτα, delta", "d", "the d in dog", example="δῶρον", meaning="gift"),
        Letter("epsilon", "Ε ε", "ἒ ψιλόν, epsilon", "e", "the e in pet", "Always short.", example="ἐγώ", meaning="I"),
        Letter("zeta", "Ζ ζ", "ζῆτα, zeta", "zd", "the sd in wisdom", often="the dz in adze, or the z in zoo",
               example="ζῷον", meaning="living thing"),
        Letter("eta", "Η η", "ἦτα, eta", "ɛː", "the e in there, held long",
               "Always long. The capital looks like an H, but it's this vowel.", often="the a in late", example="μήτηρ",
               meaning="mother", trap="the n in no"),
        Letter("theta", "Θ θ", "θῆτα, theta", "tʰ", "the t in top, with a puff of breath", often="the th in thin",
               example="θεός", meaning="god"),
        Letter("iota", "Ι ι", "ἰῶτα, iota", "i, iː", "the i in machine", "Long or short, and written the same.",
               often="the i in sit, when it's short", example="βίος", meaning="life"),
        Letter("kappa", "Κ κ", "κάππα, kappa", "k", "the k in sky", "With no puff of breath after it.", example="καλός",
               meaning="beautiful, fine"),
        Letter("lambda", "Λ λ", "λάμβδα, lambda", "l", "the l in leap", example="λόγος", meaning="word, speech, reason",
               trap="the y in yes"),
        Letter("mu", "Μ μ", "μῦ, mu", "m", "the m in map", example="μῦθος", meaning="story", trap="the u in put"),
        Letter("nu", "Ν ν", "νῦ, nu", "n", "the n in no", example="νόμος", meaning="law, custom", trap="the v in vine"),
        Letter("xi", "Ξ ξ", "ξῖ, xi", "ks", "the x in box", "Also at the start of a word.", example="ξένος",
               meaning="stranger, guest"),
        Letter("omicron", "Ο ο", "ὂ μικρόν, omicron", "o", "the o in pot", "Always short, and never the oh of go.",
               example="ὀλίγος", meaning="little, few"),
        Letter("pi", "Π π", "πῖ, pi", "p", "the p in spot", "With no puff of breath after it.", example="πόλις",
               meaning="city", trap="the n in no"),
        Letter("rho", "Ρ ρ", "ῥῶ, rho", "r", "a rolled r", "At the start of a word it always has a rough breathing, ῥ, and is "
               "said with breath.", example="ῥήτωρ", meaning="speaker", trap="the p in spot"),
        Letter("sigma", "Σ σ ς", "σῖγμα, sigma", "s, z", "the s in sing",
               "At the end of a word it's written ς. Before β, γ, δ or μ it's the z in zoo: κόσμος.", example="σοφός",
               meaning="wise", trap="the o in pot"),
        Letter("tau", "Τ τ", "ταῦ, tau", "t", "the t in stop", "With no puff of breath after it.", example="τέχνη",
               meaning="skill, art"),
        Letter("upsilon", "Υ υ", "ὖ ψιλόν, upsilon", "y, yː", "the u in French tu",
               "Say ee with your lips rounded. Long or short, and written the same.", often="the u in put, or the oo in moon",
               example="φύσις", meaning="nature", trap="the v in vine"),
        Letter("phi", "Φ φ", "φῖ, phi", "pʰ", "the p in pot, with a puff of breath", often="the f in fat", example="φίλος",
               meaning="friend"),
        Letter("chi", "Χ χ", "χῖ, chi", "kʰ", "the k in kit, with a puff of breath", often="the ch in Scottish loch",
               example="χρόνος", meaning="time", trap="the x in box"),
        Letter("psi", "Ψ ψ", "ψῖ, psi", "ps", "the ps in lapse", "Also at the start of a word.", example="ψυχή",
               meaning="soul, life"),
        Letter("omega", "Ω ω", "ὦ μέγα, omega", "ɔː", "the aw in saw, held long", "Always long.", often="the o in go",
               example="φωνή", meaning="voice", trap="the w in wine"),
    )), Group("diphthongs", "Two vowels as one", "Two vowels said together, in one syllable (diphthongs).", (
        Letter("ai", "αι", "alpha iota", "ai̯", "the i in fine", example="καί", meaning="and"),
        Letter("ei", "ει", "epsilon iota", "eː", "the é in French été, held long", "One long sound, and not a glide.",
               often="the ay in day", example="εἰμί", meaning="I am"),
        Letter("oi", "οι", "omicron iota", "oi̯", "the oi in oil", example="οἶκος", meaning="house"),
        Letter("ui", "υι", "upsilon iota", "yi̯", "the ui in French huit", "Rare.", often="the wi in twin", example="υἱός",
               meaning="son"),
        Letter("au", "αυ", "alpha upsilon", "au̯", "the ow in cow", example="αὐτός", meaning="self; he"),
        Letter("eu", "ευ", "epsilon upsilon", "eu̯", "the e in pet running into oo", "Both in one syllable.",
               often="the eu in feud", example="εὖ", meaning="well"),
        Letter("eu_long", "ηυ", "eta upsilon", "ɛːu̯", "a long eta running into oo", "Rare: mostly in the past tense of verbs in "
               "ευ- and αυ-.", often="the eu in feud", example="ηὗρον", meaning="I found"),
        Letter("ou", "ου", "omicron upsilon", "uː", "the oo in moon", example="οὐρανός", meaning="sky"),
        Letter("iota_subscript", "ᾳ ῃ ῳ", "with iota subscript", "aːi̯ ɛːi̯ ɔːi̯", "a long vowel running into a short i",
               "The small ι below was written beside the vowel, and said, in 400 BC. Later it fell silent. It matters for "
               "reading: it often marks a dative.", often="like the vowel without it", example="λόγῳ",
               meaning="by a word"),
    )), Group("breathings", "Breathings", "Every word that starts with a vowel has one of these over it (on the second letter of two). "
              "A capital has it in front.", (
        Letter("rough", "ἁ", "rough breathing", "h", "the h in hat, before the vowel", "It opens to the right, like a c.",
               example="ἕξ", meaning="six", trap="nothing: the word starts with its vowel"),
        Letter("smooth", "ἀ", "smooth breathing", "", "nothing: the word starts with its vowel",
               "It opens to the left, like a comma.", example="ἐκ", meaning="out of", trap="the h in hat, before the vowel"),
    )), Group("accents", "Accents", "They show where the voice went up: Greek had a tune where English has a loud syllable. Nearly every "
              "word has one.", (
        Letter("acute", "ά", "acute", "", "the voice goes up", "On a long vowel it climbs through it.",
               often="that syllable is said louder", example="λόγος", meaning="word"),
        Letter("circumflex", "ᾶ", "circumflex", "", "the voice goes up and comes down again",
               "Only on a long vowel, as it takes time. Some books print it as a wave, others as a curve.", often="that syllable is said louder",
               example="δῶρον", meaning="gift"),
        Letter("grave", "ὰ", "grave", "", "the voice stays down",
               "An acute on a word's last syllable turns into this before another word: καλός, but καλὸς ἀνήρ.",
               often="that syllable is said louder", example="καὶ", meaning="and"),
    )), Group("marks", "Other marks", "", (
        Letter("question", ";", "question mark", "", "a question mark", "It looks like our semicolon.", example="τίς;",
               meaning="who?", trap="a semicolon"),
        Letter("raised_dot", "·", "raised dot", "", "a semicolon or a colon", example="ἔλεγε·", meaning="he said:",
               trap="a full stop"),
        Letter("apostrophe", "’", "apostrophe", "", "a vowel was left out", "It's dropped before a vowel: ἀλλ’ ἐγώ is ἀλλὰ ἐγώ.",
               example="ἀλλ’ ἐγώ", meaning="but I"),
        Letter("diaeresis", "ϊ", "two dots", "", "this vowel is said by itself", "It doesn't belong with the one before it: "
               "three syllables, not two.", example="πραΰς", meaning="gentle"),
    ))))

LATIN = Alphabet(
    "As educated Romans said them in Cicero's day. Church Latin, which you'll hear in music and in some schools, says a few "
    "of them as Italian does.",
    "In church Latin", "consonants",
    (Group("vowels", "Vowels", "Each is long or short, and long ones are held about twice as long. A dictionary marks them with a line "
           "(ā); most texts don't.", (
        Letter("a", "a, ā", "a", "a, aː", "the a in father", "Short, it's nearer the u in cup.", example="aqua",
               meaning="water"),
        Letter("e", "e, ē", "e", "ɛ, eː", "the e in pet", "Long, it's the é of French été, held long.",
               example="vēnī", meaning="I came"),
        Letter("i", "i, ī", "i", "ɪ, iː", "the i in sit", "Long, it's the i in machine.", example="vīnum", meaning="wine"),
        Letter("o", "o, ō", "o", "ɔ, oː", "the o in pot", "Long, it's the o in go without the glide at its end.",
               example="nōmen", meaning="name"),
        Letter("u", "u, ū", "u", "ʊ, uː", "the u in put", "Long, it's the oo in moon.", example="lūna", meaning="moon"),
        Letter("y", "y", "y", "y", "the u in French tu", "Only in words from Greek.", often="like i", example="nympha",
               meaning="nymph", trap="the y in yes"),
    )), Group("diphthongs", "Two vowels as one", "Two vowels said together, in one syllable (diphthongs). Other pairs are said apart: "
              "de-us, fī-li-a.", (
        Letter("ae", "ae", "a e", "ai̯", "the i in fine", often="the e in pet", example="Caesar", meaning="Caesar",
               trap="the a in late"),
        Letter("au", "au", "a u", "au̯", "the ow in cow", example="aurum", meaning="gold", trap="the aw in saw"),
        Letter("oe", "oe", "o e", "oi̯", "the oi in oil", often="the e in pet", example="poena", meaning="punishment",
               trap="the o in go"),
        Letter("ei", "ei", "e i", "ei̯", "the ei in reign", "Rare as one sound.", example="deinde", meaning="then, next"),
        Letter("eu", "eu", "e u", "eu̯", "the e in pet running into oo", "Rare.", example="heu", meaning="alas"),
        Letter("ui", "ui", "u i", "ui̯", "the oo in moon running into i", "Only in a few words, such as cui, huic and hui.",
               example="huic", meaning="to this one"),
    )), Group("consonants", "Consonants", "The ones that aren't as in English. The others, b d f l m n p, nearly are.", (
        Letter("c", "c", "c", "k", "the k in sky", "Always, and never an s: Cicerō is said Kikeroh.",
               often="the ch in church, before e, i, ae or oe", example="Cicerō", meaning="Cicero", trap="the s in sing"),
        Letter("g", "g", "g", "ɡ", "the g in got", "Always. gn is the ngn in hangnail: magnus.",
               often="the j in jet, before e or i; gn is the ny in canyon", example="genus", meaning="birth, kind",
               trap="the j in jet"),
        Letter("h", "h", "h", "h", "the h in hat, but lighter", often="nothing", example="homō", meaning="human being"),
        Letter("i_consonant", "i, j", "i before a vowel", "j", "the y in yes",
               "At the start of a word before a vowel, and between vowels. Some books print it j.", example="iam",
               meaning="now, already", trap="the j in jet"),
        Letter("v", "v, u", "v", "w", "the w in wine", "Some books print it u: uinum is vīnum.", often="the v in vine",
               example="via", meaning="road", trap="the v in vine"),
        Letter("qu", "qu", "q u", "kʷ", "the qu in quick", example="quis", meaning="who?"),
        Letter("r", "r", "r", "r", "a rolled r", example="rēx", meaning="king"),
        Letter("s", "s", "s", "s", "the s in sing", "Always, also between vowels: rosa.", often="nearer a z, between vowels",
               example="rosa", meaning="rose", trap="the z in zoo"),
        Letter("t", "t", "t", "t", "the t in stop", "Always: nātiō is said nah-ti-oh.",
               often="ts, in ti before a vowel: grātia", example="nātiō", meaning="people, nation", trap="the sh in ship"),
        Letter("m_final", "-m", "m at the end", "", "hardly said: the vowel before it goes through the nose",
               often="the m in map", example="multum", meaning="much"),
        Letter("ch", "ch, ph, th", "c, p or t with h", "kʰ, pʰ, tʰ", "k, p or t with a puff of breath", "In words from Greek.",
               often="ph is an f", example="philosophia", meaning="philosophy", trap="the ch in church"),
        Letter("x", "x", "x", "ks", "the x in box", example="lūx", meaning="light"),
        Letter("double", "ll, tt, nn…", "two of a consonant", "", "said twice as long", "annus is a year, but anus an old woman.",
               example="annus", meaning="year"),
    )), Group("stress", "Which syllable is loud", "Latin was said with one syllable louder, as English is. Three rules cover nearly every "
              "word.", (
        Letter("stress_two", "ró-sa", "two syllables", "", "the first one", example="rosa", meaning="rose"),
        Letter("stress_long", "a-mí-cus", "three or more, the last but one long", "", "the last but one",
               "It's long if its vowel is, or if two consonants follow it: pu-el-la.", example="amīcus", meaning="friend"),
        Letter("stress_short", "fí-li-a", "three or more, the last but one short", "", "the one before that",
               example="fīlia", meaning="daughter"),
    ), quiz=False)))

ALPHABETS = {"grc": GREEK, "la": LATIN}
CHOICES = 4                 # answers to choose from in the quiz


def recording(lang: str, letter: Letter) -> str | None:
    """The file with a recording of a letter, if there is one."""
    path = os.path.join(RECORDINGS, lang, letter.key + ".wav")
    return path if os.path.exists(path) else None


def question(letter: Letter, group: Group, rng: random.Random | None = None) -> list[str]:
    """What to choose from when a letter is asked: its sound and up to three wrong ones, what it looks like first of all,
    in no order."""
    rng = rng or random
    others = list(dict.fromkeys(x.like for x in group.letters if x.like not in (letter.like, letter.trap)))
    wrong = [letter.trap] if letter.trap else []
    wrong += rng.sample(others, min(len(others), CHOICES - 1 - len(wrong)))
    out = [letter.like, *wrong]
    rng.shuffle(out)
    return out
