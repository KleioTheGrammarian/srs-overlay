"""Double-click to start Scriptorium (runs without a console window).

This is also the packaged Scriptorium.exe's starting point, and how the app runs its
tools in the background: `--tool <name>.py` runs one of scriptorium/tools (dictionaries,
texts, OdyCy) instead of the app."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if len(sys.argv) > 2 and sys.argv[1] == "--tool":
    from scriptorium.toolrun import run_tool
    sys.exit(run_tool(sys.argv[2], sys.argv[3:]))
from scriptorium.app import main  # noqa: E402

main()
