"""Double-click to start Scriptorium (runs without a console window).

This is also the packaged Scriptorium.exe's starting point, where `--tool <name>.py`
runs one of the tools (dictionaries, texts, OdyCy) instead of the app."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if len(sys.argv) > 2 and sys.argv[1] == "--tool":
    from toolrun import run_tool
    sys.exit(run_tool(sys.argv[2], sys.argv[3:]))
from app import main  # noqa: E402

main()
