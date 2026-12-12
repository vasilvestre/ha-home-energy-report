"""Load the integration package without executing its Home Assistant imports."""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _stub(name: str, path: Path) -> None:
    if name in sys.modules:
        return
    module = types.ModuleType(name)
    module.__path__ = [str(path)]
    sys.modules[name] = module


_stub("custom_components", ROOT / "custom_components")
_stub(
    "custom_components.home_energy_report",
    ROOT / "custom_components" / "home_energy_report",
)
