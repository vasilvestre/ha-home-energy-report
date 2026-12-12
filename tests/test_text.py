"""Localized formatting and note text."""

from __future__ import annotations

from custom_components.home_energy_report.text import (
    describe_notes,
    fmt_date,
    fmt_delta,
    fmt_kwh,
    fmt_money,
    fmt_num,
    fmt_price,
    month_label,
)


def test_numbers_follow_locale() -> None:
    assert fmt_num(1234.5, "fr") == "1 234,5"
    assert fmt_num(1234.5, "en") == "1 234.5"
    assert fmt_num(0.0, "fr", 2) == "0,00"
    assert fmt_num(None, "fr") == "—"


def test_energy_and_money_units() -> None:
    assert fmt_kwh(12.34, "fr") == "12,3 kWh"
    assert fmt_money(12.3, "EUR", "fr") == "12,30 €"
    assert fmt_money(12.3, "CHF", "en") == "12.30 CHF"
    assert fmt_price(0.2, "EUR", "fr") == "0,200 €/kWh"
    assert fmt_money(None, "EUR", "fr") == "—"


def test_delta_sign() -> None:
    assert fmt_delta(12.3, "fr") == "+12,3 %"
    assert fmt_delta(-2.0, "en") == "-2.0 %"
    assert fmt_delta(None, "fr") == "—"


def test_dates_and_month_labels() -> None:
    assert fmt_date("2026-11-05", "fr") == "05/11/2026"
    assert fmt_date("2026-11-05", "en") == "2026-11-05"
    assert fmt_date("not-a-date", "fr") == "not-a-date"
    assert month_label("2026-11", "fr") == "novembre 2026"
    assert month_label("2026-11", "en") == "November 2026"
    assert month_label("2026-11", "fr", short=True) == "nov. 26"


def test_every_note_code_has_text() -> None:
    report = {
        "notes": [
            {"code": "grid_missing_days", "days": 2},
            {"code": "resets", "count": 1},
            {"code": "grid_daily_only"},
            {"code": "device_cost_estimate"},
            {"code": "no_devices"},
            {"code": "device_started", "name": "TV", "date": "2026-11-05"},
            {"code": "device_no_hourly", "name": "Frigo"},
            {"code": "device_flat", "name": "PC", "days": 26},
            {"code": "device_sum_exceeds_grid"},
        ]
    }
    fr = describe_notes(report, "fr")
    en = describe_notes(report, "en")
    assert len(fr) == len(report["notes"])
    assert len(en) == len(report["notes"])
    assert any("PC" in line and "26" in line for line in fr)
    assert any("compteur inchangé" in line for line in fr)
    assert any("meter unchanged" in line for line in en)
    assert any("TV" in line and "05/11/2026" in line for line in fr)


def test_unknown_note_is_ignored() -> None:
    assert describe_notes({"notes": [{"code": "future_note"}]}, "fr") == []
