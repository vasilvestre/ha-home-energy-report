"""Aggregation tests, no Home Assistant instance needed."""

from __future__ import annotations

from datetime import datetime

from helpers import TZ, daily, hourly, make_report

from custom_components.home_energy_report.report import rows_to_daily


def test_month_totals_and_devices() -> None:
    report = make_report()
    assert report["grid"]["kwh"] == 300
    assert report["grid"]["cost"] == 60
    assert report["grid"]["avg_price"] == 0.2
    assert report["grid"]["missing_days"] == 0
    assert report["devices"][0]["kwh"] == 60
    assert report["devices"][0]["cost"] == 12
    assert report["devices"][1]["kwh"] == 30
    assert report["untracked"]["kwh"] == 210
    assert report["untracked"]["cost"] == 42


def test_heatmap_and_profile() -> None:
    report = make_report()
    device = next(item for item in report["devices"] if item["id"] == "sensor.a")
    weekday = datetime(2026, 11, 2, tzinfo=TZ).weekday()
    assert device["heatmap"][weekday][0] == 0.1
    assert device["heatmap"][weekday][23] == 0.1
    assert device["profile"][0] == 0.1
    assert device["days_with_data"] == 30
    assert device["hourly_days"] == 1
    assert report["devices"][1]["heatmap"][0][0] is None


def test_comparisons() -> None:
    rows = daily(2025, 11, 5.0) + daily(2026, 10, 8.0) + daily(2026, 11, 10.0)
    report = make_report(grid_energy_rows=rows)
    assert report["grid"]["prev_kwh"] == 240
    assert report["grid"]["last_year_kwh"] == 150
    assert report["grid"]["avg12_kwh"] == 195


def test_missing_days() -> None:
    report = make_report(grid_energy_rows=daily(2026, 11, 10.0, days=29))
    assert report["grid"]["missing_days"] == 1
    assert any(note["code"] == "grid_missing_days" for note in report["notes"])


def test_negative_change_is_clamped() -> None:
    rows = daily(2026, 11, 10.0, days=29)
    rows.append({"start": datetime(2026, 11, 30, tzinfo=TZ).timestamp(), "change": -5.0})
    values, resets = rows_to_daily(rows, TZ)
    assert resets == 1
    assert sum(values.values()) == 290


def test_device_started_mid_month() -> None:
    rows = [
        {"start": (datetime(2026, 11, 10, tzinfo=TZ)).timestamp(), "change": 2.0}
    ]
    report = make_report(
        devices=[
            {
                "id": "sensor.a",
                "name": "TV",
                "daily_rows": rows,
                "hourly_rows": hourly(10),
            }
        ]
    )
    assert any(note["code"] == "device_started" for note in report["notes"])
    assert report["devices"][0]["days_with_data"] == 1


def test_flat_counter_is_flagged() -> None:
    rows = daily(2026, 11, 0.0, days=29)
    rows.append({"start": datetime(2026, 11, 30, tzinfo=TZ).timestamp(), "change": 1.0})
    report = make_report(
        devices=[
            {
                "id": "sensor.a",
                "name": "PC",
                "daily_rows": rows,
                "hourly_rows": hourly(10),
            }
        ]
    )
    device = report["devices"][0]
    assert device["days_with_data"] == 30
    assert device["active_days"] == 1
    assert any(note["code"] == "device_flat" for note in report["notes"])
