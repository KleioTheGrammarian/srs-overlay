"""Which version of other people's files is downloaded: the dictionaries, the grammars, the tables of forms and the texts.

They're kept in repositories that go on changing, and a new version of a dictionary could be one that the program can't read.
So the version of each is the one this program was tried with, by the number that git gives it, which nobody can give to
other files. Only the texts are taken as they are now, for what has been corrected in them; one that's no longer where it
was (they are renamed now and then) comes from the version here (as_tried).

`python -m maintenance.newer_sources` says which have a newer version, and can put its number here."""
from __future__ import annotations

COMMITS = {
    "PerseusDL/lexica": "1c34cdf756c63cf37db61bd366d733431dbd7aa0",                      # LSJ, Lewis & Short, Lewis
    "helmadik/MiddleLiddell": "2dff8fe1f29fae567ed211dbcdc30fda0ebd7267",
    "alpheios-project/mjm": "f953ce47a349b50ac944ae62f41d4d517c16a957",                  # the short definitions
    "mk270/whitakers-words": "e958a5bbc17327884dacfcfe8ec5df789a30eaa4",
    "gcelano/LemmatizedAncientGreekXML": "c1f83343f869e9fab2647c2c1c3fe5618ca80a88",     # Morpheus's forms
    "alpheios-project/grammar-smyth": "d7796df9b3cbccd0a04cdc2b7aebe7d7869e1d28",
    "PerseusDL/canonical-pdlrefwk": "02768b0c37d6102be4899fc0eb57f9d348195243",          # Allen & Greenough
    "PerseusDL/canonical-greekLit": "7d430e754771db61a4ae6dc3e79965bf937623e9",
    "OpenGreekAndLatin/First1KGreek": "7d1ceb0a8849a07f79705836bd573917432bd173",
    "PerseusDL/canonical-latinLit": "2a82ab856b090e632d60112e7b38752af0998a09",
}
ODYCY_MODEL = "5737617d53b012a62f017a383b8469a6a5b9f5d9"        # of huggingface.co/chcaa/grc_odycy_joint_sm
RAW = "https://raw.githubusercontent.com"


def raw(repository: str, path: str) -> str:
    """The address of a file of a repository, in the version named here."""
    return f"{RAW}/{repository}/{COMMITS[repository]}/{path}"


def as_tried(url: str) -> str | None:
    """The address of the same file in the version named here, if `url` is that of one as it is now."""
    for repository, commit in COMMITS.items():
        now = f"{RAW}/{repository}/master/"
        if url.startswith(now):
            return f"{RAW}/{repository}/{commit}/{url[len(now):]}"
    return None
