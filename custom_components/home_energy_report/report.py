"""Aggregate recorder statistics into a monthly report.

This module is pure Python on purpose: it has no Home Assistant imports, so the
aggregation rules are testable without a running instance.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

MONTHS_EN = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
MONTHS_FR = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)


def shift_month(month: str, delta: int) -> str:
    """Return YYYY-MM shifted by delta months."""
    year, mon = (int(part) for part in month.split("-"))
    index = year * 12 + mon - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def month_start(month: str, tz: dt.tzinfo) -> dt.datetime:
    """Return local midnight on the first day of month."""
    year, mon = (int(part) for part in month.split("-"))
    return dt.datetime(year, mon, 1, tzinfo=tz)


def month_end(month: str, tz: dt.tzinfo) -> dt.datetime:
    """Return local midnight on the first day of the next month."""
    return month_start(shift_month(month, 1), tz)


def month_days(month: str, tz: dt.tzinfo) -> list[dt.date]:
    """Return every calendar day of month."""
    day = month_start(month, tz).date()
    end = month_end(month, tz).date()
    days: list[dt.date] = []
    while day < end:
        days.append(day)
        day += dt.timedelta(days=1)
    return days


def previous_month(now: dt.datetime) -> str:
    """Return the last complete month for now."""
    return shift_month(now.strftime("%Y-%m"), -1)


def _local_date(value: Any, tz: dt.tzinfo) -> dt.date:
    if isinstance(value, dt.datetime):
        when = value
    else:
        when = dt.datetime.fromtimestamp(float(value), tz=tz)
    if when.tzinfo is None:
        when = when.replace(tzinfo=tz)
    return when.astimezone(tz).date()


def _local_datetime(value: Any, tz: dt.tzinfo) -> dt.datetime:
    if isinstance(value, dt.datetime):
        when = value
    else:
        when = dt.datetime.fromtimestamp(float(value), tz=tz)
    if when.tzinfo is None:
        when = when.replace(tzinfo=tz)
    return when.astimezone(tz)


def rows_to_daily(rows: list[dict[str, Any]], tz: dt.tzinfo) -> tuple[dict[dt.date, float], int]:
    """Sum change values per local day. A negative change is a meter reset."""
    daily: dict[dt.date, float] = {}
    resets = 0
    for row in rows:
        change = row.get("change")
        if change is None:
            continue
        value = float(change)
        if value < 0:
            resets += 1
            value = 0.0
        day = _local_date(row["start"], tz)
        daily[day] = daily.get(day, 0.0) + value
    return daily, resets


def hourly_stats(
    rows: list[dict[str, Any]],
    tz: dt.tzinfo,
    start: dt.datetime,
    end: dt.datetime,
) -> tuple[list[list[float | None]], list[float | None], int]:
    """Return a weekday x hour heatmap, an hour profile, and the day count.

    Values are the mean energy per hour when data exists, not a mean power.
    """
    heat_sum = [[0.0] * 24 for _ in range(7)]
    heat_count = [[0] * 24 for _ in range(7)]
    profile_sum = [0.0] * 24
    profile_count = [0] * 24
    days: set[dt.date] = set()

    for row in rows:
        change = row.get("change")
        if change is None:
            continue
        when = _local_datetime(row["start"], tz)
        if not (start <= when < end):
            continue
        value = max(float(change), 0.0)
        weekday = when.weekday()
        hour = when.hour
        heat_sum[weekday][hour] += value
        heat_count[weekday][hour] += 1
        profile_sum[hour] += value
        profile_count[hour] += 1
        days.add(when.date())

    heatmap: list[list[float | None]] = []
    for weekday in range(7):
        heatmap.append(
            [
                round(heat_sum[weekday][hour] / heat_count[weekday][hour], 4)
                if heat_count[weekday][hour]
                else None
                for hour in range(24)
            ]
        )
    profile: list[float | None] = [
        round(profile_sum[hour] / profile_count[hour], 4) if profile_count[hour] else None
        for hour in range(24)
    ]
    return heatmap, profile, len(days)


def _sum_days(daily: dict[dt.date, float], days: list[dt.date]) -> float:
    return sum(daily.get(day, 0.0) for day in days)


def _month_value(daily: dict[dt.date, float], month: str, tz: dt.tzinfo) -> float | None:
    values = [daily[day] for day in month_days(month, tz) if day in daily]
    return sum(values) if values else None


def _round(value: float | None) -> float | None:
    return round(value, 3) if value is not None else None


def build_report(
    *,
    month: str,
    tz: dt.tzinfo,
    currency: str,
    grid_energy_rows: list[dict[str, Any]],
    grid_cost_rows: list[dict[str, Any]],
    devices: list[dict[str, Any]],
    generated_at: str,
) -> dict[str, Any]:
    """Build the JSON-ready report for one month.

    devices entries: {"id": str, "name": str, "daily_rows": [...],
    "hourly_rows": [...]}.
    """
    start = month_start(month, tz)
    end = month_end(month, tz)
    days = month_days(month, tz)

    grid_energy, grid_resets = rows_to_daily(grid_energy_rows, tz)
    has_cost = bool(grid_cost_rows)
    grid_cost, cost_resets = rows_to_daily(grid_cost_rows, tz) if has_cost else ({}, 0)

    kwh = _sum_days(grid_energy, days)
    cost = _sum_days(grid_cost, days) if has_cost else None
    avg_price = (cost / kwh) if has_cost and cost is not None and kwh > 0 else None

    missing_days = sum(1 for day in days if day not in grid_energy)
    day_rows = [
        {
            "date": day.isoformat(),
            "kwh": _round(grid_energy.get(day)),
            "cost": _round(grid_cost.get(day)) if has_cost else None,
        }
        for day in days
    ]

    window = [shift_month(month, -offset) for offset in range(24, -1, -1)]
    history: list[dict[str, Any]] = []
    for item in window:
        item_kwh = _month_value(grid_energy, item, tz)
        item_cost = _month_value(grid_cost, item, tz) if has_cost else None
        history.append(
            {"month": item, "kwh": _round(item_kwh), "cost": _round(item_cost)}
        )

    prev_month = shift_month(month, -1)
    last_year = shift_month(month, -12)
    prev_kwh = _month_value(grid_energy, prev_month, tz)
    prev_cost = _month_value(grid_cost, prev_month, tz) if has_cost else None
    last_year_kwh = _month_value(grid_energy, last_year, tz)
    last_year_cost = _month_value(grid_cost, last_year, tz) if has_cost else None

    avg12_values = [
        value
        for offset in range(1, 13)
        if (value := _month_value(grid_energy, shift_month(month, -offset), tz)) is not None
    ]
    avg12_kwh = sum(avg12_values) / len(avg12_values) if avg12_values else None
    avg12_cost_values = (
        [
            value
            for offset in range(1, 13)
            if (value := _month_value(grid_cost, shift_month(month, -offset), tz))
            is not None
        ]
        if has_cost
        else []
    )
    avg12_cost = (
        sum(avg12_cost_values) / len(avg12_cost_values) if avg12_cost_values else None
    )

    delta_pct = (
        ((kwh - prev_kwh) / prev_kwh * 100)
        if prev_kwh is not None and prev_kwh > 0
        else None
    )

    notes: list[dict[str, Any]] = []
    if missing_days:
        notes.append({"code": "grid_missing_days", "days": missing_days})
    if grid_resets or cost_resets:
        notes.append({"code": "resets", "count": grid_resets + cost_resets})
    notes.append({"code": "grid_daily_only"})
    if avg_price is not None:
        notes.append({"code": "device_cost_estimate"})

    device_reports: list[dict[str, Any]] = []
    for device in devices:
        daily, device_resets = rows_to_daily(device.get("daily_rows", []), tz)
        heatmap, profile, hourly_days = hourly_stats(
            device.get("hourly_rows", []), tz, start, end
        )
        device_kwh = _sum_days(daily, days)
        device_cost = device_kwh * avg_price if avg_price is not None else None
        first_day = min(daily) if daily else None
        days_with_data = sum(1 for day in days if day in daily)
        active_days = sum(1 for day in days if (daily.get(day) or 0) > 0)
        if days_with_data == 0 and hourly_days == 0:
            continue
        if first_day is not None and first_day > start.date():
            notes.append(
                {
                    "code": "device_started",
                    "name": device.get("name", device["id"]),
                    "date": first_day.isoformat(),
                }
            )
        if hourly_days == 0:
            notes.append(
                {"code": "device_no_hourly", "name": device.get("name", device["id"])}
            )
        if days_with_data - active_days >= 7:
            notes.append(
                {
                    "code": "device_flat",
                    "name": device.get("name", device["id"]),
                    "days": days_with_data - active_days,
                }
            )

        device_reports.append(
            {
                "id": device["id"],
                "name": device.get("name", device["id"]),
                "kwh": _round(device_kwh),
                "cost": _round(device_cost),
                "share_pct": _round(device_kwh / kwh * 100) if kwh > 0 else None,
                "prev_kwh": _round(_month_value(daily, prev_month, tz)),
                "last_year_kwh": _round(_month_value(daily, last_year, tz)),
                "days_with_data": days_with_data,
                "active_days": active_days,
                "hourly_days": hourly_days,
                "resets": device_resets,
                "heatmap": heatmap,
                "profile": profile,
            }
        )

    if not device_reports:
        notes.append({"code": "no_devices"})
    device_reports.sort(key=lambda item: item["kwh"] or 0, reverse=True)
    tracked_kwh = sum(item["kwh"] or 0 for item in device_reports)
    untracked_kwh = kwh - tracked_kwh
    if untracked_kwh < 0:
        notes.append({"code": "device_sum_exceeds_grid"})

    return {
        "month": month,
        "generated_at": generated_at,
        "currency": currency,
        "grid": {
            "kwh": _round(kwh),
            "cost": _round(cost),
            "avg_price": _round(avg_price),
            "days": day_rows,
            "missing_days": missing_days,
            "prev_kwh": _round(prev_kwh),
            "prev_cost": _round(prev_cost),
            "last_year_kwh": _round(last_year_kwh),
            "last_year_cost": _round(last_year_cost),
            "avg12_kwh": _round(avg12_kwh),
            "avg12_cost": _round(avg12_cost),
            "delta_pct": _round(delta_pct),
        },
        "devices": device_reports,
        "untracked": {
            "kwh": _round(untracked_kwh),
            "cost": _round(untracked_kwh * avg_price) if avg_price is not None else None,
        },
        "months": history[-13:],
        "notes": notes,
    }
