# Credits and licenses

Scriptorium is free software under the GNU General Public License, version 3 or later, and comes with no warranty. It's built on dictionaries, texts and tools that their makers share freely. The installer carries only Scriptorium and the group after it; everything else is downloaded by your own computer, from its makers, when you set it up. Some of it is for non-commercial use only (CC BY-NC); CC BY-SA asks that what's made from it is shared alike.

## Scriptorium

| What | By | License |
|---|---|---|
| [Scriptorium](https://www.gnu.org/licenses/gpl-3.0.html)<br>Free software: you may share and change it under the GPL's terms. It comes with no warranty. The full text is LICENSE.txt in the program folder (LICENSE in the sources). | The Scriptorium authors | GNU GPL, version 3 or later |

## Shipped with Scriptorium

| What | By | License |
|---|---|---|
| [Greek Top 1000 (deck)](https://dcc.dickinson.edu/greek-core-list) | Words 1–524 and their meanings: Christopher Francese, Greek Core Vocabulary, Dickinson College Commentaries (2014). Words 525–1000: ranked by how often they occur in 1.5 million words of Perseus texts (54 works) read by OdyCy; their cards written for Scriptorium, checked against LSJ and Middle Liddell | CC BY-SA 4.0 (Dickinson College Commentaries' list: CC BY-SA) |
| [Latin Top 1000 (deck)](https://dcc.dickinson.edu/latin-core-list1) | Latin Core Vocabulary, Dickinson College Commentaries | CC BY-SA 4.0 (Dickinson College Commentaries' list: CC BY-SA) |
| [Python 3.14](https://www.python.org)<br>Built into the installed program, with the libraries it carries (OpenSSL, SQLite, libffi, bzip2, XZ, zlib, Zstandard, Expat, mpdecimal, and on Windows the Microsoft C runtime). Their licenses are in the program folder's licenses\Python.txt (on a Mac, in the app's Contents/Resources/licenses). | Python Software Foundation | PSF License Agreement |
| [Tcl/Tk 8.6](https://www.tcl-lang.org)<br>Built into the installed program; draws its windows. The Linux version carries Ubuntu's build of it, with the libraries it needs that a desktop may not have (Xft, Xss, and what Python was built with): their licenses, as Ubuntu gives them, are in the program folder's licenses/ubuntu. | The Tcl/Tk authors | Tcl/Tk license (BSD-style) |
| [FSRS-6](https://github.com/open-spaced-repetition)<br>The memory model that says when a card comes back, its standard numbers, and how to fit them to someone's answers; written anew for Scriptorium (core\scheduler.py, core\fitting.py). | Open Spaced Repetition (Jarrett Ye and contributors) | MIT (py-fsrs); BSD 3-Clause (fsrs-optimizer) |
| [Pillow](https://python-pillow.github.io)<br>Built into the installed program; shows the manuscripts' pictures. Its license is in the program folder's licenses\Pillow.txt. | Jeffrey A. Clark and contributors; PIL by Fredrik Lundh and Secret Labs AB | MIT-CMU (HPND) |
| [Lua, by way of Lupa](https://github.com/scoder/lupa)<br>Built into the installed program; runs the scripts that nodes of the notes' graphs are written in. Its license is in the program folder's licenses\Lupa.txt. | Lua.org, PUC-Rio (Roberto Ierusalimschy, Waldemar Celes, Luiz Henrique de Figueiredo); Lupa by Stefan Behnel and contributors | MIT |
| List of manuscripts<br>Which manuscripts of a text are online, and where the text is in them (manuscripts\manuscripts.json). | The Scriptorium authors, from the libraries' own descriptions, Pinakes (IRHT–CNRS) and the editions' lists of manuscripts | CC BY-SA 4.0 |
| List of English translations<br>Which texts have an English translation, whose it is, and which of its numbers are the original's (translations\translations.json). | The Scriptorium authors, from the files of the Perseus Digital Library and Open Greek and Latin | CC BY-SA 4.0 |
| Who people and places are<br>What the reader says about a name: about 5,000 names in Greek and Latin texts, written for Scriptorium (names\greek.txt and latin.txt). | The Scriptorium authors | CC BY-SA 4.0 |
| Principal parts of Greek verbs<br>What a new card for a Greek verb shows: λαμβάνω, λήψομαι, ἔλαβον, … (principal_parts\greek.txt). | The Scriptorium authors, checked against the list of verbs in Smyth's Greek Grammar and Morpheus | CC BY-SA 4.0 |
| Words under several headwords<br>Which other headwords a card counts for: nec for neque, πράττω for πράσσω (other_headwords.tsv). | The Scriptorium authors | CC BY-SA 4.0 |
| Word families<br>What a word comes from and what's made from it, on the side panel's Family tab (families\greek.tsv and latin.tsv). | Made from Middle Liddell (Liddell and Scott; Perseus Digital Library, Unicode edition by Helma Dik) and Lewis's Elementary Latin Dictionary (Perseus Digital Library), and corrected by hand | CC BY-SA 4.0 |
| Writing exercises<br>The sentences to change, join or translate on the Practice page's Production tab, and their answers (exercises\greek.tsv and latin.tsv). | The Scriptorium authors | CC BY-SA 4.0 |
| English relatives<br>The English words that come from the Greek and Latin Top 1000 (families\english_greek.tsv and english_latin.tsv). | The Scriptorium authors | CC BY-SA 4.0 |
| Printed editions<br>Which printed book a text was made from, for saved quotes exported to a paper (editions\printed.tsv). | The headers of the Perseus Digital Library's and the First Thousand Years of Greek's files | CC BY-SA 4.0 |
| The words of the catalog's texts<br>How much of a text you'd know before you download it, on the Library's Recommended tab (profiles\greek.db and latin.db). | Counted in the texts of the Perseus Digital Library and the First Thousand Years of Greek, with OdyCy, LatinCy and Morpheus to find the headwords | CC BY-SA 4.0 |
| Greek → Latin and Latin → Greek<br>The dictionaries from one language to the other, and how translators put a word (greek_latin\across.db). | The Scriptorium authors, from Middle Liddell, LSJ, Lewis and Lewis & Short (Perseus Digital Library; Unicode Middle Liddell by Helma Dik), the Dickinson College core vocabulary and Wilfred Major's list, and by matching the verses of the Greek and the Latin Bible | CC BY-SA 4.0 |
| [The Greek Bible](https://github.com/PerseusDL/canonical-greekLit)<br>The Greek verses in How translators put it (greek_latin\across.db). | Westcott and Hort's New Testament (Perseus Digital Library) and Swete's Septuagint (First Thousand Years of Greek) | CC BY-SA 4.0 |
| [The Clementine Vulgate](https://ebible.org/latVUC/)<br>The Latin verses in How translators put it, and the books of the Latin Bible in the catalog, which are downloaded when you import one. | eBible.org | Public domain |
| Lengths of Greek vowels<br>Which syllables of a sung line are long and which short, in the reader's scansion (lengths\greek.tsv). | Learned from the verse of the Perseus Digital Library and the First Thousand Years of Greek | CC BY-SA 4.0 |
| [Greek keyboard cheatsheet](https://github.com/unicode-org/cldr)<br>MnemoType's Keyboard cheatsheet: which keys type polytonic Greek on Windows, a Mac and Linux (lang\greek_keyboards.py). | The Scriptorium authors, from Windows' own Greek Polytonic keyboard, the GreekKeys Unicode User's Guide (Society for Classical Studies), Unicode CLDR's keyboard data and xkeyboard-config's gr(polytonic) with X11's Compose tables | Part of Scriptorium (GPL); CLDR's data: Unicode License v3; xkeyboard-config and X11: MIT |
| [PyInstaller](https://pyinstaller.org)<br>Its launcher starts the installed program. | The PyInstaller team | GPL 2.0 with an exception for the programs it builds |
| [Inno Setup](https://jrsoftware.org)<br>Makes the Windows installer. | Jordan Russell and Martijn Laan | Inno Setup License |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc)<br>Only in the Mac version: its menu-bar icon and pop-up talk to macOS through it. Its license is in the app's Contents/Resources/licenses/PyObjC.txt. | Ronald Oussoren and contributors | MIT |
| [certifi](https://github.com/certifi/python-certifi)<br>Only in the Mac and Linux versions: the certificates websites are checked against when it downloads (on Linux, where the system has no file of its own). Its source is at that address; its license is in the app's Contents/Resources/licenses/certifi.txt (on Linux, the program folder's licenses/certifi.txt). | Kenneth Reitz and contributors; the certificates from Mozilla | MPL-2.0 |
| [jeepney](https://gitlab.com/takluyver/jeepney)<br>Only in the Linux version: its tray icon talks to the desktop (over D-Bus) through it. Its license is in the program folder's licenses/jeepney.txt. | Thomas Kluyver and contributors | MIT |

## Greek: downloaded when you set it up

| What | By | License |
|---|---|---|
| [LSJ, A Greek–English Lexicon](https://github.com/PerseusDL/lexica) | Liddell, Scott and Jones; Perseus Digital Library, Tufts University | CC BY-SA 4.0 |
| [Middle Liddell, An Intermediate Greek–English Lexicon](https://github.com/helmadik/MiddleLiddell)<br>Helma Dik asks that both Tufts and she be credited. | Liddell and Scott; Perseus Digital Library, Tufts University; Unicode edition by Helma Dik (Logeion) | CC BY-SA (Perseus); no license stated for the Unicode edition |
| [Short definitions](https://github.com/alpheios-project/mjm)<br>The one-line meanings on cards and in the reader. | The Alpheios project: Wilfred Major's core list, Logeion and Middle Liddell | No license stated |
| [Morpheus forms table](https://github.com/gcelano/LemmatizedAncientGreekXML)<br>Repairs the headwords the lemmatizer gets wrong. | Morpheus (Perseus Digital Library); table by Giuseppe G. A. Celano | CC BY-NC 4.0 (non-commercial) |
| [OdyCy and its lookup table](https://huggingface.co/chcaa/grc_odycy_joint_sm)<br>Matches each Greek word to its headword. | Center for Humanities Computing, Aarhus University (trained on the Universal Dependencies Ancient Greek treebanks) | MIT |
| [spaCy and the packages it needs](https://spacy.io)<br>Installed with OdyCy. | Explosion and others | MIT and other open licenses |
| [Python 3.12 for OdyCy](https://github.com/astral-sh/python-build-standalone)<br>Installed with OdyCy. | Python Software Foundation; built by Astral (python-build-standalone) | PSF License Agreement and the licenses of its libraries |
| [uv](https://github.com/astral-sh/uv)<br>Installs OdyCy's packages; deleted afterwards. | Astral | MIT or Apache 2.0 |
| [Smyth, A Greek Grammar for Colleges](https://github.com/alpheios-project/grammar-smyth) | Herbert Weir Smyth; Perseus Digital Library, Tufts University; Alpheios project edition | CC BY-NC-SA 3.0 US (non-commercial) |

## Latin: downloaded when you set it up

| What | By | License |
|---|---|---|
| [Lewis & Short, A Latin Dictionary; Lewis, An Elementary Latin Dictionary](https://github.com/PerseusDL/lexica) | Charlton T. Lewis and Charles Short; Perseus Digital Library, Tufts University | CC BY-SA 4.0 |
| [Whitaker's Words](https://github.com/mk270/whitakers-words)<br>Latin word forms and short meanings. | William A. Whitaker | Free for any use (the author's own grant) |
| [DCC Latin Core Vocabulary](https://dcc.dickinson.edu/latin-core-list1)<br>Text levels and the commonest words' meanings. | Dickinson College Commentaries | CC BY-SA |
| [LatinCy](https://huggingface.co/latincy/la_core_web_md)<br>Reads each Latin word in its sentence. Optional. | Patrick J. Burns (trained on the Universal Dependencies Latin treebanks and LASLA's) | MIT |
| [spaCy, the packages it needs, Python 3.12 and uv](https://spacy.io)<br>Installed with LatinCy, in an environment of its own. | Explosion, Astral and others | As for OdyCy, above |
| [LatinCy lookups](https://github.com/latincy/la-latincy-lookups)<br>Matches Latin forms to headwords. | Patrick J. Burns | Code MIT; its data from Wiktionary (CC BY-SA 3.0) and Universal Dependencies treebanks (CC BY-NC-SA 3.0, non-commercial) |
| [Allen & Greenough, New Latin Grammar](https://github.com/PerseusDL/canonical-pdlrefwk) | J. H. Allen and J. B. Greenough; Perseus Digital Library, Tufts University | CC BY-SA 4.0 |

## Manuscripts: shown from the libraries that hold them

| What | By | License |
|---|---|---|
| [Manuscript pictures](https://iiif.io)<br>Your computer fetches them from the library when you open a manuscript; Scriptorium doesn't carry them. | The libraries that hold the manuscripts (each is named under its pictures) | Each library's own terms, shown under every picture; some allow only non-commercial use |
| [Where the Iliad is on each page of the Venetus A](https://www.homermultitext.org)<br>The first line on each page, and the book's page order, from its release 2026f (manuscripts\marks\hmt-venetus-a.json). | The Homer Multitext project | CC BY-NC 4.0 |
| [Where John is on each page of Codex Vaticanus](https://ntvmr.uni-muenster.de)<br>Its index of the verses on each page (manuscripts\marks\ntvmr-vaticanus-john.json). | The New Testament Virtual Manuscript Room (NT.VMR), Institut für Neutestamentliche Textforschung, Münster | CC BY |
| [Which works are on which pages](https://digi.vatlib.it)<br>Matched to the catalog's works for the manuscript list (manuscripts\manuscripts.json); each entry quotes the heading it came from. | The libraries' own descriptions of their manuscripts, in their manifests: the Vatican Library and Heidelberg University Library | Each library's own terms |

## Texts: downloaded when you import them

| What | By | License |
|---|---|---|
| [Perseus canonical-greekLit and canonical-latinLit](https://github.com/PerseusDL)<br>The texts, and most of the English translations. A few of the Latin files don't state a license of their own; the collection's terms (CC BY-SA 4.0, unless a file says otherwise) are theirs too. The window names each translator. | Perseus Digital Library, Tufts University (https://www.perseus.tufts.edu/) | CC BY-SA 4.0 |
| [First1KGreek](https://github.com/OpenGreekAndLatin/First1KGreek)<br>Texts, and some English translations. | Open Greek and Latin | CC BY-SA 4.0 |
| [World English Bible](https://worldenglish.bible)<br>The translation of the New Testament's books, and, made from the Hebrew, of the Old Testament's. | Rainbow Missions, Inc.; in the Perseus Digital Library's edition | Public domain; the edition CC BY-SA 4.0 |
| [Authors' and works' Greek names](https://www.wikidata.org) | Wikidata | CC0 |
