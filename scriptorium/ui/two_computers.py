"""Settings → Two computers: turning it on (JoinWindow shows first what would be put together), how it stands, and the
things that were changed on two computers at once (ChangedTwice). ui/in_step.py does the work."""
from __future__ import annotations

import os
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from scriptorium.core import sync
from scriptorium.core.scheduler import format_gap
from scriptorium.notebook.files import title
from scriptorium.ui.dialogs import bring_forward, place_center, style_window
from scriptorium.ui.platform import bind_shortcut
from scriptorium.ui.table import Column, Table
from scriptorium.ui.theme import (BG, F_SMALL, F_SMALL_BOLD, F_UI, MUTED, SURFACE, TEXT, TEXT_DIM, FlatButton, greek_family,
                                  text_box, ui_font, ui_semibold)

TITLE = "Two computers"
COUNTS = {"cards": "Cards", "answers": "Answers", "notes": "Highlights and their notes", "quotes": "Saved quotes",
          "cutouts": "Cutouts", "texts": "Texts of your own", "papers": "Notes and graphs"}
# what was changed twice: {its kind: what it's called}, and the parts of a card
KINDS = {"cards": "Card", "notes": "Note on a text", "written": "Written in Production", "translations": "Your translation",
         "pages": "Manuscript page you typed", "cutouts": "Cutout's name", "own": "Text of your own"}
PARTS = {"front": "front", "back": "back", "hint": "hint"}


def names(those: list[str]) -> str:
    """"Laptop", "Laptop and Desk"."""
    return " and ".join([", ".join(those[:-1]), those[-1]] if len(those) > 1 else those)


def things(n: int, one: str) -> str:
    """"1 text", "1,200 texts"."""
    return f"{n:,} {one}{'' if n == 1 else 's'}"


class TwoComputers(tk.Frame):
    """The part of the Settings page. show() brings it up to date; the keeper calls it when something has happened."""

    def __init__(self, parent, app, scale: float, get_texts):
        """get_texts: opens the import window with these texts' urns ticked."""
        super().__init__(parent, bg=BG)
        self.app, self.keeper, self.scale, self.get_texts = app, app.keeper, scale, get_texts
        wide = int(560 * scale)
        self.said = tk.Label(self, bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left", wraplength=wide)
        self.said.pack(anchor="w")
        self.rows = tk.Frame(self, bg=BG)
        self.rows.pack(anchor="w")
        self._shown: list | None = None
        self.keeper.shows = self.show

    def show(self) -> None:
        """Say how it stands, with the buttons that go with that."""
        if not self.winfo_exists():
            return
        text, rows = self._say()
        self.said.config(text=text)
        shown = [(note, [label for label, _, _ in buttons]) for note, buttons in rows]
        if shown == self._shown:                    # (the pointer may be on one)
            return
        self._shown = shown
        for w in self.rows.winfo_children():
            w.destroy()
        for note, buttons in rows:
            if note:
                tk.Label(self.rows, text=note, bg=BG, fg=TEXT_DIM, font=F_SMALL, justify="left",
                         wraplength=int(560 * self.scale)).pack(anchor="w", pady=(int(10 * self.scale), 0))
            bar = tk.Frame(self.rows, bg=BG)
            bar.pack(anchor="w", pady=(int(8 * self.scale), 0))
            for i, (label, command, kind) in enumerate(buttons):
                FlatButton(bar, label, command, kind=kind).pack(side="left", padx=(8 if i else 0, 0))

    def _say(self) -> tuple[str, list[tuple[str, list[tuple]]]]:
        """What to say, and the lines under it: [(a note, or "", [(a button, what it does, its kind)])]."""
        keeper, step = self.keeper, self.keeper.step
        choose = ("Choose the folder…", self.choose, "normal")
        if step.moved and self.app.store.setting("sync_on") == "1":
            return (f"These files are a copy of another computer's or folder's ({step.me[1]}), so this one isn't kept in "
                    "step yet. To begin, choose the folder again.", [("", [choose])])
        if not step.on:
            return ("If you use Scriptorium on two computers, it can keep them in step: your cards and answers, notes and "
                    "graphs, highlights, quotes, cutouts, what you've finished and your own texts. Choose a "
                    "folder that both can see, such as one in OneDrive or Dropbox, or on a USB stick, and do the same on the other computer. It's all kept in that "
                    "folder and goes nowhere else.", [("", [choose])])
        if keeper.said == "older":
            return ("Your cards here are older than what this computer last put in the folder, so a backup was probably put "
                    "back. Nothing is done till you say which you want.",
                    [("Bring this computer up to date: what was done since the backup comes back.",
                      [("Bring it up to date", lambda: self.older("theirs"), "normal")]),
                     ("Go back on every computer: what was done since the backup is undone there too.",
                      [("Go back everywhere", lambda: self.older("mine"), "normal")])])
        rows = [("", [("Do it now", keeper.now, "normal"), ("Another folder…", self.choose, "normal"),
                      ("Stop", self.stop, "normal")])]
        texts = keeper.texts_there()
        if texts:
            rows.append((f"{things(len(texts), 'text')} on the other computer {'is' if len(texts) == 1 else 'are'}n't in this "
                         "one's Library, or not as you've changed it since. Texts are imported on each computer.",
                         [("Get it…" if len(texts) == 1 else "Get them…", lambda: self.get_texts(texts), "normal")]))
        kept = len(step.kept())
        if kept:
            rows.append((f"{things(kept, 'thing')} {'was' if kept == 1 else 'were'} changed on two computers at once. The later "
                         "change counts, and the other one is kept for you to look at.",
                         [("Look…", lambda: ChangedTwice(self.app, self.winfo_toplevel(), self.show), "normal")]))
        rows += [(note, []) for note in self.about_notes()]
        return self.how_it_stands() + f"\n{step.folder}", rows

    def about_notes(self) -> list[str]:
        """What there is to say of your notes and graphs, if anything: those that were changed on two computers, and those that
        can't be kept in step."""
        done, out = self.keeper.papers_done, []

        def named(paths: list[str]) -> str:
            its = [f"“{title(p)}”" for p in paths]
            return names(its if len(its) <= 3 else [*its[:3], f"{len(its) - 3} more"])
        if self.keeper.twice:
            n = len(self.keeper.twice)
            out.append(f"{named([path for path, _, _ in self.keeper.twice])} {'was' if n == 1 else 'were'} changed on two "
                       "computers at once. Both versions are among your notes: the earlier one has the other computer's name after its own.")
        if done.missing:
            out.append(f"{things(done.missing, 'file')} of your notes {'has' if done.missing == 1 else 'have'}n't arrived in the "
                       "folder yet.")
        if done.large:
            out.append(f"{named(done.large)} {'is' if len(done.large) == 1 else 'are'} larger than 100 MB, so "
                       f"{'it stays' if len(done.large) == 1 else 'they stay'} on this computer only.")
        out += [f"“{title(path)}” can't be kept in step: {why}" for path, why in list(done.failed.items())[:3]]
        return out

    def how_it_stands(self) -> str:
        """Whom it's in step with, or why it isn't."""
        keeper, now = self.keeper, time.time()
        if keeper.asked is not None:
            return "It's done as soon as the card on your screen is answered, or what's being imported is in."
        if keeper.busy:
            return "Working…"
        if keeper.said == "folder":
            return ("It couldn't write in the folder: there's more in error.log. It tries again in an hour, and what you do "
                    "till then is kept here.")
        if keeper.said == "failed":
            return "Something went wrong: there's more in error.log. It tries again in an hour."
        if keeper.away:
            return ("The folder isn't there at the moment. Go on as usual: what you do is put together with the rest once the "
                    "folder is back.")
        out = []
        fine = [c for c in keeper.others or [] if c.name not in keeper.waiting + keeper.newer]
        if fine:
            ago = [f"{c.name} (last changed there {format_gap(max(0, now - c.time))} ago)" for c in fine]
            out.append(f"In step with {names(ago)}.")
        if keeper.waiting:
            out.append(f"Not everything from {names(keeper.waiting)} has arrived in the folder yet: it's put together when it "
                       "has.")
        if keeper.newer:
            out.append(f"There's a newer Scriptorium on {names(keeper.newer)}, so that's left out till you've put it on this "
                       "computer too.")
        return " ".join(out) or ("On. No other computer has used the folder yet: open Settings there and choose the same "
                                 "folder.")

    # ------------------------------------------------------------ the buttons
    def choose(self) -> None:
        """Choose the folder, and see what would be put together."""
        top = self.winfo_toplevel()
        now = self.keeper.step.folder
        there = os.path.dirname(now) if now else ""
        chosen = filedialog.askdirectory(parent=top, title="A folder both computers can see", mustexist=True,
                                         initialdir=there if os.path.isdir(there) else None)
        if chosen:
            JoinWindow(self.app, top, chosen, self.show)

    def stop(self) -> None:
        """Turn it off, after asking."""
        if messagebox.askyesno(TITLE, "Stop keeping this computer in step? Everything stays as it is, here and on the other "
                               "computer. You can turn it on again at any time.", parent=self.winfo_toplevel()):
            self.keeper.step.turn_off()
            self.show()

    def older(self, back: str) -> None:
        """Say what to do now that a backup was put back."""
        ask = ("Bring this computer up to date with what was done since the backup?" if back == "theirs" else
               "Go back to these older cards on every computer? What was done since is undone there too, answers as well.")
        if messagebox.askyesno(TITLE, ask, parent=self.winfo_toplevel()):
            self.keeper.now(back=back)


class JoinWindow:
    """What there is here, what there is in the folder and what they'd come to together, before anything is done."""

    def __init__(self, app, parent, chosen: str, on_start):
        self.app, self.chosen, self.on_start = app, chosen, on_start
        self.found: sync.Round | None = None
        self.wrong: Exception | None = None
        s = self.s = app.scale
        self.wide = int(500 * s)
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(24 * s), pady=int(20 * s))
        top.title(TITLE)
        top.transient(parent)
        top.resizable(False, False)
        tk.Label(top, text="Keep in step through this folder", bg=BG, fg=TEXT, font=ui_semibold(14)).pack(anchor="w")
        tk.Label(top, text=sync.the_folder(chosen), bg=BG, fg=MUTED, font=F_SMALL, justify="left", wraplength=self.wide
                 ).pack(anchor="w", pady=(int(4 * s), int(12 * s)))
        self.mine = tk.BooleanVar(top, False)
        self.body = tk.Frame(top, bg=BG)
        self.body.pack(fill="x")
        self.bar = tk.Frame(top, bg=BG)
        self.bar.pack(fill="x", pady=(int(18 * s), 0))
        top.bind("<Escape>", lambda e: top.destroy())
        self.look()
        top.update_idletasks()
        place_center(top, *self._size(), parent)
        style_window(top)
        bring_forward(top)

    def look(self) -> None:
        """Look in the folder. That can take a moment."""
        self.found = self.wrong = None
        self._fill(["Looking at what's there…"], [("Cancel", self.top.destroy, "ghost")])
        self.app.keeper.look(self.chosen, self._looked)

    def _looked(self, found: sync.Round | None, wrong: Exception | None) -> None:
        if not self.top.winfo_exists():
            return
        self.found, self.wrong = found, wrong
        no, again = ("Not now", self.top.destroy, "ghost"), ("Look again", self.look, "normal")
        if wrong is not None:
            self._fill(["That folder can't be read just now: there's more in error.log. Nothing was changed."], [no, again])
        elif found.newer:
            self._fill([f"There's a newer Scriptorium on {names(found.newer)}. Put that on this computer first."], [no])
        elif found.waiting:
            self._fill([f"Not everything from {names(found.waiting)} has arrived in this folder yet. Wait till OneDrive, or "
                        "whatever keeps the folder the same on both, says it's done; then look again."], [no, again])
        elif not found.others:
            self._fill(["No other computer has used this folder yet. What's on this one is written there now. Then open "
                        "Settings on the other computer, choose the same folder there, and you'll see what would be put "
                        "together before anything is done."], [no, ("Start", self.start, "primary")])
        else:
            self._fill([], [no, ("Put them together", self.start, "primary")], found)
        self.top.update_idletasks()                 # (as high as it has to be now, and still all on the screen)
        w, h = self._size()
        lowest = self.top.winfo_screenheight() - h - int(80 * self.s)
        self.top.geometry(f"{w}x{h}+{self.top.winfo_x()}+{max(0, min(self.top.winfo_y(), lowest))}")

    def _size(self) -> tuple[int, int]:
        return max(self.top.winfo_reqwidth(), self.wide + int(48 * self.s)), self.top.winfo_reqheight()

    def _fill(self, texts: list[str], buttons: list[tuple], found: sync.Round | None = None) -> None:
        for w in (*self.body.winfo_children(), *self.bar.winfo_children()):
            w.destroy()
        if found:
            self._table(found)
            texts = ["What's only on one of them is added to the other, and the answers from both are put together, so every "
                     "card comes back when it should. Your cards are copied into the backups folder first."]
            if found.deleted:
                texts.append(f"{things(found.deleted, 'card')} here {'has' if found.deleted == 1 else 'have'} been deleted there "
                             f"since the two were the same, so {'it goes' if found.deleted == 1 else 'they go'} here too"
                             f"{' (or stay, if what it says here counts)' if found.differ else ''}.")
        for text in texts:
            tk.Label(self.body, text=text, bg=BG, fg=TEXT if not found else TEXT_DIM, font=ui_font(10), justify="left",
                     wraplength=self.wide).pack(anchor="w", pady=(0, int(6 * self.s)))
        if found and found.differ:
            other = found.others[0].name if len(found.others) == 1 else "the others"
            tk.Label(self.body, text=f"{things(found.differ, 'card')} {'says' if found.differ == 1 else 'say'} something else "
                     "there than here. What should count?", bg=BG, fg=TEXT, font=ui_font(10), justify="left",
                     wraplength=self.wide).pack(anchor="w", pady=(int(14 * self.s), int(4 * self.s)))
            for value, text in ((False, f"What it says on {other}"), (True, "What it says here")):
                ttk.Radiobutton(self.body, text=text, value=value, variable=self.mine, style="TCheckbutton"
                                ).pack(anchor="w", pady=int(2 * self.s))
        for i, (label, command, kind) in enumerate(reversed(buttons)):
            FlatButton(self.bar, label, command, kind=kind).pack(side="right", padx=(0, int(8 * self.s) if i else 0))

    def _table(self, found: sync.Round) -> None:
        """How much there is on each, and together."""
        s = self.s
        box = tk.Frame(self.body, bg=SURFACE, padx=int(14 * s), pady=int(10 * s))
        box.pack(fill="x", pady=(0, int(12 * s)))
        box.columnconfigure(0, weight=1)
        here, there, whole = found.papers or (0, {}, 0)
        columns = [("This computer", found.here | {"papers": here}),
                   *((c.name, c.counts | {"papers": there.get(c.name, 0)}) for c in found.others[:2]),
                   ("Together", sync.counts_of(found.state) | {"papers": whole})]
        for j, (name, _) in enumerate(columns):
            tk.Label(box, text=name, bg=SURFACE, fg=MUTED, font=F_SMALL_BOLD, wraplength=int(110 * s), justify="right"
                     ).grid(row=0, column=j + 1, sticky="se", padx=(int(18 * s), 0))
        for i, (kind, name) in enumerate(COUNTS.items(), 1):
            if any(its.get(kind) for _, its in columns):
                tk.Label(box, text=name, bg=SURFACE, fg=TEXT, font=F_UI, anchor="w").grid(row=i, column=0, sticky="w", pady=1)
                for j, (_, its) in enumerate(columns):
                    tk.Label(box, text=f"{its.get(kind, 0):,}", bg=SURFACE, font=F_UI,
                             fg=TEXT if j == len(columns) - 1 else TEXT_DIM).grid(row=i, column=j + 1, sticky="e")

    def start(self) -> None:
        """Turn it on, and do it for the first time."""
        keeper = self.app.keeper
        try:
            keeper.step.turn_on(self.chosen, self.mine.get())
        except OSError as e:
            messagebox.showerror(TITLE, f"Scriptorium can't write in that folder: {e.strerror or e}", parent=self.top)
            return
        self.top.destroy()
        keeper.now()
        self.on_start()


class ChangedTwice:
    """What was changed on two computers at once: the versions that didn't count, to copy from or to forget."""

    def __init__(self, app, parent, on_change):
        self.app, self.on_change = app, on_change
        s, fam = app.scale, greek_family(app.root)
        top = self.top = tk.Toplevel(parent, bg=BG, padx=int(20 * s), pady=int(16 * s))
        top.title("Changed on two computers")
        top.columnconfigure(0, weight=1)
        top.rowconfigure(2, weight=3)
        top.rowconfigure(4, weight=2)
        top.minsize(int(520 * s), int(420 * s))
        tk.Label(top, text="Changed on two computers", bg=BG, fg=TEXT, font=ui_semibold(15), anchor="w"
                 ).grid(row=0, column=0, sticky="ew")
        about = tk.Label(top, text="You changed these on two computers before they'd been put together. The later change is what "
                         "counts. This is what the other one said: copy from it what you want to keep.", bg=BG, fg=TEXT_DIM,
                         font=F_UI, anchor="w", justify="left")
        about.grid(row=1, column=0, sticky="ew", pady=(int(2 * s), int(12 * s)))
        about.bind("<Configure>", lambda e: about.config(wraplength=max(80, e.width - 4)))
        self.table = Table(top, [Column("What", 170), Column("", 240, wide=True), Column("Changed on", 140), Column("When", 165)],
                           s, fam, self.copy)
        self.table.grid(row=2, column=0, sticky="nsew")
        self.table.tree.bind("<<TreeviewSelect>>", lambda e: self._show())
        tk.Label(top, text="WHAT IT SAID", bg=BG, fg=MUTED, font=F_SMALL_BOLD).grid(row=3, column=0, sticky="w",
                                                                                    pady=(int(12 * s), int(4 * s)))
        self.text = text_box(top, 5)
        self.text.config(font=(fam, 12), state="disabled")
        self.text.grid(row=4, column=0, sticky="nsew")
        foot = tk.Frame(top, bg=BG)
        foot.grid(row=5, column=0, sticky="ew", pady=(int(12 * s), 0))
        self.copy_btn = FlatButton(foot, "Copy", self.copy, kind="primary", font=F_SMALL, pady=4)
        self.copy_btn.pack(side="left")
        FlatButton(foot, "Forget it", self.forget, font=F_SMALL, pady=4).pack(side="left", padx=(int(8 * s), 0))
        FlatButton(foot, "Forget them all", self.forget_all, font=F_SMALL, pady=4).pack(side="left", padx=(int(8 * s), 0))
        FlatButton(foot, "Close", top.destroy, font=F_SMALL, pady=4).pack(side="right")
        top.bind("<Escape>", lambda e: top.destroy())
        bind_shortcut(top, "<Control-w>", lambda e: top.destroy())
        self.fill()
        place_center(top, int(760 * s), int(560 * s), parent)
        style_window(top)
        bring_forward(top, self.table.tree)

    def fill(self) -> None:
        """List them, the latest first."""
        self.kept = self.app.keeper.step.kept()
        self.table.fill([(KINDS.get(k["kind"], "") + (f", {PARTS[k['field']]}" if k["field"] in PARTS and k["kind"] == "cards"
                                                      else ""),
                          k["name"], k["computer"], f"{datetime.fromtimestamp(k['at']):%d %b %Y, %H:%M}") for k in self.kept])
        self._show()

    def _show(self) -> None:
        at = self.table.chosen()
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        if at is not None and at < len(self.kept):
            self.text.insert("1.0", self.kept[at]["text"])
        self.text.config(state="disabled")

    def copy(self) -> None:
        """Copy what the chosen one said."""
        at = self.table.chosen()
        if at is not None:
            self.top.clipboard_clear()
            self.top.clipboard_append(self.kept[at]["text"])
            self.copy_btn.config(text="Copied")
            self.top.after(1500, lambda: self.copy_btn.winfo_exists() and self.copy_btn.config(text="Copy"))

    def forget(self) -> None:
        """Take the chosen one off the list."""
        at = self.table.chosen()
        if at is not None:
            self._forget([self.kept[at]["id"]])

    def forget_all(self) -> None:
        """Empty the list, after asking."""
        if self.kept and messagebox.askyesno("Changed on two computers", f"Forget all {len(self.kept)} of these? What counts now "
                                             "stays as it is.", parent=self.top):
            self._forget([k["id"] for k in self.kept])

    def _forget(self, ids: list[str]) -> None:
        self.app.keeper.step.dismiss(ids)
        self.fill()
        self.on_change()
        if not self.kept:
            self.top.destroy()
