"""Words the rules know by heart: the article and the pronouns, enclitics, verbs that take a dative.

Greek ones are kept as keys (greek.match_key), Latin ones as latin_morph writes them: small
letters, with u and i for v and j. A list only one rule needs stands next to that rule.
"""
from __future__ import annotations

from scriptorium.lang.languages import bare, match_key


def keys(words: str) -> set[str]:
    """The match keys of the words in a string, so a list of them can be written out with spaces between."""
    return {match_key(w) for w in words.split()}


def _forms_of(rows: dict) -> dict[str, set]:
    """{case: 'm f n m f n' forms} -> {key: {(case, number, gender)}}"""
    out: dict[str, set] = {}
    for case, forms in rows.items():
        for k, w in enumerate(forms.split()):
            if w != "-":
                out.setdefault(match_key(w), set()).add((case, "sp"[k // 3], "mfn"[k % 3]))
    return out


ARTICLE = _forms_of({"Nom": "ὁ ἡ τό οἱ αἱ τά", "Gen": "τοῦ τῆς τοῦ τῶν τῶν τῶν", "Dat": "τῷ τῇ τῷ τοῖς ταῖς τοῖς",
                  "Acc": "τόν τήν τό τούς τάς τά"})
_PRONOUNS = {"ἐγώ": "ἐγώ ἐμοῦ,μου ἐμοί,μοι ἐμέ,με s", "σύ": "σύ σοῦ,σου σοί,σοι σέ,σε s",
             "ἡμεῖς": "ἡμεῖς ἡμῶν ἡμῖν ἡμᾶς p", "ὑμεῖς": "ὑμεῖς ὑμῶν ὑμῖν ὑμᾶς p"}
PERSONAL: dict[str, tuple[str, str, str]] = {}          # key of a form -> (headword, case, number)
for _head, _row in _PRONOUNS.items():
    *_forms, _num = _row.split()
    for _case, _fs in zip(("Nom", "Gen", "Dat", "Acc"), _forms):
        for _f in _fs.split(","):
            PERSONAL.setdefault(match_key(_f), (_head, _case, _num))
PERSONAL[match_key("κἀγώ")] = ("ἐγώ", "Nom", "s")
WHO = {"ἐγώ": ("1", "s"), "σύ": ("2", "s"), "ἡμεῖς": ("1", "p"), "ὑμεῖς": ("2", "p")}
MISSING_FORMS = {       # common forms the Morpheus table hasn't got
    "μία": [("εἷς", "m-s---fn-")], "μιᾶς": [("εἷς", "m-s---fg-")], "μιᾷ": [("εἷς", "m-s---fd-")],
    "μίαν": [("εἷς", "m-s---fa-")], "εἷς": [("εἷς", "m-s---mn-")], "ἑνός": [("εἷς", "m-s---mg-"), ("εἷς", "m-s---ng-")],
    "ἑνί": [("εἷς", "m-s---md-"), ("εἷς", "m-s---nd-")], "ἕνα": [("εἷς", "m-s---ma-")],
    "σεαυτόν": [("σεαυτοῦ", "p-s---ma-")], "σεαυτοῦ": [("σεαυτοῦ", "p-s---mg-")], "σεαυτῷ": [("σεαυτοῦ", "p-s---md-")]}
# the endings of the present subjunctive, the indicative's, and whose they are
SUBJUNCTIVES = [(match_key("Χ" + a)[1:], match_key("Χ" + b)[1:], who) for a, b, who in (
    ("ῃς", "εις", "2s"), ("ῃ", "ει", "3s"), ("ωμεν", "ομεν", "1p"), ("ητε", "ετε", "2p"), ("ωσιν", "ουσιν", "3p"),
    ("ωσι", "ουσι", "3p"), ("ωμαι", "ομαι", "1s"), ("ηται", "εται", "3s"), ("ώμεθα", "όμεθα", "1p"),
    ("ησθε", "εσθε", "2p"), ("ωνται", "ονται", "3p"),
    ("ῇς", "εῖς", "2s"), ("ῇ", "εῖ", "3s"), ("ῶμεν", "οῦμεν", "1p"), ("ῆτε", "εῖτε", "2p"), ("ῶσιν", "οῦσιν", "3p"),
    ("ῶσι", "οῦσι", "3p"), ("ῶμαι", "οῦμαι", "1s"), ("ῆται", "εῖται", "3s"), ("ώμεθα", "ούμεθα", "1p"),
    ("ῆσθε", "εῖσθε", "2p"), ("ῶνται", "οῦνται", "3p"))]
for _w in ("τοιοῦτον", "τοσοῦτον", "τηλικοῦτον"):           # (the table has them as masculine only)
    MISSING_FORMS[_w] = [(_w[:-1] + "ς", "a-s---nn-"), (_w[:-1] + "ς", "a-s---na-")]
MISSING_FORMS = {match_key(k): v for k, v in MISSING_FORMS.items()}
# nouns that are masculine or feminine (ἡ θεός, ἡ παῖς), where the table has one
EITHER_GENDER = keys("θεός παῖς ἄνθρωπος ἵππος βοῦς κύων ὄρνις φύλαξ μάρτυς τύραννος ἄρκτος οἶς αἴξ ἔλαφος κάμηλος ὄνος "
                     "διάκονος")
ENCLITIC = keys("τις τι τινός τινί τινά τινές τινῶν τισί τισίν τινάς του τῳ που ποτέ ποτε πω πως πῃ ποι ποθεν ποθι τε γε τοι "
                "περ νυν μου μοι με σου σοι σε οὑ οἱ ἑ σφισι σφισιν εἰμι ἐστι ἐστιν ἐσμεν ἐστε εἰσι εἰσιν φημι φησι φησιν "
                "φαμεν φατε φασι φασιν γ’ τ’ μ’ σ’ ποτ’ τιν’ ἐστ’ εἰσ’")
ENCLITIC_BARE = {bare(k) for k in ENCLITIC}
INTERROGATIVE = keys("τίς τί τίνος τίνι τίνα τίνες τίνων τίσι τίσιν τίνας τοῦ τῷ")       # who?, with its own accents
NO_ACCENT = {"ὁ", "ἡ", "οἱ", "αἱ", "ἐν", "εἰς", "ἐς", "ἐκ", "ἐξ", "εἰ", "ὡς", "οὐ", "οὐκ", "οὐχ"}       # written without one
DEMONSTRATIVE = keys("οὗτος ὅδε ἐκεῖνος")
PREDICATE_POSITION = keys("πᾶς ἅπας σύμπας ὅλος μόνος ἕκαστος ἑκάτερος ἀμφότερος ἄμφω οὗτος ὅδε ἐκεῖνος αὐτός ἄκρος μέσος "
                          "ἔσχατος τοιοῦτος τοσοῦτος ἄλλος πολύς ὅσος οἷος τις εἷς δύο τρεῖς πρῶτος πρότερος ὕστερος "
                          "ἑκών ἄκων ἕτερος ἐμός σός ἡμέτερος ὑμέτερος")
WITH_SUBJUNCTIVE = keys("ἐάν ὅταν ἐπειδάν ὁπόταν ἐπάν ἐπήν ἤν")
PURPOSE = keys("ἵνα")
NEEDS_INFINITIVE = keys("βούλομαι ἐθέλω δύναμαι ἔξεστι ἔξεστιν δεῖ χρή ἐπιθυμέω πειράομαι μέλλω τολμάω")
REFLEXIVE = keys("ἑαυτοῦ αὑτοῦ ἐμαυτοῦ σεαυτοῦ σαυτοῦ ἀλλήλων")
COPULA = keys("εἰμί γίγνομαι καλέω ὀνομάζω φαίνω φαίνομαι δοκέω μένω ὑπάρχω καθίστημι αἱρέω νομίζω ἔοικα φύω τυγχάνω "
              "λέγω κρίνω ἔφυν πέφυκα φημί")
DATIVE_VERBS = keys("βοηθέω ἕπομαι ἀκολουθέω χράω χράομαι χρῶμαι μάχομαι πιστεύω ἀπιστέω δουλεύω ἐντυγχάνω ὀργίζομαι "
                    "φθονέω ἥδομαι συμμαχέω διαλέγομαι ἐπιβουλεύω χαρίζομαι εἴκω ὁμιλέω πλησιάζω ἀπειθέω πείθομαι "
                    "ἀπαντάω ὑπηρετέω συγγιγνώσκω συνοικέω")
GENITIVE_VERBS = keys("ἄρχω ἐπιθυμέω ἐράω ἐπιμελέομαι ἀμελέω δέομαι μετέχω φείδομαι ἐπιλανθάνομαι ἀπέχομαι ὀλιγωρέω "
                      "καταφρονέω καταγελάω στοχάζομαι ὀρέγομαι ἀντιποιέομαι κυριεύω ἐφίεμαι ἅπτομαι")
MOTION = {"grc": keys("ἔρχομαι βαίνω εἰσέρχομαι ἀφικνέομαι πορεύομαι βαδίζω τρέχω φεύγω πέμπω εἶμι ἥκω"),
          "la": {"uenio", "eo", "redeo", "proficiscor", "contendo", "peruenio", "aduenio", "introeo", "reuertor"}}
LATIN_FORMS = {         # forms Whitaker's program knows by rule or by heart, not in its tables
    "idem": [("idem", "p-s---mn-"), ("idem", "p-s---nn-"), ("idem", "p-s---na-")],
    "nihil": [("nihil", "n-s---nn-"), ("nihil", "n-s---na-")], "nil": [("nihil", "n-s---nn-"), ("nihil", "n-s---na-")],
    "bobus": [("bos", "n-p----d-"), ("bos", "n-p----b-")],
    "uult": [("uolo", "v3spia---")], "uultis": [("uolo", "v2ppia---")],
    **{f: [("deus", "n-p---mn-")] for f in ("di", "dii")},
    **{f: [("deus", "n-p---md-"), ("deus", "n-p---mb-")] for f in ("dis", "diis")}}
EACH = keys("ἕκαστος ἑκάτερος ἀλλήλων quisque uterque alius")
RELATIVES = keys("ὅς ὅστις ὅσος οἷος ὁπόσος ὁποῖος ὁπότερος ὅσπερ qui quicumque quisquis quis quid")
LATIN_COPULA = {"sum", "fio", "appello", "uoco", "nomino", "uideo", "uideor", "maneo", "euado", "habeo", "creo", "dico",
                "existo", "nascor", "puto", "existimo", "facio", "iudico", "lego"}
