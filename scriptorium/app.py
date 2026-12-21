"""Scriptorium: spaced-repetition flashcards that pop up over any app.

Run:  pythonw Scriptorium.pyw          (or double-click it): opens the window
      pythonw Scriptorium.pyw --tray   start in the tray, window closed (how it starts at sign-in)
      python Scriptorium.pyw --now     pop up the first cards straight away
"""
from __future__ import annotations

import os
import queue
import sys
import time
import tkinter as tk
import traceback

from scriptorium.core import scheduler, shipped_decks
from scriptorium.core.carry import carry_over
from scriptorium.core.store import Store, seed_welcome
from scriptorium.core.vocab import Vocab
from scriptorium.paths import data_dir
from scriptorium.startup import keep_startup_entry
from scriptorium.texts.dictionaries import Lexicon
from scriptorium.texts.library import Library
from scriptorium.texts.cutouts import Cutouts
from scriptorium.texts.quotes import Quotes
from scriptorium.ui import setup_window as firstrun
from scriptorium.ui.dialogs import CardDialog, bring_forward
from scriptorium.ui.manager import Manager
from scriptorium.ui.overlay import Overlay
from scriptorium.ui.platform import system, write_icon
from scriptorium.ui.theme import apply_ttk_style

IDLE_BEFORE_POPUP_MS = 1500     # wait for a pause in your typing...
MAX_WAIT_FOR_PAUSE_S = 90       # ...but not forever
FIRST_POPUP_AFTER_S = 20

MENU_REVIEW, MENU_ADD, MENU_MANAGE, MENU_PAUSE, MENU_REVIEW_SEEN, MENU_QUIT = 1, 2, 3, 4, 5, 9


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
        system.prepare(self.root, self.icon_path)      # (Windows: polytonic Greek letters reach Tk intact)
        self.root.withdraw()
        self.root.report_callback_exception = self._log_exception
        self.scale = self.root.winfo_fpixels("1i") / 96
        apply_ttk_style(self.root, self.scale)

        self.events: queue.Queue = queue.Queue()
        self.shell = system.Shell(self.events, self.icon_path, "Scriptorium", self.root)
        self.shell.default_item = MENU_MANAGE
        self.shell.start()
        self.shell.ready.wait(5)

        self.store = Store(os.path.join(self.dir, "cards.db"))
        if not self.store.setting_int("seeded"):
            if self.store.stats(time.time())["total"] == 0:
                seed_welcome(self.store, self.hotkey(system.HOTKEY_REVIEW) or "the review shortcut",
                             self.hotkey(system.HOTKEY_ADD) or "the add-card shortcut")
            self.store.set_setting("seeded", 1)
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
        self.cutouts = Cutouts(self.store)
        self.library = Library(os.path.join(self.dir, "library.db"))
        self.lexicon = Lexicon(os.path.join(self.dir, "lexicon.db"))
        self.vocab = Vocab(self.store, self.library, self.lexicon)
        self._library_seen = self.library.stamp
        carry_over(self.store, self.library)        # (texts imported just before the app was closed)
        self.readers: dict = {}           # urn -> open Reader
        self.import_job = None            # a running text import (jobs/tools.py: ImportJob)
        self.quitting = False
        self.setup = None                 # setting up dictionaries and texts (jobs/setup.py: Setup)
        self.import_dialog = None
        self.model_ok: dict[str, bool] = {}     # whether each language's model loads, once that's been tried

        self.last_deck = "Default"
        self.paused_until = 0.0
        self.next_popup_at = time.time() + FIRST_POPUP_AFTER_S
        self.waiting_since: float | None = None
        self.held_back = ""             # why due cards aren't popping up right now
        self.typing = False             # a MnemoType test is running: no pop-ups till it ends
        self.told_about_tray = False
        self.manager: Manager | None = None

        self.overlay = Overlay(self)
        self.changed()

        self.root.after(50, self._pump)
        self.root.after(1000, self._tick)
        self.root.after(30_000, self._slow_tick)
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
        elif kind == "tray_click":
            self.open_manager()
        elif kind == "quit":                    # a Mac's Quit: its app menu, Cmd+Q, the Dock
            self.quit()
        elif kind == "settings":                # a Mac's Settings… (Cmd+,)
            self.open_manager()
            self.manager.show_page("settings")
        elif kind == "menu":
            cmd = ev[1]
            if cmd == MENU_REVIEW:
                self.review_now()
            elif cmd == MENU_REVIEW_SEEN:
                self.review_seen()
            elif cmd == MENU_ADD:
                self.open_card_dialog()
            elif cmd == MENU_MANAGE:
                self.open_manager()
            elif cmd == MENU_PAUSE:
                self.toggle_pause()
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
        if practice and not (self.store.setting("practice_popups") == "1" and self.store.has_seen()):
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
        self.changed(refresh_manager=False)
        if self.manager and self.manager.top.winfo_viewable():
            self.manager.refresh_pause()
        self.root.after(30_000, self._slow_tick)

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
        if cards:
            self.overlay.present(cards, engage=engage, prev_fg=prev_fg)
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

    def record(self, card, rating: int):
        """Save the answer to a card and when it comes up next. Practice only goes into the practice log: the
        card stays due when it was."""
        if card.practice:                   # practice: when it's due stays as it was
            self.store.save_practice(card, rating, time.time())
            self.changed()
            return
        store = self.store
        new = scheduler.schedule(card.sched, rating, time.time(), None,
                                 store.retention(), store.setting_int("popup_minutes"), card.id)
        self.store.save_review(card, new, rating)
        self.changed()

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
        """The keys of one of the app's shortcuts, as text to show, or nothing if every choice for it was
        taken by another program."""
        return self.shell.hotkey_names.get(hk_id, "")

    def is_paused(self) -> bool:
        """Whether pop-ups are paused just now."""
        return time.time() < self.paused_until

    def changed(self, refresh_manager: bool = True):
        """Something changed: update tray tooltip, menu and manager."""
        if self.library.stamp != self._library_seen:            # texts were imported
            self._library_seen = self.library.stamp
            carry_over(self.store, self.library)
        now = time.time()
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
            (MENU_ADD, f"Add card…\t{self.hotkey(system.HOTKEY_ADD)}"),
            (MENU_MANAGE, "Manage cards…"),
            None,
            (MENU_PAUSE, "Resume pop-ups" if self.is_paused() else "Pause for 1 hour"),
            None,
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

    def cutouts_changed(self):
        """A cutout was saved, changed or removed: the Library page shows it, if it's been opened."""
        if self.manager is not None:
            self.manager.pages["library"].cutouts_changed()

    def quit(self):
        """Stop what's running in the background, take the icon out of the tray, and end the program."""
        self.quitting = True
        if self.import_job:
            self.import_job.stop()
        if self.manager is not None:
            self.manager.pages["production"].close()
        self.shell.stop()
        self.shell.join(2)
        self.root.destroy()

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
    if not system.single_instance("Scriptorium"):
        system.show_running(what)   # already running (in the tray): open its window (on Linux, do what's asked)
        return
    App(review_now=what == "review", open_window="--tray" not in sys.argv, add_card=what == "add").run()


if __name__ == "__main__":
    main()
