# Manuscripts

`manuscripts.json` lists digitized manuscripts of the library's texts: where to see
each one online (its IIIF manifest), how much of the text it holds, and where the
text sits in it. The **Manuscript** column of Import texts comes from it
(`scriptorium/manuscripts/catalogue.py` reads it), and the reader's **Manuscript** button opens a text's
manuscript beside it, following the reader's page. The list holds no pictures:
the libraries serve them, and each picture keeps its library's licence and credit
line, which the manifest gives.

`maintenance/find_manuscripts.py` helps fill it in and checks it (see its notes). Your own
marks, made while reading, are kept in `library.db`, not here, so a new list never
overwrites them; `python -m maintenance.find_manuscripts --my-marks` prints the ones this list
doesn't have yet, ready to add to it. The `marks` folder holds marks made from projects
that placed a whole text page by page (see "Marks files" below).

## The column

| The list says | Column |
|---|---|
| the text isn't in the list | *(blank: nobody has looked yet)* |
| `"manuscripts": []` | **None** (looked; none digitized that we know of) |
| best manuscript covers `"fragments"` | **Fragments** |
| best manuscript covers `"partial"` | **Partial** |
| a manuscript covers `"full"` | **Full** |

## Format

```json
{
 "version": 1,
 "texts": [
  {"urn": "urn:cts:greekLit:tlg0059.tlg002", "title": "Plato, Apology", "checked": "2026-12",
   "manuscripts": [
    {"name": "Clarke Plato",
     "shelfmark": "Oxford, Bodleian Library, MS. E. D. Clarke 39",
     "siglum": "B",
     "date": "895",
     "manifest": "https://iiif.bodleian.ox.ac.uk/iiif/manifest/….json",
     "covers": "full",
     "range": ["fol. 8r", "fol. 20v"],
     "marks": [["fol. 8r", "17a"]],
     "to_check": ["range"],
     "note": "Ff. 8–20v (Pinakes)."}]}
 ]
}
```

One entry per text, by the text's URN as the library has it. Within a text:

- `title`: for people reading the list; the app uses the library's own title.
- `checked`: the month (`YYYY-MM`) someone last looked for manuscripts of it.
- `manuscripts`: best first; the reader opens the first. Empty means none found.
  Entries without an `https://` manifest or a known `covers` are left out of the column.

Each manuscript:

- `name`: a short name to show (`Venetus A`, `Clarke Plato`). Required.
- `shelfmark`: city, library and shelfmark, written out. Required.
- `siglum`: the letter editors use for it, if they use one (`B`, `L`, `M`).
- `date`: as the library or the editors give it (`895`, `10th century`, `about 500`).
- `manifest`: its IIIF manifest (Presentation API 2 or 3), `https://`. Required.
- `covers`: `full`, `partial` (large parts lost or left out) or `fragments`. Required.
- `range`: the first and last page the text is on.
- `marks`: pages where a section of the text starts, as `[page, section]`: the first
  section that begins on the page (if the page opens in the middle of one, the next),
  written the way the reader cites it (`17a`, `1.1`). The more marks, the closer the
  reader can follow along: between marks on pages next to each other it's exact;
  elsewhere it guesses, in proportion between the marks and `range` (`range` is left
  out of the guess for `fragments`).
- `to_check`: what still needs checking against the manuscript or a catalogue:
  any of `shelfmark`, `siglum`, `date`, `manifest`, `covers`, `range`, `marks`.
  Leave it out once everything has been checked.
- `note`: anything a reader would want to know, and where the facts come from.

A page is named by its label in the manifest, exactly as written there (`fol. 8r`,
`117v`, `Carta: 49v`), or as `#n` for the manifest's *n*th page when no label fits:
when the label is missing, or several pages share it. `--pages URL` lists them.
In a mark, a page can also be named by its canvas's id (`https://…`).

## Marks files

Some projects have placed a whole text in a manuscript, page by page. Their data
becomes a file in `marks/`, kept apart from the list because it stays under the
project's own licence, which the file names (and Settings → Credits). The app uses its
marks for the list's manuscript with the same `urn` and `manifest`, beside the list's
own (which win on a page both mark) and below yours.

```json
{"version": 1,
 "urn": "urn:cts:greekLit:tlg0012.tlg001",
 "manifest": "https://…/vaimg.2017a.json",
 "source": "The Homer Multitext project",
 "url": "https://www.homermultitext.org/",
 "licence": "CC BY-NC 4.0",
 "made": "2026-12-11, from release 2026f (…)",
 "complete": true,
 "pages": [["https://…/canvas/VA012RN_0013", "12r"], …],
 "marks": [["12r", "1.1"], ["12v", "1.26"], …]}
```

- `source`, `url`, `licence`: shown under the pictures, and in the credits.
- `made`: when, and from what.
- `complete`: every page where a section begins has a mark, so anywhere between two
  marks is on the first one's page: the reader's place is exact all through the text.
- `pages`: the book's pages in order, one picture each, with short names, for a
  manifest that holds every photograph in no useful order (the Homer Multitext's). The
  window shows these, in this order; marks and `range` then use the short names.
- `marks`: as in the list.

The ones there now, made by `maintenance/find_manuscripts.py --make-marks`:

| File | Text, manuscript | From | Licence |
|---|---|---|---|
| `hmt-venetus-a.json` | the Iliad in the Venetus A | the Homer Multitext's release (every line placed on its page; the codex's page order) | CC BY-NC 4.0 |
| `ntvmr-vaticanus-john.json` | John in Codex Vaticanus | the NT.VMR's index of the verses on each page | CC BY |

Run `--make-marks hmt` or `--make-marks ntvmr` again to bring one up to date.

## Checking it

```
python -m maintenance.find_manuscripts --check            the format, and what is still to check
python -m maintenance.find_manuscripts --check --online   also loads every manifest and checks
                                                          the pages it and the marks files name
                                                          (slow: a second each)
```

## Filled in from libraries' contents lists

Most of the list was made by `maintenance/harvest_manuscripts.py` from the contents lists
that libraries put in their manifests: each work a manuscript holds, with its pages.

```
python -m maintenance.harvest_manuscripts vatican OUT greek       the Vatican Library's Greek collections
python -m maintenance.harvest_manuscripts vatican OUT Pal.lat Urb.lat Reg.lat
                                                                  its Latin ones that have contents lists
python -m maintenance.harvest_manuscripts heidelberg OUT          the Greek Palatine manuscripts kept in Heidelberg
python -m maintenance.harvest_manuscripts palatina OUT            Heidelberg's contents lists of those kept in Rome,
                                                                  on the Vatican's pictures (after Pal.gr above)
python -m maintenance.harvest_manuscripts match OUT LIBRARY_DB    match their headings to the catalog's works
python -m maintenance.harvest_manuscripts add OUT                 add the matches to this list
```

The first three read every manuscript a library has put online in those collections,
one request a second (the Vatican's take hours), into `OUT`; stopped, they go on where
they stopped. `match` splits each heading into author and title (`2r-6v Phalaris
(Lucianus, 120-c. 180)`, `1r-138v Plato: Leges`, `Euclides, sec. III a.C., Data`; a
heading without an author takes the one of the heading above it), finds the author in
the catalog by its English, Greek and Latin names (the Latin from Wikidata), and then
the work by its titles in all three. It takes a match when the title agrees closely and
no other work of the author comes near, and leaves out translations (a Greek work in a
Latin collection, or a heading that says `Latino` or `translatio`). The close calls are
left in `OUT/matches.txt`. `maintenance/harvest_decisions.py` answers those seen so far, as rules
(the work found, the heading, the answer: yes, no, the work it is instead, or how much of
it is there), and `OUT/decisions.json` can answer any one heading
(`{"urn|manuscript|first page": true}`) before them. `add` keeps everything in the list as it is
and appends: for each text at most 8 harvested manuscripts, colour photographs before
microfilm, whole copies before partial ones, older first, and a book that two libraries
show only once.

A harvested entry's note quotes the heading it came from (`the library's contents list:
"…"`), and its `to_check` holds `covers`: a contents list says where a work is, not
always whether all of it is there. `covers` is `fragments` or `partial` when the
heading says so (`fragmentum`, `excerpta`, `Lib. I-V`, `Ende fehlt`), when it names one
numbered piece of the work (`Epigramma 3`), or when there are far too few pages for the
text; otherwise `full`.

## Where to look

- **Pinakes** (Greek), https://pinakes.irht.cnrs.fr: every known Greek manuscript of
  a work, with folios and often a link to its pictures.
- **Biblissima's IIIF search**, https://iiif.biblissima.fr/collections/ (or
  `--search`): manifests from many libraries, by shelfmark or words.
- **The edition's list of manuscripts** (the *conspectus siglorum*) for which ones
  matter and their sigla.
- The libraries' own contents lists: many manifests have one (`--manifest URL`), and
  `harvest_manuscripts.py` reads them by the thousand (above).
- **Wikidata**: `find_manuscripts.py URN` lists the manuscripts it links to a work.

The Bibliothèque nationale de France's Gallica refuses requests from programs, so
Paris manuscripts can't be listed for now.
