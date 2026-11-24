"""The tests of Hub Core's Open WebUI Python files (template/hub/<open-webui>/): the doc router filter and
the doc check. They run on Python 3.12, Open WebUI v0.13.3's, with requirements.txt here:

    python -m pip install -r tests/open-webui/requirements.txt
    python -m pytest tests/open-webui
"""

import importlib.util
import sys
from pathlib import Path

# The template folder's name holds Copier's braces and spaces; a glob finds it without quoting it.
HUB = next((Path(__file__).resolve().parents[2] / "template" / "hub").glob("*open-webui*"))


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


load("doc_router", HUB / "filters" / "doc_router.py")
