"""Latin words whose forms no rule gives, written out after Allen & Greenough: sum and its kind, the pronouns, vīs and a
few other nouns."""
from __future__ import annotations

from scriptorium.forms.model import Paradigm
from scriptorium.lang.latin import match_key

CASES = "ngdabv"                     # the vocative only where it's written out

# (name, §, gender, the singular in the order of CASES, the plural); what's after a / is also right, "." isn't used
NOUNS = {
    "bōs": ("3rd declension", "79", "-", "bōs bovis bovī bovem bove", "bovēs boum/bovum bōbus/būbus bovēs bōbus/būbus"),
    "sūs": ("3rd declension", "79", "-", "sūs suis suī suem sue", "suēs suum suibus/sūbus/subus suēs suibus/sūbus/subus"),
    "Iuppiter": ("3rd declension", "79", "m", "Iuppiter/Iūpiter Iovis Iovī Iovem Iove", ""),
    "vīs": ("3rd declension", "79", "f", "vīs vīs vī vim vī", "vīrēs vīrium vīribus vīrēs/vīrīs vīribus"),
    "domus": ("4th and 2nd declension", "93", "f", "domus domūs/domī domuī/domō domum domō/domū",
              "domūs domuum/domōrum domibus domōs/domūs domibus"),
    "deus": ("2nd declension", "49", "m", "deus deī deō deum deō", "dī/deī/diī deōrum/deum dīs/deīs/diīs deōs dīs/deīs/diīs"),
    "vās": ("3rd declension, 2nd in the plural", "79", "n", "vās vāsis vāsī vās vāse", "vāsa vāsōrum vāsīs/vāsibus vāsa vāsīs/vāsibus"),
    "nēmō": ("3rd declension", "151", "m", "nēmō nūllīus/nēminis nēminī nēminem nūllō/nēmine", ""),
    "iūsiūrandum": ("3rd and 2nd declension", "105", "n", "iūsiūrandum iūrisiūrandī iūrīiūrandō iūsiūrandum iūreiūrandō", ""),
    "rēspūblica": ("5th and 1st declension", "105", "f", "rēspūblica reīpūblicae reīpūblicae rempūblicam rēpūblicā",
                   "rēspūblicae rērumpūblicārum rēbuspūblicīs rēspūblicās rēbuspūblicīs"),
    # Greek names and nouns (§ 44, 52, 82)
    "Aenēās": ("1st declension, Greek", "44", "m", "Aenēās Aenēae Aenēae Aenēān/Aenēam Aenēā Aenēā/Aenēa", ""),
    "Anchīsēs": ("1st declension, Greek", "44", "m", "Anchīsēs Anchīsae Anchīsae Anchīsēn/Anchīsam Anchīsē/Anchīsā Anchīsē/Anchīsā/Anchīsa", ""),
    "Andromachē": ("1st declension, Greek", "44", "f", "Andromachē/Andromacha Andromachēs/Andromachae Andromachae "
                   "Andromachēn/Andromacham Andromachē/Andromachā Andromachē/Andromacha", ""),
    "Dēlos": ("2nd declension, Greek", "52", "f", "Dēlos/Dēlus Dēlī Dēlō Dēlon/Dēlum Dēlō Dēle", ""),
    "hērōs": ("3rd declension, Greek", "82", "m", "hērōs hērōis hērōī hērōa/hērōem hērōe",
              "hērōes hērōum hērōibus hērōas/hērōēs hērōibus"),
    "lampas": ("3rd declension, Greek", "82", "f", "lampas lampados/lampadis lampadī lampada/lampadem lampade",
               "lampades/lampadēs lampadum lampadibus lampadas/lampadēs lampadibus"),
    "tigris": ("3rd declension, Greek", "82", "-", "tigris tigris/tigridos/tigridis tigrī/tigridī tigrin/tigrim/tigrem/tigrida tigrī/tigride",
               "tigrēs/tigrides tigrium/tigridum tigribus tigrīs/tigrēs/tigridas tigribus"),
    "Dīdō": ("3rd declension, Greek", "82", "f", "Dīdō Dīdōnis/Dīdūs Dīdōnī/Dīdō Dīdōnem/Dīdō Dīdōne/Dīdō Dīdō", ""),
    "Orpheus": ("2nd and 3rd declension, Greek", "82", "m", "Orpheus Orpheī/Orpheōs Orpheī/Orpheō Orphea/Orpheum Orpheō Orpheu", ""),
    "Paris": ("3rd declension, Greek", "82", "m", "Paris Paridis Paridī Paridem/Parim/Parin Paride/Parī Pari/Paris", ""),
    "Periclēs": ("3rd declension, Greek", "82", "m", "Periclēs Periclis/Periclī Periclī Periclem/Periclea/Periclēn Pericle Periclēs/Periclē", ""),
    "Capys": ("3rd declension, Greek", "82", "m", "Capys Capyos Capyī Capyn Capyë Capy", ""),
    "āēr": ("3rd declension, Greek", "81", "m", "āēr āeris āerī āera/āerem āere", ""),
    "aethēr": ("3rd declension, Greek", "81", "m", "aethēr aetheris aetherī aethera/aetherem aethere", ""),
    "superī": ("2nd declension", "46", "m", "", "superī superōrum/superum superīs superōs superīs"),
    "mīlle": ("numeral", "134", "n", "mīlle . . mīlle .", "mīlia/mīllia mīlium/mīllium mīlibus/mīllibus mīlia/mīllia mīlibus/mīllibus"),
    "cor": ("3rd declension", "59", "n", "cor cordis cordī cor corde", "corda . cordibus corda cordibus"),
}
# the persons' pronouns have no gender
PERSONS = {
    "ego": ("personal pronoun", "143", "ego meī mihi/mī mē mē", ""), "nōs": ("personal pronoun", "143", "", "nōs nostrum/nostrī nōbīs nōs nōbīs"),
    "tū": ("personal pronoun", "143", "tū tuī tibi tē tē", ""), "vōs": ("personal pronoun", "143", "", "vōs vestrum/vestrī/vostrum/vostrī vōbīs vōs vōbīs"),
    "suī": ("reflexive pronoun", "144", ". suī sibi sē/sēsē sē/sēsē", ". suī sibi sē/sēsē sē/sēsē"),
}
_ILLE = ("ille illīus illī illum illō|illī illōrum illīs illōs illīs", "illa illīus illī illam illā|illae illārum illīs illās illīs",
         "illud illīus illī illud illō|illa illōrum illīs illa illīs")
_QUIS = ("quis cuius cui quem quō|quī quōrum quibus/quīs quōs quibus/quīs", "quis/quae cuius cui quam/quem quā/quō|quae quārum quibus/quīs quās quibus/quīs",
         "quid cuius cui quid quō|quae quōrum quibus/quīs quae quibus/quīs")
_UNUS = ("ūnus ūnīus ūnī ūnum ūnō|ūnī ūnōrum ūnīs ūnōs ūnīs", "ūna ūnīus ūnī ūnam ūnā|ūnae ūnārum ūnīs ūnās ūnīs",
         "ūnum ūnīus ūnī ūnum ūnō|ūna ūnōrum ūnīs ūna ūnīs")
# masculine, feminine and neuter: singular|plural
ADJECTIVES = {
    "ille": ("pronoun", "146", _ILLE), "iste": ("pronoun", "146", tuple(x.replace("ill", "ist") for x in _ILLE)),
    "ipse": ("pronoun", "146", ("ipse ipsīus ipsī ipsum ipsō|ipsī ipsōrum ipsīs ipsōs ipsīs",
                                "ipsa ipsīus ipsī ipsam ipsā|ipsae ipsārum ipsīs ipsās ipsīs",
                                "ipsum ipsīus ipsī ipsum ipsō|ipsa ipsōrum ipsīs ipsa ipsīs")),
    "hic": ("pronoun", "146", ("hic huius huic hunc hōc|hī hōrum hīs hōs hīs", "haec huius huic hanc hāc|hae hārum hīs hās hīs",
                               "hoc huius huic hoc hōc|haec hōrum hīs haec hīs")),
    "is": ("pronoun", "146", ("is eius eī eum eō|eī/iī/ī eōrum eīs/iīs/īs eōs eīs/iīs/īs", "ea eius eī eam eā|eae eārum eīs/iīs/īs eās eīs/iīs/īs",
                              "id eius eī id eō|ea eōrum eīs/iīs/īs ea eīs/iīs/īs")),
    "īdem": ("pronoun", "146", (
        "īdem eiusdem eīdem eundem eōdem|īdem/eīdem/iīdem eōrundem eīsdem/īsdem/iīsdem eōsdem eīsdem/īsdem/iīsdem",
        "eadem eiusdem eīdem eandem eādem|eaedem eārundem eīsdem/īsdem/iīsdem eāsdem eīsdem/īsdem/iīsdem",
        "idem eiusdem eīdem idem eōdem|eadem eōrundem eīsdem/īsdem/iīsdem eadem eīsdem/īsdem/iīsdem")),
    "quī": ("relative pronoun", "147", ("quī cuius cui quem quō|quī quōrum quibus/quīs quōs quibus/quīs",
                                        "quae cuius cui quam quā|quae quārum quibus/quīs quās quibus/quīs",
                                        "quod cuius cui quod quō|quae quōrum quibus/quīs quae quibus/quīs")),
    "quis": ("interrogative pronoun", "148", _QUIS),
    "aliquis": ("indefinite pronoun", "151", (
        "aliquis/aliquī alicuius alicui aliquem aliquō|aliquī aliquōrum aliquibus aliquōs aliquibus",
        "aliqua alicuius alicui aliquam aliquā|aliquae aliquārum aliquibus aliquās aliquibus",
        "aliquid/aliquod alicuius alicui aliquid/aliquod aliquō|aliqua aliquōrum aliquibus aliqua aliquibus")),
    "quīdam": ("indefinite pronoun", "151", (
        "quīdam cuiusdam cuidam quendam quōdam|quīdam quōrundam quibusdam quōsdam quibusdam",
        "quaedam cuiusdam cuidam quandam quādam|quaedam quārundam quibusdam quāsdam quibusdam",
        "quiddam/quoddam cuiusdam cuidam quiddam/quoddam quōdam|quaedam quōrundam quibusdam quaedam quibusdam")),
    "quisquis": ("indefinite pronoun", "151", ("quisquis . . . quōquō|", "quisquis . . . quōquō|", "quidquid/quicquid . . quidquid/quicquid quōquō|")),
    "quīcumque": ("indefinite pronoun", "151", (
        "quīcumque cuiuscumque cuicumque quemcumque quōcumque|quīcumque quōrumcumque quibuscumque quōscumque quibuscumque",
        "quaecumque cuiuscumque cuicumque quamcumque quācumque|quaecumque quārumcumque quibuscumque quāscumque quibuscumque",
        "quodcumque cuiuscumque cuicumque quodcumque quōcumque|quaecumque quōrumcumque quibuscumque quaecumque quibuscumque")),
    "quisque": ("indefinite pronoun", "151", (
        "quisque cuiusque cuique quemque quōque|quīque quōrumque quibusque quōsque quibusque",
        "quaeque/quisque cuiusque cuique quamque/quemque quāque/quōque|quaeque quārumque quibusque quāsque quibusque",
        "quidque/quodque/quicque cuiusque cuique quidque/quodque/quicque quōque|quaeque quōrumque quibusque quaeque quibusque")),
    "quisquam": ("indefinite pronoun", "151", (
        "quisquam cuiusquam cuiquam quemquam quōquam|", "quisquam cuiusquam cuiquam quemquam quōquam|",
        "quicquam/quidquam cuiusquam cuiquam quicquam/quidquam quōquam|")),
    "plūs": ("comparative", "120", ("|plūrēs plūrium plūribus plūrēs/plūrīs plūribus", "|plūrēs plūrium plūribus plūrēs/plūrīs plūribus",
                                   "plūs plūris . plūs plūre|plūra plūrium plūribus plūra plūribus")),
    "uter": ("1st and 2nd declension, genitive in -īus", "113", (
        "uter utrīus/utrius utrī utrum utrō|utrī utrōrum utrīs utrōs utrīs", "utra utrīus/utrius utrī utram utrā|utrae utrārum utrīs utrās utrīs",
        "utrum utrīus/utrius utrī utrum utrō|utra utrōrum utrīs utra utrīs")),
    "alter": ("1st and 2nd declension, genitive in -īus", "113", (
        "alter alterīus/alterius alterī alterum alterō|alterī alterōrum alterīs alterōs alterīs",
        "altera alterīus/alterius alterī alteram alterā|alterae alterārum alterīs alterās alterīs",
        "alterum alterīus/alterius alterī alterum alterō|altera alterōrum alterīs altera alterīs")),
    "ūnus": ("1st and 2nd declension, genitive in -īus", "113", _UNUS),
    "alius": ("1st and 2nd declension, genitive in -īus", "113", (
        "alius alīus/alterīus aliī alium aliō|aliī aliōrum aliīs aliōs aliīs", "alia alīus/alterīus aliī aliam aliā|aliae aliārum aliīs aliās aliīs",
        "aliud alīus/alterīus aliī aliud aliō|alia aliōrum aliīs alia aliīs")),
    "uterque": ("1st and 2nd declension, genitive in -īus", "113", (
        "uterque utrīusque utrīque utrumque utrōque|utrīque utrōrumque utrīsque utrōsque utrīsque",
        "utraque utrīusque utrīque utramque utrāque|utraeque utrārumque utrīsque utrāsque utrīsque",
        "utrumque utrīusque utrīque utrumque utrōque|utraque utrōrumque utrīsque utraque utrīsque")),
    "duo": ("numeral", "134", ("|duo duōrum/duum duōbus duōs/duo duōbus", "|duae duārum duābus duās duābus", "|duo duōrum/duum duōbus duo duōbus")),
    "ambō": ("numeral", "134", ("|ambō ambōrum ambōbus ambōs/ambō ambōbus", "|ambae ambārum ambābus ambās ambābus",
                                "|ambō ambōrum ambōbus ambō ambōbus")),
    "trēs": ("numeral", "134", ("|trēs trium tribus trēs/trīs tribus", "|trēs trium tribus trēs/trīs tribus", "|tria trium tribus tria tribus")),
}
OTHER_NAMES = {"nos": "nōs", "uos": "vōs", "se": "suī"}

# the present system of the irregular verbs (§ 170, 198-206): the tenses in this order, each as six persons
TENSES = (("pi", "a"), ("ii", "a"), ("fi", "a"), ("ps", "a"), ("is", "a"))
SUM = ("sum es est sumus estis sunt", "eram erās erat erāmus erātis erant", "erō eris/ere erit erimus eritis erunt",
       "sim/siem sīs/siēs sit/siet sīmus sītis sint/sient", "essem/forem essēs/forēs esset/foret essēmus/forēmus essētis/forētis essent/forent")
POSSUM = ("possum potes potest possumus potestis possunt", "poteram poterās poterat poterāmus poterātis poterant",
          "poterō poteris poterit poterimus poteritis poterunt", "possim possīs possit possīmus possītis possint",
          "possem possēs posset possēmus possētis possent")
EO = ("eō īs it īmus ītis eunt", "ībam ībās ībat ībāmus ībātis ībant", "ībō ībis ībit ībimus ībitis ībunt",
      "eam eās eat eāmus eātis eant", "īrem īrēs īret īrēmus īrētis īrent")
EO_PASSIVE = ("eor īris/īre ītur īmur īminī euntur", "ībar ībāris/ībāre ībātur ībāmur ībāminī ībantur",
              "ībor īberis/ībere ībitur ībimur ībiminī ībuntur", "ear eāris/eāre eātur eāmur eāminī eantur",
              "īrer īrēris/īrēre īrētur īrēmur īrēminī īrentur")
VOLO = ("volō vīs vult/volt volumus vultis/voltis volunt", "volēbam volēbās volēbat volēbāmus volēbātis volēbant",
        "volam volēs volet volēmus volētis volent", "velim velīs velit velīmus velītis velint",
        "vellem vellēs vellet vellēmus vellētis vellent")
NOLO = ("nōlō nōn_vīs nōn_vult/nōn_volt nōlumus nōn_vultis/nōn_voltis nōlunt", "nōlēbam nōlēbās nōlēbat nōlēbāmus nōlēbātis nōlēbant",
        "nōlam nōlēs nōlet nōlēmus nōlētis nōlent", "nōlim nōlīs nōlit nōlīmus nōlītis nōlint",
        "nōllem nōllēs nōllet nōllēmus nōllētis nōllent")
MALO = ("mālō māvīs māvult/māvolt mālumus māvultis/māvoltis mālunt", "mālēbam mālēbās mālēbat mālēbāmus mālēbātis mālēbant",
        "mālam mālēs mālet mālēmus mālētis mālent", "mālim mālīs mālit mālīmus mālītis mālint",
        "māllem māllēs māllet māllēmus māllētis māllent")
FIO = ("fīō fīs fit fīmus fītis fīunt", "fīēbam fīēbās fīēbat fīēbāmus fīēbātis fīēbant", "fīam fīēs fīet fīēmus fīētis fīent",
       "fīam fīās fīat fīāmus fīātis fīant", "fierem fierēs fieret fierēmus fierētis fierent")
DO = ("dō dās dat damus datis dant", "dabam dabās dabat dabāmus dabātis dabant", "dabō dabis dabit dabimus dabitis dabunt",
      "dem dēs det dēmus dētis dent", "darem darēs daret darēmus darētis darent")
DO_PASSIVE = (". daris/dare datur damur daminī dantur", "dabar dabāris/dabāre dabātur dabāmur dabāminī dabantur",
              "dabor daberis/dabere dabitur dabimur dabiminī dabuntur", ". dēris/dēre dētur dēmur dēminī dentur",
              "darer darēris/darēre darētur darēmur darēminī darentur")
AIO = ("aiō ais ait . . aiunt", "aiēbam aiēbās aiēbat aiēbāmus aiēbātis aiēbant", "", ". aiās aiat . . aiant", "")
INQUAM = ("inquam inquis inquit inquimus inquitis inquiunt", ". . inquiēbat . . .", ". inquiēs inquiet . . .", "", "")
FERO_ACTIVE = "ferō fers fert ferimus fertis ferunt"
FERO_PASSIVE = "feror ferris/ferre fertur ferimur feriminī feruntur"
COMMANDS = ("2sp", "2pp", "2sf", "3sf", "2pf", "3pf")
# {the ending the headword has: (its tenses, its passive ones, its imperatives (2s 2p, future 2s 3s 2p 3p), their passive,
# the infinitive, its passive, the present participle and its stem, the gerundive's stem, §)}
VERBS = {
    "sum": (SUM, (), "es este estō estō estōte suntō", "", "esse", "", "", "", "170"),
    "possum": (POSSUM, (), "", "", "posse", "", "", "", "198"),
    "eō": (EO, EO_PASSIVE, "ī īte ītō ītō ītōte euntō", "īre īminī ītor ītor . euntor", "īre", "īrī", "iēns eunt", "eund", "203"),
    "volō": (VOLO, (), "", "", "velle", "", "volēns volent", "", "199"),
    "nōlō": (NOLO, (), "nōlī nōlīte nōlītō nōlītō nōlītōte nōluntō", "", "nōlle", "", "nōlēns nōlent", "", "199"),
    "mālō": (MALO, (), "", "", "mālle", "", "", "", "199"),
    "fīō": (FIO, (), "fī fīte fītō fītō fītōte .", "", "fierī", "", "", "", "204"),
    "dō": (DO, DO_PASSIVE, "dā date datō datō datōte dantō", "dare daminī dator dator . dantor", "dare", "darī", "dāns dant", "dand",
           "202"),
    "aiō": (AIO, (), "", "", "", "", "", "", "206"),
    "inquam": (INQUAM, (), "inque . inquitō inquitō . .", "", "", "", "", "", "206"),
}
PERFECT_STEMS = {"prosum": "prōfu", "sono": "sonu"}
SUPINE_STEMS = {"sonō": "sonit", "incidō": "incās", "occidō": "occās", "recidō": "recās"}
FUTURE_STEMS = {"absum": "āfutūr", "morior": "moritūr", "orior": "oritūr", "pario": "paritūr", "iuuo": "iuvātūr",
                "seco": "secātūr", "sono": "sonātūr", "ruo": "ruitūr"}


LIKE_EDO = {"edo", "comedo"}


def edo(start: str) -> dict[str, tuple[str, ...]]:
    """The shorter forms of edō, "eat" (start: com- in comedō), beside the regular ones: ēst for edit (§ 201)."""
    made = {f"v{who}{middle}---": form for middle, line in (
        ("pia", ". ēs ēst . ēstis ."), ("psa", "edim edīs edit edīmus edītis edint"),
        ("isa", "ēssem ēssēs ēsset ēssēmus ēssētis ēssent"))
        for who, form in zip(("1s", "2s", "3s", "1p", "2p", "3p"), line.split())}
    made |= {"v2spma---": "ēs", "v2ppma---": "ēste", "v2sfma---": "ēstō", "v3sfma---": "ēstō", "v2pfma---": "ēstōte",
             "v--pna---": "ēsse", "v3spip---": "ēstur", "v3sisp---": "ēssētur"}
    return {tag: (start + form,) for tag, form in made.items() if form != "."}


def _cells(start: str, text: str, middle: str = "---", gender: str = "-") -> dict[str, tuple[str, ...]]:
    return {f"{start}{middle}{gender}{case}-": tuple(w.replace("_", " ").split("/"))
            for case, w in zip(CASES, text.split()) if w != "."}


def paradigm(key: str, pos: str) -> Paradigm | None:
    """The forms of an irregular noun, pronoun or numeral, by its key (latin.match_key); None for any other word."""
    head = OTHER_NAMES.get(key) or _HEADS.get(key)
    forms: dict[str, tuple[str, ...]] = {}
    if head in NOUNS and pos in ("", "n"):
        name, section, gender, singular, plural = NOUNS[head]
        for number, text in (("s", singular), ("p", plural)):
            forms |= _cells("n-" + number, text, gender=gender)
        letter = "n"
    elif head in PERSONS and pos != "v":
        name, section, singular, plural = PERSONS[head]
        for number, text in (("s", singular), ("p", plural)):
            forms |= _cells("p-" + number, text)
        letter = "p"
    elif head in ADJECTIVES and pos not in ("v", "n"):
        name, section, genders = ADJECTIVES[head]
        for gender, text in zip("mfn", genders):
            singular, plural = text.split("|")
            forms |= _cells("p-s", singular, gender=gender) | _cells("p-p", plural, gender=gender)
        letter = "p"
    else:
        return None
    return Paradigm("la", head, letter, name, section, forms, frozenset(forms))


_HEADS = {match_key(h): h for table in (NOUNS, PERSONS, ADJECTIVES) for h in table}
