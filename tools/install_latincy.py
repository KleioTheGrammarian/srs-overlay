"""Install LatinCy, which reads each word of Latin in its sentence.

The same way as OdyCy (install_odycy.py does the work, and says how): an environment of
its own in %LOCALAPPDATA%\\Scriptorium\\latin-venv, on the same private Python 3.12.
LatinCy needs a newer spaCy than OdyCy works with, so they can't share one environment.

    python tools/install_latincy.py
    python tools/install_latincy.py --remove

LatinCy is by Patrick J. Burns (https://github.com/diyclassics/latincy), MIT licence.
This is its middle-sized model: the large one is four times the download and hardly
more accurate.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from install_odycy import Kit, main  # noqa: E402

# The model's wheel at a fixed commit of huggingface.co/latincy/la_core_web_md
MODEL_URL = ("https://huggingface.co/latincy/la_core_web_md/resolve/45c9ac84afecfeb54bc0f6abacbc0aaf9ce1850e/"
             "la_core_web_md-3.9.8-py3-none-any.whl")
MODEL_SHA256 = "73703cddc90b4cc945833ae9824b1edf397c4f4c8ec69dd4e39883fc82a5ae11"
# spaCy and everything it and LatinCy need, at versions that work together on Python 3.12
PACKAGES = """
annotated-doc==0.0.7 annotated-types==0.8.0 anyio==4.16.0 blis==1.3.4 catalogue==2.0.10 certifi==2026.11.20
charset-normalizer==3.5.3 click==8.5.1 cloudpathlib==0.26.0 colorama==0.4.6 confection==1.3.4 cymem==2.0.16
h11==0.16.0 httpcore2==2.18.1 httpx2==2.18.1 idna==3.22 jinja2==3.1.6 la-latincy-lookups==1.0.0
latincy-preprocess==0.5.1 markdown-it-py==4.3.0 markupsafe==3.0.4 mdurl==0.1.2 murmurhash==1.0.16 numpy==2.5.5
packaging==26.4 preshed==3.0.16 pydantic==2.14.4 pydantic-core==2.50.5 pygments==2.21.0 requests==2.34.2
rich==15.0.0 setuptools==84.2.1 shellingham==1.5.4 smart-open==10.0.4 spacy==3.8.21 spacy-legacy==3.0.12
spacy-loggers==1.0.5 srsly==2.5.6 thinc==10.0.0 tqdm==4.70.1 truststore==0.10.5 typer==0.29.3
typing-extensions==4.16.0 typing-inspection==0.4.5 urllib3==2.8.0 wasabi==1.1.3 weasel==1.1.0 wrapt==2.5.2
""".split()
LATINCY = Kit("LatinCy", "Latin", "latin-venv", "la_core_web_md", MODEL_URL, "la_core_web_md-3.9.8-py3-none-any.whl",
              MODEL_SHA256, "73 MB", PACKAGES, "43 MB", "Gallia est omnis divisa in partes tres.",
              {"est": "sum", "partes": "pars"})

if __name__ == "__main__":
    main(LATINCY, __doc__)
