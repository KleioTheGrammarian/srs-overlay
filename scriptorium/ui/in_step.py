"""Keeping in step with another computer while the app is running (Settings → Two computers; core/sync.py does the work, and
notebook/in_step.py that for your notes and graphs, which are files and come after the cards).

Every half a minute the app asks whether there's anything to do (tick). What another computer wrote is taken in at once,
and what you've done here goes to the folder every few minutes. Working it out and writing in the folder happen in the
background; only changing the files doesn't, which takes a moment, and never happens while cards are up. As the app closes
there's a last round (last), which is given a few seconds."""
from __future__ import annotations

import gc
import os
import sqlite3
import sys
import threading
import time
from collections.abc import Callable

from scriptorium.core import look, sync
from scriptorium.core.carry import carry_over
from scriptorium.lang.languages import lang_of_urn
from scriptorium.notebook.files import Notebook
from scriptorium.notebook.in_step import Done, NotesInStep
from scriptorium.texts.own import OwnTexts, is_own

EVERY = 5 * 60                  # what you do here goes to the folder at most this often
AGAIN = 3600                    # after something went wrong
AT_THE_END = 12                 # how many seconds the parts of the last round may take
COLORS = ("level_colors", "case_colors", "pos_colors")


class Keeper:
    """What does it, and what there is to say about it. `said` is what's wrong, if anything: "older" (a backup was put back:
    it's for you to say what to do), "folder" (it can't be written in) or "failed"."""

    def __init__(self, app):
        self.app = app
        self.step = sync.InStep(app.store, app.library, app.backups_dir)
        self.papers = NotesInStep(Notebook(os.path.join(app.dir, "notes")))     # your notes and graphs
        self.papers_done = Done()                   # what came of their last round,
        self.twice: list[tuple[str, str, str]] = []     # and what was changed on two computers since the app was opened
        self._papers_due = 0.0
        self.doing = False                          # a round is under way,
        self.busy = False                           # and it's one you've asked for
        self.said = ""
        self.away = False                           # the folder isn't there now
        self.waiting: list[str] = []                # the computers whose files haven't all arrived,
        self.newer: list[str] = []                  # and those with a newer Scriptorium
        self.others: list[sync.Computer] | None = None      # (None: it hasn't looked yet)
        self.shows: Callable[[], object] | None = None      # what to call when there's something else to say
        self.asked: dict | None = None              # a round you've asked for that has to wait a moment (try_again)
        self._not_before = 0.0
        self._thread: threading.Thread | None = None

    def show(self):
        """Have Settings say how it stands, if it's been opened."""
        if self.shows is not None:
            self.shows()

    # ------------------------------------------------------------ rounds
    def tick(self):
        """Do what there is to do, if this is a good moment."""
        if not self.step.on or self.doing or self.asked is not None or self.said == "older" or not self._quiet():
            return
        self._begin(own=self.step.changed_here and time.time() >= self._not_before)

    def now(self, mine: bool = False, back: str = ""):
        """A round at once, as you asked for it (see InStep.prepare for `mine` and `back`)."""
        if self.step.on and not self.doing:
            waits, self.asked = self.asked is not None, {"mine": mine, "back": back}
            self.said, self.busy = "", True
            if not waits:
                self.try_again()

    def try_again(self):
        """Do the round you asked for, or if something is going on, as soon as that's over."""
        if self.asked is None or self.app.quitting:
            return
        if not self.step.on:
            self.asked, self.busy = None, False
        elif self._quiet():
            how, self.asked = self.asked, None
            self._begin(own=True, **how)
        else:
            self.show()
            self.app.root.after(1000, self.try_again)

    def _quiet(self) -> bool:
        """Whether nothing is going on that the files changing would get in the way of."""
        app = self.app
        return not (app.overlay.visible or app.typing or app.import_job or app.setup or app.quitting
                    or app.root.tk.call("grab", "current"))         # (a window that wants an answer first)

    def _first(self, chosen: str = "") -> sync.Begun:
        try:
            return self.step.begin(chosen)
        except sync.Busy:                           # (a text was just read again: the notes in it follow first)
            self.app.changed(refresh_manager=False)
            return self.step.begin(chosen)

    def look(self, chosen: str, then: Callable[[sync.Round | None, Exception | None], None]):
        """See how it would be with this folder: then(what was found, None), or (None, what went wrong)."""
        begun = self._first(chosen)

        def work():
            found = wrong = None
            try:
                found = self.step.prepare(begun)
                found.files.close()
                found.papers = self.papers.count(begun.folder, begun.me)
            except Exception as e:  # noqa: BLE001  (the window says so, and it's in the log)
                wrong = e
            self._tell(lambda: self._looked(found, wrong, then))
        threading.Thread(target=work, name="in step, looking", daemon=True).start()

    def _looked(self, found: sync.Round | None, wrong: Exception | None, then: Callable):
        if wrong is not None:
            self.app._log_exception(type(wrong), wrong, wrong.__traceback__)
        then(found, wrong)

    def _begin(self, own: bool, again: int = 0, **how):
        """Begin a round. own: also if no other computer has written anything."""
        begun = self._first()
        self.doing = True
        if self.busy:                               # (you've asked for it: the notes too)
            self._papers_due = 0.0
        self.show()

        def work():
            done = wrong = None
            away = True
            try:
                away = not sync.there(begun.folder)
                if self.others is None and not away:
                    self.others = [c for c in sync.computers(begun.folder) if c.id != begun.me[0]]
                if own or self.step.changed_there(begun):
                    done = self.step.prepare(begun, **how)
            except Exception as e:  # noqa: BLE001  (Settings says so, and it's in the log)
                wrong = e
            self._tell(lambda: self._prepared(done, wrong, away, again, how))
        self._run(work)

    def _run(self, work: Callable[[], None]):
        self._thread = threading.Thread(target=work, name="in step", daemon=True)
        self._thread.start()

    def _tell(self, what: Callable[[], None]):
        self.app.events.put(("in step", what))

    def _prepared(self, done: sync.Round | None, wrong: Exception | None, away: bool, again: int, how: dict):
        self.away = away
        if wrong is not None:
            self._went_wrong(wrong)
        elif done is None:
            self._over("" if self.said == "folder" else self.said)
        elif not self._quiet():                     # (cards came up meanwhile: another time)
            done.files.close()
            self.doing, self.asked = False, how if self.busy else None
            self.try_again()
        elif self._commit(done):
            self._run(lambda: self._send(done))
        elif again < 3:                             # (you did something meanwhile)
            self._begin(own=True, again=again + 1, **how)
        else:
            self._over()

    def _commit(self, done: sync.Round) -> bool:
        app, before = self.app, self._as_it_is()
        try:
            if not self.step.commit(done):
                done.files.close()
                return False
        except sqlite3.OperationalError:            # the library is being saved to
            done.files.close()
            return False
        self.waiting, self.newer, self._not_before = done.waiting, done.newer, time.time() + EVERY
        if not done.alone:
            self.others = done.others
        if done.changed and not app.quitting:
            self._changed(done.changed, before)
        return True

    def _send(self, done: sync.Round):
        wrong = None
        try:
            self.step.send(done)
        except Exception as e:  # noqa: BLE001
            wrong = e
        done.files.close()
        self._tell(lambda: self._over() if wrong is None else self._went_wrong(wrong))

    def _over(self, said: str = "", papers: bool = True):
        """The cards are done: the notes are next, unless they have been."""
        if papers and not self.away and self.step.on and not self.app.quitting:
            folder, me = self.step.folder, self.step.me
            self._run(lambda: self._papers(folder, me, said))
            return
        self.doing, self.busy, self.said = False, False, said
        self.show()

    # ------------------------------------------------------------ your notes and graphs
    def _papers(self, folder: str, me: tuple[str, str], said: str):
        """Their round, in the thread: every few minutes, or when another computer has written. (Files are all it changes, one
        at a time and only if they're as they were, so it needn't wait for anything.)"""
        done = wrong = None
        try:
            if time.time() >= self._papers_due or self.papers.changed_there(folder, me[0]):
                done = self.papers.round(folder, me)
        except Exception as e:  # noqa: BLE001  (Settings says so, and it's in the log)
            wrong = e
        self._tell(lambda: self._papers_over(done, wrong, said))

    def _papers_over(self, done: Done | None, wrong: Exception | None, said: str):
        if wrong is not None:
            self._papers_due = time.time() + AGAIN
            self.app._log_exception(type(wrong), wrong, wrong.__traceback__)
            said = said or ("folder" if isinstance(wrong, OSError) else "failed")
        elif done is not None:
            self._papers_due = time.time() + EVERY
            self.papers_done = done
            self.twice += done.twice
            page = self.app.manager.pages.get("notes") if self.app.manager is not None else None
            if done.changed and page is not None:
                page.came(done.twice)
        self._over(said, papers=False)

    def _went_wrong(self, wrong: Exception):
        if isinstance(wrong, sync.NoFolder):        # (it's gone before anything was ever put in it)
            self._over()
            return
        self._not_before = time.time() + AGAIN
        if isinstance(wrong, sync.Older):
            self._over("older")
            self.app.shell.balloon("An older copy of your cards",
                                   "Keeping in step with your other computer waits till you've said what to do: Settings, "
                                   "Two computers.")
            return
        self.app._log_exception(type(wrong), wrong, wrong.__traceback__)
        self._over("folder" if isinstance(wrong, OSError) else "failed")

    # ------------------------------------------------------------ what came
    def _as_it_is(self) -> tuple:
        store = self.app.store
        return (store.languages(), [store.setting(look.setting(c)) for c in COLORS],
                {t.urn for t in OwnTexts(store).all()})

    def _changed(self, kinds: set[str], before: tuple):
        """Show what came from another computer."""
        app = self.app
        langs, colors, own = self._as_it_is()
        for urn in before[2] - own:                 # a text of yours that you removed there
            if (r := app.readers.pop(urn, None)) and r.top.winfo_exists():
                r.top.destroy()
            app.library.delete_work(urn)
        app.quotes.read_again()
        app.cutouts.read_again()
        carry_over(app.store, app.library)          # (notes are placed in this computer's copy of the text)
        manager = app.manager
        if manager is not None and "settings" in kinds:
            manager.settings_changed(languages=langs != before[0], colors=colors != before[1])
        if colors != before[1]:
            for r in list(app.readers.values()):
                if r.top.winfo_exists():
                    r.colors_changed()
        app.changed()
        if kinds & {"quotes", "quote_categories"}:
            app.quotes_changed()
        if "notes" in kinds:
            app.notes_changed()
        if kinds & {"finished", "reading"}:
            app.reading_changed()
        if kinds & {"cutouts", "cutout_categories"}:
            app.cutouts_changed()

    def texts_there(self) -> list[str]:
        """The texts in the other computers' libraries that aren't in this one, and those of your own that you've changed
        there since: they have to be imported here too."""
        store, here = self.app.store, {w["urn"]: w["imported"] or 0.0 for w in self.app.library.works()}
        langs, own = store.languages(), OwnTexts(store).changed()
        there = {u for c in self.others or () for u in c.texts if u not in here and (u in own or not is_own(u))}
        changed = {u for u, when in own.items() if u in here and when > here[u]}
        return sorted(u for u in there | changed if lang_of_urn(u) in langs)

    # ------------------------------------------------------------ the end
    def last(self):
        """The last round, as the app closes: what you've done goes to the folder. If that takes long (a drive that isn't
        answering), it's left for the next time."""
        if self._thread is not None:
            self._thread.join(AT_THE_END)           # (its event isn't heard any more: what it did is done again)
        step, app = self.step, self.app
        if not step.on or self._thread is not None and self._thread.is_alive():
            return
        gc.collect()                                # (nothing of a window may be freed in a thread while this one waits)
        gc.disable()
        try:
            if self.said != "older" and not (app.import_job or app.setup) and (step.changed_here or step.to_send):
                begun, came = self._first(), []
                self._run(lambda: came.append(step.prepare(begun)))
                self._thread.join(AT_THE_END)
                if came and self._commit(came[0]):
                    self._run(lambda: self._send(came[0]))
                    self._thread.join(AT_THE_END)
            if not self._thread or not self._thread.is_alive():
                folder, me, wrong = step.folder, step.me, []

                def work():
                    try:
                        if sync.there(folder):
                            self.papers.round(folder, me)
                    except Exception as e:  # noqa: BLE001
                        wrong.append(e)
                self._run(work)
                self._thread.join(AT_THE_END)
                if wrong:
                    raise wrong[0]
        except Exception:  # noqa: BLE001  (it mustn't keep the app from closing)
            app._log_exception(*sys.exc_info())
