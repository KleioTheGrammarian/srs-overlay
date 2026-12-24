"""Nodes of how you're getting on, and what to do next: your week, an exercise to write, something to have read by a day, and
what to read next. And of a letter, for those who are just beginning."""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta

from scriptorium.core.look_back import DAYS, finished_between, look_back, week
from scriptorium.core.reading import duration
from scriptorium.core.scheduler import DAY
from scriptorium.lang.languages import LANG_NAMES, LANGUAGES, lang_of
from scriptorium.notebook.markdown import BOLD, ITALIC, Block, Link
from scriptorium.notebook.nodes.base import (REST, Chart, Offer, Option, Shown, Source, Things, bold, head, number, para,
                                             run, short,
                                             text)
from scriptorium.notebook.nodes.texts import matching
from scriptorium.production import exercises
from scriptorium.speech.letters import ALPHABETS
from scriptorium.texts import recommend, sentences
from scriptorium.texts.finished import percent

MONTHS = "january february march april may june july august september october november december".split()
WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
SPANS = {"day": 1, "week": 7, "month": 30, "year": 365}


def day_said(d: date) -> str:
    """A day in words: 1 March, or 1 March 2028 if that's not within a year."""
    return f"{d.day} {d:%B}" + (f" {d.year}" if abs((d - date.today()).days) > 300 else "")


# ---------------------------------------------------------------- a letter

class LetterNode(Source):
    """A letter, or a mark, and how it was said."""
    kind, name = "letter", "Letter"
    about = "How to write and say it"
    known_as = "alphabet"
    what = "Which letter, or which mark?"
    size = (260.0, 200.0)

    @staticmethod
    def of(lang: str, key: str) -> dict:
        """What a node says that is of this letter (speech/letters.py)."""
        return {"kind": "letter", "lang": lang, "key": key}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        lang, key = text(of, "lang"), text(of, "key")
        its = next((x for x in ALPHABETS[lang].letters() if x.key == key), None) if lang in ALPHABETS else None
        if its is None:
            return None
        blocks = [head(its.shown, 1), para(bold(its.name), run(f"  [{its.ipa}]" if its.ipa else "", look="muted")),
                  para(its.like)]
        blocks += [para(run(its.more, look="dim"))] if its.more else []
        blocks += [para(run(f"{ALPHABETS[lang].often}: ", look="muted"), run(its.often, look="dim"))] if its.often else []
        if its.example:
            blocks.append(para(run("As in ", look="muted"), run(its.example), run(f"  {its.meaning}", look="dim")))
        return Shown("", blocks, opens=("letter", lang, key))

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want, out = text.casefold().split(), []
        for lang in things.app.store.languages():
            for x in ALPHABETS[lang].letters() if lang in ALPHABETS else ():
                if all(w in f"{x.shown} {x.name} {LANG_NAMES[lang]}".casefold() for w in want):
                    out.append(Offer(self.of(lang, x.key), f"{x.shown}  {x.name}",
                                     f"{LANG_NAMES[lang]} · {short(x.like, 80)}"))
        return out[:most]


# ---------------------------------------------------------------- your week

class WeekNode(Source):
    """A look back at the last seven days, or at a week that stays that one."""
    kind, name = "week", "Week summary"
    about = "What you learned and read"
    known_as = "your week review"
    what = "Which week?"
    size = (340.0, 320.0)
    WORDS, SLIPS = 14, 6                                # that are listed

    @staticmethod
    def of(since: float | None = None) -> dict:
        """What a node says that is of the last seven days; or of those from this time on."""
        return {"kind": "week", **({"since": int(since)} if since is not None else {})}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        app, now = things.app, time.time()
        since, until = week(now)
        if "since" in of:
            since = float(number(of, "since", 0, 10 ** 11))
            until = since + DAYS * DAY
        app.vocab.refresh()
        its = look_back(app.store, since, until, app.vocab.unit_of)
        first, last = datetime.fromtimestamp(since + DAY / 4), datetime.fromtimestamp(until - DAY / 2)
        dates = f"{day_said(first.date())} to {day_said(last.date())}"
        n, slips = len(its.learned), len(its.slipped)
        blocks = [para(run(dates, look="muted")),
                  para(bold(f"{n} word{'s' * (n != 1)} learned"),
                       run(f"  in {its.answered:,} answer{'s' * (its.answered != 1)}",
                                                                                  look="dim"))]
        if its.learned:
            fronts = [short(front, 24) for _, front, _ in its.learned]
            blocks.append(para(run(", ".join(fronts[:self.WORDS]) + (f" and {n - self.WORDS} more" if n > self.WORDS else "")),
                               gap=False))
        blocks.append(para(bold(f"{slips} card{'s' * (slips != 1)} slipped")))
        blocks += [para(run(short(x.front, 24)), run(f"  {short(x.back, 50)}", look="dim"), gap=False)
                   for x in its.slipped[:self.SLIPS]]
        read = f"{its.read.words:,} words read" if its.read.words else "Nothing in the reading log"
        blocks.append(para(bold(read), run(f"  in {duration(its.read.seconds)}" if its.read.seconds else "", look="dim")))
        blocks += [para(run(title), run(f"  {day.words:,} words", look="dim"), gap=False) for title, day in its.texts[:5]]
        done = finished_between(app.library, app.finished, since, until)
        if done:
            blocks.append(para(bold("Finished: "), run(", ".join(done))))
        return Shown("Your week", blocks, opens=("stats", "week"))

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        now = time.time()
        out = [Option("The last seven days, always", self.of(), "since" not in of, "Which week")]
        for back in range(5):
            since, _ = week(now, back)
            its = self.of(since)
            out.append(Option(f"The week from {day_said(datetime.fromtimestamp(since + DAY / 4).date())}", its, of == its,
                              "Which week"))
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        out = [Offer(self.of(), "The last seven days", "It’s always the week up to today")]
        for back in range(1, 9):
            since, _ = week(time.time(), back)
            out.append(Offer(self.of(since), f"The week from {day_said(datetime.fromtimestamp(since + DAY / 4).date())}",
                             "It stays that week"))
        return [o for o in out if all(w in o.name.casefold() for w in text.casefold().split())][:most]


# ---------------------------------------------------------------- an exercise

class ExerciseNode(Source):
    """An exercise to write in Greek or Latin, with your answer, and beside that the answer given."""
    kind, name = "exercise", "Exercise"
    about = "Write the answer on the graph"
    known_as = "writing exercise practice"
    what = "Which one? A word of it, or: simple, fuller, harder"
    size = (400.0, 200.0)
    writes = "answer"

    @staticmethod
    def of(lang: str, its_id: str) -> dict:
        """What a node says that is of this one."""
        return {"kind": "exercise", "lang": lang, "id": its_id}

    @staticmethod
    def _get(of: dict) -> tuple[str, exercises.Exercise | None]:
        lang, its_id = text(of, "lang"), text(of, "id")
        return lang, next((x for x in exercises.exercises(lang) if x.id == its_id), None) if lang in LANGUAGES else None

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        (lang, x), answer = self._get(of), text(of, "answer", "").strip()
        if x is None:
            return None
        blocks = [para(run(x.task))]
        blocks += [para(bold(x.given))] if x.given else []
        blocks += [para(run("With: ", look="muted"), run(x.words))] if x.words else []
        if answer:
            blocks += [Block("rule", 0), *(para(line, gap=not n) for n, line in enumerate(answer.split("\n")))]
            blocks += self._said(things, x, lang, answer)
        elif of.get("told") is True:
            blocks += [para(run("The answer", look="muted")), *(para(a, gap=False) for a in x.answers)]
        else:
            blocks.append(para(run("Double-click here to write your answer.", ITALIC, "muted")))
        return Shown(f"{exercises.KINDS[x.kind]} · {exercises.LEVELS[x.level]}", blocks, opens=("section", lang, x.ref))

    @staticmethod
    def _said(things: Things, x: exercises.Exercise, lang: str, answer: str) -> list[Block]:
        """What there is to say of an answer: which of those given it is, or where it's different from the nearest."""
        found = exercises.compare(answer, x, lang)
        if found.same:
            out = [para(bold("The same words, in another order." if found.moved else "That’s it."))]
            out += [para(run("Only look at the accents of ", look="dim"), run(mine), run(": here it’s ", look="dim"), run(its),
                         gap=False) for mine, its in found.accents]
            others = [a for n, a in enumerate(x.answers) if n != found.n or found.moved]
            return out + ([para(run("Also: ", look="muted"), run(" / ".join(others)))] if others else [])
        its, at, runs, back = x.answers[found.n], 0, [], things.paint.get("yellow", "")
        for a, b in found.missing:
            runs += [run(its[at:a]), run(its[a:b], back=back)]
            at = b
        return [para(run("An answer. In colour is what yours doesn’t have, which needn’t be wrong.", look="muted")),
                para(*runs, run(its[at:]), gap=False)]

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        lang, x = self._get(of)
        if x is None:
            return []
        out = [] if text(of, "answer", "").strip() else [Option("Show the answer", {**of, "told": of.get("told") is not True},
                                                                of.get("told") is True)]
        if text(of, "answer", "").strip():
            out.append(Option("Begin again", self.of(lang, x.id)))
        after = exercises.choose(exercises.exercises(lang), {x.kind}, x.level, set(), x.id)
        return out + ([Option("Another like it", self.of(lang, after.id))] if after is not None and after.id != x.id else [])

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        want, out = text.casefold().split(), []
        for lang in things.app.store.languages():
            for x in exercises.exercises(lang):
                about = f"{LANG_NAMES[lang]} · {exercises.KINDS[x.kind]} · {exercises.LEVELS[x.level]}"
                if all(w in f"{x.task} {x.given} {x.words} {about}".casefold() for w in want):
                    out.append(Offer(self.of(lang, x.id), short(f"{x.task} {x.given}", 80), about))
        return out[:most]


# ---------------------------------------------------------------- a goal

def by_when(typed: str, today: date) -> tuple[str, date | None]:
    """What's to be read, and by what day, from "Iliad 1 by 1 March", "Iliad 1 in 3 weeks", "Iliad 1 by 2027-03-01"."""
    m = re.search(r"\s+in\s+(\d{1,3}|an?|one|two|three|four|five|six)\s+(day|week|month|year)s?\s*$", typed, re.IGNORECASE)
    if m:
        n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}.get(m[1].lower()) or int(m[1])
        return typed[:m.start()].strip(), today + timedelta(days=n * SPANS[m[2].lower()])
    m = re.search(r"\s+by\s+(?:the\s+end\s+of\s+)?(\S.*?)\s*$", typed, re.IGNORECASE)
    if not m:
        return typed.strip(), None
    rest, said = typed[:m.start()].strip(), m[1].lower().replace(",", " ")
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", said)
    try:
        if iso:
            return rest, date(int(iso[1]), int(iso[2]), int(iso[3]))
        words = said.split()
        days = [k for k, name in enumerate(WEEKDAYS) if len(words) == 1 and len(said) >= 3 and name.startswith(said)]
        if days:
            return rest, today + timedelta(days=(days[0] - today.weekday() - 1) % 7 + 1)
        month = next(k for w in words for k, name in enumerate(MONTHS,
                                                               1) if len(w.strip(".")) >= 3 and name.startswith(w.strip(".")))
        numbers = [int(n) for w in words if (n := re.sub(r"(st|nd|rd|th)$", "", w)).isdigit()]
        year = next((n for n in numbers if 1900 <= n <= 2300), 0)
        day = next((n for n in numbers if n != year), 0)
        # (only a month: its end, if that's what was said, and otherwise its first day)
        last = "end of" in m.group().lower()
        for y in (year,) if year else (today.year, today.year + 1):
            its = date(y, month, day or 1)
            if last and not day:
                its = (date(y + month // 12, month % 12 + 1, 1)) - timedelta(days=1)
            if its > today or year:
                return rest, its
    except (ValueError, StopIteration):
        pass
    return rest, None


class GoalNode(Source):
    """A text, or a book of one, that you want to have read by a day: how far you are, and how much a day it takes."""
    kind, name = "goal", "Reading goal"
    about = "What to finish, and by when"
    known_as = "goal target"
    what = "What, and by when? For example Iliad 1 by 1 March"
    size = (330.0, 190.0)
    LATELY = 14                                         # days that your pace is measured by

    @staticmethod
    def of(urn: str, part: str = "", by: date | None = None) -> dict:
        """What a node says that is of this one."""
        return {"kind": "goal", "urn": urn, "since": date.today().isoformat(), **({"part": part} if part else {}),
                **({"by": by.isoformat()} if by is not None else {})}

    @staticmethod
    def _progress(things: Things, urn: str, part: str) -> tuple[float, int, int]:
        """(how much of it is read, from 0 to 1; how many words it has; how many of them you've read in the last weeks)"""
        app = things.app
        lib, whole = app.library, things.work(urn).get("n_tokens") or 0
        sizes, words = lib.sizes(urn), whole
        done = app.finished.share(lib, urn)
        if part:
            a, b = lib.part_spans(urn)[part]
            done = app.finished.shares(lib, urn, [(a, b)])[0]
            words = round(whole * sum(sizes[a:b + 1]) / max(1, sum(sizes)))
        pages: dict[str, int] = {}                      # (a page that's been read again is still one page)
        lately, since = 0, time.time() - GoalNode.LATELY * DAY
        for r in app.reading.lines():
            if r.urn == urn and (not part or r.place.split(".")[0].split("–")[0] == part):
                pages[r.place] = max(pages.get(r.place, 0), r.words)
                lately += r.words if r.at >= since else 0
        return max(done, min(1.0, sum(pages.values()) / words if words else 0.0)), words, lately

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        urn, part = text(of, "urn"), text(of, "part", "")
        work, by = things.work(urn), date.fromisoformat(of["by"]) if of.get("by") else None
        if work is None or part and part not in things.app.library.part_spans(urn):
            return None
        done, words, lately = self._progress(things, urn, part)
        what, today = things.called(work) + (f" {part}" if part else ""), date.today()
        left, said = round(words * (1 - done)), []
        if done >= 1:
            said.append(para(bold("You’ve read it."), run(f"  {words:,} words", look="dim")))
        else:
            said.append(para(bold(f"{percent(done)} read" if done else "Not begun"), run(f"  about {left:,} words to go",
                                                                                         look="dim")))
            days, pace = (by - today).days if by is not None else 0, lately / self.LATELY
            if by is not None and days > 0:
                said.append(para(run(f"{days} day{'s' * (days != 1)} left: about {-(-left // days):,} words a day"),
                                 gap=False))
            elif by is not None:
                said.append(para(run(f"The day was {day_said(by)}." if days else "Today’s the day."), gap=False))
            if pace >= 1:
                end = today + timedelta(days=min(36500, round(left / pace)))
                said.append(para(run(f"You’ve read {pace:,.0f} a day of it lately. At that pace you’d be done by "
                                     f"{day_said(end)}.",
                                     look="dim")))
        bars = (("", done, things.level_color(4), f"{percent(done)} read"), ("", 1 - done, REST, ""))
        return Shown(f"{what}, by {day_said(by)}" if by is not None else what, said, chart=Chart(bars, True),
                     opens=("text", urn))

    def options(self, things: Things, of: dict) -> list[Option]:
        """See Source."""
        by = date.fromisoformat(of["by"]) if of.get("by") else None
        base = max(by or date.today(), date.today())
        out = [Option(name, {**of, "by": (base + timedelta(days=n)).isoformat()}, under="By when") for name, n in
               (("A week later" if by else "In a week", 7), ("A month later" if by else "In a month", 30))]
        if by is not None:
            out += [Option("A week earlier", {**of, "by": max(date.today() + timedelta(days=1),
                                                              by - timedelta(days=7)).isoformat()},
                           under="By when"),
                    Option("No day", {k: v for k, v in of.items() if k != "by"}, under="By when")]
        return out

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        what, by = by_when(text, date.today())
        words, part = what.split(), ""
        if len(words) > 1 and words[-1].isdigit():
            part = words.pop()
        out = []
        for w in matching(things, " ".join(words)):
            if part and part not in things.app.library.parts(w["urn"]):
                continue
            name = things.called(w) + (f" {part}" if part else "")
            whens = [by] if by is not None else [date.today() + timedelta(days=30), date.today() + timedelta(days=91), None]
            out += [Offer(self.of(w["urn"], part, d), name,
                          f"By {day_said(d)}" if d is not None else "With no day to be done by")
                    for d in whens]
        return out[:most]


# ---------------------------------------------------------------- what to read next

class NextNode(Source):
    """What to read next, by the words you know: the first of the Library's Recommended tab."""
    kind, name = "next", "Read next"
    about = "Texts you're ready for"
    known_as = "what to read next recommend"
    what = "In which language?"
    size = (400.0, 300.0)
    waits = "Looking at the texts…"

    @staticmethod
    def of(lang: str) -> dict:
        """What a node says that is of a language."""
        return {"kind": "next", "lang": lang}

    def shown(self, things: Things, of: dict) -> Shown | None:
        """See Source."""
        lang, app = text(of, "lang"), things.app
        if lang not in LANGUAGES:
            return None
        app.vocab.refresh()
        known = sum(level >= 2 and lang_of(u[2:]) == lang for u, level in app.vocab.levels.items())
        title, opens = f"What to read next in {LANG_NAMES[lang]}", ("recommended", lang)
        if known < recommend.START:
            return Shown(title,
                         [para(f"Texts are recommended once you know {recommend.START} words. You know {known} so far."),
                                 para(run("The commonest words help most.", look="dim"), gap=False)], opens=opens)

        def begin():
            lib, done = app.library, app.finished
            works = lib.works()
            sizes = {w["urn"]: len(lib.sizes(w["urn"])) for w in works if w["urn"] in done.texts()}
            finished = {u: done.spans(u, sizes.get(u, 1)) for u in done.texts()}
            vocab, read, path = sentences.snapshot(app.vocab), done.texts() | app.reading.texts(), lib.path
            hidden = app.store.setting("recommend_hidden").split()
            return lambda stop: recommend.choose(recommend.look(lang, vocab, recommend.Mine(path), works, finished, read),
                                                 hidden)
        # (it's worked out once a day, or when you've learned a good many words)
        its = things.helpers.later(("next", lang), (app.library.stamp, int(time.time() // DAY), known // 25), begin)
        blocks = []
        for name, texts in (("Now", its.now), ("With a few more words", its.few), ("As a stretch", its.stretch),
                            ("Nearest to what you know", its.nearest)):
            if texts:
                blocks.append(para(run(name, BOLD, "muted")))
                for t in texts[:3]:
                    called = ", ".join(x for x in (t.author, t.title) if x) + (f" {t.part}" if t.part else "")
                    more = f", {t.more} words from {t.goal}%" if t.more else ""
                    blocks.append(para(run(called, link=Link("text", t.urn, f"{t.part}.1" if t.part else "")) if t.mine else
                                       run(called), run(f"  {t.known.pct:.0f}% known{more}", look="dim"), gap=False))
        return Shown(title, blocks or [para("There’s nothing to choose from yet.")], opens=opens)

    def offers(self, things: Things, text: str, most: int = 60) -> list[Offer]:
        """See Source."""
        return [Offer(self.of(x), LANG_NAMES[x], "By the words you know in it") for x in things.app.store.languages()
                if x in LANGUAGES and LANG_NAMES[x].casefold().startswith(text.strip().casefold())]


SOURCES = [WeekNode(), GoalNode(), NextNode(), ExerciseNode()]
LETTER = LetterNode()
