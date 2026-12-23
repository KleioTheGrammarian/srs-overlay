"""Double-click to start Scriptorium (runs without a console window).

This is also the packaged Scriptorium.exe's starting point, and how the app runs its
tools in the background: `--tool <name>.py` runs one of scriptorium/tools (dictionaries,
texts, OdyCy) instead of the app."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if sys.platform != "win32" and not os.environ.get("SSL_CERT_FILE"):
    # The certificates websites are checked against, where Python finds no file of them: on a Mac certifi's
    # (python.org's Python doesn't use the Mac's own; from the sources, its "Install Certificates.command" gives
    # it one), on Linux the system's own file, or certifi's (paths.certificates_file). Set here, it's there for
    # the tools the app runs too.
    import ssl

    from scriptorium.paths import certificates_file
    chosen = certificates_file(sys.platform, ssl.get_default_verify_paths().cafile)
    if chosen:
        os.environ["SSL_CERT_FILE"] = chosen
if len(sys.argv) > 2 and sys.argv[1] == "--tool":
    from scriptorium.toolrun import run_tool
    sys.exit(run_tool(sys.argv[2], sys.argv[3:]))
from scriptorium.start import main  # noqa: E402

main()
