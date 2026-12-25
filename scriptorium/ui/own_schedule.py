"""Settings → Reviews → Fit the schedule to my answers: works out how long you remember, in the background
(tools/fit_schedule.py), says how that compares with the standard schedule, and goes by it if you say so."""
from __future__ import annotations

import json
import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox

from scriptorium.core import fitting
from scriptorium.core.scheduler import STANDARD, Memory
from scriptorium.core.store import answers_by_card
from scriptorium.ui.theme import BG, F_SMALL, MUTED, TEXT_DIM, FlatButton


def _days(gaps: list[int]) -> str:
    return ", ".join(f"{d:,}" for d in gaps[:-1]) + f" and {gaps[-1]:,}"


class OwnSchedule(tk.Frame):
    """What the schedule goes by, and the buttons to change that. show() brings it up to date."""

    def __init__(self, parent, app, scale: float, on_change):
        super().__init__(parent, bg=BG)
        self.app, self.on_change = app, on_change
        self.job = None                         # the tool, while it's running
        self.done = 0.0                         # and how far it is
        self.found: fitting.Fit | None = None   # what it came to, till you've said whether to use it
        self.said = ""                          # what else came of the last time: same, failed, few, no copy
        self._counted = (None, 0)
        self.note = tk.Label(self, bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=int(560 * scale))
        self.note.pack(anchor="w")
        self.buttons = tk.Frame(self, bg=BG)
        self.buttons.pack(anchor="w")

    def answers(self) -> int:
        """How many of your answers there are to go by. Counted again only when the cards have changed."""
        store = self.app.store
        if self._counted[0] != store.version:
            n = sum(fitting.countable([fitting.history((r["ts"], r["rating"], r["marked"]) for r in rows)
                                       for rows in (before, since) if rows])
                    for _, before, since in answers_by_card(store.db))
            self._counted = (store.version, n)
        return self._counted[1]

    def show(self) -> None:
        """Say how it stands, with the buttons that go with that."""
        text, buttons = self._say()
        self.note.config(text=text, fg=TEXT_DIM if self.found else MUTED)
        for w in self.buttons.winfo_children():
            w.destroy()
        for i, (label, command, kind) in enumerate(buttons):
            FlatButton(self.buttons, label, command, kind=kind).pack(side="left", padx=(8 if i else 0, 0), pady=(8, 0))
        if not buttons:
            tk.Frame(self.buttons, bg=BG, height=1, width=1).pack()     # (or it keeps the height it had)

    def _say(self) -> tuple[str, list[tuple]]:
        memory, when, made_from = fitting.from_text(self.app.store.setting("own_schedule"))
        own = memory != STANDARD
        fit = ("Fit it again" if own else "Fit the schedule to my answers", self.start, "normal")
        back = [("Back to standard", self.back, "normal")] if own else []
        if self.job:
            return f"Working out how long you remember, from your answers… {self.done:.0%}", []
        if self.found:
            return self._compare(self.found), [("Use it", self.use, "primary"), ("Not now", self.leave, "normal")]
        if self.said == "failed":
            return ("That didn't work, and nothing was changed: there's more in error.log.", [fit, *back])
        if self.said == "no copy":
            return ("Your cards couldn't be copied first, so nothing was changed: there's more in error.log.",
                    [fit, *back])
        if own:
            text = (f"Fitted to you on {datetime.fromtimestamp(when):%d %b %Y}, from {made_from:,} answers: cards come "
                    "back when you, rather than most people, would have forgotten them.")
            if self.said == "same":
                text += (" This time a newly fitted one didn't guess your latest answers clearly better than the "
                         "standard schedule, so nothing was changed.")
            return text, [fit, *back]
        n = self.answers()
        if n < fitting.ENOUGH:
            return (f"When a card comes back goes by how long most people remember one. After {fitting.ENOUGH:,} "
                    "answers to cards you'd seen on an earlier day, Scriptorium can work out how long you do. "
                    f"So far there {'is' if n == 1 else 'are'} {n:,}.", [])
        if self.said == "same":
            return ("A schedule fitted to you didn't guess your latest answers clearly better than the standard one, so "
                    "nothing was changed. It's worth another try when there are a good many more.", [fit])
        return (f"When a card comes back goes by how long most people remember one. From your {n:,} answers Scriptorium "
                "can work out how long you do, and whether that guesses your latest answers better. Nothing changes "
                "until you say so.", [fit])

    def _compare(self, fit: fitting.Fit) -> str:
        """How the schedule found compares with the standard one, in words."""
        store = self.app.store
        text = (f"A schedule fitted to your {fit.answers:,} answers would suit you better. Tried on the latest "
                f"{fit.recent:,}, without having seen them, it was better than the standard one at guessing which cards "
                "you'd remember.")
        if abs(fit.standard - fit.fitted) >= 0.01:
            text += (f" You remembered {fit.remembered:.0%} of them: the standard one expected {fit.standard:.0%}, "
                     f"yours {fit.fitted:.0%}.")
        memory, now = Memory(fit.w), time.time()
        usual, yours = (fitting.first_gaps(m, store.retention()) for m in (STANDARD, memory))
        if usual != yours:
            text += f"\n\nA card that's always Good would come back after {_days(yours)} days, not {_days(usual)}."
        else:
            text += "\n\nA card that's always Good would come back as before: the gaps after Hard or Forgot change."
        is_now, would_be = store.waiting(now), store.due_with(memory, now)
        text += (f" {is_now:,} of your studied cards {'is' if is_now == 1 else 'are'} due now; with yours it would "
                 f"be {would_be:,}." if would_be != is_now else " As many of your cards would be due now as already are.")
        return text + " Your cards are copied first, and you can go back to the standard schedule at any time."

    # ------------------------------------------------------------ the buttons
    def start(self) -> None:
        """Work it out, in the background."""
        from scriptorium.jobs.tools import ToolJob
        if getattr(self.app, "import_job", None) or getattr(self.app, "setup", None):
            messagebox.showinfo("Fit the schedule", "Wait for the import or setup that's running to finish first.",
                                parent=self.winfo_toplevel())
            return
        self.found, self.said, self.done = None, "failed", 0.0      # (till the tool has said otherwise)
        self.output: list[str] = []
        self.job = ToolJob(self.app, "fit_schedule.py", [], self._line, self._finished)
        self.show()

    def _line(self, line: str) -> None:
        try:
            said = json.loads(line)
            if "done" in said:
                self.done = said["done"]
                if self.job and self.winfo_exists():
                    self.show()
                return
            if said["fit"] is None:
                self.said = ""                  # too few answers: show() says so
                return
            fit = fitting.Fit(**said["fit"])
        except (ValueError, TypeError, KeyError):
            self.output.append(line)            # an error's
            return
        self.found, self.said = (fit, "") if fit.better else (None, "same")

    def _finished(self, code: int) -> None:
        self.job = None
        if code != 0:
            self.found, self.said = None, "failed"
        if self.said == "failed":
            self.app.log_text("Fitting the schedule failed:\n" + "\n".join(self.output))
        if self.winfo_exists():
            self.show()

    def use(self) -> None:
        """Go by the schedule that was found."""
        if self._go_by(fitting.to_text(self.found, time.time())):
            self.found = None
        self._changed()

    def leave(self) -> None:
        """Leave the schedule as it is."""
        self.found = None
        self.show()

    def back(self) -> None:
        """Go by the standard schedule again."""
        self.said = ""
        self._go_by("")
        self._changed()

    def _go_by(self, own: str) -> bool:
        top = self.winfo_toplevel()
        top.config(cursor="watch")                      # (every answer is gone through again: a moment, or two)
        top.update_idletasks()
        try:
            self.app.use_schedule(own)
        except Exception as e:  # noqa: BLE001  (a full disk, a locked file: nothing was changed)
            self.app.log_text(f"The schedule wasn't changed: {e!r}")
            self.found, self.said = None, "no copy"
            return False
        finally:
            top.config(cursor="")
        self.said = ""
        return True

    def _changed(self) -> None:
        self.show()
        self.on_change()
