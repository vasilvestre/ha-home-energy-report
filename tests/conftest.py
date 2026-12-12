"""Test configuration for the integration."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

try:
    import homeassistant  # noqa: F401
except ModuleNotFoundError:
    # Keep the aggregation tests runnable without the full Home Assistant test
    # stack. The functional tests skip themselves in that environment.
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
else:
    try:
        import pytest_homeassistant_custom_component  # noqa: F401
    except ModuleNotFoundError:
        pass
    else:
        pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture
def recorder_db_url():
    """Use an in-memory database, bypassing the plugin setup-order assert."""
    return "sqlite://"
