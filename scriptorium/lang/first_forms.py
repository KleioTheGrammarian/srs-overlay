"""The forms to learn first: what each case says, a noun of each of the commonest kinds, and a verb. The First weeks tab
shows them. (All the others are in the grammars.)"""
from __future__ import annotations

from typing import NamedTuple


class Table(NamedTuple):
    """A small table. section: where the grammar has it in full, by its number there."""
    title: str
    about: str
    section: str
    head: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


GRAMMAR = {"grc": "smyth", "la": "ag"}

FIRST_FORMS = {
    "grc": (
        Table("What the cases say", "English tells who does what by the order of the words. Greek does it by their endings: ὁ "
              "ἄνθρωπος τῷ θεῷ δῶρον φέρει is “the man brings the god a gift” in any order.", "",
              ("Case", "What it says", "For example"),
              (("Nominative", "who does it", "ὁ ἄνθρωπος, the man"), ("Genitive", "of, from", "τοῦ ἀνθρώπου, of the man"),
               ("Dative", "to, for, by, with", "τῷ θεῷ, to the god"), ("Accusative", "whom or what it's done to", "δῶρον, a gift"))),
        Table("The: ὁ, ἡ, τό", "Learn this one by heart first. Nouns have nearly the same endings, and as it comes before most "
              "nouns, it tells you their case even when you don't know the word.", "332",
              ("", "Masculine", "Feminine", "Neuter"),
              (("Nominative", "ὁ", "ἡ", "τό"), ("Genitive", "τοῦ", "τῆς", "τοῦ"), ("Dative", "τῷ", "τῇ", "τῷ"),
               ("Accusative", "τόν", "τήν", "τό"),
               ("Plural: nominative", "οἱ", "αἱ", "τά"), ("Genitive", "τῶν", "τῶν", "τῶν"), ("Dative", "τοῖς", "ταῖς", "τοῖς"),
               ("Accusative", "τούς", "τάς", "τά"))),
        Table("Three nouns", "Most nouns go like one of these, or have endings of their own (the third declension), which can "
              "wait.", "231",
              ("", "man", "land", "gift"),
              (("Nominative", "ἄνθρωπος", "χώρα", "δῶρον"), ("Genitive", "ἀνθρώπου", "χώρας", "δώρου"),
               ("Dative", "ἀνθρώπῳ", "χώρᾳ", "δώρῳ"), ("Accusative", "ἄνθρωπον", "χώραν", "δῶρον"),
               ("Plural: nominative", "ἄνθρωποι", "χῶραι", "δῶρα"), ("Genitive", "ἀνθρώπων", "χωρῶν", "δώρων"),
               ("Dative", "ἀνθρώποις", "χώραις", "δώροις"), ("Accusative", "ἀνθρώπους", "χώρας", "δῶρα"))),
        Table("Two verbs", "The ending says who does it, so “I” and “you” are mostly left out.", "383",
              ("", "loosen", "be"),
              (("I", "λύω", "εἰμί"), ("you", "λύεις", "εἶ"), ("he, she, it", "λύει", "ἐστί(ν)"), ("we", "λύομεν", "ἐσμέν"),
               ("you (plural)", "λύετε", "ἐστέ"), ("they", "λύουσι(ν)", "εἰσί(ν)"))),
    ),
    "la": (
        Table("What the cases say", "English tells who does what by the order of the words. Latin does it by their endings: "
              "servus puellae dōnum dat is “the slave gives the girl a gift” in any order. There's no word for “the” or “a”.",
              "",
              ("Case", "What it says", "For example"),
              (("Nominative", "who does it", "servus, the slave"), ("Genitive", "of", "servī, of the slave"),
               ("Dative", "to, for", "puellae, to the girl"), ("Accusative", "whom or what it's done to", "dōnum, a gift"),
               ("Ablative", "by, with, from", "dōnō, with a gift"))),
        Table("Three nouns", "Many nouns go like one of these. The other kinds (declensions) can wait.", "46",
              ("", "slave", "girl", "gift"),
              (("Nominative", "servus", "puella", "dōnum"), ("Genitive", "servī", "puellae", "dōnī"),
               ("Dative", "servō", "puellae", "dōnō"), ("Accusative", "servum", "puellam", "dōnum"),
               ("Ablative", "servō", "puellā", "dōnō"),
               ("Plural: nominative", "servī", "puellae", "dōna"), ("Genitive", "servōrum", "puellārum", "dōnōrum"),
               ("Dative", "servīs", "puellīs", "dōnīs"), ("Accusative", "servōs", "puellās", "dōna"),
               ("Ablative", "servīs", "puellīs", "dōnīs"))),
        Table("Two verbs", "The ending says who does it, so “I” and “you” are mostly left out.", "184",
              ("", "love", "be"),
              (("I", "amō", "sum"), ("you", "amās", "es"), ("he, she, it", "amat", "est"), ("we", "amāmus", "sumus"),
               ("you (plural)", "amātis", "estis"), ("they", "amant", "sunt"))),
    ),
}
