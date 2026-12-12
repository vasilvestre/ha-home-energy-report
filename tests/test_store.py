"""Report storage: JSON files, PDF paths, and atomic writes."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("homeassistant")

from custom_components.home_energy_report import store  # noqa: E402


class FakeHass:
    """The small part of HomeAssistant used by the store module."""

    def __init__(self, root) -> None:
        self.config = SimpleNamespace(path=lambda *parts: str(root.joinpath(*parts)))

    async def async_add_executor_job(self, func, *args):
        return func(*args)


@pytest.mark.asyncio
async def test_save_load_and_list(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "SHARE_DIR", str(tmp_path / "share"))
    hass = FakeHass(tmp_path)
    report = {"month": "2026-11", "grid": {"kwh": 10}}
    await store.async_save_report(hass, report)

    directory = tmp_path / "home_energy_report"
    assert not list(directory.glob("*.tmp"))
    assert await store.async_load_report(hass, "2026-11") == report

    await store.async_save_report(hass, {"month": "2026-10"})
    assert store.list_months(hass) == ["2026-11", "2026-10"]
    assert store.latest_month(hass) == "2026-11"


@pytest.mark.asyncio
async def test_missing_and_corrupt_reports(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "SHARE_DIR", str(tmp_path / "share"))
    hass = FakeHass(tmp_path)
    assert await store.async_load_report(hass, "2026-09") is None

    path = store.report_path(hass, "2026-09")
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    assert await store.async_load_report(hass, "2026-09") is None


@pytest.mark.asyncio
async def test_pdf_uses_share_when_available(tmp_path, monkeypatch) -> None:
    share = tmp_path / "share"
    share.mkdir()
    monkeypatch.setattr(store, "SHARE_DIR", str(share))
    hass = FakeHass(tmp_path)

    path = await store.async_write_pdf(hass, "2026-11", b"%PDF-test")
    assert path == share / "2026-11.pdf"
    assert path.read_bytes() == b"%PDF-test"
    assert not list(share.glob("*.tmp"))


@pytest.mark.asyncio
async def test_pdf_falls_back_to_config(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "SHARE_DIR", str(tmp_path / "missing"))
    hass = FakeHass(tmp_path)
    path = await store.async_write_pdf(hass, "2026-11", b"%PDF-test")
    assert path == store.report_path(hass, "2026-11").parent / "pdf" / "2026-11.pdf"
