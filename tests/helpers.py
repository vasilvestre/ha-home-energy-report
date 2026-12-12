"""Synthetic reports for tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from custom_components.home_energy_report.report import build_report

TZ = ZoneInfo("Europe/Paris")


def daily(year: int, month: int, value: float, days: int = 30) -> list[dict[str, Any]]:
    start = datetime(year, month, 1, tzinfo=TZ)
    return [
        {"start": (start + timedelta(days=index)).timestamp(), "change": value}
        for index in range(days)
    ]


def hourly(day: int, value: float = 0.1) -> list[dict[str, Any]]:
    start = datetime(2026, 11, day, tzinfo=TZ)
    return [
        {"start": (start + timedelta(hours=hour)).timestamp(), "change": value}
        for hour in range(24)
    ]


def make_report(**overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "month": "2026-11",
        "tz": TZ,
        "currency": "EUR",
        "grid_energy_rows": daily(2026, 11, 10.0),
        "grid_cost_rows": daily(2026, 11, 2.0),
        "devices": [
            {
                "id": "sensor.a",
                "name": "TV",
                "daily_rows": daily(2026, 11, 2.0),
                "hourly_rows": hourly(2),
            },
            {
                "id": "sensor.b",
                "name": "Frigo",
                "daily_rows": daily(2026, 11, 1.0),
                "hourly_rows": [],
            },
        ],
        "generated_at": "2026-12-01T06:00:00+01:00",
    }
    kwargs.update(overrides)
    return build_report(**kwargs)
