"""Bridge helper to import the standalone `matching-engine` package cleanly."""

from __future__ import annotations

import sys
from pathlib import Path

_ENGINE_DIR = str(Path(__file__).resolve().parents[3] / "matching-engine")
if _ENGINE_DIR not in sys.path:
    # Append rather than prepend so `backend/tests` is never shadowed by `matching-engine/tests`.
    sys.path.append(_ENGINE_DIR)
