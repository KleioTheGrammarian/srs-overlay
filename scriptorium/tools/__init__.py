"""The programs the app runs in the background: building the dictionaries, importing texts, installing
models. From a terminal, in the project's folder:  python -m scriptorium.tools.build_library --help"""

# the ones Scriptorium.pyw --tool runs (jobs/tools.py, toolrun.py)
NAMES = ("build_lexicon", "build_latin", "build_library", "build_grammar", "install_odycy", "install_latincy",
         "read_sentences", "fit_schedule", "run_scripts", "install_lua")
