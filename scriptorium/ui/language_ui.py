"""What the windows say and show about each language. (What's true of it whatever shows it: lang/languages.py.)"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LanguageUI:
    """What the windows say for one language. A new language needs one of these (see
    docs/adding-a-language.md)."""
    style: str                      # the text style its words are in (bookview.py); style + "b" is the bold one
    sample: str                     # a few words of it, to show the reader's colours on (Settings)
    case_sample: tuple[tuple[str, str], ...]    # and a sentence with every case in it: (words, their case or "")
    # and one with every part of speech in it, in lines: (a word, its part of speech, as parses.WORD_CLASSES has it)
    pos_sample: tuple[tuple[tuple[str, str], ...], ...]
    example_form: str               # a form that isn't its own headword, for the word panel's explanation

    # the Library page and the import window
    starters: str                   # the starter texts
    levels: str                     # the texts at either end of the scale of levels...
    levels_alone: str               # ...and the same when it's the only language you study
    sources: str                    # where its texts come from
    read_with_model: str            # how its words are matched to headwords with its model
    read_without_model: str         # and without
    plain_is_poor: bool             # is it worth a warning when the model isn't there?
    needs_dictionaries: bool        # can't its texts be imported before its dictionaries are built?

    # setting it up, and its model in Settings
    model_choice: str               # the box to tick in the welcome window
    model_about: str                # and what's under it
    without_model: str              # what reads its texts when the model doesn't
    model_installed: str
    model_missing: str

    # where you type
    look_up_hint: str               # Dictionaries: in the empty box
    dictionary_intro: str           # and what a dictionary opens with, before you look anything up
    write_hint: str                 # Production
    caveat: str
    no_forms: str                   # when what checks a sentence isn't there yet
    no_verse: str                   # Scansion: when none of your texts are in verse
    like_capitals: str              # MnemoType: letters whose shapes are the same mistake to mix up as a capital


UI = {
    "grc": LanguageUI(
        style="g",
        sample="ἐν ἀρχῇ ἦν ὁ λόγος",
        # friend, the boy is bringing wine to his father's guest
        case_sample=(("ὦ", ""), ("φίλε,", "Voc"), ("ὁ παῖς", "Nom"), ("τῷ", "Dat"), ("τοῦ πατρὸς", "Gen"),
                     ("ξένῳ", "Dat"), ("οἶνον", "Acc"), ("φέρει", "")),
        # stranger, Socrates and I are always telling two fine stories in the agora
        pos_sample=((("ὦ", "INTJ"), ("ξένε,", "NOUN"), ("ὁ", "DET"), ("Σωκράτης", "PROPN"), ("καὶ", "CONJ"),
                     ("ἐγὼ", "PRON")),
                    (("ἀεὶ", "ADV"), ("δὴ", "PART"), ("δύο", "NUM"), ("καλοὺς", "ADJ"), ("λόγους", "NOUN"),
                     ("ἐν", "ADP"), ("ἀγορᾷ", "NOUN"), ("λέγομεν.", "VERB"))),
        example_form="ἐστί",
        starters="ten well-known Greek works (Xenophon's Anabasis, three Plato dialogues, Lysias 1, John, "
                 "the Iliad, Herodotus, Antigone, Medea)",
        levels="the Gospel of John to Pindar",
        levels_alone="1 (the Gospel of John) to 10 (Pindar)",
        sources="Greek from Perseus canonical-greekLit (classical) and First1KGreek (mostly later)",
        read_with_model="OdyCy, which reads each word in its sentence (the most accurate).",
        read_without_model="frequency lookup table (works without context, so some forms come out "
                           "wrong). OdyCy is more accurate: Install OdyCy sets it up.",
        plain_is_poor=True,
        needs_dictionaries=False,
        model_choice="With OdyCy, the accurate lemmatizer",
        model_about="Matches each word to its headword by reading its sentence: far fewer wrong "
                    "headwords. About 130 MB more to download.",
        without_model="the lookup table",
        model_installed="OdyCy: it reads each word in its sentence, so far fewer words get the wrong "
                        "headword. New Greek texts are read with it, and Practice → Production checks your "
                        "sentences with it.",
        model_missing="The lookup table: it takes each word on its own, without its sentence, so some forms "
                      "get the wrong headword. OdyCy reads each word in its sentence: about 130 MB to "
                      "download and a couple of minutes, with nothing else to install. Practice → Production "
                      "needs it.",
        look_up_hint="Type Greek, or Beta Code (lu/w, qeo/s)",
        dictionary_intro="Pick a headword on the left, or type a word above it: Greek, or Beta Code if you have no "
                         "Greek keyboard (lu/w for λύω, qeo/s for θεός). Press Enter to look up an inflected form "
                         "such as ἔλυσε. Switch to “English meaning” to find the Greek for an English word.\n\n"
                         "In an entry every Greek word is a link: click it to go to its entry, and use ← and → "
                         "(or Alt+Left and Alt+Right) to go back and forward.",
        write_hint="Type Greek, or Beta Code (o( a)/nqrwpos tre/xei). Accents are optional: the ones you leave out "
                   "are filled in.",
        caveat="Take all of this with a grain of salt. A program reads your sentence and can misread it, and its "
               "rules know only common mistakes in Attic prose: other dialects and poetry will likely set off false "
               "alarms.",
        no_forms="The table of Greek word forms isn't there yet. It's made along with your first Greek text: "
                 "import one on the Library page, then come back.",
        no_verse="There's no Greek verse among your texts yet. Add some on the Library page, such as Homer's Iliad or "
                 "Sophocles' Antigone, then come back.",
        like_capitals="ς/σ",
    ),
    "la": LanguageUI(
        style="la",
        sample="arma virumque canō Trōiae quī",
        # Marcus, the boy is gladly giving his father's friend wine at home
        case_sample=(("Mārce,", "Voc"), ("puer", "Nom"), ("patris", "Gen"), ("amīcō", "Dat"), ("vīnum", "Acc"),
                     ("domī", "Loc"), ("cum", ""), ("gaudiō", "Abl"), ("dat", "")),
        # oh Marcus, Gaius and I don't always read two good books in the forum
        pos_sample=((("ō", "INTJ"), ("Mārce,", "PROPN"), ("ego", "PRON"), ("et", "CONJ"), ("Gāius", "PROPN")),
                    (("in", "ADP"), ("forō", "NOUN"), ("duōs", "NUM"), ("bonōs", "ADJ"), ("librōs", "NOUN"),
                     ("nōn", "PART"), ("semper", "ADV"), ("legimus.", "VERB"))),
        example_form="tulit",
        starters="ten well-known Latin works (Caesar's Gallic War, Cicero against Catiline, Catullus, the Aeneid, "
                 "Ovid's Metamorphoses, Sallust's Catiline, Nepos' Hannibal, Pliny's letters, Horace's Odes, "
                 "Phaedrus)",
        levels="Nepos to Persius",
        levels_alone="1 to 10 (Nepos about 3, Vergil 7, Persius 10)",
        sources="Latin from Perseus canonical-latinLit (classical) and the Latin Bible from eBible.org",
        read_with_model="LatinCy, which reads each word in its sentence, checked against Whitaker's "
                        "Words and Lewis & Short.",
        read_without_model="Whitaker's Words, checked against Lewis and Lewis & Short. It takes each word on "
                           "its own; LatinCy reads it in its sentence.",
        plain_is_poor=False,
        needs_dictionaries=True,
        model_choice="With LatinCy, the same for Latin",
        model_about="Tells rosa from rosā by the sentence. About 155 MB more to download.",
        without_model="Whitaker's Words alone",
        model_installed="LatinCy: it reads each word in its sentence, and Whitaker's Words says which forms the "
                        "word can have. New Latin texts are read with it, and Practice → Production checks your "
                        "sentences with it.",
        model_missing="Whitaker's Words: it takes each word on its own, without its sentence, so it can't tell "
                      "rosa from rosā. LatinCy reads each word in its sentence: about 155 MB to download and a "
                      "couple of minutes, with nothing else to install. Practice → Production needs it for Latin.",
        look_up_hint="Type a Latin word (amo, virtus); u/v and macrons don't matter",
        dictionary_intro="Pick a headword on the left, or type a word above it (u or v, i or j, with or without "
                         "macrons). Press Enter to look up an inflected form such as tulit or virumque. Switch to "
                         "“English meaning” to find the Latin for an English word.\n\n"
                         "In an entry every word of a Latin quotation, and every Greek word, is a link: click it to "
                         "go to its entry, and use ← and → (or Alt+Left and Alt+Right) to go back and forward.",
        write_hint="Type Latin. Long marks are optional, and u/v don't matter.",
        caveat="Take all of this with a grain of salt. A program reads your sentence and can misread it, and its "
               "rules know only common mistakes in classical prose: poetry, early and later Latin will likely set "
               "off false alarms.",
        no_forms="The table of Latin word forms isn't there yet. It comes with the Latin dictionaries.",
        no_verse="There's no Latin verse among your texts yet. Add some on the Library page, such as the Aeneid or Ovid's "
                 "Metamorphoses, then come back.",
        like_capitals="",
    ),
}
