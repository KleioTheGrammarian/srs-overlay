"""How editors spell Latin: one prints quom, volgus, adpeto and expecto where another has cum, vulgus, appeto and exspecto.
It's the same word in both. plain() writes a word one way, whichever way it was spelled, for telling whether two editions
have the same one (lang/same_word.py). What comes out isn't always how anybody writes it (aequum: aecum).

What can be another word, or another form of one, isn't here: ut and uti, honos and honor, omnis and omnes, consili and
consilii. Words come as bare() gives them, with u for v and i for j."""
from __future__ import annotations

import re
from functools import lru_cache

_RULES = [(re.compile(old), new) for old, new in (
    # after u or v: suom, quom, vivont, sequuntur, and quoius for cuius
    (r"uo(?=m(?:que|ue|ne)?$|nt(?:ur)?(?:que)?$)", "uu"),
    ("quu", "cu"),
    ("quoi", "cui"),
    (r"uol(?=[cgnst])", "uul"),                                 # volgus, volnus, voltus
    (r"uo(?=rs|rt|ster|str)", "ue"),                            # divorsus, vorto, voster
    # a prefix before the next letter
    (r"^ad(?=s[cpt]|gn)", "a"), (r"^ad(?=qu)", "ac"), (r"^ad(?=([cfglnprst]))", r"a\1"),
    (r"^con(?=([lmr]))", r"co\1"), (r"^con(?=[bp])", "com"), (r"^conn(?=ec|ex|iu|ix|ub)", "con"), ("^coniunx$", "coniux"),
    (r"^in(?=([lmr]))", r"i\1"), (r"^in(?=[bp])", "im"),
    (r"^ob(?=([cfgp]))", r"o\1"), (r"^ob(?=[st])", "op"), ("^aps(?=[^i])", "abs"),
    (r"^sub(?=([cfgmpr]))", r"su\1"), ("^sup(?=t)", "sub"), ("^exs(?!c|ter|$)", "ex"), ("^ecf", "eff"), ("^transs", "trans"),
    (r"^(ab|ad|con|de|dis|e|in|ob|pro|re|sub)ii(?=c)", r"\1i"),  # abiicio
    # i or u, e or i
    (r"^(max|opt|plur|prox|pess|inf|min|post|ult|int|finit|marit|legit|dec|sept|aest|exist)um(?=[aeiou])", r"\1im"),
    (r"(iss|err|ill)um(?=(?:[aeiou]|ae|am|as|is|os|um|us|arum|orum)(?:que)?$)", r"\1im"),
    (r"lub(?=e[tnra]|i[dt])", "lib"), ("^monum", "monim"), ("^incl[uy]t", "inclit"),
    (r"iund(?=[aeiou])", "iend"),                               # faciundi
    (r"^(intel|neg)leg", r"\1lig"), (r"^(ben|mal)i(?=dic|fic|uol)", r"\1e"),
    ("^epistol", "epistul"), ("^adolesc(?=en)", "adulesc"),
    # consonants
    (r"^(at|per|prae|re|)tempt(?=[aeo])", r"\1tent"), ("mp(?=[st])", "m"),      # sumptus, and hiemps
    (r"m(?=qu|[cd])", "n"),                                     # numquam, eumdem
    ("^nequi[cd]qu", "nequiqu"), ("quicqu", "quidqu"), ("^set$", "sed"), ("^haut$", "haud"), ("^aput$", "apud"),
    ("^(?:cott|quot)idi", "cotidi"), (r"^k(?=ae|ar|alend)", "c"), (r"^lach?r[iy]", "lacri"), ("^sylu", "silu"), ("^hyem", "hiem"), ("pulc(?=er|r)", "pulch"),
    ("^paull", "paul"), ("^caussa", "causa"), ("^littor", "litor"), ("^liter(?=[aiou])", "litter"), ("^quatuor", "quattuor"),
    ("^iupiter$", "iuppiter"), ("^milli(?=a|bus|um)", "mili"), ("^querell", "querel"), ("^oportun", "opportun"),
    ("^solicit", "sollicit"), ("^soll?enn", "sollemn"), ("^solemn", "sollemn"),
    # ae, oe or e
    ("^coel(?=[eiou])", "cael"), ("^coen(?=a)", "cen"), ("^c[ao]eter", "ceter"), ("^moe(?=st|r[eo])", "mae"),
    ("^foemin", "femin"), ("^f[ao]en(?=[eiou])", "fen"), ("^opsc[ao]en", "opscen"), ("^praeli(?=[aou])", "proeli"),
    ("^secul(?=[aiou])", "saecul"))]
_OLD = re.compile(r"(?<!^q)uom(?:que)?$")          # not quom, which some have beside novum


@lru_cache(maxsize=100_000)
def plain(word: str) -> str:
    """A word in one spelling: quom, quum and cum are all cum."""
    for old, new in _RULES:
        word = old.sub(new, word)
    return word


def is_old(words) -> bool:
    """Whether a text writes novom and suom for novum and suum; it will have novos for novus too."""
    return sum(1 for w in words if _OLD.search(w)) >= 3


def old_nominative(old: str, other: str) -> bool:
    """Whether a word of a text that writes novom, novos, can be the novus that the other has. By itself it can't be told: novos
    is also "new" of several people or things."""
    return old.endswith("uos") and other.endswith("uus") and plain(old[:-2]) == plain(other[:-2])
