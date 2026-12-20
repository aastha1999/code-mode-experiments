"""Make `common` and this directory importable when pytest starts at the repo root."""

import sys
from pathlib import Path

_SIM = Path(__file__).resolve().parent
_REPO = _SIM.parent
for entry in (str(_REPO), str(_SIM)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
