"""Functional tests with a real Home Assistant test instance."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

pytest.importorskip("homeassistant")

from helpers import make_report  # noqa: E402
from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.home_energy_report import (  # noqa: E402
    DOMAIN,
    SERVICE_BACKFILL,
    SERVICE_GENERATE,
    _async_notify,
    _async_register_panel,
    _monthly_callback,
)
from custom_components.home_energy_report.const import (  # noqa: E402
    CONF_NOTIFY_SERVICE,
    PANEL_URL_PATH,
    PANEL_VIEW,
)
from custom_components.home_energy_report.views import (  # noqa: E402
    PanelView,
    PdfView,
    ReportView,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations, recorder_mock):
    """Load the custom integration and an in-memory recorder."""
    yield


@pytest.fixture(autouse=True)
def skip_frontend_dependencies(monkeypatch):
    """Frontend assets are absent from the test harness; hassfest checks them."""
    monkeypatch.setattr(
        "homeassistant.config_entries.async_process_deps_reqs", AsyncMock()
    )
    monkeypatch.setattr(
        "homeassistant.setup.async_process_deps_reqs", AsyncMock()
    )


def _fake_http():
    return SimpleNamespace(register_view=Mock())


async def _setup_entry(hass: HomeAssistant, monkeypatch) -> MockConfigEntry:
    monkeypatch.setattr(
        "custom_components.home_energy_report._async_register_panel", AsyncMock()
    )
    monkeypatch.setattr(
        "custom_components.home_energy_report._async_initial_generate", AsyncMock()
    )
    monkeypatch.setattr(hass, "http", _fake_http(), raising=False)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow_is_single_instance(hass, monkeypatch) -> None:
    monkeypatch.setattr(
        "custom_components.home_energy_report._async_register_panel", AsyncMock()
    )
    monkeypatch.setattr(
        "custom_components.home_energy_report._async_initial_generate", AsyncMock()
    )
    monkeypatch.setattr(hass, "http", _fake_http(), raising=False)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance"


async def test_options_flow_saves_notify_service(hass) -> None:
    hass.services.async_register("notify", "mobile_app_test", lambda call: None)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_NOTIFY_SERVICE: "mobile_app_test"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_NOTIFY_SERVICE] == "mobile_app_test"


async def test_setup_and_unload_registers_services(hass, monkeypatch) -> None:
    entry = await _setup_entry(hass, monkeypatch)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.services.has_service(DOMAIN, SERVICE_GENERATE)
    assert hass.services.has_service(DOMAIN, SERVICE_BACKFILL)
    assert hass.data[DOMAIN]["entry"] is entry

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert not hass.services.has_service(DOMAIN, SERVICE_GENERATE)
    assert not hass.services.has_service(DOMAIN, SERVICE_BACKFILL)


async def test_generate_service_writes_json_and_pdf(hass, monkeypatch) -> None:
    await _setup_entry(hass, monkeypatch)
    report = make_report()
    monkeypatch.setattr(
        "custom_components.home_energy_report.async_build_report",
        AsyncMock(return_value=report),
    )
    monkeypatch.setattr(
        "custom_components.home_energy_report.store.SHARE_DIR",
        str(hass.config.path("missing-share")),
    )

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_GENERATE,
        {"month": "2026-11"},
        blocking=True,
        return_response=True,
    )
    assert response == {"month": "2026-11", "kwh": 300, "cost": 60}

    json_path = Path(hass.config.path("home_energy_report", "2026-11.json"))
    assert json_path.exists()
    pdf_path = Path(hass.config.path("home_energy_report", "pdf", "2026-11.pdf"))
    assert pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF")


async def test_generate_rejects_invalid_month(hass, monkeypatch) -> None:
    await _setup_entry(hass, monkeypatch)
    with pytest.raises(HomeAssistantError, match="Invalid month"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_GENERATE,
            {"month": "2026-13"},
            blocking=True,
        )


async def test_backfill_generates_the_expected_months(hass, monkeypatch) -> None:
    await _setup_entry(hass, monkeypatch)
    fixed = dt.datetime(2026, 12, 12, 12, tzinfo=dt.UTC)
    monkeypatch.setattr(
        "custom_components.home_energy_report.dt_util.now", lambda: fixed
    )
    generate = AsyncMock(return_value={})
    monkeypatch.setattr(
        "custom_components.home_energy_report.async_generate", generate
    )

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_BACKFILL,
        {"months": 2},
        blocking=True,
        return_response=True,
    )
    assert response == {"months": ["2026-10", "2026-11"]}
    assert [call.args[1] for call in generate.await_args_list] == [
        "2026-10",
        "2026-11",
    ]


async def test_monthly_callback_only_runs_on_first_day(hass, monkeypatch) -> None:
    generate = AsyncMock(return_value={})
    monkeypatch.setattr(
        "custom_components.home_energy_report.async_generate", generate
    )
    monkeypatch.setattr(
        "custom_components.home_energy_report.async_load_report",
        AsyncMock(return_value=None),
    )
    callback = _monthly_callback(hass)

    await callback(dt.datetime(2026, 12, 2, 6, tzinfo=dt.UTC))
    generate.assert_not_awaited()

    await callback(dt.datetime(2026, 12, 1, 6, tzinfo=dt.UTC))
    generate.assert_awaited_once_with(
        hass, "2026-11", write_pdf=True, notify=True
    )


async def test_monthly_callback_skips_existing_report(hass, monkeypatch) -> None:
    generate = AsyncMock(return_value={})
    monkeypatch.setattr(
        "custom_components.home_energy_report.async_generate", generate
    )
    monkeypatch.setattr(
        "custom_components.home_energy_report.async_load_report",
        AsyncMock(return_value={"month": "2026-11"}),
    )
    await _monthly_callback(hass)(dt.datetime(2026, 12, 1, 6, tzinfo=dt.UTC))
    generate.assert_not_awaited()


async def test_notify_uses_configured_service(hass) -> None:
    calls = []
    hass.services.async_register(
        "notify", "mobile_app_test", lambda call: calls.append(call)
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={CONF_NOTIFY_SERVICE: "mobile_app_test"},
    )
    entry.add_to_hass(hass)
    hass.data[DOMAIN] = {"entry": entry}

    await _async_notify(hass, make_report(), Path("/tmp/report.pdf"))
    await hass.async_block_till_done()

    assert len(calls) == 1
    assert "PDF" in calls[0].data["message"]


async def test_notify_falls_back_to_persistent_notification(hass) -> None:
    calls = []
    hass.services.async_register(
        "persistent_notification", "create", lambda call: calls.append(call)
    )
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    hass.data[DOMAIN] = {"entry": entry}

    await _async_notify(hass, make_report(), None)
    await hass.async_block_till_done()

    assert len(calls) == 1
    assert calls[0].data["notification_id"] == "home_energy_report_2026-11"


async def test_panel_registration_uses_an_authenticated_iframe(hass) -> None:
    hass.data.pop("frontend_panels", None)
    with patch(
        "custom_components.home_energy_report.panel_custom.async_register_panel",
        AsyncMock(),
    ) as register:
        await _async_register_panel(hass)

    register.assert_awaited_once()
    kwargs = register.await_args.kwargs
    assert kwargs["frontend_url_path"] == PANEL_URL_PATH
    assert kwargs["module_url"] == PANEL_VIEW
    assert kwargs["embed_iframe"] is True
    assert kwargs["sidebar_title"] == "Energy report"
    assert kwargs["sidebar_icon"] == "mdi:file-chart-outline"


async def test_panel_module_is_public_and_embeds_report(hass) -> None:
    view = PanelView()
    assert view.requires_auth is False
    response = await view.get(None)
    body = response.body.decode()
    assert response.content_type == "application/javascript"
    assert 'customElements.define("home-energy-report"' in body
    assert "auth/sign_path" in body


async def test_report_view_reads_hass_from_request(hass) -> None:
    request = SimpleNamespace(app={"hass": hass}, query={"month": "2026-11"})
    with (
        patch(
            "custom_components.home_energy_report.views.async_load_report",
            AsyncMock(return_value=make_report()),
        ),
        patch(
            "custom_components.home_energy_report.views.async_sign_path",
            side_effect=lambda _hass, path, _ttl: path,
        ),
    ):
        response = await ReportView().get(request)

    assert response.status == 200
    assert response.content_type == "text/html"
    assert response.body.decode().startswith("<!doctype html>")


async def test_pdf_view_reads_hass_from_request(hass, tmp_path) -> None:
    pdf = tmp_path / "2026-11.pdf"
    pdf.write_bytes(b"%PDF-test")
    request = SimpleNamespace(app={"hass": hass})
    with patch(
        "custom_components.home_energy_report.views.pdf_path", return_value=pdf
    ):
        response = await PdfView().get(request, "2026-11")

    assert response.status == 200
    assert response.body == b"%PDF-test"
