"""Greek verbs in -μι, and those that are wholly irregular (εἰμί, οἶδα), after Smyth § 416-422 and 768-799."""
from __future__ import annotations

import unicodedata
from collections.abc import Iterator

from scriptorium.forms.greek_accents import BACK, DIAERESIS, PENULT, letters, syllables
from scriptorium.forms.greek_nouns import in_menos, participle
from scriptorium.forms.greek_verbs import (
    COMMANDS,
    FIRST,
    MIDDLE_SUBJUNCTIVE,
    PEOPLE,
    SUBJUNCTIVE,
    Conjugator,
    Made,
    Stem,
    _last,
    _preverbs,
    with_augment,
)
from scriptorium.lang.greek import bare
from scriptorium.texts.principal_parts import PREVERBS, joined

_O_SUBJUNCTIVE, _O_MIDDLE = "ω ῳς ῳ ωμεν ωτε ωσι", "ωμαι ῳ ωται ωμεθα ωσθε ωνται"


def _optative(i: str) -> tuple[str, str]:
    return (f"{i}ην {i}ης {i}η {i}μεν/{i}ημεν {i}τε/{i}ητε {i}εν/{i}ησαν", f"{i}μην {i}ο {i}το {i}μεθα {i}σθε {i}ντο")


def _middle(v: str) -> tuple[str, str, str]:
    return (f"{v}μαι {v}σαι {v}ται {v}μεθα {v}σθε {v}νται", f"{v}μην {v}σο {v}το {v}μεθα {v}σθε {v}ντο", f"{v}σο {v}σθω {v}σθε {v}σθων")


# by the last vowel of the stem: the present, its 3rd plural's accent, the imperfect, the subjunctive, its middle, the
# commands, and the participle's kind
PRESENTS = {
    "ε": ("ημι ης/εις ησι εμεν ετε εᾱσι", BACK, "ην εις/ης ει εμεν ετε εσαν", SUBJUNCTIVE, MIDDLE_SUBJUNCTIVE, "ει ετω ετε εντων", "εις"),
    "ε ": ("ημι ης/εις ησι εμεν ετε ᾱσι", FIRST, "ην εις/ης ει εμεν ετε εσαν", SUBJUNCTIVE, MIDDLE_SUBJUNCTIVE, "ει ετω ετε εντων", "εις"),
    "α": ("ημι ης ησι αμεν ατε ᾱσι", FIRST, "ην ης η αμεν ατε ασαν", SUBJUNCTIVE, MIDDLE_SUBJUNCTIVE, "η ατω ατε αντων", "ᾱς"),
    "ο": ("ωμι ως ωσι ομεν οτε οᾱσι", BACK, "ουν ους ου ομεν οτε οσαν", _O_SUBJUNCTIVE, _O_MIDDLE, "ου οτω οτε οντων", "ους"),
    "υ": ("ῡμι ῡς ῡσι υμεν υτε υᾱσι", BACK, "ῡν ῡς ῡ υμεν υτε υσαν", "υω υῃς υῃ υωμεν υητε υωσι", "υωμαι υῃ υηται υωμεθα υησθε υωνται",
          "ῡ υτω υτε υντων", "ῡς"),
}
SECTIONS = {"ε": "416", "ε ": "777", "α": "416", "ο": "416", "υ": "418"}


def presents(c: Conjugator, verb: str) -> Iterator[tuple[str, str, Made]]:
    """Every way a verb in -μι or -αμαι could have its present and imperfect, as greek_verbs.presents gives them."""
    w = letters(verb)
    deponent = w.endswith("μαι")
    stem = w[:-4] if deponent else w[:-3]
    kinds = {"α": "α", "υ": "υ", "ε": "ε", "ο": "ο"}.get(w[-4:-3], "") if deponent else \
        {"η": ("ε", "ε ", "α"), "ω": "ο", "υ": "υ"}.get(w[-3:-2], ())
    if not deponent:
        stem = w[:-3]
    apart = stem.endswith("προι")                       # προίημι: its οι is two syllables
    for v in kinds:
        made = _present(c, Stem(stem + DIAERESIS if apart else stem), v, deponent)
        for past in [Stem(stem + DIAERESIS, 1)] if apart else with_augment(stem, verb):
            forms = made | _imperfect(c, past, v, deponent)
            if apart:
                forms = {t: [unicodedata.normalize("NFD", f).replace(DIAERESIS, "") for f in found] for t, found in forms.items()}
            yield f"verb in -{'μαι' if deponent else 'μι'}", SECTIONS[v], forms


def _present(c: Conjugator, stem: Stem, v: str, deponent: bool) -> Made:
    out: Made = {}
    active, third, _, subjunctive, middle_subjunctive, commands, kind = PRESENTS[v]
    short = v.strip()
    optative, middle_optative = _optative(short + "ι")
    middle, _, middle_commands = _middle(short)
    back = short == "υ"
    if not deponent:
        c.row(out, "pia", stem, active)
        out["v3ppia---"] = c.put(stem, active.split()[-1], third)
        c.row(out, "psa", stem, subjunctive, BACK if back else FIRST)
        c.row(out, "poa", stem, "υοιμι υοις υοῑ υοιμεν υοιτε υοιεν" if back else optative, BACK if back else FIRST)
        c.row(out, "pma", stem, commands, people=COMMANDS)
        out["v--pna---"] = c.put(stem, short + "ναι", PENULT)
        c.genders(out, "pa", participle(c.d, stem.text, kind, syllables(stem.text)))
    where = BACK if back or deponent else FIRST
    c.row(out, "pie", stem, middle)
    c.row(out, "pse", stem, middle_subjunctive, where)
    c.row(out, "poe", stem, "υοιμην υοιο υοιτο υοιμεθα υοισθε υοιντο" if back else middle_optative, where)
    if short == "ε":
        _in_oi(c, out, "poe", stem)
    c.row(out, "pme", stem, middle_commands, people=COMMANDS)
    out["v--pne---"] = c.put(stem, short + "σθαι")
    c.middle_participle(out, "pe", stem, short + "μεν")
    if deponent and short == "α":
        out["v2spme---"] += c.put(stem, "ω")                        # ἐπίστω
    return out


def _in_oi(c: Conjugator, out: Made, mark: str, stem: Stem):
    """τιθοῖτο and θοῖτο, beside τιθεῖτο and θεῖτο (§ 746 c)."""
    for who, e in zip(("3s", "1p", "2p", "3p"), ("οιτο", "οιμεθα", "οισθε", "οιντο")):
        out[f"v{who}{mark}---"] += c.put(stem, e, FIRST)


def _imperfect(c: Conjugator, past: Stem, v: str, deponent: bool) -> Made:
    out: Made = {}
    if not deponent:
        c.row(out, "iia", past, PRESENTS[v][2])
    c.row(out, "iie", past, _middle(v.strip())[1])
    if deponent and v == "α":
        out["v2siie---"] = c.put(past, "ω") + out["v2siie---"]     # ἐδύνω, ἠπίστω
    return out


# the second aorists of τίθημι, δίδωμι and ἵημι: the plural, the subjunctive, its middle, the optative's vowels, the
# commands, the infinitive, the participle's kind and the middle's vowel
_KAPPA = {
    "θηκα": ("ε", "εμεν ετε εσαν", SUBJUNCTIVE, MIDDLE_SUBJUNCTIVE, "ες ετω ετε εντων", "ειναι", "εις"),
    "δωκα": ("ο", "ομεν οτε οσαν", _O_SUBJUNCTIVE, _O_MIDDLE, "ος οτω οτε οντων", "ουναι", "ους"),
    "ηκα": ("ε", "ειμεν ειτε εισαν", SUBJUNCTIVE, MIDDLE_SUBJUNCTIVE, "ες ετω ετε εντων", "ειναι", "εις"),
}


def aorists(c: Conjugator, part: str) -> Iterator[tuple[str, Made]]:
    """ἔθηκα, ἔδωκα, ἧκα and their compounds: what they could be, as greek_verbs.ways gives it."""
    w = letters(part)
    for end, (v, plural, subjunctive, middle_subjunctive, commands, infinitive, kind) in _KAPPA.items():
        if not w.endswith(end) or end == "ηκα" and w[:-3] == "":
            continue
        root = "" if end == "ηκα" else end[0]
        before = w[:-len(end)]
        if end == "ηκα" and (len(before) < 2 or not any(written == before for _, written, _ in _preverbs(w))):
            continue
        past = Stem(before + root, syllables(before) - (end != "ηκα") if len(before) > 1 else 0)     # ἀπέθηκα, ἀφῆκα
        starts = [Stem(before + root, max(0, syllables(before) - 1))] if end == "ηκα" else _without(before, root)
        for stem in starts:
            out: Made = {}
            c.row(out, "aia", past, f"{end[-3]}κα {end[-3]}κας {end[-3]}κε " + plural)
            out["v3paia---"] += c.put(past, f"{end[-3]}καν")
            c.row(out, "asa", stem, subjunctive, FIRST)
            optative, middle_optative = _optative(v + "ι")
            c.row(out, "aoa", stem, optative, FIRST)
            c.row(out, "ama", stem, commands, people=COMMANDS)
            out["v--ana---"] = c.put(stem, infinitive, PENULT)
            c.genders(out, "aa", participle(c.d, stem.text, kind, syllables(stem.text)))
            c.row(out, "aim", past, "ειμην εισο ειτο ειμεθα εισθε ειντο" if end == "ηκα" else f"{v}μην ου {v}το {v}μεθα {v}σθε {v}ντο")
            c.row(out, "asm", stem, middle_subjunctive, FIRST)
            c.row(out, "aom", stem, middle_optative, FIRST)
            if v == "ε":
                _in_oi(c, out, "aom", stem)
            c.row(out, "amm", stem, f"ου {v}σθω {v}σθε {v}σθων", people=COMMANDS)
            stays = c.put(stem, "ου", FIRST)                # προσθοῦ, but ἀπόδου (§426)
            out["v2samm---"] = stays + out["v2samm---"] if syllables(stem.text) < 2 else out["v2samm---"] + stays
            out["v--anm---"] = c.put(stem, v + "σθαι", PENULT)
            c.middle_participle(out, "am", stem, v + "μεν")
            yield "a", out


def _without(before: str, root: str) -> list[Stem]:
    """The start of ἔθηκα or ἀπέδωκα without its augment."""
    if before in ("ε", letters("ἐ")):
        return [Stem(root)]
    return [Stem(joined(p, root), _last(p, root)) for p in PREVERBS
            if joined(p, letters("ἐ") + root) == before + root or letters(joined(p, "ἐ" + root)) == before + root
            or p[0] == "προ" and before == "πρου"]


# ---------------------------------------------------------------- written out

_ON = ("ὤν ὄντος ὄντι ὄντα|ὄντες ὄντων οὖσι ὄντας", "οὖσα οὔσης οὔσῃ οὖσαν|οὖσαι οὐσῶν οὔσαις οὔσας", "ὄν ὄντος ὄντι ὄν|ὄντα ὄντων οὖσι ὄντα")
_ION = ("ἰών ἰόντος ἰόντι ἰόντα|ἰόντες ἰόντων ἰοῦσι ἰόντας", "ἰοῦσα ἰούσης ἰούσῃ ἰοῦσαν|ἰοῦσαι ἰουσῶν ἰούσαις ἰούσας",
        "ἰόν ἰόντος ἰόντι ἰόν|ἰόντα ἰόντων ἰοῦσι ἰόντα")
_EIDOS = ("εἰδώς εἰδότος εἰδότι εἰδότα|εἰδότες εἰδότων εἰδόσι εἰδότας", "εἰδυῖα εἰδυίας εἰδυίᾳ εἰδυῖαν|εἰδυῖαι εἰδυιῶν εἰδυίαις εἰδυίας",
          "εἰδός εἰδότος εἰδότι εἰδός|εἰδότα εἰδότων εἰδόσι εἰδότα")
_PHAS = ("φάς φάντος φάντι φάντα|φάντες φάντων φᾶσι φάντας", "φᾶσα φάσης φάσῃ φᾶσαν|φᾶσαι φασῶν φάσαις φάσας", "φάν φάντος φάντι φάν|φάντα φάντων φᾶσι φάντα")
# {the verb: (its section, {tense, mood and voice: its persons (commands: four), its infinitive, or its participle})}
WHOLE = {
    "εἰμί": ("768", {
        "pia": "εἰμί εἶ ἐστί/ἔστι ἐσμέν ἐστέ εἰσί", "psa": "ὦ ᾖς ᾖ ὦμεν ἦτε ὦσι",
        "poa": "εἴην εἴης εἴη εἴημεν/εἶμεν εἴητε/εἶτε εἴησαν/εἶεν", "pma": "ἴσθι ἔστω ἔστε ἔστων/ὄντων/ἔστωσαν",
        "iia": "ἦ/ἦν ἦσθα ἦν ἦμεν ἦτε/ἦστε ἦσαν", "pna": "εἶναι", "ppa": _ON,
        "fim": "ἔσομαι ἔσῃ/ἔσει ἔσται ἐσόμεθα ἔσεσθε ἔσονται", "fom": "ἐσοίμην ἔσοιο ἔσοιτο ἐσοίμεθα ἔσοισθε ἔσοιντο", "fnm": "ἔσεσθαι",
        "fpm": "ἐσομεν"}),
    "εἶμι": ("773", {
        "pia": "εἶμι εἶ εἶσι ἴμεν ἴτε ἴασι", "psa": "ἴω ἴῃς ἴῃ ἴωμεν ἴητε ἴωσι", "poa": "ἴοιμι/ἰοίην ἴοις ἴοι ἴοιμεν ἴοιτε ἴοιεν",
        "pma": "ἴθι ἴτω ἴτε ἰόντων", "iia": "ᾖα/ᾔειν ᾔεισθα/ᾔεις ᾔει/ᾔειν ᾖμεν ᾖτε ᾖσαν/ᾔεσαν", "pna": "ἰέναι", "ppa": _ION}),
    "φημί": ("783", {
        "pia": "φημί φῄς/φής φησί φαμέν φατέ φασί", "psa": "φῶ φῇς φῇ φῶμεν φῆτε φῶσι",
        "poa": "φαίην φαίης φαίη φαῖμεν/φαίημεν φαίητε/φαῖτε φαῖεν/φαίησαν", "pma": "φάθι/φαθί φάτω φάτε φάντων",
        "iia": "ἔφην ἔφησθα/ἔφης ἔφη ἔφαμεν ἔφατε ἔφασαν", "pna": "φάναι", "ppa": _PHAS}),
    "οἶδα": ("794", {
        "ria": "οἶδα οἶσθα οἶδε ἴσμεν ἴστε ἴσασι", "rsa": "εἰδῶ εἰδῇς εἰδῇ εἰδῶμεν εἰδῆτε εἰδῶσι",
        "roa": "εἰδείην εἰδείης εἰδείη εἰδεῖμεν/εἰδείημεν εἰδεῖτε/εἰδείητε εἰδεῖεν/εἰδείησαν", "rma": "ἴσθι ἴστω ἴστε ἴστων",
        "lia": "ᾔδη/ᾔδειν ᾔδησθα/ᾔδεις ᾔδει/ᾔδειν ᾖσμεν/ᾔδεμεν ᾖστε/ᾔδετε ᾖσαν/ᾔδεσαν", "rna": "εἰδέναι", "rpa": _EIDOS}),
    "κεῖμαι": ("791", {
        "pie": "κεῖμαι κεῖσαι κεῖται κείμεθα κεῖσθε κεῖνται", "pse": ". . κέηται . κέησθε κέωνται", "poe": ". . κέοιτο . . κέοιντο",
        "pme": "κεῖσο κείσθω κεῖσθε κείσθων", "iie": "ἐκείμην ἔκεισο ἔκειτο ἐκείμεθα ἔκεισθε ἔκειντο", "pne": "κεῖσθαι", "ppe": "κειμεν"}),
    "κάθημαι": ("790", {
        "pie": "κάθημαι κάθησαι κάθηται καθήμεθα κάθησθε κάθηνται", "pse": "καθῶμαι καθῇ καθῆται καθώμεθα καθῆσθε καθῶνται",
        "poe": "καθοίμην καθοῖο/καθῇο καθοῖτο/καθῇτο καθοίμεθα/καθῄμεθα καθοῖσθε/καθῇσθε καθοῖντο/καθῇντο", "pme": "κάθησο καθήσθω κάθησθε καθήσθων",
        "iie": "ἐκαθήμην/καθήμην ἐκάθησο/καθῆσο ἐκάθητο/καθῆστο/καθῆτο ἐκαθήμεθα/καθήμεθα ἐκάθησθε/καθῆσθε ἐκάθηντο/καθῆντο",
        "pne": "καθῆσθαι", "ppe": "καθημεν"}),
    "ἧμαι": ("789", {
        "pie": "ἧμαι ἧσαι ἧσται ἥμεθα ἧσθε ἧνται", "pme": "ἧσο ἥσθω ἧσθε ἥσθων", "iie": "ἥμην ἧσο ἧστο ἥμεθα ἧσθε ἧντο",
        "pne": "ἧσθαι", "ppe": "ἡμεν"}),
    "χρή": ("793", {
        "pia": ". . χρή", "psa": ". . χρῇ", "poa": ". . χρείη", "iia": ". . χρῆν/ἐχρῆν", "pna": "χρῆναι", "fia": ". . χρήσει"}),
    "δεῖ": ("397", {
        "pia": ". . δεῖ", "psa": ". . δέῃ", "poa": ". . δέοι", "iia": ". . ἔδει", "pna": "δεῖν", "fia": ". . δεήσει", "aia": ". . ἐδέησε"}),
    "ἕπομαι": ("383", {
        "pie": "ἕπομαι ἕπῃ/ἕπει ἕπεται ἑπόμεθα ἕπεσθε ἕπονται", "pse": "ἕπωμαι ἕπῃ ἕπηται ἑπώμεθα ἕπησθε ἕπωνται",
        "poe": "ἑποίμην ἕποιο ἕποιτο ἑποίμεθα ἕποισθε ἕποιντο", "pme": "ἕπου ἑπέσθω ἕπεσθε ἑπέσθων",
        "iie": "εἱπόμην εἵπου εἵπετο εἱπόμεθα εἵπεσθε εἵποντο", "pne": "ἕπεσθαι", "ppe": "ἑπομεν",
        "fim": "ἕψομαι ἕψῃ/ἕψει ἕψεται ἑψόμεθα ἕψεσθε ἕψονται", "fom": "ἑψοίμην ἕψοιο ἕψοιτο ἑψοίμεθα ἕψοισθε ἕψοιντο", "fnm": "ἕψεσθαι",
        "fpm": "ἑψομεν", "aim": "ἑσπόμην ἕσπου ἕσπετο ἑσπόμεθα ἕσπεσθε ἕσποντο", "asm": "σπῶμαι σπῇ σπῆται σπώμεθα σπῆσθε σπῶνται",
        "aom": "σποίμην σποῖο σποῖτο σποίμεθα σποῖσθε σποῖντο", "amm": "σποῦ σπέσθω σπέσθε σπέσθων", "anm": "σπέσθαι", "apm": "σπομεν"}),
    "πρίαμαι": ("416", {
        "aim": "ἐπριάμην ἐπρίω ἐπρίατο ἐπριάμεθα ἐπρίασθε ἐπρίαντο", "asm": "πρίωμαι πρίῃ πρίηται πριώμεθα πρίησθε πρίωνται",
        "aom": "πριαίμην πρίαιο πρίαιτο πριαίμεθα πρίαισθε πρίαιντο", "amm": "πρίω πριάσθω πρίασθε πριάσθων",
        "anm": "πρίασθαι", "apm": "πριαμεν"}),
    "ἔξεστι": ("768", {
        "pia": ". . ἔξεστι", "psa": ". . ἐξῇ", "poa": ". . ἐξείη", "pma": ". ἐξέστω . .", "iia": ". . ἐξῆν", "pna": "ἐξεῖναι",
        "fim": ". . ἐξέσται"}),
}
SINGLE = {"ἧμαι", "χρή", "δεῖ", "ἔξεστι", "κάθημαι", "πρίαμαι", "ἕπομαι"}         # with no compounds of their own here
_OTHER_VERBS = {"δέδοικα", "ἔοικα", "εἶπον", "προσεῖπον", "εἶδον", "ἦλθον"}
# beside a verb's other forms: ἕσταμεν and ἑστώς are as right as ἑστήκαμεν and ἑστηκώς (§ 417)
ALSO = {"ἀφίημι": {"iia": "ἠφίην ἠφίεις ἠφίει ἠφίεμεν ἠφίετε ἠφίεσαν"},                                   # § 450, 451
        "ἀνέχω": {"iie": "ἠνειχόμην ἠνείχου ἠνείχετο ἠνειχόμεθα ἠνείχεσθε ἠνείχοντο",
                  "aim": "ἠνεσχόμην ἠνέσχου ἠνέσχετο ἠνεσχόμεθα ἠνέσχεσθε ἠνέσχοντο"},
        "ἵστημι": {
    "ria": ". . . ἕσταμεν ἕστατε ἑστᾶσι", "rsa": "ἑστῶ ἑστῇς ἑστῇ ἑστῶμεν ἑστῆτε ἑστῶσι",
    "roa": "ἑσταίην ἑσταίης ἑσταίη ἑσταῖμεν/ἑσταίημεν ἑσταῖτε/ἑσταίητε ἑσταῖεν/ἑσταίησαν", "rma": "ἕσταθι ἑστάτω ἕστατε ἑστάντων",
    "lia": ". . . ἕσταμεν ἕστατε ἕστασαν", "rna": "ἑστάναι", "rpa": (
        "ἑστώς ἑστῶτος ἑστῶτι ἑστῶτα|ἑστῶτες ἑστώτων ἑστῶσι ἑστῶτας", "ἑστῶσα ἑστώσης ἑστώσῃ ἑστῶσαν|ἑστῶσαι ἑστωσῶν ἑστώσαις ἑστώσας",
        "ἑστός ἑστῶτος ἑστῶτι ἑστός|ἑστῶτα ἑστώτων ἑστῶσι ἑστῶτα")}}


def whole(c: Conjugator, verb: str) -> Iterator[tuple[str, str, Made]]:
    """A verb of WHOLE, or a compound of one, as presents gives it."""
    for simple, (section, tenses) in WHOLE.items():
        if verb == simple:
            yield "irregular verb", section, _whole(c, tenses, None)
        elif simple not in SINGLE and bare(verb).endswith(bare(simple)) and len(verb) > len(simple):
            for preverb in PREVERBS:
                if letters(joined(preverb, simple)) == letters(verb):
                    yield "irregular verb", section, _whole(c, tenses, preverb)


def is_verb(lemma: str) -> bool:
    """Whether a headword looks like a verb's."""
    return lemma in WHOLE or lemma in _OTHER_VERBS or letters(lemma).endswith(("ω", "μαι", "μι"))


def also(c: Conjugator, verb: str) -> Made:
    """The forms of ALSO a verb or its simple verb has."""
    for simple, tenses in ALSO.items():
        if verb == simple:
            return _whole(c, tenses, None)
        for preverb in PREVERBS if bare(verb).endswith(bare(simple)) else ():
            if letters(joined(preverb, simple)) == letters(verb):
                return _whole(c, tenses, preverb, stays=True)
    return {}


def _whole(c: Conjugator, tenses: dict, preverb: tuple[str, str, str] | None, stays: bool = False) -> Made:
    """The forms of a table written out, with a preverb if there's one. stays: the accent never goes back onto it."""
    out: Made = {}

    def put(mark: str, words: str) -> list[str]:
        found = []
        for word in words.split("/"):
            if preverb is None:
                found.append(word)
                continue
            if stays:
                found.append(joined(preverb, word))
                continue
            kept = joined(preverb, word)
            floor = syllables(preverb[1]) if mark[0] in "il" else _last(preverb, word)
            back = c.p.word(kept, "", BACK, "", floor)
            first = back if mark[1] in "im" and mark[0] in "pr" or mark[0] == "f" else [kept]
            found += [*first, *back, kept]
        return found
    for mark, words in tenses.items():
        if mark[1] == "n":
            out[f"v--{mark}---"] = put(mark, words)
        elif isinstance(words, tuple):
            for gender, text in zip("mfn", words):
                for number, cells in zip("sp", text.split("|")):
                    for case, word in zip("ngda", cells.split()):
                        out[f"t-{number}{mark}{gender}{case}-"] = [joined(preverb, word)] if preverb else [word]
        elif mark[1] == "p":
            stem = letters(joined(preverb, words) if preverb else words)
            c.genders(out, mark[0] + mark[2], in_menos(c.d, stem, syllables(stem) - 2))
        else:
            for who, word in zip(COMMANDS if mark[1] == "m" else PEOPLE, words.split()):
                if word != ".":
                    out[f"v{who}{mark}---"] = put(mark, word)
    return out
