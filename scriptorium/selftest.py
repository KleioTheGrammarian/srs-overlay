"""`Scriptorium.exe --selftest <folder>`: does a packaged build work?

packaging/build.py runs this on every build, with SCRIPTORIUM_DATA, APPDATA and
LOCALAPPDATA pointing at empty folders, so it starts like a brand-new copy. It opens
the app with its windows invisible, checks the welcome window comes up, shows every
page, a saved quote, the credits, the Find in texts window (for a card, for a grammar's section and for a search), a word's
profile and
the manuscript window (with no network: a text it has no manuscript of), checks Pillow
shows pictures, websites' certificates can be checked (on a Mac, with the ones the app carries) and the
manuscript list and its marks files, the list of English translations and those of names came along, makes sure every
tool's code is in the build, runs three tools the way the app
does (in the background, reading what they print), and writes report.json and a
picture of each page into <folder>. Given folders that have the dictionaries and OdyCy or
LatinCy, it has the Production page check a sentence too (the checks that expect a
brand-new copy, such as the welcome window's, fail then). Nothing is written to the
registry, or on a Mac to the launch agents. Exit code 0
means every check passed. (On a Mac it takes no pictures: they're taken with Windows' own functions.)
"""
from __future__ import annotations

import contextlib
import importlib
import json
import os
import struct
import sys
import time
import traceback
import zlib

from scriptorium.tools import NAMES

PAGES = ("practice", "cards", "library", "dicts", "grammars", "stats", "settings")


def run(out: str) -> int:
    """Run every check, write report.json and the pictures into this folder, and return the exit code: 0 if
    all of them passed."""
    os.makedirs(out, exist_ok=True)
    report = {"checks": [], "failures": [], "tools": {}, "registry_writes": []}

    def check(ok, what):
        report["checks"].append([bool(ok), what])
        if not ok:
            report["failures"].append(what)

    def save():
        report["ok"] = not report["failures"]
        with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)

    try:
        _run(out, report, check)
    except Exception:  # noqa: BLE001
        report["failures"].append("crashed: " + traceback.format_exc())
    save()
    return 0 if not report["failures"] else 1


def _run(out, report, check):
    import tkinter as tk

    from scriptorium import startup
    # never the registry or a launch agent: record what would have been written
    startup.write_entry = lambda command: report["registry_writes"].append(["set", startup.RUN_NAME, command])
    startup.delete_entry = lambda name=startup.RUN_NAME: report["registry_writes"].append(["delete", name])
    if sys.platform == "win32":             # (and if anything else wrote to the registry)
        import winreg
        winreg.SetValueEx = lambda k, name, r, t, value: report["registry_writes"].append(["set", name, value])
        winreg.DeleteValue = lambda k, name: report["registry_writes"].append(["delete", name])
    orig_init = tk.Toplevel.__init__

    def invisible(self, *a, **k):
        orig_init(self, *a, **k)
        self.attributes("-alpha", 0.01)

    tk.Toplevel.__init__ = invisible

    from scriptorium.ui.platform import system
    system.set_dpi_aware()
    from scriptorium import app as appmod
    from scriptorium.ui import setup_window as firstrun
    from scriptorium import paths
    from scriptorium.jobs.tools import ToolJob
    appmod.keep_startup_entry = lambda wanted: None
    # never GitHub: the check for a newer version is given an answer of its own below
    report["update_asks"] = 0

    def no_network(current, timeout=None):
        report["update_asks"] += 1
        return False, None

    appmod.updates.ask = no_network
    shown = []
    sw_init = firstrun.SetupWindow.__init__

    def record(self, *a, **k):
        shown.append(self)
        sw_init(self, *a, **k)

    firstrun.SetupWindow.__init__ = record

    report["python"] = sys.version
    report["frozen"] = paths.FROZEN
    a = appmod.App(open_window=True)
    a.shell.balloon = lambda t, m: None
    report["tk"] = a.root.tk.call("info", "patchlevel")
    report["data"] = a.dir

    def pump(sec):
        end = time.time() + sec
        while time.time() < end:
            a.root.update()
            time.sleep(0.02)

    # The welcome window comes 0.3 s after the main window is made, which a slow computer (GitHub's Macs) can
    # take seconds over: wait for it, up to 30 s.
    start = time.time()
    pump(2.0)
    while not shown and time.time() < start + 30:
        pump(0.2)
    report["welcome_after"] = round(time.time() - start, 1)
    check(a.dir == os.environ.get("SCRIPTORIUM_DATA", a.dir), "the data folder is the one given")
    welcomed = len(shown) == 1 and shown[0].top.title() == "Welcome to Scriptorium"
    check(welcomed, "the welcome window opens" + ("" if welcomed else
          f" ({len(shown)} came: {', '.join(repr(w.top.title()) for w in shown) or 'none'}, "
          f"in {report['welcome_after']} s)"))
    from scriptorium.core import shipped_decks
    decks = {d.split("::")[0] for d in a.store.decks()}
    shipped = set(shipped_decks.available())
    check(shipped >= {"Greek Top 1000", "Latin Top 1000"} and shipped <= decks
          and all(d.split("::")[0] not in shipped or d in a.store.paused() for d in a.store.decks()),
          f"the shipped decks are in the deck list, turned off ({', '.join(sorted(shipped)) or 'none found'})")
    from scriptorium.manuscripts import catalogue as manuscripts
    from scriptorium.notebook import tutorial
    from scriptorium.notebook.nodes import KINDS as NODES
    mss = manuscripts.shared()
    check(len(mss) > 0 and not mss.error and mss.marked() > 0,
          f"the manuscript list is in the build ({len(mss)} texts, {mss.marked()} marks files"
          f"{'; ' + mss.error if mss.error else ''})")
    from scriptorium.texts import translations
    english = translations.shared()
    check(len(english) > 0, f"the list of English translations is in the build ({len(english)} texts)")
    from scriptorium.lang.languages import LANGUAGES
    from scriptorium.texts import names
    known = [len(names.the_list(lang).exact) for lang in LANGUAGES]
    check(all(known), f"the lists of who people are are in the build ({' and '.join(map(str, known))} names)")
    from scriptorium.texts import editions, principal_parts
    parts, books = len({p[0] for p in principal_parts.the_list().values()}), len(editions.the_list())
    check(parts and books, f"so are the principal parts ({parts} verbs) and the printed editions ({books} texts)")
    if shown:
        _capture(shown[0].top, os.path.join(out, "welcome.png"), pump)
        shown[0].close()
    m = a.manager
    m.top.geometry("1300x860+20+20")
    for key in PAGES:
        try:
            m.show_page(key)
            pump(0.6)
            _capture(m.top, os.path.join(out, f"page_{key}.png"), pump)
            check(True, f"page {key}")
        except Exception:  # noqa: BLE001
            check(False, f"page {key}: {traceback.format_exc()}")
    for key in m.pages["practice"].tabs:
        try:
            m.open_practice(key)
            pump(0.6)
            _capture(m.top, os.path.join(out, f"practice_{key}.png"), pump)
            check(m.showing(key), f"Practice, {key}")
        except Exception:  # noqa: BLE001
            check(False, f"Practice, {key}: {traceback.format_exc()}")

    try:                                 # Practice → Sentences: with no texts it says where to get some
        page = m.open_practice("sentences")
        pump(0.5)
        check(page.found or page.note.cget("text"), f"the Sentences tab says how it stands ({page.note.cget('text')})")
        from scriptorium.ui.stuck_card import StuckCard
        card = a.store.q("SELECT id FROM cards WHERE word IS NOT NULL AND word != '' LIMIT 1").fetchone()
        card = card or a.store.q("SELECT id FROM cards LIMIT 1").fetchone()
        a.open_stuck_card(card[0], parent=m.top)
        pump(0.5)
        win = StuckCard._open
        _capture(win.top, os.path.join(out, "stuck_card.png"), pump)
        check(win.front.cget("text") and win.place.cget("text"), "the window for a card that won't stick opens")
        win.close()
    except Exception:  # noqa: BLE001
        check(False, f"the Sentences tab and the window for a stuck card: {traceback.format_exc()}")

    try:                                 # Practice → Letters and First weeks; Library → Recommended
        from scriptorium.speech.letters import ALPHABETS
        letters = m.open_practice("letters")
        letters.start_quiz(ALPHABETS[letters.lang].groups[0])
        asked = letters.quiz.letter
        letters.answer(asked.like)
        pump(0.4)
        _capture(m.top, os.path.join(out, "letters_quiz.png"), pump)
        check(letters.quiz.right, f"the Letters tab asks how a letter is said ({asked.shown}: {asked.like})")
        letters.choose_lang(letters.lang)
        weeks = m.open_practice("first_weeks")
        pump(0.3)
        check(weeks.open == "letters", f"First weeks starts with the letters ({weeks.open})")
        from scriptorium.texts import reading_sets
        from scriptorium.texts.profiles import Profiles
        known = []
        for lang in LANGUAGES:
            with contextlib.closing(Profiles(lang)) as its:
                known.append(len(its.texts()))
        check(all(known), f"the words of the catalog's texts are in the build ({' and '.join(map(str, known))} texts)")
        check(all(reading_sets.sets_in(lang) for lang in LANGUAGES), "so are the reading sets")
        across = a.lexicon.across
        said = {lang: d.across.said_of(d.across.word(word), 2) for (lang, d), word in zip(across.items(), ("λόγος", "verbum"))
                if d.available}
        check(len(said) == len(across), f"and the dictionaries from one language to the other ({said})")
        from scriptorium.texts.greek_and_latin import lookalikes, models, rules
        both = next(iter(across.values())).across
        verse, lists = both.chapter("JOH", "1")[0], (rules(), models(), lookalikes())
        check(verse.pairs and all(lists),
              f"the Bible in both, and what's matched by hand ({', '.join(str(len(x)) for x in lists)})")
        m.show_page("library")
        page = m.pages["library"]
        page.show_tab("recommended")
        for _ in range(40):
            pump(0.3)
            if page.recommended.note.cget("text"):
                break
        _capture(m.top, os.path.join(out, "recommended.png"), pump)
        check(page.recommended.note.cget("text"),
              f"the Recommended tab says how it stands ({page.recommended.note.cget('text')})")
        page.show_tab("texts")
    except Exception:  # noqa: BLE001
        check(False, f"the letters, the first weeks and the recommended texts: {traceback.format_exc()}")

    try:                                 # Library → Saved Quotes, with one made up for this
        from scriptorium.texts.quotes import excerpt
        line = [(0, "1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", [])]
        quote = a.quotes.add({"urn": "urn:cts:greekLit:tlg9999.tlg999", "author": "Homer", "title": "Iliad"},
                             excerpt(line, {}, (0, 0), (0, len(line[0][3])), [(0, 6, 11, "ἀείδω")]))
        m.show_page("library")
        page = m.pages["library"]
        page.show_tab("quotes")
        page.quotes.list.tree.selection_set(quote.item)
        pump(0.5)
        _capture(m.top, os.path.join(out, "saved_quotes.png"), pump)
        said = page.quotes.list.tree.item(quote.item, "values")
        check(tuple(said[1:3]) == ("Homer, Iliad", "1.1"), f"the Saved Quotes tab lists a quote ({said[1]} {said[2]})")
        page.quotes.details.open_word(6)
        pump(0.3)
        _capture(m.top, os.path.join(out, "saved_quotes_word.png"), pump)
        panel = page.quotes.details.word.panel
        said = panel.w_form.cget("text"), panel.w_lemma.cget("text")
        check(said == ("ἄειδε", "from  ἀείδω"), f"a word of a quote opens under it ({' '.join(said)})")
        page.quotes.to_production()
        pump(0.3)
        writing = m.pages["practice"].page("production")
        check(m.showing("production") and writing.text() == quote.text, "a quote opens in Production")
        writing.new()
        a.quotes.remove(quote.item)
        page.show_tab("texts")
    except Exception:  # noqa: BLE001
        check(False, f"the Saved Quotes tab and its quote: {traceback.format_exc()}")

    try:                                 # Library → Highlights, and Statistics' tabs, with a note and a page read made up
        work, now = {"urn": "urn:cts:greekLit:tlg9999.tlg999", "author": "Homer", "title": "Iliad"}, time.time()
        note = a.notes.add(work, line, excerpt(line, {}, (0, 6), (0, 11), [(0, 6, 11, "ἀείδω")]), "green", "sing!")
        m.show_page("library")
        page.show_tab("notes")
        page.notes.tree.selection_set(str(note.id))
        pump(0.5)
        _capture(m.top, os.path.join(out, "notes.png"), pump)
        said = page.notes.details.words.get("1.0", "end-1c"), page.notes.details.writing.written
        m.show_page("notes")                # and the Notes page: the tutorial, which is there at first, and what's written
        desk, notes = m.pages["notes"], m.pages["notes"].note
        desk.show_tab("notes")
        first = f"{tutorial.FOLDER}/{tutorial.FIRST}"
        pump(0.8)
        _capture(m.top, os.path.join(out, "notes_page.png"), pump)
        notes.view.t.see("end")
        files = [desk.book.exists(f"Tutorial/{p}") for p in tutorial.files()]
        check(notes.path == first and "Homer and Vergil" in notes.view.t.get("1.0", "end") and len(files) >= 17 and all(files),
              f"the Notes page begins with the tutorial ({notes.path}, {len(files)} files)")
        notes.set_mode("edit")
        notes.editor.t.insert("end", "\nξένος")
        m.show_page("library")
        desk.desk.look(now=True)
        pump(0.8)
        found = [f.path for f in desk.desk.index.search("ΞΕΝΟΣ")]
        check(found == [first] and desk.book.read(notes.path).text.endswith("ξένος"),
              f"what's written there is saved and found ({', '.join(found)})")
        m.show_page("notes")                # and the graph: the tutorial's first, and a line of its own
        desk.show_tab("graph")
        pump(1.0)
        _capture(m.top, os.path.join(out, "notes_graph.png"), pump)
        nodes = list(desk.graph.graph.nodes)
        drawn = len(desk.graph.board.c.find_withtag("node"))
        desk.graph.connect(nodes[3], nodes[-1])
        for kind, typed in (("highlight", ""), ("card", ""), ("stats", "due"), ("term", "aorist"), ("letter", "alpha"),
                            ("week", ""), ("exercise", ""), ("parts", "λύω")):
            offers = NODES[kind].offers(desk.graph.sources.things, typed)      # and some of the app's own things
            if offers:
                desk.graph.sources.put(offers[0].of)
        pump(0.5)
        desk.graph.board.choose(n.id for n in desk.graph.graph.nodes.values() if n.of.get("kind") == "card")
        desk.graph.sources.use("review")                # and one that works with what's connected to it
        its = [n for n in desk.graph.graph.nodes.values() if n.kind == "app"]
        reviews = its[-1].title == "Review cards" and "1 card" in its[-1].text
        shows = [desk.graph.contents.shown(n) is not None for n in its]
        _capture(m.top, os.path.join(out, "notes_things.png"), pump)
        c = desk.graph.board.c              # written on by hand too
        desk.graph.pen.turn("pen")
        for n, seq in enumerate(["<ButtonPress-1>", *["<B1-Motion>"] * 30, "<ButtonRelease-1>"]):
            c.event_generate(seq, x=60 + n * 6, y=c.winfo_height() // 2 + n % 9, state=256 * (0 < n), time=n * 9 + 1)
        pump(0.3)
        _capture(m.top, os.path.join(out, "notes_ink.png"), pump)
        desk.graph.pen.turn("pen")
        from scriptorium.notebook import drawing        # saved as a picture, shown like slides, made from a template
        from scriptorium.ui.graph.picture_dialog import PictureDialog, fonts
        from scriptorium.ui.template_dialog import TemplateDialog
        picture = PictureDialog(desk.graph)
        shapes, size, back = picture.drawn()
        picture.close()
        im = drawing.png(shapes, *size, back, fonts())
        im.save(os.path.join(out, "notes_picture.png"))
        colors = len(im.resize((200, 200)).getcolors(40_000) or range(40_000))
        check(im.size == size and colors > 20 and "</svg>" in drawing.svg(shapes, *size, back),
              f"the graph can be saved as a picture ({size[0]} × {size[1]}, {len(shapes)} things on it)")
        desk.graph.present()
        slides = desk.graph.presenting
        slides.next()
        pump(1.0)
        _capture(slides.top, os.path.join(out, "notes_present.png"), pump)
        check(slides.at == 0 and "1 / " in slides.said.cget("text"), f"the graph is presented ({slides.said.cget('text')})")
        slides.close()
        first = desk.graph.path
        dialog = TemplateDialog(desk, "")
        dialog.choose("essay")
        dialog.boxes["subject"][0].insert(0, "An essay")
        dialog.make()
        pump(0.5)
        made = desk.graph.path, len(desk.graph.graph.nodes)
        desk.graph.add_graph(first)                     # with the first graph on it
        pump(0.5)
        _capture(m.top, os.path.join(out, "notes_template.png"), pump)
        desk.graph.save()
        check(made[0] == "An essay.canvas" and made[1] > 5, f"a graph is made from a template ({made[1]} things)")
        desk.show_tab("links")
        end = time.time() + 15
        while time.time() < end and (desk.links.busy or len(desk.links.map.lines) < 2):
            pump(0.1)
        _capture(m.top, os.path.join(out, "notes_links.png"), pump)
        check((made[0], first) in {tuple(sorted(x)) for x in desk.links.map.lines} | set(desk.links.map.lines),
              f"the link map shows a graph that's on another ({len(desk.links.map.lines)} links)")
        desk.show_tab("scripts")                        # and a node of one's own, in Lua
        from scriptorium.scripting import reference
        name, _, source = next(x for x in reference.examples() if x[0] == "First letters")
        desk.scripts.preview.box.delete(0, "end")
        desk.scripts.preview.box.insert(0, "Il. 1.1-7")
        desk.scripts.new(name, source)
        end = time.time() + 40
        while time.time() < end and desk.scripts.preview.result is None and not a.lua.missing:
            pump(0.1)
        pump(0.4)
        _capture(m.top, os.path.join(out, "notes_scripts.png"), pump)
        ran = desk.scripts.preview.result
        seen = " ".join(b.text for b in desk.scripts.preview.contents.shown(desk.scripts.preview.contents.graph.nodes["script"]).blocks)
        check(ran is not None and not ran.wrong and "Mostly α" in seen,
              f"a script in Lua is run ({'no Lua' if a.lua.missing else ran.wrong or f'{ran.ms} ms' if ran is not None else 'nothing came'})")
        desk.graph.open(first)
        desk.show_tab("graph")
        pump(0.3)
        m.show_page("library")
        file = desk.book.read(desk.graph.path).text if desk.graph.path else ""
        check(drawn > 20 and file.count('"fromNode"') == len(desk.graph.graph.edges) == 4,
              f"the graph shows the tutorial's first, and a line drawn on it is saved ({drawn} things drawn)")
        written = desk.book.read_ink(desk.graph.path) if desk.graph.path else None
        check(written is not None and written.text.count('"p":') == 1, "what's written on the graph by hand is saved")
        check(reviews, "a node on the graph uses the card that's connected to it")
        check(len(shows) >= 7 and all(shows) and file.count('"of":') == len(shows),
              f"the app's own things can be put on the graph ({', '.join(n.of['kind'] for n in its)})")
        check(said == ("ἄειδε", "sing!"), f"the Highlights tab lists a note ({' '.join(said)})")
        a.reading.add(work["urn"], "Homer, Iliad", "1.1", 90, 5, now)
        m.show_page("stats")
        stats = m.pages["stats"]
        for key, tile in (("cards", "cards"), ("reading", "today"), ("week", "words")):
            stats.show_tab(key)
            pump(0.5)
            _capture(m.top, os.path.join(out, f"stats_{key}.png"), pump)
            said = stats.tabs[key].tiles.its[tile][0].cget("text")
            check(stats.tab == key and (key == "cards" or said == "5"), f"Statistics, {key} ({said})")
        a.notes.remove(note.id)
        a.reading.remove([r.id for r in a.reading.lines(now - 1)])
        stats.show_tab("cards")
        page.show_tab("texts")
        from scriptorium.texts import reading_sheet as sheets
        from scriptorium.ui import finished_dialog, reading_sheet
        sheet = sheets.Sheet("grc", "Homer, Iliad", "1.1", [sheets.Row("l", "1", [("μῆνιν ἄειδε", 1)])], [("ἀείδω", "sing")])
        check("<sup>1</sup>" in sheets.as_html(sheet) and hasattr(reading_sheet, "SheetDialog")
              and hasattr(finished_dialog, "FinishedDialog"), "a reading sheet can be made")
    except Exception:  # noqa: BLE001
        check(False, f"notes, the reading log and the reading sheet: {traceback.format_exc()}")

    try:                                 # Settings → Credits and licenses
        from scriptorium.ui.dialogs import CreditsWindow
        CreditsWindow.show(a, m.top)
        pump(0.6)
        win = CreditsWindow._open.top
        _capture(win, os.path.join(out, "credits.png"), pump)
        check(win.winfo_exists() and win.title() == "Credits and licenses", "the credits window opens")
        win.destroy()
    except Exception:  # noqa: BLE001
        check(False, f"the credits window opens: {traceback.format_exc()}")

    try:                                 # Pillow: the manuscript window's pictures (no network here)
        import io as _io

        from scriptorium.ui import manuscript_window as manuscript
        import PIL
        from PIL import Image, ImageTk
        buf = _io.BytesIO()
        Image.new("RGB", (64, 48), (120, 90, 40)).save(buf, "JPEG")
        pic = manuscript.decode(buf.getvalue())
        photo = ImageTk.PhotoImage(pic, master=a.root)
        check(manuscript.FORMAT == "jpg" and pic.size == (64, 48) and photo.width() == 64,
              f"Pillow is in the build and shows pictures (Pillow {PIL.__version__})")
    except Exception:  # noqa: BLE001
        check(False, f"Pillow is in the build and shows pictures: {traceback.format_exc()}")

    try:                                 # what downloads check websites against (no network here)
        import ssl
        loaded = ssl.create_default_context().cert_store_stats()["x509_ca"]
        cafile = ssl.get_default_verify_paths().cafile          # (None if the file isn't there)
        check(loaded > 0 or cafile, f"websites' certificates can be checked ({loaded} loaded"
                                    + (f", from {os.path.basename(cafile)})" if cafile else ")"))
    except Exception:  # noqa: BLE001
        check(False, f"websites' certificates can be checked: {traceback.format_exc()}")

    try:                                 # the manuscript window, for a text the list doesn't have
        from scriptorium.ui import manuscript_window as manuscript
        win = manuscript.ManuscriptWindow.show(a, "urn:cts:greekLit:tlg9999.tlg999")
        win.top.geometry("700x800+40+40")

        def message() -> list[str]:
            box = win._msg_box
            return [c.cget("text") for c in box.winfo_children()] if box is not None and box.winfo_exists() else []

        said, t0 = [], time.time()
        while said != ["No manuscript of this text is listed."] and time.time() - t0 < 5:   # (a slow computer)
            pump(0.2)
            said = message() if win.top.winfo_exists() else ["the window closed itself"]
        if win.top.winfo_exists():
            _capture(win.top, os.path.join(out, "manuscript.png"), pump)
        check(said == ["No manuscript of this text is listed."],
              f"the manuscript window opens ({'; '.join(said) or 'nothing said'})")
        if win.top.winfo_exists():
            win.close()
    except Exception:  # noqa: BLE001
        check(False, f"the manuscript window opens: {traceback.format_exc()}")

    try:                                 # what sung verse, exercises and two editions need, and the windows made late
        from scriptorium.production.exercises import exercises
        from scriptorium.texts import other_editions, transcribe
        from scriptorium.texts.scansion import lengths
        from scriptorium.ui import compare_window, reading_panel, sentence_view
        there = [len(exercises(lang)) for lang in LANGUAGES], len(lengths("grc")), len(other_editions.listed(
            "urn:cts:greekLit:tlg0085.tlg005", ""))
        check(all(there[0]) and there[1] and there[2], "the exercises, the vowels' lengths and the list of other editions are "
              f"in the build ({' and '.join(map(str, there[0]))} exercises, {there[1]} vowels)")
        read = transcribe.Printed([(0, "1.1", "l", "μῆνιν ἄειδε θεὰ Πηληϊάδεω Ἀχιλῆος", [])], "grc").read("μηνιν αειδε θεα")
        check(read.cites == ("1.1", "1.1") and not read.words and all(hasattr(m_, w) for m_, w in (
            (compare_window, "CompareWindow"), (reading_panel, "CutoutReading"), (sentence_view, "SentenceView"))),
              "what's read in a manuscript is found in the text")
    except Exception:  # noqa: BLE001
        check(False, f"exercises, editions and reading a manuscript: {traceback.format_exc()}")

    try:                                 # Cards → Find in texts, with no texts yet (a new copy has none)
        from scriptorium.ui.places_window import PlacesWindow
        win = PlacesWindow.show(a, "L:λόγος", m.top)
        pump(0.5)
        said = win.count_lbl.cget("text")
        _capture(win.top, os.path.join(out, "find_in_texts.png"), pump)
        check(win.top.winfo_exists() and "no texts" in said, f"the Find in texts window opens ({said})")
        win.close()
    except Exception:  # noqa: BLE001
        check(False, f"the Find in texts window opens: {traceback.format_exc()}")

    try:                                 # the Library's Search tab, and a word's profile, with no texts yet either
        from scriptorium.texts.search import Part, Query
        from scriptorium.ui.word_profile import WordProfile
        m.show_page("library")
        page = m.pages["library"]
        page.show_tab("search")
        pump(0.3)
        win = page.search.run(Query("la", (Part("ut"), Part("", False, (("mood", "Sub"),)))))
        pump(0.5)
        said = win.count_lbl.cget("text")
        check("no texts" in said and win.source.heading == "ut + any subjunctive form, within 10 words",
              f"the Library's Search tab searches ({win.source.heading}: {said})")
        win.close()
        _capture(m.top, os.path.join(out, "search.png"), pump)
        page.show_tab("texts")
        win = WordProfile.show(a, "λόγος", "λόγος", m.top)
        pump(0.5)
        check(win.done and "no texts" in win.said.cget("text"), f"a word's profile opens ({win.said.cget('text')})")
        win.close()
    except Exception:  # noqa: BLE001
        check(False, f"the Library's Search tab searches: {traceback.format_exc()}")

    try:                                 # a class pack: made, saved, and opened again
        from scriptorium.core import pack
        from scriptorium.ui.pack_windows import MakePack, OpenPack
        win = MakePack(a, m.top)
        win.fields["name"].insert(0, "A trial")
        win.tree._toggle("deck:")
        pump(0.3)
        _capture(win.top, os.path.join(out, "pack.png"), pump)
        path = os.path.join(out, "trial" + pack.ENDING)
        pack.save(pack.gather(a.store, a.library, win.chosen()), path)
        said = win.said.cget("text")
        win.close()
        its = OpenPack(a, m.top, pack.read(path), "trial", lambda urns: None)
        pump(0.3)
        check(its.pack.cards and "everything in it already" in its.said.cget("text"),
              f"a class pack can be made and opened ({said})")
        its.top.destroy()
    except Exception:  # noqa: BLE001
        check(False, f"a class pack can be made and opened: {traceback.format_exc()}")

    try:                                 # two computers in step, through a folder of the test's own
        from scriptorium.core import sync
        folder = os.path.join(out, "in step")
        os.makedirs(folder, exist_ok=True)
        found: list = []

        def wait(done):
            end = time.time() + 30
            while not done() and time.time() < end:
                pump(0.1)
        a.paused_until = time.time() + 60       # (no cards now: a round waits till they're answered)
        if a.overlay.visible:
            a.overlay.close()
        a.keeper.look(folder, lambda its, wrong: found.extend((its, wrong)))
        wait(lambda: found)
        a.keeper.step.turn_on(folder)
        a.keeper.now()
        wait(lambda: not a.keeper.doing)
        its, = sync.computers(a.keeper.step.folder)
        check(found[0] is not None and its.counts["cards"] == len(a.store.db.execute("SELECT id FROM cards").fetchall())
              and not a.keeper.said, f"this computer's cards go to a folder to be kept in step ({its.counts['cards']} cards)")
        a.keeper.step.turn_off()
        a.paused_until = 0.0
        m.show_page("settings")
        m.pages["settings"].show_category("computers")
        pump(0.3)
        check("OneDrive" in m.pages["settings"].in_step.said.cget("text"), "Settings offers to keep two computers in step")
        from scriptorium.ui import keys
        its = m.pages["settings"]
        its.show_category("shortcuts")
        its.shortcuts.rows["reader.sheet"].ask(0)
        its.shortcuts.rows["reader.sheet"].choose("F9")
        pump(0.3)
        chosen = keys.mine.of("reader.sheet"), a.store.setting("keys")
        _capture(m.top, os.path.join(out, "shortcuts.png"), pump)
        its.shortcuts.all_usual()
        check(chosen == (("F9",), '{"reader.sheet": ["F9"]}') and keys.mine.of("reader.sheet") == ("Ctrl+P",)
              and not a.store.setting("keys"), "a shortcut is changed on the Settings page, and put back")
    except Exception:  # noqa: BLE001
        check(False, f"this computer's cards go to a folder to be kept in step: {traceback.format_exc()}")

    try:                                 # MnemoType's Keyboard cheatsheet, from its button
        from scriptorium.ui.keyboard_sheet import KeyboardSheet
        m.open_practice("typing").open_keyboards()
        pump(0.5)
        win = KeyboardSheet._open
        rows = [w for col in win.table.winfo_children() for w in col.winfo_children()]
        _capture(win.top, os.path.join(out, "keyboards.png"), pump)
        check(win.top.winfo_exists() and len(rows) > 80 and win.canvas.find_all(),
              f"the keyboard cheatsheet opens ({win.layout.name}: {len(rows)} parts in its table)")
        win.close()
    except Exception:  # noqa: BLE001
        check(False, f"the keyboard cheatsheet opens: {traceback.format_exc()}")

    try:                                 # Cards → Mark as forgotten, on a card studied three days ago, then Undo
        st = a.store
        cid = st.add("λόγος", "word, reason", "Self-test")
        card = st.get(cid)
        st.save_review(card, st.after_answer(card, 7, time.time() - 3 * 86400), 7)
        answered = st.stats(time.time())["ratings"]
        m.show_page("cards")
        page = m.pages["cards"]
        page.refresh()
        page.tree.selection_set(str(cid))
        page.tree.see(str(cid))
        pump(0.4)
        ed = page.editor
        ed.forget.click()
        pump(0.4)
        marked = st.get(cid).sched.state, ed.forget.button.cget("text"), st.stats(time.time())["ratings"]
        _capture(m.top, os.path.join(out, "forgotten.png"), pump)
        ed.forget.click()
        pump(0.2)
        back = st.get(cid).sched.state
        st.delete([cid])
        a.changed()
        check(marked == ("relearning", "Undo", answered) and back == "review",
              f"Mark as forgotten sends a card back and Undo puts it back ({marked[0]}, then {back})")
    except Exception:  # noqa: BLE001
        check(False, f"Mark as forgotten sends a card back: {traceback.format_exc()}")

    try:                                 # a newer version on GitHub (made up): offered in the sidebar, then skipped
        from scriptorium.jobs import updates
        made_up = updates.Release((99, 0, 0), updates.PAGES + "tag/v99.0.0", ("Scriptorium-Setup-99.0.0.exe",
                                                                              "Scriptorium-99.0.0-mac.dmg",
                                                     "Scriptorium-99.0.0-linux-x86_64.tar.gz",
                                                     "Scriptorium-99.0.0-linux-aarch64.tar.gz"))
        m.show_page("settings")
        m.pages["settings"].show_category("about")
        a._update_heard(True, made_up)
        pump(0.4)
        offered = (m.update_box.winfo_ismapped(), m.update_lbl.cget("text"),
                   any(item and item[0] == appmod.MENU_UPDATE for item in a.shell.menu_items),
                   m.pages["settings"].update_page.winfo_ismapped())
        _capture(m.top, os.path.join(out, "update.png"), pump)
        a.skip_update()
        pump(0.3)
        skipped = (m.update_box.winfo_ismapped(), a.store.setting("update_skipped"),
                   any(item and item[0] == appmod.MENU_UPDATE for item in a.shell.menu_items))
        a._update_heard(False, None)                # offline: nothing said but in Settings
        pump(0.2)
        quiet = (m.update_box.winfo_ismapped(), m.pages["settings"].update_status.cget("text"))
        a.store.set_setting("update_skipped", "")
        a.store.set_setting("update_checked", "0")
        a.update_said = ""
        check(offered == (True, "Scriptorium 99.0.0 is out", True, True) and skipped == (False, "99.0.0", False)
              and not quiet[0] and "Couldn't reach GitHub" in quiet[1],
              f"a newer version is offered with a button to its page, and Skip and offline hide it "
              f"({offered}, {skipped}, {quiet})")
    except Exception:  # noqa: BLE001
        check(False, f"a newer version is offered: {traceback.format_exc()}")

    try:                                 # Grammars → In your texts, and the reader's Grammar tab
        from scriptorium.grammar import links as grammar_links
        from scriptorium.ui import grammar_tab
        from scriptorium.ui.places_window import PlacesWindow, TopicWords
        topics = {b: grammar_links.topics_of(b) for b in grammar_links.BOOK_NAME}
        topic = topics["smyth"][0]
        win = PlacesWindow.show(a, TopicWords(a, grammar_links.Search("smyth", topic, topic.entries[0])), m.top)
        pump(0.5)
        said = win.count_lbl.cget("text")
        check(win.top.winfo_exists() and "no texts" in said and hasattr(grammar_tab, "GrammarTab"),
              f"the links between texts and grammars are in the build "
              f"({', '.join(f'{b}: {len(t)} topics' for b, t in topics.items())}; {said})")
        win.close()
    except Exception:  # noqa: BLE001
        check(False, f"the links between texts and grammars are in the build: {traceback.format_exc()}")

    for name in NAMES:                # their code is in the build (imports only: main() isn't run)
        try:
            importlib.import_module(f"scriptorium.tools.{name}")
            check(True, f"tool {name} is in the build")
        except Exception as e:  # noqa: BLE001
            check(False, f"tool {name} is in the build: {e!r}")

    from scriptorium.jobs.models import nlp_python
    from scriptorium.toolrun import tool_command
    check(os.path.isfile(os.path.join(paths.TOOLS_DIR, "read_sentences.py"))
          and os.path.isfile(tool_command("read_sentences.py", [], sys.executable)[2]),
          "the sentence reader is in the build, where the importer and Practice, Production look for it")
    for lang, text, rule in (("grc", "οἱ στρατιῶται φεύγει.", "verb number"), ("la", "In urbem habitamus.", "place")):
        if not nlp_python(lang) or lang not in a.store.languages():
            continue                     # (a brand-new copy has no model: this is for a folder that has)
        page = m.open_practice("production")
        page.set_lang(lang)
        page.new()
        page.box.insert("1.0", text)
        pump(0.5)
        t0 = time.time()
        while page._built != f"{lang}:" and time.time() - t0 < 60:
            pump(0.5)                    # it's finding out whether the model loads
            page.refresh()
        page.check()
        while page.asked is not None and time.time() - t0 < 120:
            pump(0.2)
        found = [f.rule for s in page.result.sentences for f in s.findings] if page.result else page.status.cget("text")
        _capture(m.top, os.path.join(out, f"production_{lang}.png"), pump)
        check(rule in found, f"Practice, Production checks a sentence ({lang}: {found})")

    for script, args, expect in (("build_library.py", ["--help"], "usage"),
                                 ("install_odycy.py", ["--help"], "usage"),
                                 ("install_latincy.py", ["--help"], "usage")):
        lines, done = [], []
        ToolJob(a, script, args, lines.append, done.append)
        t0 = time.time()
        while not done and time.time() - t0 < 120:
            pump(0.2)
        report["tools"][script] = {"code": done[0] if done else None, "lines": lines[:8]}
        check(done == [0] and any(expect in l for l in lines),
              f"{script} {' '.join(args)} runs in the background and its output comes back")
    a.quit()


def _capture(win, path, pump):
    """A picture of a window, even an invisible one (PrintWindow), as a PNG. Only on Windows."""
    if sys.platform != "win32":
        return
    import ctypes
    import ctypes.wintypes as wt

    from scriptorium.ui.platform import system
    user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f, r, args in [(user32.GetWindowDC, ctypes.c_void_p, [wt.HWND]),
                       (user32.ReleaseDC, ctypes.c_int, [wt.HWND, ctypes.c_void_p]),
                       (user32.PrintWindow, wt.BOOL, [wt.HWND, ctypes.c_void_p, wt.UINT]),
                       (gdi32.CreateCompatibleDC, ctypes.c_void_p, [ctypes.c_void_p]),
                       (gdi32.CreateCompatibleBitmap, ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]),
                       (gdi32.SelectObject, ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_void_p]),
                       (gdi32.GetDIBits, ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p, wt.UINT, wt.UINT,
                                                        ctypes.c_void_p, ctypes.c_void_p, wt.UINT]),
                       (gdi32.DeleteObject, wt.BOOL, [ctypes.c_void_p]),
                       (gdi32.DeleteDC, wt.BOOL, [ctypes.c_void_p])]:
        f.restype, f.argtypes = r, args
    hwnd = system.handle(win)
    pump(0.3)
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(hwnd, mdc, 2)
    bmi = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0) + b"\0" * 16
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.create_string_buffer(bmi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)
    data = buf.raw
    rgb = bytearray(w * h * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = data[2::4], data[1::4], data[0::4]
    raw = b"".join(b"\0" + bytes(rgb[y * w * 3:(y + 1) * w * 3]) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
