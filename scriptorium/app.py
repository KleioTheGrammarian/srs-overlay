"""Scriptorium: spaced-repetition flashcards that pop up over any app.

Run:  pythonw Scriptorium.pyw          (or double-click it): opens the window
      pythonw Scriptorium.pyw --tray   start in the tray, window closed (how it starts at sign-in)
      python Scriptorium.pyw --now     pop up the first cards straight away
"""
from __future__ import annotations

import os
import platform
import queue
import sqlite3
import subprocess
import sys
import time
import tkinter as tk
import traceback
from collections import deque

from scriptorium.core import backups, look, scheduler, shipped_decks, typed
from scriptorium.core.carry import carry_over
from scriptorium.core.reading import ReadingLog
from scriptorium.core.store import Answered, Store, correct_welcome, seed_welcome
from scriptorium.core.typed import Verdict
from scriptorium.core.vocab import Vocab
from scriptorium.forms.words import Forms
from scriptorium.jobs import updates
from scriptorium.paths import data_dir
from scriptorium.startup import keep_startup_entry, launch_args
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.finished import Finished
from scriptorium.texts.gaps import clue, gap_for
from scriptorium.texts.my_translations import MyTranslations
from scriptorium.texts.notes import Notes
from scriptorium.texts.quotes import Quotes
from scriptorium.texts.sentences import Sentences
from scriptorium.ui import keys
from scriptorium.ui import setup_window as firstrun
from scriptorium.ui.dialogs import CardDialog, bring_forward
from scriptorium.ui.in_step import Keeper
from scriptorium.ui.lua import close_lua
from scriptorium.ui.manager import Manager
from scriptorium.ui.overlay import Overlay
from scriptorium.ui.platform import RELEASE_FILE, system, write_icon
from scriptorium.ui.theme import apply_ttk_style
from scriptorium.version import VERSION

IDLE_BEFORE_POPUP_MS = 1500     # wait for a pause in your typing...
MAX_WAIT_FOR_PAUSE_S = 90       # ...but not forever
FIRST_POPUP_AFTER_S = 20
AGAIN = "--again"               # started by a copy that's about to end (App.restart)
EVERYWHERE = {system.HOTKEY_REVIEW: "anywhere.review", system.HOTKEY_ADD: "anywhere.add"}   # the shortcuts from any program
MOST_UNDO = 50                  # how many answers can be taken back, one after another

MENU_REVIEW, MENU_ADD, MENU_MANAGE, MENU_PAUSE, MENU_REVIEW_SEEN, MENU_UPDATE, MENU_UNDO, MENU_QUIT = (
    1, 2, 3, 4, 5, 6, 7, 9)


def new_answers() -> deque[Answered]:
    """An empty list of the answers given since the app started, the latest last; the oldest drop out."""
    return deque(maxlen=MOST_UNDO)


class App:
    """The running program: one hidden Tk window, and everything that lasts as long as it does (the cards, the
    library, the dictionaries, the pop-up, the tray icon, the main window). Pages and windows are given the
    app and read these from it."""

    def __init__(self, review_now: bool = False, open_window: bool = False, add_card: bool = False):
        self.dir = data_dir()
        self.log_path = os.path.join(self.dir, "error.log")
        self.icon_path = os.path.join(self.dir, "icon.ico")
        if not os.path.exists(self.icon_path):
            write_icon(self.icon_path)

        self.root = tk.Tk()
        system.prepare(self.root, self.icon_path, look.is_light())     # (Windows: polytonic letters reach Tk intact)
        self.root.withdraw()
        self.root.report_callback_exception = self._log_exception
        self.scale = self.root.winfo_fpixels("1i") / 96
        self.sizes = look.sizes_that_fit(self.scale, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self.size = min(look.size(), self.sizes[-1])    # how big everything is, in % (a smaller screen since: less)
        if self.size != 100:            # Tk's scaling is what points come to, so every font goes by it, and self.scale
            self.root.tk.call("tk", "scaling", float(self.root.tk.call("tk", "scaling")) * self.size / 100)
            self.scale = self.root.winfo_fpixels("1i") / 96
        apply_ttk_style(self.root, self.scale)

        self.events: queue.Queue = queue.Queue()
        self.shell = system.Shell(self.events, self.icon_path, "Scriptorium", self.root)
        self.shell.default_item = MENU_MANAGE
        self.shell.start()
        self.shell.ready.wait(5)

        cards = os.path.join(self.dir, "cards.db")
        self.went_back = False          # whether a copy of the cards has just taken their place (go_back)
        try:
            self.went_back = backups.put_in_place(cards)
        except OSError:                 # it's still open somewhere: the next start tries again
            self._log_exception(*sys.exc_info())
        self.store = Store(cards)
        keys.use(self.store)
        self._asked_for: dict[int, str] = {}            # your shortcuts from any program, as the system was told
        self.shortcuts_changed()
        if not self.store.setting_int("seeded"):
            if self.store.stats(time.time())["total"] == 0:
                seed_welcome(self.store, self.hotkey(system.HOTKEY_REVIEW) or "the review shortcut",
                             self.hotkey(system.HOTKEY_ADD) or "the add-card shortcut")
            self.store.set_setting("seeded", 1)
        correct_welcome(self.store)
        try:
            shipped_decks.add_new(self.store)       # Greek and Latin Top 1000, turned off
        except (OSError, ValueError):                 # a damaged file mustn't stop it starting
            self._log_exception(*sys.exc_info())
        # "Start when you sign in" is kept with your settings too, so it comes back if the
        # sign-in entry went missing (or was written somewhere Windows doesn't look); an
        # older version's entry is brought up to date
        try:
            keep_startup_entry(self.store.setting("start_with_windows") == "1")
        except OSError:
            pass

        self.quotes = Quotes(self.store)
        self.notes = Notes(self.store)
        self.finished = Finished(self.store)
        self.reading = ReadingLog(self.store)
        self.cutouts = Cutouts(self.store)
        self.library = Library(os.path.join(self.dir, "library.db"))
        self.lexicon = Lexicon(os.path.join(self.dir, "lexicon.db"))
        try:
            self.lexicon.la.mend()
        except sqlite3.Error:                         # it can't be written now: next time, then
            pass
        self.vocab = Vocab(self.store, self.library, self.lexicon)
        self.forms = Forms(self.lexicon)
        self.sentences = Sentences(self.dir, self.library.path)
        self.my_translations = MyTranslations(self.store)
        self._library_seen = self.library.stamp
        carry_over(self.store, self.library)        # (texts imported just before the app was closed)
        self.readers: dict = {}           # urn -> open Reader
        self.sentence_readers: dict = {}  # a language -> what has its model read sentences (ui/model_readers.py)
        self.import_job = None            # a running text import (jobs/tools.py: ImportJob)
        self.quitting = False
        self.restarting = False           # it's to start again once it has ended (restart)
        self.setup = None                 # setting up dictionaries and texts (jobs/setup.py: Setup)
        self.import_dialog = None
        self.model_ok: dict[str, bool] = {}     # whether each language's model loads, once that's been tried

        self.last_deck = "Default"
        self.answers = new_answers()    # those that can still be undone (undo_answer)
        self.paused_until = 0.0
        self.next_popup_at = time.time() + FIRST_POPUP_AFTER_S
        self.waiting_since: float | None = None
        self.held_back = ""             # why due cards aren't popping up right now
        self.typing = False             # a MnemoType test is running: no pop-ups till it ends
        self.told_about_tray = False
        self.manager: Manager | None = None
        # a newer version (jobs/updates.py): the one on offer, and what the last check came to for Settings
        self.started = time.time()
        self.newer = self._remembered_update()
        self.update_said = ""           # "" (not asked yet), checking, newest, found, skipped or failed
        self._update_tried = 0.0        # when it last asked, whether or not it got through
        self._update_asking = False
        # the daily copy of the cards (core/backups.py): when it last looked whether one's wanted, and failed
        self._backup_looked = self._backup_failed = 0.0
        self._backing_up = False
        self.keeper = Keeper(self)      # keeps in step with another computer, if that's turned on

        self.overlay = Overlay(self)
        self.changed()
        if self.store.has_gaps():           # (the list of sentences they're from, a little after starting)
            self.root.after(20_000, lambda: self.sentences.bring_up_to_date(self.library.stamp))

        self.root.after(50, self._pump)
        self.root.after(1000, self._tick)
        self.root.after(30_000, self._slow_tick)
        self.root.after(8000, self.keeper.tick)     # (what the other computer did since, before you start on your cards)
        if review_now:
            self.root.after(300, self.review_now)
        elif add_card:                      # (--add: a Linux desktop's own shortcut, on Wayland)
            self.root.after(300, self.open_card_dialog)
        elif open_window:                   # started by hand: show that it's running
            self.root.after(100, self.open_manager)

    # ------------------------------------------------------------ loop
    def _pump(self):
        """Tray clicks, the tray menu, the shortcuts and starting the app again all come
        through here: one of them going wrong is logged, and the rest still work."""
        try:
            while True:
                try:
                    ev = self.events.get_nowait()
                except queue.Empty:
                    break
                try:
                    self._handle(ev)
                except Exception:  # noqa: BLE001
                    self._log_exception(*sys.exc_info())
        finally:
            if not self.quitting:
                self.root.after(50, self._pump)

    def _handle(self, ev):
        kind = ev[0]
        if kind == "hotkey":
            _, hk, fg = ev
            if hk == system.HOTKEY_REVIEW:
                if self.overlay.visible:
                    self.overlay.engage()
                else:
                    self.review_now(engage=True, prev_fg=fg)
            elif hk == system.HOTKEY_ADD:
                self.open_card_dialog(prev_fg=fg)
        elif kind == "hotkeys":                 # the shortcuts from any program are other ones now, or couldn't be had
            if self.manager is not None:
                self.manager.pages["settings"].show_shortcuts()
        elif kind == "tray_click":
            self.open_manager()
        elif kind == "quit":                    # a Mac's Quit: its app menu, Cmd+Q, the Dock
            self.quit()
        elif kind == "settings":                # a Mac's Settings… (Cmd+,)
            self.open_manager()
            self.manager.show_page("settings")
        elif kind == "update":                  # GitHub's answer, from the thread that asked
            self._update_heard(ev[1], ev[2])
        elif kind == "backup":                  # the daily copy is made, or wasn't, from the thread making it
            self._backed_up(ev[1], ev[3])
        elif kind == "in step":                 # part of a round is done, in its thread
            ev[1]()
        elif kind == "menu":
            cmd = ev[1]
            if cmd == MENU_REVIEW:
                self.review_now()
            elif cmd == MENU_REVIEW_SEEN:
                self.review_seen()
            elif cmd == MENU_UNDO:
                self.undo_answer()
            elif cmd == MENU_ADD:
                self.open_card_dialog()
            elif cmd == MENU_MANAGE:
                self.open_manager()
            elif cmd == MENU_PAUSE:
                self.toggle_pause()
            elif cmd == MENU_UPDATE:
                self.open_update_page()
            elif cmd == MENU_QUIT:
                self.quit()

    def _tick(self):
        """Every second: decide whether it's a good moment to pop up."""
        try:
            self._maybe_popup()
        finally:
            self.root.after(1000, self._tick)

    def _maybe_popup(self):
        now = time.time()
        ov = self.overlay
        if ov.engaged and system.foreground() != ov.hwnd:
            ov.disengage()          # you clicked back into another app
        self.held_back = ""
        if ov.visible or self.is_paused() or now < self.next_popup_at:
            self.waiting_since = None
            return
        # nothing due: practice, if you asked for it (Settings: studied cards keep coming)
        practice = (self.store.due_count(now) == 0)
        if practice and (self.store.setting("practice_popups") != "1" or not self.store.has_seen()
                         or self.store.catching_up()):              # (you're doing less a day for now)
            return
        if self.typing:
            self.held_back = "a typing test is running"
            return
        if self.store.setting("skip_fullscreen") == "1" and system.foreground_is_fullscreen():
            self.held_back = "a fullscreen app is in front"
            return
        if self.waiting_since is None:
            self.waiting_since = now
        if (system.idle_ms() < IDLE_BEFORE_POPUP_MS
                and now - self.waiting_since < MAX_WAIT_FOR_PAUSE_S):
            return
        self.waiting_since = None
        if practice:
            self.review_seen(quiet=True)
        else:
            self.review_now(quiet=True)

    def _slow_tick(self):
        try:
            self.changed(refresh_manager=False)
            if self.manager and self.manager.top.winfo_viewable():
                self.manager.refresh_pause()
            self._maybe_check_update()
            self._maybe_back_up()
            self.keeper.tick()
        finally:
            self.root.after(30_000, self._slow_tick)

    # ------------------------------------------------------------ the daily copy of your cards and notes (core/backups.py)
    @property
    def backups_dir(self) -> str:
        """The folder the copies of your cards and notes go in."""
        return os.path.join(self.dir, "backups")

    @property
    def backup_failed(self) -> bool:
        """Whether today's copy couldn't be made (Settings says so)."""
        return self._backup_failed > self._backup_looked

    def _maybe_back_up(self):
        """Copy the cards and the notes, in the background, if it's time to and Settings → Back up my cards and notes is
        ticked."""
        now = time.time()
        if self._backing_up or self.store.setting("auto_backup") != "1":
            return
        if backups.due(now, self.started, self._backup_looked, self._backup_failed):
            self._backing_up = True
            backups.make_in_background(self.store.path, self.backups_dir,
                                       lambda ok, made, wrong: self.events.put(("backup", ok, made, wrong)),
                                       os.path.join(self.dir, "notes"))

    def _backed_up(self, ok: bool, wrong: Exception | None):
        """The copy is made (or nothing had changed), or it went wrong: that goes in the log, Settings says so, and
        it's tried again in an hour."""
        self._backing_up = False
        if ok:
            self._backup_looked = time.time()
        else:
            self._backup_failed = time.time()
            self._log_exception(type(wrong), wrong, wrong.__traceback__)
        page = self.manager.pages.get("settings") if self.manager is not None else None
        if page is not None:
            page.show_backup()

    # ------------------------------------------------------------ a newer version (jobs/updates.py)
    def _maybe_check_update(self):
        """Ask GitHub whether there's a newer version, if it's time to and Settings → Updates is ticked. Never
        before the welcome window has been answered, as you can untick it there."""
        store = self.store
        if store.setting("check_updates") != "1" or store.setting("setup_offered") != "1":
            return
        try:
            checked = float(store.setting("update_checked") or 0)
        except ValueError:
            checked = 0.0
        if updates.due(time.time(), self.started, checked, self._update_tried):
            self.check_for_update()

    def _remembered_update(self) -> updates.Release | None:
        """The newer version the last check found, if it's still newer than this copy: it's kept in the settings,
        so it's offered again after a restart without asking GitHub, and not once that version is installed."""
        if self.store.setting("check_updates") != "1":
            return None
        return updates.to_offer(updates.Release.from_text(self.store.setting("update_found")), VERSION,
                                self.store.setting("update_skipped"), RELEASE_FILE, platform.machine())

    def check_for_update(self):
        """Ask GitHub now, in the background (Settings' Check now, or once a day). The answer comes back through
        the queue, to _update_heard()."""
        if self._update_asking:
            return
        self._update_asking = True
        self._update_tried = time.time()
        self.update_said = "checking"
        updates.ask_in_background(VERSION, lambda ok, release: self.events.put(("update", ok, release)))
        self.changed()                  # (Settings says it's asking)

    def _update_heard(self, ok: bool, release):
        """GitHub answered, or couldn't be reached: offer the newer version if there is one. Not getting through
        is said only in Settings, and it asks again in an hour."""
        self._update_asking = False
        store = self.store
        if not ok:
            self.update_said = "failed"
            self.changed()
            return
        store.set_setting("update_checked", time.time())
        self.newer = updates.to_offer(release, VERSION, store.setting("update_skipped"), RELEASE_FILE,
                                      platform.machine())
        store.set_setting("update_found", self.newer.to_text() if self.newer else "")
        if self.newer:
            self.update_said = "found"
            if store.setting("update_told") != self.newer.name and self.shell.has_icon:     # once a version
                store.set_setting("update_told", self.newer.name)
                self.shell.balloon(f"Scriptorium {self.newer.name} is out",
                                   "Its page is a click away in Scriptorium's window, or in this icon's menu.")
        else:
            skipped = release is not None and updates.version_of(store.setting("update_skipped")) == release.version
            self.update_said = "skipped" if skipped else "newest"
        self.changed()

    def open_update_page(self):
        """Open the newer version's page on GitHub in your browser (only ever a page of Scriptorium's releases)."""
        if self.newer is not None and self.newer.page.startswith(updates.PAGES):
            import webbrowser
            webbrowser.open(self.newer.page)

    def set_update_checks(self, on: bool):
        """Settings → Updates ticked or unticked. Unticked, a newer version already on offer goes too (Check now
        still asks, as you asked)."""
        self.store.set_setting("check_updates", "1" if on else "0")
        if not on and self.newer is not None:
            self.store.set_setting("update_found", "")
            self.newer, self.update_said = None, ""
            self.changed()

    def skip_update(self):
        """Don't tell me about this version again: the next one is offered when it comes."""
        if self.newer is not None:
            self.store.set_setting("update_skipped", self.newer.name)
            self.store.set_setting("update_found", "")
            self.newer, self.update_said = None, "skipped"
            self.changed()

    # ------------------------------------------------------------ actions
    def review_now(self, engage: bool = False, prev_fg: int = 0, quiet: bool = False,
                   deck: str | None = None):
        """Pop up the cards that are due, unless some are up already. With none due, a balloon says when the
        next is, or nothing does if `quiet`. `engage` gives the pop-up the keyboard at once, and `prev_fg`
        is the window to give it back to."""
        if self.overlay.visible:
            return
        now = time.time()
        cards = self.store.due_cards(now, self.store.setting_int("batch_size"), deck)
        # a box to type in, if you want one: only when you've asked for the review yourself, as it takes the keyboard
        typing = not quiet and self.store.setting("type_answers") == "1"
        if cards:
            self.overlay.present(cards, engage=engage or typing, prev_fg=prev_fg, typing=typing)
        elif not quiet and (held := self.store.held_back(now, deck)):
            self.shell.balloon("That's today's share", f"{held:,} more can wait. To do some more today, open Scriptorium.")
        elif not quiet:
            nxt = self.store.next_due()
            when = (f"Next card in {scheduler.format_gap(nxt - now)}."
                    if nxt and nxt > now else "Add some cards to get started.")
            self.shell.balloon("Nothing due", when)

    def review_seen(self, engage: bool = False, prev_fg: int = 0, quiet: bool = False,
                    deck: str | None = None):
        """Cards you've studied, never new ones: those due, then practice (see Store.seen_cards)."""
        if self.overlay.visible:
            return
        cards = self.store.seen_cards(time.time(), self.store.setting_int("batch_size"), deck)
        if cards:
            self.overlay.present(cards, engage=engage, prev_fg=prev_fg)
        elif not quiet:
            self.shell.balloon("No cards studied yet",
                               "Cards you've studied come up here; new ones never do.")

    def gap_for(self, card) -> tuple:
        """A sentence from your texts with the word a card teaches left out, and what the word means: (Gap, clue), or
        (None, "") while there's none to show."""
        unit = self.vocab.unit_of(card.id)
        if not unit or not self.library.available:
            return None, ""
        self.sentences.bring_up_to_date(self.library.stamp)
        try:
            gap = gap_for(self.sentences.path, self.vocab, self.library, unit)
        except sqlite3.Error:                   # (a damaged list, which is made again: the card shows as it's written)
            self._log_exception(*sys.exc_info())
            return None, ""
        return (gap, clue(card, unit, self.lexicon)) if gap else (None, "")

    def check_typed(self, card, typed_answer: str, gap=None) -> Verdict:
        """What you typed for a card, against what it says (core/typed.py)."""
        self.vocab.refresh()
        return typed.check(card, typed_answer, self.vocab, self.store.setting("type_accents") == "1", gap)

    def open_stuck_card(self, card_id: int, on_done=None, parent=None):
        """Open the window for a card that won't stick, or go to that card in it."""
        from scriptorium.ui.stuck_card import StuckCard
        StuckCard.show(self, card_id, on_done, parent)

    def record(self, card, rating: int):
        """Save the answer to a card and when it comes up next. Practice only goes into the practice log: the
        card stays due when it was."""
        store = self.store
        if card.practice:                   # practice: when it's due stays as it was
            self.answers.append(store.save_practice(card, rating, time.time()))
        else:
            self.answers.append(store.save_review(card, store.after_answer(card, rating, time.time()), rating))
        self.changed()

    def use_schedule(self, own: str):
        """Go by a schedule fitted to your answers (fitting.to_text), or by the standard one again (""). The cards
        are copied first, under a name of its own: that copy is never deleted."""
        if own:
            self.store.backup(os.path.join(self.dir, "backups"), "cards-before-fitting")
        self.store.use_schedule(own)
        self.overlay.new_schedule()
        self.changed()

    def last_answer(self) -> Answered | None:
        """The last answer you gave, if it can still be undone: None if there's none since the app started, or its
        card has changed since."""
        return self.answers[-1] if self.answers and self.store.can_undo(self.answers[-1]) else None

    def undo_answer(self) -> bool:
        """Take back the last answer (the pop-up's Undo, the tray menu, the Cards page), and show its card in the
        pop-up again with the ratings, to give the right one. Again, and it's the answer before that. False if
        there's nothing to undo."""
        last = self.last_answer()
        if last is None or not self.store.undo_answer(last):
            return False
        self.answers.pop()
        card = self.store.get(last.card_id)
        card.practice = last.practice
        self.overlay.take_back(card)
        self.changed()
        return True

    def overlay_closed(self):
        """The pop-up has gone: count the time to the next one from now."""
        self.next_popup_at = time.time() + self.store.setting_int("popup_minutes") * 60
        self.changed()

    def open_card_dialog(self, card=None, on_saved=None, prev_fg: int = 0, deck: str | None = None, **more):
        """Open the window for adding a card, or for changing one if it's given. on_saved is called once it's
        saved. What else CardDialog takes (a new card's pictures and text) can be given too."""
        CardDialog(self, card, on_saved, prev_fg, deck, **more)

    def open_reader(self, urn: str):
        """Open a text in the reader, or bring its window forward; the Reader."""
        from scriptorium.ui.reader import Reader
        r = self.readers.get(urn)
        if r and r.top.winfo_exists():
            r.top.deiconify()
            bring_forward(r.top)
            return r
        r = self.readers[urn] = Reader(self, urn)
        return r

    def toggle_pause(self):
        """Stop pop-ups for an hour, or start them again."""
        self.paused_until = 0 if self.is_paused() else time.time() + 3600
        self.changed()

    def open_manager(self):
        """Show the main window, made the first time, and the welcome window after it if this copy is new."""
        if self.manager is None:
            self.manager = Manager(self)
        self.manager.show()
        self.root.after(300, lambda: firstrun.maybe_welcome(self))

    def hotkey(self, hk_id: int) -> str:
        """The keys of one of the shortcuts that work from any program, as text to show, or nothing if it was taken by
        another one, or you want none."""
        name = self.shell.hotkey_names.get(hk_id, "")
        return keys.shown(name, everywhere=True) if name and hk_id in self._asked_for else name

    def shortcuts_changed(self):
        """You chose other keys (Settings → Shortcuts): the app's windows listen to them, and the system is asked for those
        that are to work from any program. ("hotkeys" comes when it has answered.)"""
        keys.changed()
        its = {hk: (keys.mine.of(action) or ("",))[0] for hk, action in EVERYWHERE.items() if keys.mine.is_mine(action)}
        if its != self._asked_for:
            self._asked_for = its
            self.shell.set_hotkeys(its)

    def is_paused(self) -> bool:
        """Whether pop-ups are paused just now."""
        return time.time() < self.paused_until

    def changed(self, refresh_manager: bool = True):
        """Something changed: update tray tooltip, menu and manager."""
        if self.library.stamp != self._library_seen:            # texts were imported
            self._library_seen = self.library.stamp
            carry_over(self.store, self.library)
        now = time.time()
        if self.store.caught_up(now):
            self.store.stop_catching_up(now, done=True)
            self.shell.balloon("You've caught up", "Cards come up as they always did, new ones too.")
        due = self.store.due_count(now)
        seen = self.store.seen_due_count(now)
        if self.is_paused():
            tip = "Scriptorium · paused"
        else:
            tip = f"Scriptorium · {due} due" if due else "Scriptorium · all caught up"
        self.shell.set_tip(tip)
        self.shell.menu_items = [
            (MENU_REVIEW, f"Review now ({due} due)\t{self.hotkey(system.HOTKEY_REVIEW)}"),
            (MENU_REVIEW_SEEN, f"Review seen cards ({seen} due)" if seen else "Practise seen cards"),
            *([(MENU_UNDO, "Undo last answer")] if self.last_answer() else []),
            (MENU_ADD, f"Add card…\t{self.hotkey(system.HOTKEY_ADD)}"),
            (MENU_MANAGE, "Manage cards…"),
            None,
            (MENU_PAUSE, "Resume pop-ups" if self.is_paused() else "Pause for 1 hour"),
            None,
            *([(MENU_UPDATE, f"Get Scriptorium {self.newer.name}…")] if self.newer else []),
            (MENU_QUIT, "Quit"),
        ]
        if refresh_manager and self.manager and self.manager.top.winfo_viewable():
            self.manager.refresh()
        for r in list(self.readers.values()):
            if r.top.winfo_exists():
                r.cards_changed()

    def quotes_changed(self):
        """A quote was saved or removed in a window: the Library page shows it, if it's been opened."""
        if self.manager is not None:
            self.manager.pages["library"].quotes_changed()
            self.manager.pages["notes"].things_changed()

    def notes_changed(self, by=None):
        """A highlight or a note was made, changed or removed: show it in its text and on the Library page, but not in
        the window it was done in (`by`)."""
        for r in list(self.readers.values()):
            if r is not by and r.top.winfo_exists():
                r.notes.changed_elsewhere()
        if self.manager is not None:
            if self.manager.pages["library"] is not by:
                self.manager.pages["library"].notes_changed()
            self.manager.pages["notes"].things_changed()

    def reading_changed(self, by=None):
        """Something was read or marked as finished, or that was put right: show it in the text, on the Library page and
        in Statistics, but not in the window it was done in (`by`)."""
        for r in list(self.readers.values()):
            if r is not by and r.top.winfo_exists():
                r.progress.changed_elsewhere()
        if self.manager is not None:
            self.manager.reading_changed(by)
            self.manager.pages["notes"].things_changed()

    def cutouts_changed(self):
        """A cutout was saved, changed or removed: the Library page shows it, if it's been opened."""
        if self.manager is not None:
            self.manager.pages["library"].cutouts_changed()
            self.manager.pages["notes"].things_changed()

    def quit(self):
        """Stop what's running in the background, take the icon out of the tray, and end the program."""
        self.quitting = True
        for r in list(self.readers.values()):
            if r.top.winfo_exists():
                r.close()                   # (what you're writing in it is saved, and the time you've read)
        if self.import_job:
            self.import_job.stop()
        if self.manager is not None:
            self.manager.pages["cards"].close()     # (what you've changed on a card is saved)
            self.manager.pages["practice"].close()
            self.manager.pages["notes"].close()     # (what you're writing there is saved)
        for r in self.sentence_readers.values():
            r.close()
        close_lua(self)
        self.sentences.close()
        if self.manager is not None:
            self.manager.top.withdraw()
        self.keeper.last()                  # (what you've done goes to the folder: a moment, and never long)
        self.shell.stop()
        self.shell.join(2)
        self.root.destroy()

    def restart(self):
        """Quit, and start again with the window open: for what's only looked at as the app starts (its theme and
        its size)."""
        self.restarting = True
        self.quit()

    def go_back(self, copy: str):
        """Go back to a copy of the card file: copy how things are now, and start again with the other. An OSError or a
        sqlite3.Error, and nothing done, if either can't be copied."""
        self.store.backup(self.backups_dir, "cards-before-going-back")
        backups.go_back(copy, self.store.path)
        self.restart()

    def log_text(self, text: str):
        """Add something to error.log that didn't come as an exception."""
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(time.strftime("\n[%Y-%m-%d %H:%M:%S]\n") + text.rstrip() + "\n")

    def _log_exception(self, exc, val, tb):
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(time.strftime("\n[%Y-%m-%d %H:%M:%S]\n"))
            traceback.print_exception(exc, val, tb, file=f)
        traceback.print_exception(exc, val, tb)

    def run(self):
        """Run until quit() is called."""
        self.root.mainloop()


def main():
    """Start the app as the command line says. If it's running already, show that one's window instead."""
    if "--selftest" in sys.argv:        # a packaged build checks itself (packaging/build.py)
        from scriptorium import selftest
        sys.exit(selftest.run(sys.argv[sys.argv.index("--selftest") + 1]))
    system.set_dpi_aware()
    what = "review" if "--now" in sys.argv else "add" if "--add" in sys.argv else "show"
    if not only_copy(wait=20 if AGAIN in sys.argv else 0):
        system.show_running(what)   # already running (in the tray): open its window (on Linux, do what's asked)
        return
    app = App(review_now=what == "review", open_window="--tray" not in sys.argv, add_card=what == "add")
    app.run()
    if app.restarting:
        start_again()


def only_copy(wait: float) -> bool:
    """Whether no other copy is running, giving one that's ending so many seconds to go."""
    until = time.time() + wait
    while not system.single_instance("Scriptorium"):
        if time.time() >= until:
            return False
        time.sleep(0.2)
    return True


def start_again() -> None:
    """Start another copy, which waits for this one to end (App.restart)."""
    args = [a for a in launch_args() if a != "--tray"] + [AGAIN]
    # (the packaged program: a start of its own, not one of this copy's parts)
    subprocess.Popen(args, env=os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


if __name__ == "__main__":
    main()
