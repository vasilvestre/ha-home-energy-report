"""Read Energy dashboard preferences and recorder statistics."""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from homeassistant.components.energy.data import async_get_manager
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .report import build_report, month_end, month_start, shift_month

_LOGGER = logging.getLogger(__name__)


class EnergySources:
    """Grid and device statistics configured in the Energy dashboard."""

    def __init__(
        self,
        energy_id: str,
        cost_id: str | None,
        price: float | None,
        device_ids: list[str],
    ) -> None:
        self.energy_id = energy_id
        self.cost_id = cost_id
        self.price = price
        self.device_ids = device_ids


async def async_get_sources(hass: HomeAssistant) -> EnergySources:
    """Return the grid and device statistics from the Energy dashboard."""
    manager = await async_get_manager(hass)
    preferences = manager.data or {}
    grid = next(
        (
            source
            for source in preferences.get("energy_sources", [])
            if source.get("type") == "grid"
        ),
        None,
    )
    if grid is None:
        raise HomeAssistantError(
            "No grid source in the Energy dashboard. Add your Linky meter first."
        )

    if grid.get("stat_energy_from"):
        # HA 2026.12 exposes the grid flow flattened on the source.
        flow = grid
    else:
        flows = grid.get("flow_from") or []
        if isinstance(flows, dict):
            flows = [flows]
        flow = next((item for item in flows if item.get("stat_energy_from")), None)
    if flow is None:
        raise HomeAssistantError("The grid source has no consumption statistic.")

    price = flow.get("number_energy_price")
    if price is None and (price_entity := flow.get("entity_energy_price")):
        state = hass.states.get(price_entity)
        if state is not None and state.state not in ("unknown", "unavailable"):
            try:
                price = float(state.state)
            except ValueError:
                _LOGGER.debug("Cannot parse energy price from %s", price_entity)

    device_ids: list[str] = []
    for device in preferences.get("device_consumption") or []:
        stat_id = device.get("stat_consumption")
        if stat_id and stat_id not in device_ids:
            device_ids.append(stat_id)

    return EnergySources(
        energy_id=flow["stat_energy_from"],
        cost_id=flow.get("stat_cost"),
        price=float(price) if price is not None else None,
        device_ids=device_ids,
    )


async def _async_fetch(
    hass: HomeAssistant,
    units: dict[str, str],
    start: dt.datetime,
    end: dt.datetime,
    period: str,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch change statistics for the given statistic IDs."""

    def _fetch() -> dict[str, list[dict[str, Any]]]:
        return statistics_during_period(
            hass,
            dt_util.as_utc(start),
            dt_util.as_utc(end),
            set(units),
            period,
            units,
            {"change"},
        )

    result = await get_instance(hass).async_add_executor_job(_fetch)
    return {stat_id: [dict(row) for row in rows] for stat_id, rows in result.items()}


def _device_name(
    hass: HomeAssistant, registry: er.EntityRegistry, stat_id: str
) -> str:
    state = hass.states.get(stat_id)
    if state is not None:
        return state.name
    entry = registry.async_get(stat_id)
    if entry is not None:
        return entry.name or entry.original_name or stat_id
    return stat_id


async def async_build_report(hass: HomeAssistant, month: str) -> dict[str, Any]:
    """Build the report by reading the Energy dashboard and the recorder."""
    sources = await async_get_sources(hass)
    timezone = dt_util.get_time_zone(hass.config.time_zone)
    start = month_start(month, timezone)
    end = month_end(month, timezone)
    window_start = month_start(shift_month(month, -24), timezone)
    currency = hass.config.currency or "EUR"

    units = {sources.energy_id: "kWh"}
    if sources.cost_id:
        units[sources.cost_id] = currency
    for stat_id in sources.device_ids:
        units[stat_id] = "kWh"

    daily = await _async_fetch(hass, units, window_start, end, "day")
    hourly_units = {stat_id: "kWh" for stat_id in sources.device_ids}
    hourly = (
        await _async_fetch(hass, hourly_units, start, end, "hour")
        if hourly_units
        else {}
    )

    if sources.cost_id:
        cost_rows = daily.get(sources.cost_id, [])
    elif sources.price is not None:
        cost_rows = [
            {
                "start": row["start"],
                "change": (row.get("change") or 0.0) * sources.price,
            }
            for row in daily.get(sources.energy_id, [])
        ]
    else:
        cost_rows = []

    registry = er.async_get(hass)
    devices = [
        {
            "id": stat_id,
            "name": _device_name(hass, registry, stat_id),
            "daily_rows": daily.get(stat_id, []),
            "hourly_rows": hourly.get(stat_id, []),
        }
        for stat_id in sources.device_ids
    ]

    return build_report(
        month=month,
        tz=timezone,
        currency=currency,
        grid_energy_rows=daily.get(sources.energy_id, []),
        grid_cost_rows=cost_rows,
        devices=devices,
        generated_at=dt_util.now().isoformat(timespec="seconds"),
    )
