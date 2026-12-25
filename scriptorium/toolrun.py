"""Running one of the tools: `Scriptorium.pyw --tool build_lexicon.py [args]`.

The packaged program has no Python to run scriptorium/tools with, but it carries the tools
themselves, and Scriptorium.exe --tool runs them the same way: as if each were the script,
returning its exit code. The app starts them in the background (jobs/tools.py) and reads
what they print.
"""
from __future__ import annotations

import io
import os
import runpy
import sys
import traceback

from scriptorium import paths
from scriptorium.tools import NAMES

TOOLS = tuple(f"{name}.py" for name in NAMES)


def _output() -> None:
    """A program without a console has no sys.stdout; the app gives it a pipe to print
    to, so print there (as UTF-8, a line at a time, as the app reads it)."""
    for name, handle, number in (("stdout", -11, 1), ("stderr", -12, 2)):
        stream = getattr(sys, name)
        if stream is None:
            if os.name == "nt":                 # Windows: the pipe is a handle, made into a file number
                import ctypes
                import msvcrt
                h = ctypes.windll.kernel32.GetStdHandle(handle)
                if not h or h == ctypes.c_void_p(-1).value:
                    continue
                try:
                    fd = msvcrt.open_osfhandle(h, os.O_WRONLY)
                except OSError:
                    continue
            else:                               # a Mac: it's file number 1 or 2 already
                fd = number
            try:
                stream = io.TextIOWrapper(io.FileIO(fd, "w", closefd=False), encoding="utf-8",
                                          errors="replace", line_buffering=True)
            except OSError:                     # (nothing there to print to)
                continue
            setattr(sys, name, stream)
        else:
            try:
                stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
            except (AttributeError, ValueError):
                pass


def _input() -> None:
    """The same for what the app writes to a tool: a program without a console has no sys.stdin."""
    if sys.stdin is not None:
        try:
            sys.stdin.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        return
    fd = 0
    if os.name == "nt":
        import ctypes
        import msvcrt
        h = ctypes.windll.kernel32.GetStdHandle(-10)
        if not h or h == ctypes.c_void_p(-1).value:
            return
        try:
            fd = msvcrt.open_osfhandle(h, os.O_RDONLY)
        except OSError:
            return
    try:
        sys.stdin = io.TextIOWrapper(io.FileIO(fd, "r", closefd=False), encoding="utf-8")
    except OSError:                                     # (nothing there to read)
        pass


def run_tool(script: str, args: list[str]) -> int:
    """Run one of the tools in this process, as if it had been started from a terminal with these arguments,
    and return its exit code."""
    _output()
    _input()
    if script not in TOOLS:
        print(f"There's no tool called {script}. The tools: {', '.join(TOOLS)}", file=sys.stderr)
        return 2
    sys.argv = [script, *args]
    try:
        runpy.run_module(f"scriptorium.tools.{script[:-3]}", run_name="__main__", alter_sys=True)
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


def plain_python() -> str:
    """python.exe, when the app itself runs under pythonw.exe (on a Mac, the Python the app runs on)."""
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "python.exe")
    return cand if os.path.exists(cand) else exe


def tool_command(script: str, args: list[str], python: str | None = None) -> list[str]:
    """How one of the tools is run in the background: by Scriptorium.pyw --tool, with
    Python, or by the packaged Scriptorium.exe itself. Another Python
    (OdyCy's, LatinCy's) runs the copy of the code that the packaged program carries."""
    if python is None and paths.FROZEN:
        return [sys.executable, "--tool", script, *args]
    return [python or plain_python(), "-u", os.path.join(paths.CODE_DIR, "Scriptorium.pyw"), "--tool", script, *args]
