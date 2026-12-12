"""Running a tool inside the packaged program: `Scriptorium.exe --tool build_lexicon.py [args]`.

The packaged program has no Python to run tools/*.py with, but it carries the tools
themselves: this runs one as if it were the script, and returns its exit code. The app
starts it in the background (library_page.tool_command) and reads what it prints.
"""
from __future__ import annotations

import io
import os
import runpy
import sys
import traceback

TOOLS = ("build_lexicon.py", "build_latin.py", "build_library.py", "build_grammar.py", "install_odycy.py",
         "install_latincy.py")


def _output() -> None:
    """A program without a console has no sys.stdout; the app gives it a pipe to print
    to, so print there (as UTF-8, a line at a time, as the app reads it)."""
    for name, handle in (("stdout", -11), ("stderr", -12)):
        stream = getattr(sys, name)
        if stream is None:
            import ctypes
            import msvcrt
            h = ctypes.windll.kernel32.GetStdHandle(handle)
            if not h or h == ctypes.c_void_p(-1).value:
                continue
            try:
                fd = msvcrt.open_osfhandle(h, os.O_WRONLY)
            except OSError:
                continue
            stream = io.TextIOWrapper(io.FileIO(fd, "w", closefd=False), encoding="utf-8",
                                      errors="replace", line_buffering=True)
            setattr(sys, name, stream)
        else:
            try:
                stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
            except (AttributeError, ValueError):
                pass


def run_tool(script: str, args: list[str]) -> int:
    _output()
    if script not in TOOLS:
        print(f"There's no tool called {script}. The tools: {', '.join(TOOLS)}", file=sys.stderr)
        return 2
    sys.argv = [script, *args]
    try:
        runpy.run_module(script[:-3], run_name="__main__", alter_sys=True)
    except SystemExit as e:
        if e.code is None or isinstance(e.code, int):
            return e.code or 0
        print(e.code, file=sys.stderr)              # raise SystemExit("message"): say it, exit 1
        return 1
    except BaseException:  # noqa: BLE001  (a window-less program would show it in a box)
        traceback.print_exc()
        return 1
    finally:
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except (AttributeError, ValueError, OSError):
                pass
    return 0
