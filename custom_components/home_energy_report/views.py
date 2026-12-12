"""HTTP views for the report panel and the PDF."""

from __future__ import annotations

import logging
import re

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.util import dt as dt_util

from .const import PDF_VIEW, REPORT_VIEW
from .report import previous_month
from .store import async_load_report, list_months, pdf_path

_LOGGER = logging.getLogger(__name__)

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _lang(hass) -> str:
    return "fr" if (hass.config.language or "").startswith("fr") else "en"


class ReportView(HomeAssistantView):
    """Serve the HTML report."""

    url = REPORT_VIEW
    name = "api:home_energy_report:report"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = self.hass
        month = request.query.get("month")
        if not month or not MONTH_RE.match(month):
            month = previous_month(dt_util.now())

        report = await async_load_report(hass, month)
        if report is None:
            from . import async_generate

            try:
                report = await async_generate(hass, month, write_pdf=False)
            except Exception as err:  # noqa: BLE001 - surface the reason to the user
                _LOGGER.exception("Cannot generate report %s", month)
                return web.Response(
                    text=f"Cannot generate the report: {err}",
                    status=500,
                    content_type="text/plain",
                )

        from .render import render_html

        months = list_months(hass)
        if month not in months:
            months.insert(0, month)
        pdf_url = f"{PDF_VIEW}/{month}"
        body = await hass.async_add_executor_job(
            render_html, report, _lang(hass), months, pdf_url
        )
        return web.Response(text=body, content_type="text/html", charset="utf-8")


class PdfView(HomeAssistantView):
    """Serve the generated PDF."""

    url = f"{PDF_VIEW}/{{month}}"
    name = "api:home_energy_report:pdf"
    requires_auth = True

    async def get(self, request: web.Request, month: str) -> web.Response:
        if not MONTH_RE.match(month):
            raise web.HTTPBadRequest(text="Invalid month, expected YYYY-MM")

        hass = self.hass
        path = pdf_path(hass, month)
        if not path.exists():
            from . import async_generate

            try:
                await async_generate(hass, month, write_pdf=True)
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Cannot generate PDF %s", month)
                raise web.HTTPInternalServerError(text=str(err)) from err

        data = await hass.async_add_executor_job(path.read_bytes)
        return web.Response(
            body=data,
            content_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="home-energy-report-{month}.pdf"'
            },
        )
