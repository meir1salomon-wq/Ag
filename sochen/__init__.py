"""סוכן קולי בעברית למכירות, שירות ושימור לקוחות. רץ כולו על המחשב המקומי."""

__version__ = "1.2.0"

import os as _os

from .cores import CALM as _CALM

for _k, _v in _CALM.items():                                  # לפני שספריות החישוב נטענות
    _os.environ.setdefault(_k, _v)

if _os.name == "nt":                                         # ספריות ההפעלה של מיקרוסופט מגיעות עם ההתקנה, ולא תמיד קיימות ב-Windows
    import sys as _sys
    from pathlib import Path as _Path
    for _folder in {_Path(_sys.prefix), _Path(_sys.prefix) / "Scripts", _Path(_sys.executable).parent}:
        if _folder.is_dir():
            _os.add_dll_directory(str(_folder.resolve()))
