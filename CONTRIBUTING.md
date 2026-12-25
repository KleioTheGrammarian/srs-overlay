# Contributing

## Getting it running

You need Windows and Python 3.10 or later. There's nothing to install:

    git clone https://github.com/KleioTheGrammarian/language-scriptorium.git
    cd language-scriptorium
    python Scriptorium.pyw

Your own cards and texts go in `data/`, which git leaves out. To try a change without touching them, use
another folder (PowerShell):

    $env:SCRIPTORIUM_DATA = "$env:TEMP\scriptorium-try"
    python Scriptorium.pyw

Only one copy runs at a time, so quit the one in the tray first. A copy run from the sources shows error
messages in the terminal, and keeps them in `error.log` in its data folder.

`pip install pillow lupa` is optional. Pillow shows the manuscripts whose libraries send only JPEG. Lupa runs the scripts on
the Notes page's Scripting tab, which otherwise asks to download it. The tests that need them are skipped without them.

## Finding your way

[Architecture](docs/architecture.md) says what's in each folder and has a table of where to look for what.
Each file starts with what it's for.

The code reference has a page for every file, with its classes, functions and source, and a search box. It's
made from the code, so it isn't in the repository. To build it and open it:

    python -m pip install pdoc==16.*
    python -m maintenance.build_docs
    start docs/api/index.html

It shows the docstrings as they are in the code, so to improve a page, change the docstring and build again.
Every public class and function has one: please give yours one too, saying what its name doesn't.

## Testing a change

    python -m unittest                          all of them, which can take well over half an hour
    python -m tests.part 1 6                    the first of six parts; run a few at once to be done sooner
    python -m unittest tests.test_scheduler -v  one file

They need no downloads, no models and no network. They make what they need in temporary folders, and never
touch your data, the registry or your keyboard layout; please keep it that way. A few open a small,
nearly see-through window. GitHub runs them on every push and pull request, on Python 3.12 and 3.14,
and starts the app once on empty folders (`scriptorium/selftest.py`).

With a bug fix, add a test that fails without it. For a change to a window, say in the pull request what you
clicked to try it, with a picture if it looks different.

## House style

- **The standard library only.** The app installs with a double-click and runs from its sources with no pip.
- **Python 3.10 has to run it**, and 3.12 the import tool.
- Lines up to 120 characters. Names that say what a thing is; a comment only for what the code can't say.
- **Nothing outside `ui/` imports a window**: the tests check this and the rest of the
  [three rules](docs/architecture.md#three-rules).
- What the app says is plain, short and in the second person ("your cards"), with no exclamation marks.
- Cards and settings can't be made again. A change to `cards.db` or `library.db` has to open older files
  (see [The databases](docs/architecture.md#the-databases)).

## Texts, dictionaries and models

Say who made anything new and under which license in `scriptorium/credits.py`, then run
`python -m scriptorium.credits` to bring CREDITS.md up to date. Scriptorium isn't sold, and some of what it
downloads is for non-commercial use only.

Nothing from the network belongs in the repository, except what's in `resources/`.

## Good places to start

- **Corrections**: a wrong headword, level, scansion or grammar link. The tables are easy to change, and
  [Architecture](docs/architecture.md#where-to-look-for) says where they are.
- **Manuscripts** for texts that have none: the [list's README](resources/manuscripts/README.md) has the
  format.
- **Another language**: [Adding a language](docs/adding-a-language.md).

By contributing you agree that your work is shared under the project's [license](LICENSE), the GNU GPL,
version 3 or later.
