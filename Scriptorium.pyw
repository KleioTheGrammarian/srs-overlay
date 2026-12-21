"""Double-click to start Scriptorium (runs without a console window).

This is also the packaged Scriptorium.exe's starting point, and how the app runs its
tools in the background: `--tool <name>.py` runs one of scriptorium/tools (dictionaries,
texts, OdyCy) instead of the app."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if sys.platform == "darwin" and not os.environ.get("SSL_CERT_FILE"):
    # python.org's Python on a Mac doesn't use the Mac's own list of the certificates websites are checked
    # against: the Mac app carries certifi's. (From the sources, python.org's "Install Certificates.command"
    # gives Python one.) Set here, it's there for the tools the app runs too.
    import ssl
    if not ssl.get_default_verify_paths().cafile:
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass
if len(sys.argv) > 2 and sys.argv[1] == "--tool":
    from scriptorium.toolrun import run_tool
    sys.exit(run_tool(sys.argv[2], sys.argv[3:]))
from scriptorium.app import main  # noqa: E402

main()
