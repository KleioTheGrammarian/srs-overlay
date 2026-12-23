"""Grammar terms in plain English: "aorist", what it means, and an example. For the parse of a word in the reader (point
at a term) and the window that lists them all (ui/terms_window.py)."""
from __future__ import annotations

import re
from typing import NamedTuple


class Term(NamedTuple):
    """A term: what it means, and an example by language. It has none for a language that hasn't got the thing."""
    what: str
    examples: dict[str, str]


def _t(what: str, grc: str = "", la: str = "") -> Term:
    return Term(what, {lang: e for lang, e in (("grc", grc), ("la", la)) if e})


# by subject, in the order a beginner meets them. The names in the first six are as a parse has them (parses.py)
SUBJECTS: dict[str, dict[str, Term]] = {
    "Kinds of word": {
        "noun": _t("A word for a person, a place, a thing or an idea. Its ending changes with its part in the sentence.",
                   "λόγος, word; πόλις, city", "rēx, king; urbs, city"),
        "verb": _t("A word for what someone does or what happens. Its ending says who does it and when.",
                   "λύω, I set free; λύει, he or she sets free", "amō, I love; amat, he or she loves"),
        "adjective": _t("A word that describes a noun. It has the same gender, number and case as its noun.",
                        "ἀγαθὸς ἀνήρ, a good man; ἀγαθὴ γυνή, a good woman", "bonus vir, a good man; bona fēmina, a good woman"),
        "adverb": _t("A word that says how, when or where. Its form doesn't change.",
                     "καλῶς, well; νῦν, now", "bene, well; nunc, now"),
        "pronoun": _t("A word that stands in for a noun: I, this one, who, someone.",
                      "ἐγώ, I; οὗτος, this man; τίς; who?", "ego, I; hic, this man; quis? who?"),
        "article": _t("The word for “the”. Greek often has it where English hasn't: with names, and with ideas.",
                      "ὁ ἄνθρωπος, the man; ὁ Σωκράτης, Socrates; ἡ ἀρετή, virtue"),
        "preposition": _t("A small word before a noun, such as in, from or with. Each has its noun in a certain case, or means "
                          "something else with each case.",
                          "ἐν τῇ πόλει, in the city; εἰς τὴν πόλιν, into the city", "in urbe, in the city; in urbem, into the city"),
        "conjunction": _t("A word that joins words or clauses: and, but, because, if, when.",
                          "καί, and; εἰ, if; ὅτε, when", "et, and; sī, if; quod, because"),
        "particle": _t("A small word that shows how a sentence follows from the last one, or gives it a tone. Many are best left "
                       "out in English.",
                       "μέν … δέ, on the one hand … on the other; γάρ, for; γε, at least", "nōn, not; -ne, which makes a question"),
        "interjection": _t("A cry or a call that stands outside the sentence.", "ὦ, O; οἴμοι, alas!", "ō, oh; heu, alas!"),
        "numeral": _t("A number.", "τρεῖς, three; τρίτος, third", "trēs, three; tertius, third"),
        "proper name": _t("The name of a person, a people or a place.", "Σωκράτης, Socrates; Ἀθῆναι, Athens",
                          "Caesar; Rōma, Rome"),
    },
    "Case": {
        "nominative": _t("The case of the subject: who does it, or who is something.",
                         "ὁ ἵππος τρέχει, the horse runs", "equus currit, the horse runs"),
        "genitive": _t("The “of” case: whose it is, or what it's part of.",
                       "ὁ τοῦ ἀνδρὸς οἶκος, the man's house. After some prepositions it's “from”: ἐκ τῆς πόλεως, out of the city",
                       "domus rēgis, the king's house; pars urbis, part of the city"),
        "dative": _t("The “to” or “for” case: who is given something, or has the good or harm of it.",
                     "δίδωμι τῷ παιδί, I give to the child. It's also “with” a tool and “at” a time: λίθῳ, with a stone",
                     "puerō dō, I give to the boy"),
        "accusative": _t("The case of the direct object: who or what it's done to. It also says how long, and with some "
                         "prepositions, where to.", "ὁρῶ τὸν ἵππον, I see the horse", "equum videō, I see the horse"),
        "vocative": _t("The case for calling someone.", "ὦ Σώκρατες, Socrates!", "Mārce, Marcus!"),
        "ablative": _t("The “by, with or from” case: how or with what it's done, when, and from where.", "",
                       "gladiō, with a sword; prīmā lūce, at first light; ab urbe, from the city"),
        "locative": _t("“At” a place. Only names of towns and small islands have it, and a few other words.", "",
                       "Rōmae, at Rome; domī, at home"),
    },
    "Number and gender": {
        "singular": _t("One.", "ὁ ἵππος, the horse", "equus, a horse"),
        "plural": _t("More than one.", "οἱ ἵπποι, the horses", "equī, horses"),
        "dual": _t("Two, mostly a pair. It's common in Homer, and rarer in Attic, which can use the plural too.",
                   "τὼ ὀφθαλμώ, the two eyes"),
        "masculine": _t("One of the three kinds of noun. Men are masculine, but so are many things. It decides the form of the "
                        "noun's adjectives.", "ὁ ποταμός, the river", "fluvius magnus, a great river"),
        "feminine": _t("One of the three kinds of noun. Women are feminine, but so are many things and ideas. It decides the form "
                       "of the noun's adjectives.", "ἡ θάλαττα, the sea", "via longa, a long road"),
        "neuter": _t("The third kind of noun, neither masculine nor feminine: mostly things. The nominative and the accusative are "
                     "always the same.", "τὸ δῶρον, the gift. In the plural its verb is singular: τὰ ζῷα τρέχει, the animals run",
                     "dōnum, a gift; dōna, gifts"),
    },
    "Person and voice": {
        "1st": _t("The one speaking: I, or we.", "λύω, I set free; λύομεν, we set free", "amō, I love; amāmus, we love"),
        "2nd": _t("The one spoken to: you.", "λύεις and, for several, λύετε, you set free", "amās and, for several, amātis, you love"),
        "3rd": _t("Anyone else: he, she, it or they.", "λύει, he or she sets free; λύουσι, they set free",
                  "amat, he or she loves; amant, they love"),
        "active": _t("The subject does it.", "λύει, he sets free", "amat, he loves"),
        "middle": _t("The subject does it to or for itself. Some verbs have only this, and mean something quite ordinary.",
                     "λούομαι, I wash (myself); λύομαι, I ransom: I get someone set free for myself; ἔρχομαι, I go"),
        "passive": _t("It's done to the subject.", "ἐλύθην, I was set free",
                      "amor, I'm loved. Some verbs look passive and aren't: loquor, I speak"),
        "middle/passive": _t("The form can be either, and only the sentence says which. The two look the same in the present, the "
                             "imperfect and the perfect.", "λύεται, he ransoms, or he's being set free"),
    },
    "Tense": {
        "present": _t("What's happening now, or what always happens.", "λύω, I'm setting free, or I set free",
                      "amō, I love, or I'm loving"),
        "imperfect": _t("What was going on, or used to happen.", "ἔλυον, I was setting free", "amābam, I was loving, or I used to love"),
        "future": _t("What's going to happen.", "λύσω, I'll set free", "amābō, I'll love"),
        "aorist": _t("Greek's plain past: it happened, without saying how long it took. In the other moods it isn't about the past, "
                     "but about doing it once.", "ἔλυσα, I set free; λῦσον, set free!"),
        "perfect": _t("What has been done.", "λέλυκα, I've set free, and they're free now",
                      "amāvī, I've loved, or just I loved: Latin uses it for both"),
        "pluperfect": _t("What had already been done before something else in the past.", "ἐλελύκη, I had set free",
                         "amāveram, I had loved"),
        "future perfect": _t("What will have been done by then.", "λελύσεται, it will have been set free. Rare in Greek",
                             "amāverō, I'll have loved. Common after “if” and “when” in talk of the future"),
    },
    "Mood and other forms": {
        "indicative": _t("The mood for saying what is so, or asking whether it is.", "λύει, he sets free", "amat, he loves"),
        "subjunctive": _t("The mood for what's wanted, feared or possible, not for what is so.",
                          "λύωμεν, let's set free; ἵνα λύῃ, so that he sets free", "amēmus, let's love; ut amet, so that he loves"),
        "optative": _t("The mood for wishes, and with ἄν for what might be. It also takes the subjunctive's place after a verb in "
                       "the past.", "εἴθε λύοι, if only he'd set free!; λύοι ἄν, he might set free"),
        "imperative": _t("The mood for telling someone to do something.", "λῦε, set free!", "amā, love!"),
        "infinitive": _t("The “to do” form: the verb used as a noun, without saying who.", "λύειν, to set free", "amāre, to love"),
        "participle": _t("The verb used as an adjective: doing it, or having done it.",
                         "λύων, setting free; λύσας, having set free", "amāns, loving; amātus, loved, or having been loved"),
        "gerund": _t("The verb used as a noun: the doing of it.", "", "ars amandī, the art of loving; ad pugnandum, for fighting"),
        "gerundive": _t("An adjective made from a verb, for what is to be done.", "",
                        "Carthāgō dēlenda est, Carthage must be destroyed; ad urbem capiendam, to capture the city"),
        "supine": _t("A form in -tum, to say what someone goes to do, or in -tū, after an adjective.", "",
                     "auxilium petītum vēnērunt, they came to ask for help; mīrābile dictū, amazing to say"),
        "comparative": _t("More so. Also “rather” or “too”.", "σοφώτερος, wiser, or rather wise", "altior, higher, or rather high"),
        "superlative": _t("Most so. Also “very”.", "σοφώτατος, wisest, or very wise", "altissimus, highest, or very high"),
    },
    "Kinds of verb and pronoun": {
        "deponent verb": _t("A verb that looks middle or passive but means something active.", "ἔρχομαι, I go; βούλομαι, I want",
                            "sequor, I follow; loquor, I speak"),
        "impersonal verb": _t("A verb with no one as its subject. English has “it”.", "δεῖ, it's necessary; ἔξεστι, it's allowed",
                              "licet, it's allowed; pluit, it's raining"),
        "contract verb": _t("A verb whose stem ends in α, ε or ο, which runs together with its ending.",
                            "φιλέω, I love, is said φιλῶ; τιμάω, I honour, τιμῶ"),
        "-μι verb": _t("One of a few very common verbs with endings of their own.", "τίθημι, I put; δίδωμι, I give; εἰμί, I am"),
        "second aorist": _t("An aorist made on another stem, with the imperfect's endings. It means what any aorist does.",
                            "λείπω, I leave; ἔλιπον, I left"),
        "verbal adjective": _t("An adjective made from a verb: in -τέος, what must be done; in -τός, what's done or can be.",
                               "λυτέος, to be set free; γραπτός, written", "The gerundive: amandus, to be loved"),
        "personal pronoun": _t("I, you, he, she, we, they. Mostly left out as a subject, as the verb's ending says it.",
                               "ἐγώ, I; σύ, you; ἡμεῖς, we", "ego, I; tū, you; nōs, we"),
        "possessive": _t("My, your, our: whose it is.", "ἐμός, my; ἡμέτερος, our", "meus, my; noster, our"),
        "reflexive pronoun": _t("One that points back to the subject: myself, themselves.", "ἑαυτόν, himself", "sē, himself, herself or themselves"),
        "demonstrative": _t("One that points at something: this, that.", "οὗτος and ὅδε, this; ἐκεῖνος, that", "hic, this; ille, that"),
        "relative pronoun": _t("Who, which or that, when it adds more about a noun.", "ὁ ἀνὴρ ὃν εἶδον, the man whom I saw",
                               "vir quem vīdī, the man whom I saw"),
        "interrogative": _t("One that asks: who? what? which?", "τίς; who? With its accent always acute", "quis? who?"),
        "indefinite": _t("Someone, anything: one that doesn't say which.", "τις, someone. With no accent of its own", "aliquis, someone"),
    },
    "How words are made": {
        "headword": _t("The form a word is listed under in a dictionary.", "λύω, for ἔλυσα; λόγος, for λόγου", "amō, for amāvit; rēx, for rēgem"),
        "stem": _t("The part of a word that stays the same while its endings change.", "λογ- in λόγος, λόγου, λόγοι",
                   "rēg- in rēgis, rēgem, rēgēs"),
        "declension": _t("The set of endings a noun or an adjective takes for its cases. There are a few, and each has many words.",
                         "First: χώρα, land. Second: λόγος, word. Third: φύλαξ, guard",
                         "First: puella, girl. Second: dominus, master. Third: rēx, king. Fourth: manus, hand. Fifth: rēs, thing"),
        "conjugation": _t("The set of endings a verb takes.", "λύω's and τίθημι's are the two main ones",
                          "First: amō, amāre. Second: moneō, monēre. Third: regō, regere. Fourth: audiō, audīre"),
        "principal parts": _t("The few forms of a verb that all its others are made from.",
                              "λύω, λύσω, ἔλυσα, λέλυκα, λέλυμαι, ἐλύθην: present, future, aorist, perfect, perfect middle, aorist passive",
                              "amō, amāre, amāvī, amātum: I love, to love, I loved, loved"),
        "augment": _t("What marks a past tense at a verb's beginning: ἐ-, or a longer first vowel.", "λύω, ἔλυον; ἄγω, ἦγον"),
        "reduplication": _t("The first sound said twice, for the perfect.", "λύω, λέλυκα", "currō, I run; cucurrī, I ran"),
        "enclitic": _t("A word said together with the one before it, with no stress of its own.", "λόγος τις, some word",
                       "-que, and: senātus populusque, the senate and the people"),
        "elision": _t("A last vowel dropped before another vowel.", "ἀλλ’ ἐγώ, for ἀλλὰ ἐγώ",
                      "In verse, without being written: multum ille is said mult’ ille"),
        "crasis": _t("Two words run together into one.", "κἀγώ, for καὶ ἐγώ"),
        "agreement": _t("Matching: an adjective has its noun's gender, number and case, and a verb its subject's person and number.",
                        "σοφοὶ ἄνδρες λέγουσιν, wise men say", "bonī virī dīcunt, good men say"),
    },
    "Sentences": {
        "subject": _t("Who or what does it, or is something. It's in the nominative.", "ὁ παῖς τρέχει, the boy runs", "puer currit, the boy runs"),
        "object": _t("Who or what it's done to, mostly in the accusative.", "ὁ παῖς τὸν ἵππον ὁρᾷ, the boy sees the horse",
                     "puer equum videt, the boy sees the horse"),
        "clause": _t("A part of a sentence with a verb of its own.", "ὅτε ἦλθεν, when he came", "cum vēnisset, when he had come"),
        "apposition": _t("A second noun beside the first, saying who or what it is. It's in the same case.",
                         "Κῦρος ὁ βασιλεύς, Cyrus the king", "Cicerō cōnsul, Cicero the consul"),
        "purpose clause": _t("One that says what for: so that.", "ἔρχεται ἵνα μάθῃ, he comes so that he may learn",
                             "venit ut discat, he comes so that he may learn"),
        "result clause": _t("One that says what comes of it: so … that.", "οὕτω σοφός ἐστιν ὥστε πάντα οἶδεν, he's so wise that he knows everything",
                            "tam sapiēns est ut omnia sciat, he's so wise that he knows everything"),
        "condition": _t("An “if”, and what follows from it.", "εἰ ἦλθεν, εἶδεν ἄν, if he had come, he'd have seen",
                        "sī vēnisset, vīdisset, if he had come, he'd have seen"),
        "indirect statement": _t("What someone says or thinks, told by someone else: he says that …",
                                 "λέγει ὅτι ἦλθεν, or φησὶν ἐλθεῖν, he says that he came", "dīcit eum vēnisse, he says that he came"),
        "genitive absolute": _t("A noun and a participle, both genitive, that stand apart from the sentence and say when or why.",
                                "τοῦ ἡλίου ἀνατείλαντος, when the sun had risen"),
        "ablative absolute": _t("A noun and a participle, both ablative, that stand apart from the sentence and say when or why.", "",
                                "urbe captā, when the city had been captured"),
    },
    "Verse": {
        "scansion": _t("A line's pattern of long (–) and short (⏑) syllables.", "μῆνιν ἄειδε θεά: – ⏑ ⏑ – ⏑ ⏑ –",
                       "arma virumque canō: – ⏑ ⏑ – ⏑ ⏑ –"),
        "hexameter": _t("The line of epic, with six feet. Each is a long and two shorts (a dactyl) or two longs (a spondee).",
                        "Homer's and Hesiod's", "Vergil's, and Ovid's in the Metamorphoses"),
        "caesura": _t("The place inside a line where one word ends and you can pause.", "μῆνιν ἄειδε θεὰ ‖ Πηληϊάδεω Ἀχιλῆος",
                      "arma virumque canō ‖ Trōiae quī prīmus ab ōrīs"),
    },
}
TERMS = {name: term for terms in SUBJECTS.values() for name, term in terms.items()}
_IN_A_PARSE = [name for subject in list(SUBJECTS)[:6] for name in SUBJECTS[subject]]
_PIECE = re.compile("(" + "|".join(rf"(?<!\w){re.escape(n)}(?!\w)" for n in sorted(_IN_A_PARSE, key=len, reverse=True)) + ")")


def pieces(parse: str) -> list[tuple[str, str]]:
    """A parse (parses.describe_morph) cut into its words: [(what it says, the term it is, or "")]"""
    out = []
    for k, piece in enumerate(_PIECE.split(parse)):
        if k % 2:
            out.append((piece, piece))
        else:
            out += [(word, "") for word in piece.split()]
    return out
