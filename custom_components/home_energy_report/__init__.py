"""Home Energy Report integration."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import voluptuous as vol
from homeassistant.components import panel_custom
from homeassistant.components.frontend import async_remove_panel
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    CONF_NOTIFY_SERVICE,
    DEFAULT_MONTHS_BACK,
    DOMAIN,
    MAX_MONTHS_BACK,
    PANEL_ICON,
    PANEL_URL_PATH,
    PANEL_VIEW,
)
from .data import async_build_report
from .report import previous_month, shift_month
from .store import async_load_report, async_save_report, async_write_pdf
from .text import fmt_kwh, fmt_money, month_label, t
from .views import PanelView, PdfView, ReportView

_LOGGER = logging.getLogger(__name__)

SERVICE_GENERATE = "generate"
SERVICE_BACKFILL = "backfill"
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

GENERATE_SCHEMA = vol.Schema({vol.Optional("month"): cv.string})
BACKFILL_SCHEMA = vol.Schema({vol.Optional("months", default=DEFAULT_MONTHS_BACK): vol.Coerce(int)})


def _lang(hass: HomeAssistant) -> str:
    return "fr" if (hass.config.language or "").startswith("fr") else "en"


def _validate_month(month: str) -> None:
    if not MONTH_RE.match(month):
        raise HomeAssistantError(f"Invalid month {month!r}, expected YYYY-MM")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the integration."""
    data = hass.data.setdefault(DOMAIN, {})
    data.setdefault("lock", asyncio.Lock())
    data["entry"] = entry

    if not data.get("views_registered"):
        hass.http.register_view(PanelView())
        hass.http.register_view(ReportView())
        hass.http.register_view(PdfView())
        data["views_registered"] = True

    _register_services(hass)
    await _async_register_panel(hass)

    data["unsub"] = async_track_time_change(
        hass, _monthly_callback(hass), hour=6, minute=0, second=0
    )
    hass.async_create_task(_async_initial_generate(hass))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the integration."""
    data = hass.data.get(DOMAIN, {})
    if unsub := data.pop("unsub", None):
        unsub()
    for service in (SERVICE_GENERATE, SERVICE_BACKFILL):
        hass.services.async_remove(DOMAIN, service)
    try:
        async_remove_panel(hass, PANEL_URL_PATH)
    except (KeyError, ValueError):
        pass
    data.pop("entry", None)
    return True


async def _async_register_panel(hass: HomeAssistant) -> None:
    panels = hass.data.get("frontend_panels", {})
    if PANEL_URL_PATH in panels:
        return
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name="home-energy-report",
        sidebar_title="Rapport énergie" if _lang(hass) == "fr" else "Energy report",
        sidebar_icon=PANEL_ICON,
        module_url=PANEL_VIEW,
        embed_iframe=True,
        require_admin=False,
    )


def _register_services(hass: HomeAssistant) -> None:
    async def _generate(call) -> dict[str, Any]:
        month = call.data.get("month") or previous_month(dt_util.now())
        _validate_month(month)
        report = await async_generate(hass, month, write_pdf=True)
        return {
            "month": month,
            "kwh": report["grid"]["kwh"],
            "cost": report["grid"]["cost"],
        }

    async def _backfill(call) -> dict[str, Any]:
        count = max(1, min(int(call.data.get("months", DEFAULT_MONTHS_BACK)), MAX_MONTHS_BACK))
        current = previous_month(dt_util.now())
        generated: list[str] = []
        for offset in range(count - 1, -1, -1):
            month = shift_month(current, -offset)
            await async_generate(hass, month, write_pdf=True)
            generated.append(month)
        return {"months": generated}

    hass.services.async_register(
        DOMAIN,
        SERVICE_GENERATE,
        _generate,
        schema=GENERATE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BACKFILL,
        _backfill,
        schema=BACKFILL_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_generate(
    hass: HomeAssistant,
    month: str,
    *,
    write_pdf: bool = True,
    notify: bool = False,
) -> dict[str, Any]:
    """Build, store, and optionally export and notify one monthly report."""
    data = hass.data.setdefault(DOMAIN, {})
    lock: asyncio.Lock = data.setdefault("lock", asyncio.Lock())

    async with lock:
        report = await async_build_report(hass, month)
        await async_save_report(hass, report)
        path = None
        if write_pdf:
            lang = _lang(hass)
            pdf_bytes = await hass.async_add_executor_job(_render_pdf, report, lang)
            path = await async_write_pdf(hass, month, pdf_bytes)
        if notify:
            await _async_notify(hass, report, path)
    return report


def _render_pdf(report: dict[str, Any], lang: str) -> bytes:
    from .pdf import render_pdf

    return render_pdf(report, lang)


async def _async_notify(hass: HomeAssistant, report: dict[str, Any], path) -> None:
    lang = _lang(hass)
    month = report["month"]
    title = t(
        lang,
        f"Rapport énergie {month_label(month, lang)}",
        f"Energy report {month_label(month, lang)}",
    )
    parts = [fmt_kwh(report["grid"]["kwh"], lang)]
    if report["grid"]["cost"] is not None:
        parts.append(fmt_money(report["grid"]["cost"], report["currency"], lang))
    message = " · ".join(parts)
    if path is not None:
        message += f"\nPDF : {path}"

    entry = hass.data.get(DOMAIN, {}).get("entry")
    service = entry.options.get(CONF_NOTIFY_SERVICE, "") if entry else ""
    if service:
        await hass.services.async_call(
            "notify",
            service,
            {
                "title": title,
                "message": message,
                "data": {"url": f"/{PANEL_URL_PATH}"},
            },
            blocking=False,
        )
    else:
        await hass.services.async_call(
            "persistent_notification",
            "create",
            {
                "title": title,
                "message": message,
                "notification_id": f"home_energy_report_{month}",
            },
            blocking=False,
        )


async def _async_initial_generate(hass: HomeAssistant) -> None:
    """Generate the previous month once recorder statistics are ready."""
    await asyncio.sleep(60)
    if not hass.data.get(DOMAIN, {}).get("entry"):
        return
    month = previous_month(dt_util.now())
    try:
        if await async_load_report(hass, month) is None:
            await async_generate(hass, month, write_pdf=True, notify=False)
    except Exception:  # noqa: BLE001 - a missing Energy dashboard must not break setup
        _LOGGER.warning("Initial energy report generation failed", exc_info=True)


def _monthly_callback(hass: HomeAssistant):
    async def _run(now) -> None:
        if now.day != 1:
            return
        month = previous_month(now)
        if await async_load_report(hass, month) is not None:
            return
        try:
            await async_generate(hass, month, write_pdf=True, notify=True)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Monthly energy report generation failed")

    return _run
