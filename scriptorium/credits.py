"""Who made what Scriptorium uses, and under which license: the one list behind
Settings → Credits and licenses and CREDITS.md.

    python -m scriptorium.credits          rewrite CREDITS.md from this list
"""
from __future__ import annotations

import os

from scriptorium import paths

# (group, [(name, by, license, url, note)])
CREDITS = [
    ("Scriptorium", [
        ("Scriptorium", "The Scriptorium authors", "GNU GPL, version 3 or later",
         "https://www.gnu.org/licenses/gpl-3.0.html",
         "Free software: you may share and change it under the GPL's terms. It comes with no warranty. "
         "The full text is LICENSE.txt in the program folder (LICENSE in the sources)."),
    ]),
    ("Shipped with Scriptorium", [
        ("Greek Top 1000 (deck)",
         "Words 1–524 and their meanings: Christopher Francese, Greek Core Vocabulary, Dickinson College "
         "Commentaries (2014). Words 525–1000: ranked by how often they occur in 1.5 million words of "
         "Perseus texts (54 works) read by OdyCy; their cards written for Scriptorium, checked against "
         "LSJ and Middle Liddell",
         "CC BY-SA 4.0 (Dickinson College Commentaries' list: CC BY-SA)",
         "https://dcc.dickinson.edu/greek-core-list", ""),
        ("Latin Top 1000 (deck)",
         "Latin Core Vocabulary, Dickinson College Commentaries",
         "CC BY-SA 4.0 (Dickinson College Commentaries' list: CC BY-SA)",
         "https://dcc.dickinson.edu/latin-core-list1", ""),
        ("Python 3.14", "Python Software Foundation", "PSF License Agreement", "https://www.python.org",
         "Built into the installed program, with the libraries it carries (OpenSSL, SQLite, libffi, "
         "bzip2, XZ, zlib, Zstandard, Expat, mpdecimal, and on Windows the Microsoft C runtime). Their "
         "licenses are in the program folder's licenses\\Python.txt (on a Mac, in the app's "
         "Contents/Resources/licenses)."),
        ("Tcl/Tk 8.6", "The Tcl/Tk authors", "Tcl/Tk license (BSD-style)", "https://www.tcl-lang.org",
         "Built into the installed program; draws its windows. The Linux version carries Ubuntu's build of it, "
         "with the libraries it needs that a desktop may not have (Xft, Xss, and what Python was built with): "
         "their licenses, as Ubuntu gives them, are in the program folder's licenses/ubuntu."),
        ("FSRS-6", "Open Spaced Repetition (Jarrett Ye and contributors)", "MIT (py-fsrs); BSD 3-Clause (fsrs-optimizer)",
         "https://github.com/open-spaced-repetition",
         "The memory model that says when a card comes back, its standard numbers, and how to fit them to someone's "
         "answers; written anew for Scriptorium (core\\scheduler.py, core\\fitting.py)."),
        ("Pillow", "Jeffrey A. Clark and contributors; PIL by Fredrik Lundh and Secret Labs AB",
         "MIT-CMU (HPND)", "https://python-pillow.github.io",
         "Built into the installed program; shows the manuscripts' pictures. Its license is in the "
         "program folder's licenses\\Pillow.txt."),
        ("Lua, by way of Lupa", "Lua.org, PUC-Rio (Roberto Ierusalimschy, Waldemar Celes, Luiz Henrique de Figueiredo); Lupa by "
         "Stefan Behnel and contributors", "MIT", "https://github.com/scoder/lupa",
         "Built into the installed program; runs the scripts that nodes of the notes' graphs are written in. Its license is in "
         "the program folder's licenses\\Lupa.txt."),
        ("List of manuscripts", "The Scriptorium authors, from the libraries' own descriptions, Pinakes "
         "(IRHT–CNRS) and the editions' lists of manuscripts", "CC BY-SA 4.0", "",
         "Which manuscripts of a text are online, and where the text is in them "
         "(manuscripts\\manuscripts.json)."),
        ("List of English translations", "The Scriptorium authors, from the files of the Perseus Digital Library and "
         "Open Greek and Latin", "CC BY-SA 4.0", "",
         "Which texts have an English translation, whose it is, and which of its numbers are the original's "
         "(translations\\translations.json)."),
        ("Who people and places are", "The Scriptorium authors", "CC BY-SA 4.0", "",
         "What the reader says about a name: about 5,000 names in Greek and Latin texts, written for Scriptorium "
         "(names\\greek.txt and latin.txt)."),
        ("Principal parts of Greek verbs", "The Scriptorium authors, checked against the list of verbs in Smyth's Greek "
         "Grammar and Morpheus", "CC BY-SA 4.0", "",
         "What a new card for a Greek verb shows: λαμβάνω, λήψομαι, ἔλαβον, … (principal_parts\\greek.txt)."),
        ("Words under several headwords", "The Scriptorium authors", "CC BY-SA 4.0", "",
         "Which other headwords a card counts for: nec for neque, πράττω for πράσσω (other_headwords.tsv)."),
        ("Word families", "Made from Middle Liddell (Liddell and Scott; Perseus Digital Library, Unicode edition by Helma Dik) and "
         "Lewis's Elementary Latin Dictionary (Perseus Digital Library), and corrected by hand", "CC BY-SA 4.0", "",
         "What a word comes from and what's made from it, on the side panel's Family tab (families\\greek.tsv and latin.tsv)."),
        ("Writing exercises", "The Scriptorium authors", "CC BY-SA 4.0", "",
         "The sentences to change, join or translate on the Practice page's Production tab, and their answers "
         "(exercises\\greek.tsv and latin.tsv)."),
        ("English relatives", "The Scriptorium authors", "CC BY-SA 4.0", "",
         "The English words that come from the Greek and Latin Top 1000 (families\\english_greek.tsv and english_latin.tsv)."),
        ("Printed editions", "The headers of the Perseus Digital Library's and the First Thousand Years of Greek's files",
         "CC BY-SA 4.0", "",
         "Which printed book a text was made from, for saved quotes exported to a paper (editions\\printed.tsv)."),
        ("The words of the catalog's texts", "Counted in the texts of the Perseus Digital Library and the First Thousand Years of "
         "Greek, with OdyCy, LatinCy and Morpheus to find the headwords", "CC BY-SA 4.0", "",
         "How much of a text you'd know before you download it, on the Library's Recommended tab (profiles\\greek.db and "
         "latin.db)."),
        ("Greek → Latin and Latin → Greek", "The Scriptorium authors, from Middle Liddell, LSJ, Lewis and Lewis & Short (Perseus "
         "Digital Library; Unicode Middle Liddell by Helma Dik), the Dickinson College core vocabulary and Wilfred Major's list, and "
         "by matching the verses of the Greek and the Latin Bible", "CC BY-SA 4.0", "",
         "The dictionaries from one language to the other, and how translators put a word (greek_latin\\across.db)."),
        ("The Greek Bible", "Westcott and Hort's New Testament (Perseus Digital Library) and Swete's Septuagint (First Thousand Years "
         "of Greek)", "CC BY-SA 4.0", "https://github.com/PerseusDL/canonical-greekLit",
         "The Greek verses in How translators put it (greek_latin\\across.db)."),
        ("The Clementine Vulgate", "eBible.org", "Public domain", "https://ebible.org/latVUC/",
         "The Latin verses in How translators put it, and the books of the Latin Bible in the catalog, which are downloaded when you "
         "import one."),
        ("Lengths of Greek vowels", "Learned from the verse of the Perseus Digital Library and the First Thousand Years of Greek",
         "CC BY-SA 4.0", "",
         "Which syllables of a sung line are long and which short, in the reader's scansion (lengths\\greek.tsv)."),
        ("Greek keyboard cheatsheet", "The Scriptorium authors, from Windows' own Greek Polytonic keyboard, the "
         "GreekKeys Unicode User's Guide (Society for Classical Studies), Unicode CLDR's keyboard data and "
         "xkeyboard-config's gr(polytonic) with X11's Compose tables", "Part of Scriptorium (GPL); CLDR's data: "
         "Unicode License v3; xkeyboard-config and X11: MIT", "https://github.com/unicode-org/cldr",
         "MnemoType's Keyboard cheatsheet: which keys type polytonic Greek on Windows, a Mac and Linux "
         "(lang\\greek_keyboards.py)."),
        ("PyInstaller", "The PyInstaller team", "GPL 2.0 with an exception for the programs it builds",
         "https://pyinstaller.org", "Its launcher starts the installed program."),
        ("Inno Setup", "Jordan Russell and Martijn Laan", "Inno Setup License", "https://jrsoftware.org",
         "Makes the Windows installer."),
        ("PyObjC", "Ronald Oussoren and contributors", "MIT", "https://github.com/ronaldoussoren/pyobjc",
         "Only in the Mac version: its menu-bar icon and pop-up talk to macOS through it. Its license is in "
         "the app's Contents/Resources/licenses/PyObjC.txt."),
        ("certifi", "Kenneth Reitz and contributors; the certificates from Mozilla", "MPL-2.0",
         "https://github.com/certifi/python-certifi",
         "Only in the Mac and Linux versions: the certificates websites are checked against when it downloads "
         "(on Linux, where the system has no file of its own). Its source is at that address; its "
         "license is in the app's Contents/Resources/licenses/certifi.txt (on Linux, the program folder's "
         "licenses/certifi.txt)."),
        ("jeepney", "Thomas Kluyver and contributors", "MIT", "https://gitlab.com/takluyver/jeepney",
         "Only in the Linux version: its tray icon talks to the desktop (over D-Bus) through it. Its license "
         "is in the program folder's licenses/jeepney.txt."),
    ]),
    ("Greek: downloaded when you set it up", [
        ("LSJ, A Greek–English Lexicon", "Liddell, Scott and Jones; Perseus Digital Library, Tufts University",
         "CC BY-SA 4.0", "https://github.com/PerseusDL/lexica", ""),
        ("Middle Liddell, An Intermediate Greek–English Lexicon",
         "Liddell and Scott; Perseus Digital Library, Tufts University; Unicode edition by Helma Dik (Logeion)",
         "CC BY-SA (Perseus); no license stated for the Unicode edition",
         "https://github.com/helmadik/MiddleLiddell", "Helma Dik asks that both Tufts and she be credited."),
        ("Short definitions", "The Alpheios project: Wilfred Major's core list, Logeion and Middle Liddell",
         "No license stated", "https://github.com/alpheios-project/mjm",
         "The one-line meanings on cards and in the reader."),
        ("Morpheus forms table", "Morpheus (Perseus Digital Library); table by Giuseppe G. A. Celano",
         "CC BY-NC 4.0 (non-commercial)", "https://github.com/gcelano/LemmatizedAncientGreekXML",
         "Repairs the headwords the lemmatizer gets wrong."),
        ("OdyCy and its lookup table", "Center for Humanities Computing, Aarhus University "
         "(trained on the Universal Dependencies Ancient Greek treebanks)", "MIT",
         "https://huggingface.co/chcaa/grc_odycy_joint_sm", "Matches each Greek word to its headword."),
        ("spaCy and the packages it needs", "Explosion and others", "MIT and other open licenses",
         "https://spacy.io", "Installed with OdyCy."),
        ("Python 3.12 for OdyCy", "Python Software Foundation; built by Astral (python-build-standalone)",
         "PSF License Agreement and the licenses of its libraries",
         "https://github.com/astral-sh/python-build-standalone", "Installed with OdyCy."),
        ("uv", "Astral", "MIT or Apache 2.0", "https://github.com/astral-sh/uv",
         "Installs OdyCy's packages; deleted afterwards."),
        ("Smyth, A Greek Grammar for Colleges",
         "Herbert Weir Smyth; Perseus Digital Library, Tufts University; Alpheios project edition",
         "CC BY-NC-SA 3.0 US (non-commercial)", "https://github.com/alpheios-project/grammar-smyth", ""),
    ]),
    ("Latin: downloaded when you set it up", [
        ("Lewis & Short, A Latin Dictionary; Lewis, An Elementary Latin Dictionary",
         "Charlton T. Lewis and Charles Short; Perseus Digital Library, Tufts University",
         "CC BY-SA 4.0", "https://github.com/PerseusDL/lexica", ""),
        ("Whitaker's Words", "William A. Whitaker", "Free for any use (the author's own grant)",
         "https://github.com/mk270/whitakers-words", "Latin word forms and short meanings."),
        ("DCC Latin Core Vocabulary", "Dickinson College Commentaries", "CC BY-SA",
         "https://dcc.dickinson.edu/latin-core-list1", "Text levels and the commonest words' meanings."),
        ("LatinCy", "Patrick J. Burns (trained on the Universal Dependencies Latin treebanks and LASLA's)", "MIT",
         "https://huggingface.co/latincy/la_core_web_md", "Reads each Latin word in its sentence. Optional."),
        ("spaCy, the packages it needs, Python 3.12 and uv", "Explosion, Astral and others",
         "As for OdyCy, above", "https://spacy.io", "Installed with LatinCy, in an environment of its own."),
        ("LatinCy lookups", "Patrick J. Burns",
         "Code MIT; its data from Wiktionary (CC BY-SA 3.0) and Universal Dependencies treebanks "
         "(CC BY-NC-SA 3.0, non-commercial)", "https://github.com/latincy/la-latincy-lookups",
         "Matches Latin forms to headwords."),
        ("Allen & Greenough, New Latin Grammar",
         "J. H. Allen and J. B. Greenough; Perseus Digital Library, Tufts University",
         "CC BY-SA 4.0", "https://github.com/PerseusDL/canonical-pdlrefwk", ""),
    ]),
    ("Manuscripts: shown from the libraries that hold them", [
        ("Manuscript pictures", "The libraries that hold the manuscripts (each is named under its pictures)",
         "Each library's own terms, shown under every picture; some allow only non-commercial use",
         "https://iiif.io", "Your computer fetches them from the library when you open a manuscript; "
         "Scriptorium doesn't carry them."),
        ("Where the Iliad is on each page of the Venetus A", "The Homer Multitext project",
         "CC BY-NC 4.0", "https://www.homermultitext.org",
         "The first line on each page, and the book's page order, from its release 2026f "
         "(manuscripts\\marks\\hmt-venetus-a.json)."),
        ("Where John is on each page of Codex Vaticanus",
         "The New Testament Virtual Manuscript Room (NT.VMR), Institut für Neutestamentliche "
         "Textforschung, Münster", "CC BY", "https://ntvmr.uni-muenster.de",
         "Its index of the verses on each page (manuscripts\\marks\\ntvmr-vaticanus-john.json)."),
        ("Which works are on which pages", "The libraries' own descriptions of their manuscripts, in their "
         "manifests: the Vatican Library and Heidelberg University Library", "Each library's own terms",
         "https://digi.vatlib.it", "Matched to the catalog's works for the manuscript list "
         "(manuscripts\\manuscripts.json); each entry quotes the heading it came from."),
    ]),
    ("Texts: downloaded when you import them", [
        ("Perseus canonical-greekLit and canonical-latinLit", "Perseus Digital Library, Tufts University "
         "(https://www.perseus.tufts.edu/)", "CC BY-SA 4.0", "https://github.com/PerseusDL",
         "The texts, and most of the English translations. A few of the Latin files don't state a license of their "
         "own; the collection's terms (CC BY-SA 4.0, unless a file says otherwise) are theirs too. The window names "
         "each translator."),
        ("First1KGreek", "Open Greek and Latin", "CC BY-SA 4.0",
         "https://github.com/OpenGreekAndLatin/First1KGreek", "Texts, and some English translations."),
        ("World English Bible", "Rainbow Missions, Inc.; in the Perseus Digital Library's edition", "Public domain; "
         "the edition CC BY-SA 4.0", "https://worldenglish.bible", "The translation of the New Testament's books, and, made from "
         "the Hebrew, of the Old Testament's."),
        ("Authors' and works' Greek names", "Wikidata", "CC0", "https://www.wikidata.org", ""),
    ]),
]

INTRO = ("Scriptorium is free software under the GNU General Public License, version 3 or later, and "
         "comes with no warranty. It's built on dictionaries, texts and tools that their makers share "
         "freely. The installer carries only Scriptorium and the group after it; everything else is "
         "downloaded by your own computer, from its makers, when you set it up. Some of it is for "
         "non-commercial use only (CC BY-NC); CC BY-SA asks that what's made from it is shared alike.")


def markdown() -> str:
    """The credits as the text of CREDITS.md."""
    out = ["# Credits and licenses", "", INTRO, ""]
    for group, items in CREDITS:
        out += [f"## {group}", "", "| What | By | License |", "|---|---|---|"]
        for name, by, lic, url, note in items:
            what = (f"[{name}]({url})" if url else name) + (f"<br>{note}" if note else "")
            out.append(f"| {what} | {by} | {lic} |")
        out.append("")
    return "\n".join(out)


def write_markdown(path: str | None = None) -> str:
    """Write CREDITS.md, or another file, and return its path."""
    path = path or os.path.join(paths.APP_DIR, "CREDITS.md")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(markdown())
    return path


if __name__ == "__main__":
    print(write_markdown())
