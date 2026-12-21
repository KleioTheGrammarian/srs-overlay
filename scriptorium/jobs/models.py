"""The models that read a language in its sentences (OdyCy, LatinCy): are they installed, and do they load?"""
from __future__ import annotations

import os
import subprocess
import threading

from scriptorium.lang.languages import LANGUAGES, lang_of_urn
from scriptorium.paths import venv_python


def nlp_python(lang: str = "grc") -> str | None:
    """The Python with a language's model installed, if there is one."""
    p = venv_python(LANGUAGES[lang].model.venv())
    return p if os.path.exists(p) else None


def model_ok(app, lang: str) -> bool | None:
    """Whether a language's model loads; None when that hasn't been tried yet."""
    return app.model_ok.get(lang)


def can_read_again(app, work: dict) -> bool:
    """Whether a text of the library (Library.works) can be read again without harm. One that its language's model
    read would get worse headwords if the model doesn't load now."""
    lang = lang_of_urn(work["urn"])
    return bool(model_ok(app, lang)) or work["engine"] != LANGUAGES[lang].model.engine


def check_model(app, lang: str, done):
    """Find out (once, in the background) whether a language's model can be loaded."""
    if model_ok(app, lang) is not None:
        done(model_ok(app, lang))
        return
    py = nlp_python(lang)
    if not py:
        app.model_ok[lang] = False
        done(False)
        return
    asking = app.__dict__.setdefault("_checking_models", {})
    if lang in asking:                      # another page has just asked
        asking[lang].append(done)
        return
    asking[lang] = [done]

    def finished(ok):
        for fn in asking.pop(lang, ()):
            fn(ok)

    def run():
        try:
            r = subprocess.run([py, "-c", f"import spacy, {LANGUAGES[lang].model.packages[0]}"], capture_output=True,
                               timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ok = r.returncode == 0
        except Exception:  # noqa: BLE001
            ok = False
        app.model_ok[lang] = ok
        app.root.after(0, lambda: finished(ok))

    threading.Thread(target=run, daemon=True).start()


def check_models(app, done):
    """check_model for each language you study; done(whether they all load)."""
    langs = app.store.languages()
    left = list(langs)

    def one(lang):
        left.remove(lang)
        if not left:
            done(all(model_ok(app, x) for x in langs))

    for lang in langs:
        check_model(app, lang, lambda _, lang=lang: one(lang))
