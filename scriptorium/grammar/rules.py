"""Which sections of the grammars a word in a text belongs to, by its headword and its form.

Written by hand from the two books' contents. A topic is what a word is ("the optative",
"ἐπί", "verbs of remembering") and the sections about it. It says which sections there are
to choose from, never which use this is: nothing in the texts marks a genitive as
possessive, so the panel lists the uses of the genitive. What can be seen from the text is
marked: an ἄν in the same sentence, the case after a preposition.

Each topic is T(title, what it matches, sections):

  what it matches
      "word word"                 headwords (accents count in Greek; macrons don't in Latin)
      "'quam", "qui !quamquam"    the word as it's written; every form of qui but that one
      "ADP: word word"            the same, only as that part of speech
      "Mood=Opt", "Case=Gen&VerbForm=-"
                                  features; -  means it has none, a|b either, !x not x
      "~τέος"                     how the headword or the form ends
  sections, a line each
      1824-1834 with ἄν: what might or would happen | ἄν κέ
                                  a section (through a later one), what it's about, and
                                  after the bar what in the sentence points to it: any of
                                  these headwords (cum/SCONJ: as that part of speech), 'forms,
                                  or @Case=Gen&Number=Sing features (Number== the same as the
                                  word's own), where
          ἄν                      anywhere in the sentence but the word itself
          before: after:          earlier, later in it
          near: shortly:          within four words of it; within the two before it
          beside:                 on either side, with no other verb or start of a clause between
          prev:                   the word just before
          last: next:             the word before, after, past any particles and adverbs
          verb:                   the next verb with a mood
          self:                   the word itself
          case:                   the case a preposition has here
          a + b, not a            both; the opposite
      !2065 ...                   only listed when its cue is there
      ?1972 ...                   its cue is marked here, but not put under the text: checked against texts
                                  parsed by hand (treebanks), such a guess was right less than 60% of the time
      -509 ...                    can't be told apart in a text, so not something to search for
      ~504 ...                    a search for it takes words that only could be it
      1689/gen                    the part of 1689 about the genitive
      221=ab                      the paragraph of 221 that starts with ab

links.py reads these tables; tests/test_grammar_links.py checks every section exists.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class T:
    """One topic as it's written in the tables below. The top of this file explains how to read and write
    them."""
    title: str              # "The optative"
    match: str
    lines: str
    many: str = ""          # what a list of them is called: "optatives" (default: the title)
    kind: str = field(default="")


# ==================================================================== Smyth

TIME = "ἡμέρα νύξ ἔτος ἐνιαυτός μήν χειμών θέρος ἑσπέρα χρόνος ὥρα ἔαρ ὄρθρος"
PREPOSITIONS = [("ἀμφί", "1681", "gen dat acc"), ("ἀνά", "1682", "dat acc"), ("ἀντί", "1683", "gen"),
                ("ἀπό", "1684", "gen"), ("διά", "1685", "gen acc"), ("εἰς", "1686", "acc"), ("ἐν", "1687", "dat"),
                ("ἐκ", "1688", "gen"), ("ἐπί", "1689", "gen dat acc"), ("κατά", "1690", "gen acc"),
                ("μετά", "1691", "gen dat acc"), ("παρά", "1692", "gen dat acc"), ("περί", "1693", "gen dat acc"),
                ("πρό", "1694", "gen"), ("πρός", "1695", "gen dat acc"), ("σύν", "1696", "dat"),
                ("ὑπέρ", "1697", "gen acc"), ("ὑπό", "1698", "gen dat acc")]
OF_GENITIVE = " ".join(p for p, _, cases in PREPOSITIONS if "gen" in cases)
FEARING = "φοβέω δείδω δέδοικα φοβέομαι ὀκνέω κίνδυνος"

SMYTH = [
    # ------------------------------------------------------------ cases
    T("The genitive", "Case=Gen", f"""
        1289-1296 overview
        1297-1305 possession or belonging
        1306-1319 the whole something is part of
        1323-1324 material or contents
        1325-1327 measure
        1328-1335 the subject or object of a noun's action
        1336-1337 value
        1339-1371 with verbs: sharing, touching, remembering, hearing, ruling
        1372-1374 price
        1375-1379 the charge, with verbs of accusing
        1392-1400 separation
        1401-1404 difference and comparison, with verbs
        ?1431-1436 comparison, with comparatives | near: @Degree=Cmp
        1405-1409 cause
        1410-1411 source
        1412-1430 with adjectives
        1437-1443 with adverbs
        1444-1447 time within which | self: {TIME}
        ?-2070-2075 genitive absolute | near: @Case=Gen&VerbForm=Part&Number==&Gender== + not prev: ὁ + not self: ὅς ὅστις ὅσος""",
      "genitives"),
    T("The dative", "Case=Dat", f"""
        1450-1459 overview
        1460-1468 with verbs of helping, obeying, trusting, meeting
        1469-1473 the indirect object
        ?1476-1480 possession | εἰμί γίγνομαι ὑπάρχω
        1481-1485 for whose advantage or disadvantage
        1486-1487 a speaker's feeling | self: ἐγώ σύ
        ?1488-1494 the agent, with a perfect passive or -τέος | near: @Tense=Pres&Voice=Pass&Aspect=Perf @VerbForm=Gdv
        1495-1498 whose point of view
        1499-1502 with adjectives
        1507-1512 instrument or means
        1513-1516 manner
        1517-1520 cause
        1521-1528 accompaniment
        1531-1538 place
        1539-1543 time when | self: {TIME}
        1544-1550 with compound verbs""", "datives"),
    T("The accusative", "Case=Acc", f"""
        1551-1562 overview
        1590-1599 the direct object
        1563-1577 a noun of the verb's own meaning (cognate)
        1580-1587 how long or how far | self: {TIME} στάδιον στάδιος παρασάγγης σταθμός ὁδός
        1588-1589 the goal, in poetry
        1600-1605 in respect of what
        1606-1611 as an adverb
        1612-1633 two accusatives with one verb
        ?1972-1981 the subject of an infinitive | near: @VerbForm=Inf + not prev: ὁ
        2076-2078 accusative absolute""", "accusatives"),
    T("The vocative", "Case=Voc", "1283-1288 overview", "vocatives"),
    T("The nominative", "Case=Nom&VerbForm=-", """
        938-943 overview
        910-911 in the predicate""", "nominatives"),
    T("The dual", "Number=Dual", """
        999 the dual of nouns
        954-957 a dual subject and its verb""", "duals"),
    # ------------------------------------------------------------ adjectives, article, pronouns
    T("The comparative", "Degree=Cmp", """
        1066-1084 overview
        1069-1070 followed by the genitive or ἤ | beside: ἤ
        ?1431-1436 the genitive with it | near: @Case=Gen
        1513-1514 by how much (dative)""", "comparatives"),
    T("The superlative", "Degree=Sup", """
        1085-1093 overview
        1086-1087 strengthened with ὡς or ὅτι | prev: ὡς ὅτι
        ?1315 with a genitive of the whole | near: @Case=Gen""", "superlatives"),
    T("The article", "DET: ὁ", """
        1099-1117 where it comes from; as a pronoun
        ?1106-1112 ὁ μέν … ὁ δέ | next: μέν δέ
        1118-1121 marking something known
        1122-1124 marking a class
        1131-1135 with abstract nouns
        1136-1142 with proper names
        1153 making a noun of another word
        1154-1167 between article and noun (attributive position)
        1168-1171 outside them (predicate position)
        2049-2053 with a participle | next: @VerbForm=Part&Case==
        2025-2037 with an infinitive | self: 'το 'του 'τω + next: @VerbForm=Inf""", "articles"),
    T("ὁ as a pronoun", "PRON: ὁ", """
        1100-1105 in Homer
        1106-1112 in Attic prose"""),
    T("Personal pronouns", "ἐγώ σύ ἡμεῖς ὑμεῖς", """
        1190-1195 when they're said
        !?1486-1487 the dative for a speaker's feeling | self: @Case=Dat"""),
    T("ἕ, σφεῖς, μιν", "ἕ σφεῖς μιν νιν οὗ", """
        1228-1229 of the subject of the main clause
        1190-1195 personal pronouns"""),
    T("Possessive pronouns", "ἐμός σός ἡμέτερος ὑμέτερος σφέτερος ἑός", "1196-1203 overview"),
    T("αὐτός", "αὐτός", """
        1204-1208 overview
        1206-1209 self
        1210-1211 the same, after the article | prev: ὁ
        1212-1217 him, her, it"""),
    T("Reflexive pronouns", "ἑαυτοῦ ἐμαυτοῦ σεαυτοῦ σαυτοῦ", """
        1218-1232 overview
        1225-1229 of the main clause's subject"""),
    T("Demonstratives", "οὗτος ὅδε ἐκεῖνος τοιοῦτος τοιόσδε τοσοῦτος τοσόσδε κεῖνος", """
        1238-1261 overview
        1240-1245 οὗτος, ὅδε and ἐκεῖνος compared
        1176-1181 with the article"""),
    T("τίς; who?", "τίς ποῖος πόσος πότερος", """
        1262-1265 overview
        2636-2646 questions
        2663-2670 indirect questions"""),
    T("τις, someone", "τις", "1266-1270 overview"),
    T("ἄλλος and ἕτερος", "ἄλλος ἕτερος", "1271-1276 overview"),
    T("ἀλλήλων, each other", "ἀλλήλων", "1277-1278 overview"),
    T("Relative pronouns", "PRON: ὅς ὅστις ὅσος οἷος ὅσπερ ὅστε ὁπόσος ὁποῖος ὁπότερος", """
        2488-2500 relative clauses
        2501-2502 agreeing with what it refers to
        2509-2521 when what it refers to is left out
        2522-2538 its case attracted
        ?2554 of purpose | verb: @Tense=Fut
        2555 of cause
        2556-2559 of result
        2560-2573 of condition, as whoever | next: ἄν κέ
        2663-2670 in indirect questions | self: ὅστις ὁπόσος ὁποῖος ὁπότερος"""),
    T("οὐδείς and μηδείς", "οὐδείς μηδείς", """
        2736 overview
        2760-2762 with another negative | beside: οὐ μή οὐδέ μηδέ οὔτε μήτε οὐδείς μηδείς"""),
    T("πᾶς", "πᾶς ἅπας σύμπας", "1174 with and without the article"),
    # ------------------------------------------------------------ moods
    T("The subjunctive", "Mood=Sub", f"""
        1795-1812 overview
        1797-1799 let us …
        1800-1804 don't …! (with μή) | shortly: μή μηδέ μηδείς + self: @Tense=Past&Aspect=Perf + not {FEARING} + not before: ἵνα ὅπως ὡς ὄφρα ἐάν ἤν εἰ ἄν ὅς ὅστις οὐ
        1805-1808 what are we to do?
        2193-2206 purpose, after ἵνα, ὅπως, ὡς | beside: ἵνα ὅπως ὄφρα + not beside: ἄν κέ
        2221-2232 after verbs of fearing | beside: μή + {FEARING}
        2323-2328 if … (future), after ἐάν | beside: ἐάν ἤν + @Tense=Fut @Mood=Imp @Mood=Opt
        2337-2339 if ever … (general), after ἐάν | beside: ἐάν ἤν + @Tense=Pres&Aspect=-&Mood=Ind + not @Tense=Fut @Mood=Imp @Mood=Opt
        2401-2403 when …, until … (future) | beside: ὅταν ἐπειδάν ἐπήν ἐπάν ὁπόταν ἕως μέχρι πρίν + @Tense=Fut @Mood=Imp
        2410-2412 whenever … | beside: ὅταν ἐπειδάν ἐπήν ἐπάν ὁπόταν ὅτε ὁπότε + not @Tense=Fut @Mood=Imp
        2567 whoever … | beside: ὅς ὅστις ὅσος οἷος ὅσπερ + before: ἄν κέ
        2754-2756 οὐ μή: it surely won't … | οὐ + μή""", "subjunctives"),
    T("The optative", "Mood=Opt", f"""
        1814-1820 a wish
        1824-1834 with ἄν: what might or would happen | ἄν κέ + not beside: εἰ
        ?2193-2206 purpose, after ἵνα, ὅπως, ὡς | beside: ἵνα ὅπως ὡς ὄφρα + not beside: ἄν κέ
        2221-2232 after verbs of fearing | beside: μή + {FEARING}
        2329-2334 if … should … | before: εἰ + ἄν κέ + not beside: ἄν κέ
        ?2340-2341 if ever …, in the past | beside: εἰ + @Tense=Past&Aspect=Imp&Mood=Ind + not ἄν κέ
        ?2404-2408 when …, until … | before: ὅτε ὁπότε ἐπεί ἐπειδή ἕως πρίν
        ?2414-2417 whenever …, in the past | beside: ὅτε ὁπότε ἐπεί ἐπειδή
        2599-2609 what someone said, after a past tense | beside: ὅτι ὡς + not beside: ἄν κέ
        ?2677-2679 what someone asked | before: τίς ὅστις εἰ ὅπως πότερον""", "optatives"),
    T("The imperative", "Mood=Imp", """
        1835-1839 commands
        1840-1844 prohibitions, with μή | shortly: μή μηδέ μήτε μηδείς""", "imperatives"),
    T("An indicative with ἄν", "Mood=Ind&Tense=Past|Pqp", """
        !1784-1789 what would have happened | beside: ἄν κέ + not self: φημί
        !1790-1794 what used to happen | beside: ἄν κέ + not self: φημί
        !2302-2320 in an unreal condition | beside: ἄν κέ + εἰ + not self: φημί""", "indicatives"),
    # ------------------------------------------------------------ tenses
    T("The present", "Tense=Pres&Aspect=-&Mood=Ind", """
        1875-1888 overview
        1876 what usually happens
        1883-1884 telling the past as present""", "presents"),
    T("The imperfect", "Tense=Past&Aspect=Imp&Mood=Ind", """
        1889-1909 overview
        1893-1894 what used to happen
        1895-1897 what was attempted
        1900-1901 starting to""", "imperfects"),
    T("The future", "Tense=Fut&Aspect=-&Mood=Ind", "1910-1922 overview", "futures"),
    T("The aorist", "Tense=Past&Aspect=Perf&Mood=Ind", """
        1923-1944 overview
        1924-1926 starting to (verbs of state)
        1927-1929 a course of action as one whole
        1931-1935 a general truth""", "aorists"),
    T("The perfect", "Tense=Pres&Aspect=Perf&Mood=Ind", """
        1945-1951 overview
        1946-1947 with a present meaning""", "perfects"),
    T("The pluperfect", "Tense=Pqp&Mood=Ind", "1952-1954 overview", "pluperfects"),
    T("The future perfect", "Tense=Fut&Aspect=Perf", "1955-1958 overview", "future perfects"),
    T("Its tense outside the indicative", "Mood=Sub|Opt|Imp", "1859-1864 kind of action, not time"),
    # ------------------------------------------------------------ verbal nouns
    T("The infinitive", "VerbForm=Inf", """
        1966-1971 overview
        ?1972-1981 its subject | @Case=Acc
        1984-1988 as a subject | beside: δεῖ χρή ἔξεστι δέω πρέπω προσήκω
        1991-1999 after verbs of wishing and commanding | beside: βούλομαι ἐθέλω κελεύω δέομαι ἀξιόω πειράω ἐάω πείθω συμβουλεύω
        2000 after being able, having to | beside: δύναμαι οἷός ἔχω ἐπίσταμαι
        2001-2007 after adjectives, adverbs and nouns
        2008-2011 of purpose and result
        2013-2015 as a command or wish
        2016-2024 after verbs of saying and thinking | beside: φημί οἴομαι νομίζω ἡγέομαι δοκέω λέγω ἐλπίζω ὑπισχνέομαι
        2025-2037 with the article | last: 'το 'του 'τω
        2260-2272 after ὥστε | beside: ὥστε
        2453-2457 after πρίν | beside: πρίν
        ?1845-1849 with ἄν | near: ἄν κέ""", "infinitives"),
    T("The participle", "VerbForm=Part", f"""
        2039-2048 overview
        2049-2053 as an adjective or, with the article, a noun | last: ὁ
        2054-2069 saying how, when or why
        2061 when
        2064 because
        !2065 in order to (future) | self: @Tense=Fut + not last: ὁ
        2066 although | before: καίπερ
        2067 if
        2086 with ὡς: the reason someone gave | shortly: ὡς ἅτε
        !2070-2075 genitive absolute | self: @Case=Gen + near: @Case=Gen&Number==&VerbForm=- + not shortly: ὁ {OF_GENITIVE} + not near: ἀκούω πυνθάνομαι αἰσθάνομαι
        !?2076-2078 accusative absolute | self: δεῖ ἔξεστι δοκέω πάρειμι δέω
        2088-2093 completing a verb
        2096 with τυγχάνω, λανθάνω, φθάνω | beside: τυγχάνω λανθάνω φθάνω
        ?2098-2099 with verbs of beginning and stopping | beside: ἄρχω παύω λήγω ἀπολείπω διαλείπω κάμνω ἀνέχω
        ?2100 with verbs of rejoicing and grieving | beside: χαίρω ἥδομαι τέρπω ἄχθομαι αἰσχύνομαι
        ?2106-2109 with verbs of knowing and showing | beside: οἶδα γιγνώσκω μανθάνω δείκνυμι δηλόω φαίνω ἀγνοέω δῆλος
        2110-2115 with verbs of perceiving | self: @Case=Acc|Gen + beside: ὁράω ἀκούω αἰσθάνομαι πυνθάνομαι εὑρίσκω καταλαμβάνω
        ?1845-1849 with ἄν | near: ἄν κέ
        1872-1874 its tense""", "participles"),
    T("The -τέος adjective", "~τέος", "2149-2152 what must be done", "-τέος adjectives"),
    # ------------------------------------------------------------ voices
    T("The middle", "Voice=Mid&Deponent=-", """
        1713-1718 overview
        1719-1724 doing it for oneself
        1725 having it done""", "middles"),
    T("The passive", "Voice=Pass&Deponent=-", "1735-1758 overview", "passives"),
    # ------------------------------------------------------------ verbs that take a case
    T("Verbs of sharing", "μετέχω μεταδίδωμι μέτεστι κοινωνέω μεταλαμβάνω", "1343-1344 with the genitive"),
    T("Verbs of touching and trying", "ἅπτω πειράω ψαύω ἀντιλαμβάνω ἀντέχω ἐπιλαμβάνω συλλαμβάνω",
      "1345-1346 with the genitive"),
    T("Verbs of beginning", "ἄρχω", "1348 with the genitive"),
    T("Verbs of reaching and obtaining", "τυγχάνω ἐφικνέομαι ἐξικνέομαι λαγχάνω κυρέω κληρονομέω ἀποτυγχάνω",
      "1350-1352 with the genitive"),
    T("Verbs of remembering and caring", "μιμνήσκω ἀναμιμνήσκω ἐπιλανθάνομαι μνημονεύω ἀμνημονέω κήδω φροντίζω "
      "ἐπιμελέομαι μέλω μεταμέλω ἀμελέω ὀλιγωρέω ἐντρέπω ἐνθυμέομαι καταμελέω", "1356-1360 with the genitive"),
    T("Verbs of hearing and perceiving", "ἀκούω κλύω ἀκροάομαι πυνθάνομαι αἰσθάνομαι ὀσφραίνομαι",
      "1361-1368 with the genitive"),
    T("Verbs of filling", "πίμπλημι ἐμπίμπλημι ἐμπίπλημι ἀναπίμπλημι πληρόω πλήθω γέμω εὐπορέω", "1369 with the genitive"),
    T("Verbs of ruling and leading", "ἄρχω κρατέω ἡγέομαι ἡγεμονεύω ἀνάσσω βασιλεύω στρατηγέω τυραννεύω τυραννέω", "1370-1371 with the genitive"),
    T("Verbs of buying and selling", "ὠνέομαι πωλέω ἀποδίδωμι πιπράσκω ἀξιόω", "1372-1374 the price in the genitive"),
    T("Verbs of accusing", "κατηγορέω αἰτιάομαι διώκω γράφω ἁλίσκομαι φεύγω καταγιγνώσκω καταδικάζω "
      "καταψηφίζω καταψηφίζομαι κατακρίνω",
      """1375-1379 the charge in the genitive
         1385 those with κατα- | self: κατηγορέω καταγιγνώσκω καταδικάζω καταψηφίζω καταψηφίζομαι κατακρίνω"""),
    T("Verbs of separating and lacking", "ἀπέχω παύω ἀπορέω στέρομαι στερέω ἀποστερέω ἀπαλλάσσω κωλύω λήγω εἴργω "
      "ἐλευθερόω ἁμαρτάνω ψεύδω", "1392-1396 with the genitive"),
    T("δέω, δέομαι, δεῖ", "δέω δεῖ δέομαι", """
        1397-1400 with the genitive
        1985-1986 δεῖ with the infinitive | beside: @VerbForm=Inf"""),
    T("Verbs of differing and surpassing", "διαφέρω ἡττάομαι ἡσσάομαι ὑστερέω πλεονεκτέω περιγίγνομαι λείπω",
      "1401-1404 with the genitive"),
    T("Verbs of wonder, envy and anger", "θαυμάζω ἄγαμαι ζηλόω εὐδαιμονίζω ἐπαινέω μέμφομαι φθονέω ὀργίζω",
      "1405-1409 the cause in the genitive"),
    T("Verbs of helping, pleasing and threatening", "βοηθέω λυσιτελέω ἀρέσκω χαλεπαίνω ὀργίζω ἀπειλέω φθονέω ἐνοχλέω",
      "1461-1462 with the dative"),
    T("Verbs of meeting and yielding", "ἀπαντάω εἴκω ὑπείκω πλησιάζω πελάζω ὑποχωρέω", "1463 with the dative"),
    T("Verbs of obeying, trusting and advising", "πείθω δουλεύω πιστεύω συμβουλεύω παραινέω ὑπακούω ἀπιστέω "
      "παρακελεύομαι προστάσσω", "1464 with the dative"),
    T("κελεύω", "κελεύω", "1465 with the accusative, or in Homer the dative"),
    T("Verbs of being like, or fitting", "ἔοικα πρέπω ὁμοιόω", "1466 with the dative"),
    T("χράομαι", "χράομαι", "1509 with the dative"),
    T("Verbs of following", "ἕπομαι ἀκολουθέω", "1524 with the dative"),
    T("Verbs of fighting and dealing with", "μάχομαι πολεμέω ἀγωνίζομαι διαλέγομαι ὁμιλέω ἐρίζω σπένδω",
      "1523 with the dative"),
    T("Verbs of asking, teaching and taking away", "ἐρωτάω αἰτέω διδάσκω ἀποστερέω κρύπτω πράσσω ἐκδύω ἐνδύω "
      "ἀμφιέννυμι ἀναμιμνήσκω ἀφαιρέω", "1628-1633 with two accusatives"),
    T("Verbs of calling, making and choosing", "καλέω ὀνομάζω αἱρέω ἀποδείκνυμι καθίστημι", "1613-1618 "
      "with an object and what it's called or made"),
    T("τυγχάνω, λανθάνω, φθάνω", "τυγχάνω λανθάνω φθάνω", "2096 with a participle | beside: @VerbForm=Part"),
    # ------------------------------------------------------------ irregular verbs
    T("εἰμί", "εἰμί", "768-772 its forms"),
    T("εἶμι", "εἶμι", "773-776 its forms"),
    T("ἵημι", "ἵημι ἀφίημι ἐφίημι μεθίημι προίημι", "777-782 its forms"),
    T("φημί", "φημί", "783-788 its forms"),
    T("ἧμαι", "ἧμαι κάθημαι", "789-790 its forms"),
    T("κεῖμαι", "κεῖμαι κατάκειμαι", "791 its forms"),
    T("ἠμί", "ἠμί", "792 its forms"),
    T("χρή", "χρή", """
        793 its forms
        1985-1986 with the infinitive | beside: @VerbForm=Inf"""),
    T("οἶδα", "οἶδα", "794-799 its forms"),
    T("τίθημι, ἵστημι, δίδωμι", "τίθημι ἵστημι δίδωμι", "416 their forms"),
    # ------------------------------------------------------------ conjunctions and particles
    T("ἄν", "ἄν κέ", """
        1761-1767 overview
        1824-1834 with the optative | near: @Mood=Opt
        1784-1794 with the indicative | near: @Mood=Ind&Tense=Past|Pqp
        1768 with the subjunctive, in clauses | verb: @Mood=Sub
        1845-1849 with an infinitive or participle
        2283 in ἐάν"""),
    T("οὐ and μή", "οὐ μή", """
        2688-2701 overview
        2702 where μή is used | self: μή
        2711-2727 with an infinitive | next: @VerbForm=Inf
        2728-2734 with a participle | next: @VerbForm=Part
        2739-2749 after verbs of denying and preventing
        ?2754-2758 οὐ μή | self: οὐ + next: μή
        !?2754-2758 οὐ μή | self: μή + prev: οὐ
        2760-2762 several in one clause
        2221-2232 μή after verbs of fearing | self: μή + before: φοβέω δείδω δέδοικα φοβέομαι
        2651 in questions"""),
    T("οὐδέ and μηδέ", "οὐδέ μηδέ", "2930-2941 overview"),
    T("οὔτε and μήτε", "οὔτε μήτε", "2942-2950 overview"),
    T("ἵνα", "ἵνα", "2193-2206 in order that"),
    T("ὅπως", "ὅπως", """
        2929 overview
        2193-2206 in order that
        2209-2219 after verbs of effort | beside: ἐπιμελέομαι σκοπέω πράσσω μέλω σκέπτομαι σπουδάζω μηχανάομαι φροντίζω"""),
    T("ὄφρα", "ὄφρα", """
        2193-2206 in order that
        2383-2394 while, until"""),
    T("ὡς", "ὡς", """
        2988-3001 overview
        2086 with a participle | next: @VerbForm=Part
        ?2193-2206 in order that | verb: @Mood=Sub @Mood=Opt
        2577-2588 that …
        2240-2248 since …
        1086-1087 with a superlative | next: @Degree=Sup
        3002 like (accented)
        3003 to (a person)"""),
    T("ὥστε", "ὥστε", """
        2249-2259 overview
        2260-2272 with the infinitive | beside: @VerbForm=Inf
        2273-2278 with a finite verb"""),
    T("ὅτι", "ὅτι", """
        2577-2588 that …
        2240-2248 because …"""),
    T("διότι", "διότι διόπερ οὕνεκα ὁτιή", "2240-2248 because …"),
    T("εἰ", "εἰ εἴπερ", """
        2280-2288 overview
        2297 the kinds of condition, in a table
        2298-2301 present and past | verb: @Mood=Ind&Tense=Pres|Past|Pqp + not ἄν κέ + not prev: ὥσπερ
        2302-2320 unreal | ἄν κέ + verb: @Mood=Ind&Tense=Past|Pqp + not @Mood=Opt
        2329-2334 if … should | verb: @Mood=Opt + ἄν κέ
        ?2340-2341 if ever, in the past | verb: @Mood=Opt + @Tense=Past&Aspect=Imp&Mood=Ind + not ἄν κέ
        2671-2674 whether …"""),
    T("ἐάν", "ἐάν ἤν ἐάνπερ", """
        2283 its forms
        2323-2328 future conditions
        2337-2339 general conditions"""),
    T("εἴτε", "εἴτε", "2852-2855 overview"),
    T("ἐπεί and ἐπειδή", "ἐπεί ἐπειδή ἐπείπερ", """
        2383-2394 when, after
        2395-2397 with a past tense | verb: @Mood=Ind
        2240-2248 since"""),
    T("ὅτε, ὁπότε, ἡνίκα", "ὅτε ὁπότε ἡνίκα εὖτε ἦμος", """
        2383-2394 when
        2395-2397 with a past tense | verb: @Mood=Ind
        ?2414-2417 whenever, in the past | verb: @Mood=Opt"""),
    T("ὅταν and ἐπειδάν", "ὅταν ἐπειδάν ἐπήν ἐπάν ὁπόταν", """
        2401-2403 when, in the future
        2410-2412 whenever"""),
    T("ἕως, μέχρι, ἄχρι", "ἕως μέχρι ἄχρι ἔστε εἷος", """
        2418-2421 until, for a purpose
        2422-2424 so long as, while
        2425-2429 until"""),
    T("πρίν", "πρίν πάρος", """
        2430-2440 overview
        ?2441-2442 with the indicative | verb: @Mood=Ind
        2443-2447 with the subjunctive | verb: @Mood=Sub
        2453-2457 with the infinitive | after: @VerbForm=Inf + beside: @VerbForm=Inf"""),
    T("καίπερ", "καίπερ", """
        2083-2085 with a participle
        2892 overview"""),
    T("ὥσπερ", "ὥσπερ καθάπερ", "2462-2473 comparing"),
    T("πότερον", "πότερον πότερος", """
        2656-2661 whether … or, in a question
        2675 in an indirect question"""),
    T("ἆρα", "ἆρα", "2650-2655 asking a question"),
    T("ἀλλά", "ἀλλά", "2775-2786 overview"),
    T("ἄρα", "ἄρα ῥα", "2787-2799 overview"),
    T("ἀτάρ", "ἀτάρ αὐτάρ", "2801 overview"),
    T("αὖ", "αὖ αὖτε", "2802 overview"),
    T("γάρ", "γάρ", "2803-2820 overview"),
    T("γε", "γε", "2821-2829 overview"),
    T("γοῦν", "γοῦν", "2830-2833 overview"),
    T("δέ", "δέ", "2834-2839 overview"),
    T("δή", "δή", "2840-2847 overview"),
    T("δῆτα, δήπου, δῆθεν", "δῆτα δήπου δῆθεν", "2848-2851 overview"),
    T("ἤ", "ἤ", """
        2856-2863 overview
        1069-1070 than, after a comparative | near: @Degree=Cmp"""),
    T("ἦ", "ἦ", """
        2864-2866 overview
        2650 asking a question"""),
    T("ἠδέ", "ἠδέ ἰδέ", "2867 overview"),
    T("καί", "καί", """
        2868 overview
        2869-2880 and
        2881-2891 also, even"""),
    T("καίτοι", "καίτοι", "2893 overview"),
    T("μά and νή", "μά νή ναί", """
        2894 μά
        2922-2923 ναί and νή
        1596 swearing by (accusative)"""),
    T("μέν", "μέν", "2895-2916 overview"),
    T("μέντοι", "μέντοι", "2917-2919 overview"),
    T("μήν", "PART ADV: μήν", "2920-2921 overview"),
    T("νῦν", "νῦν νυν", "2924-2928 overview"),
    T("οὐκοῦν", "οὐκοῦν οὔκουν", "2951-2954 overview"),
    T("οὖν", "οὖν", "2955-2964 overview"),
    T("περ", "πέρ περ", "2965 overview"),
    T("πλήν", "πλήν", "2966 overview"),
    T("τε", "τε", "2967-2983 overview"),
    T("τοι", "PART ADV: τοι", "2984-2987 overview"),
    T("τοίνυν, τοιγάρ", "τοίνυν τοιγάρ τοιγαροῦν τοιγάρτοι", "2987 overview"),
    T("Prepositions with the genitive only", "ADP: ἄνευ ἕνεκα πλήν χωρίς μεταξύ μέχρι ἄχρι πέραν ἐγγύς εἴσω ἔξω "
      "ἐντός ἐκτός ἔμπροσθεν ὄπισθεν πρόσθεν χάριν ἄτερ", "1700 the list"),
    T("ἅμα", "ἅμα ὁμοῦ", """
        1701 with the dative
        2081 with a participle | next: @VerbForm=Part"""),
]
for _word, _n, _cases in PREPOSITIONS:
    SMYTH.append(T(_word, f"ADP: {_word}", f"{_n} overview\n" + "\n".join(
        f"{_n}/{c} with the {name} | case: {c.capitalize()}" for c, name in
        (("gen", "genitive"), ("dat", "dative"), ("acc", "accusative")) if c in _cases.split()), kind="prep"))


# ==================================================================== Allen and Greenough

LA_TIME = "dies nox annus mensis hora tempus hiems aestas uer uesper biduum triduum saeculum aetas"
AD_VERBS = ("abutor deutor defungor defruor perfruor perfungor utor fruor fungor potior uescor")
TAKES_ABLATIVE = "ab cum de ex in pro sine sub"

AG = [
    # ------------------------------------------------------------ cases
    T("The genitive", "Case=Gen", """
        341-342 overview
        343 possession
        344 material
        345 quality
        346 the whole something is part of
        347-348 the object of a feeling or action
        349 with adjectives
        ?350-351 with verbs of remembering | beside: memini obliuiscor reminiscor admoneo
        ?352-353 with verbs of accusing | beside: accuso arguo damno absoluo condemno
        ?354 with verbs of pity and shame | beside: misereo misereor miseret paeniteo paenitet piget pudet taedet miseresco
        355 with interest and refert | 'interest refert
        356 with verbs of plenty and want
        417 how much something is worth
        -504 of a gerund or gerundive | self: @VerbForm=Gdv""", "genitives"),
    T("The dative", "Case=Dat", """
        360 overview
        361-365 the indirect object
        366-369 with verbs of trusting, pleasing, obeying, sparing
        370-372 with compound verbs
        ?373 possession | sum desum
        ?374-375 the agent, with a gerundive | near: @VerbForm=Gdv
        376-379 for whom, or from whose point of view
        380 a speaker's feeling | self: ego tu nos uos
        381 taking away from
        ?382 purpose | sum do
        383-385 with adjectives
        -505 of a gerund or gerundive | self: @VerbForm=Gdv""", "datives"),
    T("The accusative", "Case=Acc", f"""
        386 overview
        387-389 the direct object
        390 a noun of the verb's own meaning (cognate)
        391-396 two accusatives
        397 as an adverb, of respect, in exclamations
        423-424 how long | self: {LA_TIME}
        425 how far | self: passus pes mille
        427 the place to which | self: domus rus
        ?459 the subject of an infinitive | near: @VerbForm=Inf
        -506 of a gerund or gerundive, with ad | self: @VerbForm=Gdv""", "accusatives"),
    T("The ablative", "Case=Abl", f"""
        398-399 overview
        400-402 separation
        403 source and material
        404 cause
        ?405 the agent, with ab | before: ab
        ?406-407 comparison | near: @Degree=Cmp
        408-409 means or instrument
        ?410 with utor, fruor, fungor, potior, vescor | beside: {AD_VERBS}
        ?411 with opus and usus | beside: 'opus 'usus
        412 manner
        ?413 accompaniment | near: 'cum
        ?414 by how much, with a comparative | near: @Degree=Cmp
        415 quality
        416 price
        418 in what respect
        -419-420 ablative absolute | beside: @Case=Abl&VerbForm=Part&Number== + not shortly: {TAKES_ABLATIVE}
        423-424 time when | self: {LA_TIME}
        426-429 place
        -507 of a gerund or gerundive | self: @VerbForm=Gdv""", "ablatives"),
    T("The locative", "Case=Loc", """
        421-422 overview
        427 at a town, at home""", "locatives"),
    T("The vocative", "Case=Voc", "340 overview", "vocatives"),
    T("The nominative", "Case=Nom&VerbForm=-", """
        339 the subject
        283-284 in the predicate""", "nominatives"),
    # ------------------------------------------------------------ adjectives and pronouns
    T("The comparative", "Degree=Cmp", """
        291-292 overview
        ?406 followed by an ablative | near: @Case=Abl
        407 followed by quam | after: 'quam
        ?414 by how much (ablative) | near: @Case=Abl""", "comparatives"),
    T("The superlative", "Degree=Sup", "291-293 overview", "superlatives"),
    T("Personal pronouns", "ego tu nos uos", "295 overview"),
    T("hic, iste, ille, is", "PRON DET: hic iste ille is olle", "296-297 overview"),
    T("idem and ipse", "idem ipse", "298 overview"),
    T("se and suus", "sui suus", """
        299 overview
        300 in a subordinate clause
        301 special uses"""),
    T("Possessive pronouns", "meus tuus noster uester suus", "302 overview"),
    T("qui, quae, quod", "PRON: qui !quamquam !quamuis", """
        303-307 agreeing with what it refers to
        308 special uses
        519-520 of condition
        ?531 of purpose | verb: @Mood=Sub
        ?534-535 of characteristic | verb: @Mood=Sub
        ?540 of cause | verb: @Mood=Sub
        333 as a question word"""),
    T("quis", "PRON: quis quisnam", """
        333 in questions
        ?573-576 in indirect questions | verb: @Mood=Sub
        310 meaning anyone | prev: si ne nisi num"""),
    T("aliquis, quidam, quispiam", "aliquis quidam quispiam aliqui", "310-311 overview"),
    T("quisquam, quivis, quilibet", "quisquam quiuis quilibet ullus !quamquam !quamuis", "311-312 overview"),
    T("quisque and uterque", "quisque uterque", "313 overview"),
    T("nemo", "nemo", "314 overview"),
    T("alius and alter", "alius alter ceteri ceterus reliquus", "315 overview"),
    T("quicumque and quisquis", "quicumque quisquis", """
        310 overview
        519-520 in general conditions"""),
    # ------------------------------------------------------------ moods
    T("The subjunctive", "Mood=Sub", """
        438 overview
        439-440 let …, or granting that …
        441-442 a wish | before: utinam
        443-444 what am I to do?
        445-447 what might or would happen
        ?529-533 purpose, after ut, ne, qui | beside: ut ne qui quo neue neu
        ?534-535 of characteristic, after qui | beside: qui
        ?536-538 result, after ut | before: ut + before: tam ita tantus sic adeo talis tot
        ?563-566 after verbs of asking and commanding | beside: ut ne + rogo oro peto impero hortor moneo postulo mando persuadeo
        564 after verbs of fearing | beside: ne ut + timeo uereor metuo
        546-549 after cum: when, since, although | beside: cum/SCONJ
        551 after antequam, priusquam | beside: antequam priusquam
        ?553 until: after dum, quoad | beside: dum quoad donec
        558-559 after quin, quominus | beside: quin quominus
        573-576 indirect questions | beside: quis cur quomodo unde quando num utrum an quantus qualis quot uter + not prev: si ne nisi num + not before: si ut ne cum
        516-517 in conditions | beside: si nisi ni sin seu siue
        524 as if … | before: quasi tamquam uelut ceu
        ?527 although … | beside: 'quamuis licet 'quamquam etsi
        ?528 provided that … | beside: dum modo dummodo
        ?583 in a clause inside indirect discourse | beside: qui quod quia quoniam + @VerbForm=Inf
        593 drawn in by another subjunctive
        480-485 its tense""", "subjunctives"),
    T("The imperative", "Mood=Imp", """
        448 commands
        449 the future imperative
        450 how to say don't""", "imperatives"),
    # ------------------------------------------------------------ tenses
    T("The present", "Tense=Pres&Aspect=-&Mood=Ind", """
        465 overview
        466 with iam diu, since … | 'diu 'dudum 'pridem 'iamdiu 'iamdudum 'iampridem
        467 what's attempted
        469 telling the past as present""", "presents"),
    T("The imperfect", "Tense=Past&Aspect=Imp&Mood=Ind", "470-471 overview", "imperfects"),
    T("The future", "Tense=Fut&Aspect=-&Mood=Ind", "472 overview", "futures"),
    T("The perfect", "Tense=Pres|Past&Aspect=Perf&Mood=Ind", """
        473 overview
        474-475 what is no more; general truths
        476 with a present meaning | self: odi memini noui nosco coepi consuesco""", "perfects"),
    T("The pluperfect", "Tense=Pqp&Mood=Ind", "477 overview", "pluperfects"),
    T("The future perfect", "Tense=Fut&Aspect=Perf&Mood=Ind", "478 overview", "future perfects"),
    # ------------------------------------------------------------ verbal nouns
    T("The infinitive", "VerbForm=Inf", """
        451 overview
        452-453 as a noun
        454-455 with impersonal verbs | beside: licet oportet decet placet necesse iuuat libet
        456-458 completing another verb | beside: possum debeo uolo nolo malo cupio conor incipio coepi soleo audeo queo nequeo statuo
        ?459 with an accusative subject | @Case=Acc
        579-582 in indirect discourse | beside: dico puto scio credo audio nego sentio uideo arbitror existimo spero respondeo
        584 its tense in indirect discourse
        463 telling a story (historical)""", "infinitives"),
    T("The participle", "VerbForm=Part", f"""
        488 overview
        489-493 its tenses
        494 as an adjective
        495-497 in the predicate
        !419-420 ablative absolute | self: @Case=Abl + beside: @Case=Abl&Number==&VerbForm=- + not shortly: {TAKES_ABLATIVE}
        !498-499 the future participle | self: @Tense=Fut""", "participles"),
    T("Gerund and gerundive", "VerbForm=Gdv", """
        500 the gerundive
        501-502 the gerund
        503 which to use with an object
        194 saying what must be done | beside: sum + self: @Case=Nom|Acc + not near: ad
        !~504 in the genitive | self: @Case=Gen
        !?~505 in the dative | self: @Case=Dat
        !~506 in the accusative, with ad | self: @Case=Acc + near: ad
        !~507 in the ablative | self: @Case=Abl""", "gerunds and gerundives"),
    T("The supine", "VerbForm=Sup", """
        508 overview
        !-509 in -um, after verbs of motion | self: @Case=Acc
        !510 in -u | self: @Case=Abl""", "supines"),
    T("The passive", "Voice=Pass&Deponent=-&VerbForm=!Gdv", "156 overview", "passives"),
    T("Deponent verbs", "Deponent=Yes", "190-192 overview", "deponent verbs"),
    # ------------------------------------------------------------ verbs that take a case
    T("Verbs of remembering and forgetting", "memini obliuiscor reminiscor", "350 with the genitive"),
    T("Verbs of reminding", "admoneo commoneo commonefacio", "351 with the genitive"),
    T("Verbs of accusing and condemning", "accuso arguo damno absoluo condemno", "352-353 with the genitive"),
    T("Verbs of pity and shame", "misereo misereor miseresco miseret paeniteo paenitet piget pudet taedet",
      "354 with the genitive"),
    T("interest and refert", "refert 'interest", "355 with the genitive"),
    T("Verbs that take the dative", "aduersor cedo credo faueo fido ignosco impero indulgeo inuideo irascor minitor "
      "noceo parco pareo placeo resisto seruio studeo suadeo persuadeo suscenseo tempero obtempero confido diffido "
      "displiceo opitulor subuenio", "367 the list"),
    T("More verbs that take the dative", "libet licet satisfacio benefacio maledico gratificor gratulor nubo permitto "
      "plaudo probo supplico excello", "368 the list"),
    T("Verbs that take the ablative", AD_VERBS, "410 the list"),
    T("opus est", "opus", "?411 with the ablative | near: sum"),
    T("Verbs of naming and choosing", "appello nomino creo uoco habeo iudico", "393 with two accusatives"),
    T("Verbs of asking and teaching", "doceo rogo posco flagito celo oro interrogo postulo", "394-396 with two "
      "accusatives"),
    # ------------------------------------------------------------ irregular verbs
    T("sum", "sum", "170 its forms"),
    T("possum and prosum", "possum prosum", "198 their forms"),
    T("volo, nolo, malo", "uolo nolo malo", """
        199 their forms
        ?565 with a subjunctive | near: @Mood=Sub
        450 noli, don't | self: 'noli 'nolite + @VerbForm=Inf"""),
    T("fero", "fero affero aufero confero defero differo effero infero offero perfero praefero profero refero transfero",
      "200 its forms"),
    T("edo", "edo", "201 its forms"),
    T("do", "do", "202 its forms"),
    T("eo", "eo abeo adeo exeo ineo intereo obeo pereo praetereo redeo subeo transeo", "203 its forms", kind="verb"),
    T("facio and fio", "facio fio", "204 their forms"),
    T("coepi, odi, memini", "coepi odi memini", "205 their forms"),
    T("aio, inquam, fari", "aio inquam for quaeso queo nequeo", "206 their forms", kind="verb"),
    T("Impersonal verbs", "licet oportet libet decet pudet piget paenitet paeniteo taedet miseret pluit",
      "207-208 overview"),
    # ------------------------------------------------------------ conjunctions and particles
    T("ut", "ut uti", """
        531 in order that
        537-538 so that (result)
        563-566 that, after verbs of asking and commanding | before: rogo oro peto impero hortor moneo postulo mando persuadeo
        ?568-571 that, after it happens, he brings about | before: facio efficio accido fio euenio
        ?543 when, as soon as | verb: @Mood=Ind
        527 although"""),
    T("ne", "SCONJ: ne", """
        531 in order that … not
        450 in prohibitions
        439 let … not
        564 that, after verbs of fearing | before: timeo uereor metuo"""),
    T("-ne", "PART: ne", """
        332 asking a question
        335 in double questions | after: an"""),
    T("cum, when", "SCONJ: cum", """
        544 overview
        545 when, with the indicative | verb: @Mood=Ind
        546-549 when, since, although, with the subjunctive | verb: @Mood=Sub
        548 whenever"""),
    T("si, nisi", "si nisi ni sin siue seu quodsi", """
        511-513 overview
        514 the kinds of condition, in a table
        515 plain present and past | verb: @Mood=Ind
        516 future
        517 contrary to fact | verb: @Mood=Sub&Tense=Past|Pqp
        518 general
        525 how si, nisi, sin, sive differ"""),
    T("quasi, tamquam", "quasi tamquam uelut ceu tanquam", "524 as if …"),
    T("etsi, quamquam, quamvis", "etsi tametsi etiamsi 'quamquam 'quamuis licet", "527 although …"),
    T("dum, donec, quoad", "SCONJ CCONJ: dum donec quoad", """
        552 overview
        ?553 until … may | verb: @Mood=Sub
        554 until
        555 as long as
        556 while | self: dum
        528 provided that | self: dum + verb: @Mood=Sub"""),
    T("dummodo", "dummodo modo", "528 provided that"),
    T("postquam, ubi, simul", "postquam posteaquam ubi simul", "543 when, after, as soon as"),
    T("antequam and priusquam", "antequam priusquam", "550-551 before"),
    T("quod, quia, quoniam", "quia quoniam quandoquidem 'quod", """
        539-540 because, since
        572 quod: the fact that | self: 'quod"""),
    T("quin", "quin", """
        557 overview
        558 after hindering, doubting
        559 who … not"""),
    T("quominus", "quominus", "558 after hindering"),
    T("quam", "'quam", """
        407 than, after a comparative | before: @Degree=Cmp
        293 with a superlative | next: @Degree=Sup + not before: @Degree=Cmp"""),
    T("utinam", "utinam", "442 if only"),
    T("num, nonne", "num nonne", "332 asking a question"),
    T("utrum … an", "utrum an anne necne", "334-335 double questions"),
    T("cur, quando, unde …", "cur quando unde quomodo quare quot qualis quantus", """
        333 in questions
        ?573-576 in indirect questions | verb: @Mood=Sub"""),
    T("non", "non haud", "325-328 negatives"),
    T("neque, neve", "neque nec neue neu", "328 negatives joined"),
    T("et, -que, atque", "et que atque ac", "323-324 and"),
    T("aut, vel, -ve", "aut uel ue", "323-324 or"),
    T("sed, at, autem, vero", "sed at autem uero uerum", "323-324 but"),
    T("nam, enim", "nam enim namque etenim", "323-324 for"),
    T("ergo, igitur, itaque", "ergo igitur itaque", "323-324 therefore"),
    T("etiam, quoque, quidem", "etiam quoque quidem iam nunc primum quin", "322 special notes"),
    T("immo", "immo", "329 no, rather"),
]
for _word in ("ab ad ante apud circa circiter circum contra cum de ex extra in infra inter iuxta ob penes per pone post "
              "prae praeter pro prope propter secundum sub subter super supra tenus trans uersus").split():
    AG.append(T(_word, f"ADP: {_word}", "221=" + _word + " its uses\n220 which case it takes", kind="prep"))
AG.append(T("Prepositions", "ADP: absque aduersus aduersum cis citra clam coram erga intra sine ultra causa gratia insuper",
            "220-221 overview"))

BOOKS = {"smyth": SMYTH, "ag": AG}
LANG = {"smyth": "grc", "ag": "la"}
