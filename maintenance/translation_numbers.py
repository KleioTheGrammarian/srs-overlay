"""Translations whose numbers aren't the original's, and what the original calls those parts; find_translations.py puts them
in the list. {"7.11-38": "7.1"}: the translation's 7.11 is the original's 7.1, its 7.12 is 7.2, and so on to 7.38. None: that
number is of no use (it's in the wrong place, or its verses are in another order).

Each was found by reading the two side by side, where find_translations.py's report says few of the names agree."""
from __future__ import annotations

SEPTUAGINT = "tlg0527."
# The Septuagint's chapters and verses, by the Hebrew Bible's as English ones number them (Swete's edition, which is the
# library's). The Psalms are worked out: see psalms().
HEBREW = {
    "tlg002": {"36.8": "37.1", "36.9-38": None, "37": None, "37.1": "38.1", "38": None, "38.24": "39.1", "39": None,    # Exodus
               "39.1": "36.8"},
    "tlg003": {"7.1-10": "6.31", "7.11-38": "7.1"},                                                                     # Leviticus
    "tlg004": {"12.16": "13.1", "13.1-33": "13.2", "29.40": "30.1", "30.1-16": "30.2"},                                 # Numbers
    "tlg006": {"8.30-35": "9.3", "9.3-27": "9.9"},                                                                      # Joshua
    "tlg011": {"23.29": "24.1", "24.1-22": "24.2"},                                                                     # 1 Samuel
    "tlg013": {"7": None, "7.1": "7.38", "7.13": "7.1", "20": "21", "21": "20"},                                        # 1 Kings
    "tlg029": {"24.23-34": "24.38", "30.1-14": "24.24", "30.15-33": "24.50", "31.1-9": "24.69", "31.10-31": "29.28"},   # Proverbs
    "tlg031": {"6.1": "5.17", "6.2-13": "6.1"},                                                                         # Song of Songs
    "tlg032": {"40.1-5": "39.31", "40.6-24": "40.1", "41.1-8": "40.20", "41.9-34": "41.1"},                             # Job
    "tlg036": {"13.16": "14.1", "14.1-9": "14.2"},                                                                      # Hosea
    "tlg041": {"1.17": "2.1", "2.1-10": "2.2"},                                                                         # Jonah
    "tlg042": {"2.1-13": "2.2"},                                                                                        # Nahum
    "tlg049": {"25.14": None, "25.15-38": "32.1", **{str(n): str(n + 7) for n in range(26, 45)}, "45.1-5": "51.31",     # Jeremiah
               "46": "26", "47": "29", "48": "31", "49": None, "49.1-5": "30.1", "49.7-22": "29.8", "49.23-27": "30.12",
               "49.28-33": "30.6", "49.34-39": "25.14", "50": "27", "51": "28"},
    "tlg056": {"3.24-30": "3.91", "4.1-3": "3.98", "4.4-37": "4.1"},                                                    # Daniel
}
FILES = {
    # Ezra and Nehemiah are one book in the Septuagint
    "tlg0527.tlg018.perseus-eng4": {str(n): str(n + 10) for n in range(1, 14)},
    # Demonax, by Harmon: from section 24 its numbers go wrong, and at 49 the other way
    "tlg0062.tlg008.perseus-eng2": {"24-44": "25", "45": None, "48": None, "49-64": "48"},
    # Dialogues of the Sea-gods, by the Fowlers: an older order
    "tlg0062.tlg067.perseus-eng4": {"5": "7", "6": "8", "7": "11", "8": "5", "9": "6", "10": "9", "11": "10"},
    # On Fractures, by Adams
    "tlg0627.tlg009.perseus-eng2": {"32-33": "33", "34": None},
    # Metamorphoses, both: "708" stands where the Cave of Sleep starts
    "phi0959.phi006.perseus-eng3": {"11.592": None, "11.708": "11.592"},
    "phi0959.phi006.perseus-eng4": {"11.592": None, "11.708": "11.592"},
    # to Quintus 1.1: the sections marked are the chapters
    "phi0474.phi058.perseus-eng1": {"1.1.1-16": None},
    # Suetonius' Augustus: two chapters aren't marked
    "phi1348.abo012.perseus-eng2": {"59-99": "61"},
    # Bede: book 1 is called the preface, and book 2 is "1"
    "stoa0054.stoa006.perseus-eng1": {"praefatio.1-34": "1.1", "1": "2"},
}
LEAVE_OUT = {"tlg0627.tlg006.perseus-eng3"}             # the Epidemics, by Adams: divided otherwise than the Greek


def psalms(greek: dict[int, int], english: dict[int, int]) -> dict[str, str | None]:
    """The Septuagint's psalms and verses, by the Hebrew's. Given the last verse of each psalm in both: the Greek counts
    the title too, in one verse or two, so its last number is higher by as much."""
    out: dict[str, str | None] = {"10.1-18": "9.22", "114.1-8": "113.1", "115.1-18": "113.9", "116.1-9": "114.1",
                                  "116.10-19": "115.1", "147.1-11": "146.1", "147.12-20": "147.1"}
    for n, last in english.items():
        if n in (10, 114, 115, 116, 147):
            continue
        its = n if n < 10 or n > 147 else n - 1
        title = greek.get(its, 0) - last if n != 9 else 1
        if title in (0, 1, 2):
            if n != its or title:
                out[f"{n}.1-{last}"] = f"{its}.{title + 1}"
        else:                                           # (some of its verses are divided otherwise)
            out[str(n)], out[f"{n}.1-{last}"] = str(its), None
    return out


def numbers_of(name: str, numbering, translation) -> dict[str, str | None]:
    """What the original calls the parts of a translation that it numbers otherwise: {} if there are none."""
    out = FILES.get(name)
    if out is None and name.startswith(SEPTUAGINT) and "perseus-eng" in name:
        work = name.split(".")[1]
        out = HEBREW.get(work, {})
        if work == "tlg027":
            greek: dict[int, int] = {}
            english: dict[int, int] = {}
            for parts in numbering.parts:
                if len(parts) > 1:
                    greek[parts[0][0]] = max(greek.get(parts[0][0], 0), parts[1][0])
            for m in translation.marks:
                its = [n for _, n in m.path]
                if len(its) > 1 and its[0].isdigit() and its[1].isdigit():
                    english[int(its[0])] = max(english.get(int(its[0]), 0), int(its[1]))
            out = psalms(greek, english)
    out = dict(out or {})
    for its, new in list(out.items()):                  # a chapter doesn't start where its number is, then
        chapter, _, verses = its.partition(".")
        if chapter.isdigit() and verses.split("-")[0] == "1" and new != f"{chapter}.1" and "." not in verses:
            out.setdefault(chapter, None)
    return out
