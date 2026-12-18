"""JSON report storage and PDF files."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import SHARE_DIR, STORAGE_DIR

_LOGGER = logging.getLogger(__name__)


def _report_dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(STORAGE_DIR))


def _pdf_dir(hass: HomeAssistant) -> Path:
    share = Path(SHARE_DIR)
    if share.is_dir():
        return share
    return _report_dir(hass) / "pdf"


def report_path(hass: HomeAssistant, month: str) -> Path:
    return _report_dir(hass) / f"{month}.json"


def pdf_path(hass: HomeAssistant, month: str) -> Path:
    return _pdf_dir(hass) / f"{month}.pdf"


async def async_load_report(hass: HomeAssistant, month: str) -> dict[str, Any] | None:
    path = report_path(hass, month)

    def _read() -> dict[str, Any] | None:
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            _LOGGER.warning("Cannot read report %s: %s", path, err)
            return None

    return await hass.async_add_executor_job(_read)


async def async_save_report(hass: HomeAssistant, report: dict[str, Any]) -> None:
    path = report_path(hass, report["month"])

    def _write() -> None:
        directory = path.parent
        directory.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)

    await hass.async_add_executor_job(_write)


async def async_write_pdf(hass: HomeAssistant, month: str, data: bytes) -> Path:
    def _write() -> Path:
        path = pdf_path(hass, month)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".pdf.tmp")
        temporary.write_bytes(data)
        temporary.replace(path)
        return path

    return await hass.async_add_executor_job(_write)


def list_months(hass: HomeAssistant) -> list[str]:
    directory = _report_dir(hass)
    if not directory.is_dir():
        return []
    return sorted((path.stem for path in directory.glob("*.json")), reverse=True)


def latest_month(hass: HomeAssistant) -> str | None:
    months = list_months(hass)
    return months[0] if months else None
