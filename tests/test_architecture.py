"""How the code is put together: docs/architecture.md, held to by the tests.

  - nothing but the app's own start needs a window: the rest must work without Tkinter, as the import
    tool runs it in OdyCy's Python;
  - each folder imports only the folders below it;
  - no two modules import each other.

Run with:  python -m unittest tests.test_architecture -v
"""
import ast
import os
import subprocess
import sys
import unittest

from scriptorium.tools import NAMES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "scriptorium")
# what each folder may import from the others, besides paths.py, upstream.py and itself
MAY_IMPORT = {
    "lang": set(),
    "forms": {"lang", "texts"},
    "core": {"lang", "texts", "forms"},
    "texts": {"lang", "core"},
    "grammar": {"lang", "texts"},
    "speech": {"lang", "texts"},
    "manuscripts": set(),
    "notebook": {"lang", "texts", "forms", "core", "grammar", "production", "speech", "manuscripts",
                 "scripting"},
    "production": {"lang", "grammar"},
    "scripting": {"lang"},
    "importing": {"lang", "texts", "production", "toolrun"},
    "tools": {"lang", "core", "texts", "grammar", "importing", "scripting"},     # (core: for fit_schedule, which reads your cards)
    "jobs": {"lang", "toolrun"},
    "ui": {"lang", "forms", "core", "texts", "grammar", "speech", "manuscripts", "notebook", "production", "importing", "jobs",
           "scripting", "toolrun", "credits", "startup", "version"},
}
STARTS_THE_APP = {"start", "app", "selftest"}                # they may import anything
NEEDS_TKINTER = {"jobs.setup"} | STARTS_THE_APP     # (jobs/setup.py only to know when a window has gone)


def modules() -> dict[str, str]:
    """{"ui.theme": its path}, for every module but the packages' own files"""
    out = {}
    for folder, _, names in os.walk(PACKAGE):
        for n in names:
            if n.endswith(".py") and n != "__init__.py":
                path = os.path.join(folder, n)
                out[os.path.relpath(path, PACKAGE)[:-3].replace(os.sep, ".")] = path
    return out


def imports(path: str, known) -> tuple[set[str], set[str], set[str]]:
    """(every module of ours it imports, those it imports at once, the top names of everything it imports)"""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    every, at_once, names = set(), set(), set()
    later = {n for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.Lambda)) for n in ast.walk(fn)}
    later |= {n for i in tree.body if isinstance(i, ast.If) and "TYPE_CHECKING" in ast.unparse(i.test)
              for n in ast.walk(i)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            names.add(n.module.split(".")[0])
            if n.module.split(".")[0] == "scriptorium":
                base = n.module.removeprefix("scriptorium").strip(".")
                for a in n.names:
                    full = f"{base}.{a.name}".strip(".")
                    found = full if full in known else base
                    every.add(found)
                    if n not in later:
                        at_once.add(found)
    return every, at_once, names


class StructureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = modules()
        cls.imports = {m: imports(p, cls.modules) for m, p in cls.modules.items()}

    def test_each_folder_imports_only_those_below_it(self):
        wrong = []
        for m, (every, _, _) in self.imports.items():
            part = m.split(".")[0]
            if part not in MAY_IMPORT:              # a module at the top: not the windows, unless it starts the app
                wrong += [f"{m} imports {x}" for x in every
                          if x.startswith("ui") and m not in STARTS_THE_APP]
                continue
            wrong += [f"{m} imports {x}" for x in sorted(every)
                      if x and x.split(".")[0] not in MAY_IMPORT[part] | {part, "paths", "upstream"}]
        self.assertEqual(wrong, [])

    def test_only_the_windows_use_tkinter(self):
        wrong = [m for m, (_, _, names) in self.imports.items()
                 if "tkinter" in names and not m.startswith("ui.") and m not in NEEDS_TKINTER]
        self.assertEqual(wrong, [])

    def test_no_circles(self):
        def walk(m, trail):
            if m in trail:
                self.fail("a circle of imports: " + " > ".join(trail[trail.index(m):] + [m]))
            if m not in done:
                for x in sorted(self.imports[m][1] & set(self.modules)):
                    walk(x, trail + [m])
                done.add(m)
        done: set[str] = set()
        for m in self.modules:
            walk(m, [])

    def test_every_tool_is_listed(self):
        here = {m.split(".")[1] for m in self.modules if m.startswith("tools.")}
        self.assertEqual(set(NAMES), here)

    def test_the_rest_works_without_tkinter(self):
        """Everything but the windows, imported by a Python that can't load Tkinter or anything from outside
        its standard library."""
        rest = sorted(f"scriptorium.{m}" for m in self.modules if not m.startswith("ui.") and m not in NEEDS_TKINTER)
        code = ("import sys, importlib\n"
                "for name in ('tkinter', '_tkinter', 'PIL', 'spacy', 'numpy'): sys.modules[name] = None\n"
                "for name in sys.argv[1:]: importlib.import_module(name)\n"
                "print(len(sys.argv) - 1, [m for m in sys.modules if m.startswith('scriptorium.ui')])")
        r = subprocess.run([sys.executable, "-B", "-c", code, *rest], cwd=ROOT, capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), f"{len(rest)} []")


if __name__ == "__main__":
    unittest.main()
