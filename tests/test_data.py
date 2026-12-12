"""Energy dashboard extraction and report orchestration."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

pytest.importorskip("homeassistant")

from homeassistant.exceptions import HomeAssistantError  # noqa: E402

from custom_components.home_energy_report import data  # noqa: E402


class FakeStates:
    def __init__(self, price: str | None = None) -> None:
        self.price = price

    def get(self, entity_id: str):
        if self.price is None:
            return None
        return SimpleNamespace(state=self.price)


class FakeHass:
    def __init__(self, price: str | None = None) -> None:
        self.states = FakeStates(price)
        self.config = SimpleNamespace(time_zone="Europe/Paris", currency="EUR")


async def _get_sources(monkeypatch, preferences: dict, hass=None):
    async def fake_manager(_hass):
        return SimpleNamespace(data=preferences)

    monkeypatch.setattr(data, "async_get_manager", fake_manager)
    return await data.async_get_sources(hass or FakeHass())


@pytest.mark.asyncio
async def test_flattened_grid_source(monkeypatch) -> None:
    preferences = {
        "energy_sources": [
            {
                "type": "grid",
                "stat_energy_from": "sensor.grid",
                "stat_cost": "sensor.cost",
                "number_energy_price": 0.2,
            }
        ],
        "device_consumption": [
            {"stat_consumption": "sensor.a"},
            {"stat_consumption": "sensor.a"},
            {"stat_consumption": "sensor.b"},
        ],
    }
    sources = await _get_sources(monkeypatch, preferences)
    assert sources.energy_id == "sensor.grid"
    assert sources.cost_id == "sensor.cost"
    assert sources.price == 0.2
    assert sources.device_ids == ["sensor.a", "sensor.b"]


@pytest.mark.asyncio
async def test_legacy_flow_from_list_and_dict(monkeypatch) -> None:
    flow = {"stat_energy_from": "sensor.grid", "stat_cost": "sensor.cost"}
    for flows in ([flow], flow):
        preferences = {"energy_sources": [{"type": "grid", "flow_from": flows}]}
        sources = await _get_sources(monkeypatch, preferences)
        assert sources.energy_id == "sensor.grid"
        assert sources.cost_id == "sensor.cost"


@pytest.mark.asyncio
async def test_missing_grid_is_an_error(monkeypatch) -> None:
    with pytest.raises(HomeAssistantError, match="No grid source"):
        await _get_sources(monkeypatch, {"energy_sources": []})


@pytest.mark.asyncio
async def test_missing_consumption_statistic_is_an_error(monkeypatch) -> None:
    preferences = {"energy_sources": [{"type": "grid", "flow_from": [{}]}]}
    with pytest.raises(HomeAssistantError, match="no consumption statistic"):
        await _get_sources(monkeypatch, preferences)


@pytest.mark.asyncio
async def test_price_entity_is_read(monkeypatch) -> None:
    preferences = {
        "energy_sources": [
            {
                "type": "grid",
                "flow_from": [
                    {
                        "stat_energy_from": "sensor.grid",
                        "entity_energy_price": "sensor.price",
                    }
                ],
            }
        ]
    }
    sources = await _get_sources(monkeypatch, preferences, FakeHass("0.2512"))
    assert sources.price == 0.2512


@pytest.mark.asyncio
async def test_invalid_price_entity_is_ignored(monkeypatch) -> None:
    preferences = {
        "energy_sources": [
            {
                "type": "grid",
                "flow_from": [
                    {
                        "stat_energy_from": "sensor.grid",
                        "entity_energy_price": "sensor.price",
                    }
                ],
            }
        ]
    }
    sources = await _get_sources(monkeypatch, preferences, FakeHass("unknown"))
    assert sources.price is None


def test_device_name_prefers_state_name() -> None:
    hass = FakeHass()
    hass.states.get = lambda entity_id: SimpleNamespace(name="TV")  # type: ignore[method-assign]
    assert data._device_name(hass, object(), "sensor.a") == "TV"


def test_device_name_falls_back_to_registry() -> None:
    registry = SimpleNamespace(
        async_get=lambda entity_id: SimpleNamespace(name=None, original_name="Frigo")
    )
    assert data._device_name(FakeHass(), registry, "sensor.a") == "Frigo"


def test_device_name_falls_back_to_statistic_id() -> None:
    registry = SimpleNamespace(async_get=lambda entity_id: None)
    assert data._device_name(FakeHass(), registry, "sensor.a") == "sensor.a"


@pytest.mark.asyncio
async def test_fetch_wraps_recorder_in_executor(monkeypatch) -> None:
    captured = {}

    class FakeRecorder:
        async def async_add_executor_job(self, func, *args):
            return func(*args)

    def fake_statistics(hass, start, end, statistic_ids, period, units, types):
        captured.update(
            statistic_ids=statistic_ids,
            period=period,
            units=units,
            types=types,
        )
        return {"sensor.a": [{"start": 1, "change": 2.0, "extra": "dropped"}]}

    monkeypatch.setattr(data, "get_instance", lambda hass: FakeRecorder())
    monkeypatch.setattr(data, "statistics_during_period", fake_statistics)
    start = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    end = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    result = await data._async_fetch(
        FakeHass(), {"sensor.a": "kWh"}, start, end, "day"
    )
    assert result["sensor.a"][0]["start"] == 1
    assert result["sensor.a"][0]["change"] == 2.0
    assert captured["statistic_ids"] == {"sensor.a"}
    assert captured["period"] == "day"
    assert captured["units"] == {"sensor.a": "kWh"}
    assert captured["types"] == {"change"}


@pytest.mark.asyncio
async def test_build_report_synthesizes_cost_from_price(monkeypatch) -> None:
    sources = data.EnergySources("sensor.grid", None, 0.2, ["sensor.dev"])
    start = dt.datetime(2026, 11, 2, tzinfo=dt.UTC)

    async def fake_sources(_hass):
        return sources

    async def fake_fetch(_hass, units, _start, _end, period):
        if period == "day":
            return {
                "sensor.grid": [{"start": start, "change": 10.0}],
                "sensor.dev": [{"start": start, "change": 2.0}],
            }
        return {"sensor.dev": [{"start": start, "change": 0.1}]}

    monkeypatch.setattr(data, "async_get_sources", fake_sources)
    monkeypatch.setattr(data, "_async_fetch", fake_fetch)
    monkeypatch.setattr(data.er, "async_get", lambda hass: object())
    monkeypatch.setattr(
        data, "_device_name", lambda hass, registry, stat_id: "TV"
    )

    report = await data.async_build_report(FakeHass(), "2026-11")
    assert report["grid"]["kwh"] == 10.0
    assert report["grid"]["cost"] == 2.0
    assert report["grid"]["avg_price"] == 0.2
    assert report["devices"][0]["name"] == "TV"
    assert report["devices"][0]["kwh"] == 2.0
    assert report["devices"][0]["cost"] == 0.4
