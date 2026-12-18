"""Optional, volunteer-supplied NLLB language-name mappings.

Add a language to the web service without editing any source file: drop a JSON
object into ``api/languages.extra.json`` (or point the ``EXTRA_LANGUAGES``
environment variable at another file) mapping NLLB codes to the display name
that is written into the translation prompt::

    {"bod_Tibt": "藏语", "mon_Cyrl": "Mongolian", "uig_Arab": "维吾尔语"}

The mapping is merged over the built-in tables in ``hymt.py`` / ``hymt3.py``,
so an entry here can also override a built-in name. Unknown / malformed files
are ignored on purpose — a bad community file must never break the service.
"""
from __future__ import annotations

import json
import os
from typing import Dict

_DEFAULT = os.path.join(os.path.dirname(__file__), "languages.extra.json")


def load_extra_languages() -> Dict[str, str]:
    """Return {nllb_code: display_name} from the optional extra-languages file."""
    path = os.environ.get("EXTRA_LANGUAGES", _DEFAULT)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items()}
