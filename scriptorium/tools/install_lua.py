"""Put Lupa (Lua for Python, github.com/scoder/lupa) in a folder of its own, for the scripts of the notes' graphs, when the app is
run from its sources: Python's own packages are left alone. The installed app has it already.

    python -m scriptorium.tools.install_lua <folder>
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

LUPA = "lupa==2.9"


def main() -> None:
    """Download it with pip, and see that it works."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder")
    folder = os.path.abspath(ap.parse_args().folder)
    os.makedirs(folder, exist_ok=True)
    print(f"Downloading {LUPA}")
    code = subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-deps",
                            "--only-binary", ":all:", "--upgrade", "--target", folder, LUPA])
    if code:
        raise SystemExit("pip couldn't download it.")
    code = subprocess.call([sys.executable, "-c", "import sys; sys.path.append(sys.argv[1]); from lupa import lua54; "
                            "assert lua54.LuaRuntime().eval('6 * 7') == 42", folder])
    if code:
        raise SystemExit("It was downloaded, but it doesn't work with this Python.")
    print("Lua is ready.")


if __name__ == "__main__":
    main()
