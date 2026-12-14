"""HTML and PDF smoke tests."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO

from helpers import TZ, daily, make_report
from pypdf import PdfReader

from custom_components.home_energy_report.pdf import render_pdf
from custom_components.home_energy_report.render import render_html


def test_html_report() -> None:
    report = make_report()
    body = render_html(
        report,
        "fr",
        {"2026-11": "/home_energy_report/report?month=2026-11&authSig=x"},
        "/home_energy_report/pdf/2026-11?authSig=y",
    )
    assert body.startswith("<!doctype html>")
    assert 'lang="fr"' in body
    assert "Rapport énergie" in body
    assert "300,0 kWh" in body
    assert "PDF" in body
    assert 'location.href=this.value' in body
    assert "month=2026-11&amp;authSig=x" in body


def test_pdf_report() -> None:
    data = render_pdf(make_report(), "fr")
    assert data.startswith(b"%PDF")
    assert len(data) > 8000


def _flat_report():
    rows = daily(2026, 11, 0.0, days=29)
    rows.append({"start": datetime(2026, 11, 30, tzinfo=TZ).timestamp(), "change": 1.0})
    return make_report(
        devices=[
            {
                "id": "sensor.a",
                "name": "PC",
                "daily_rows": rows,
                "hourly_rows": [],
            }
        ]
    )


def test_html_shows_active_days_and_flat_note() -> None:
    body = render_html(
        _flat_report(),
        "fr",
        {"2026-11": "/home_energy_report/report?month=2026-11&authSig=x"},
        "/home_energy_report/pdf/2026-11?authSig=y",
    )
    assert "Jours actifs" in body
    assert "1/30" in body
    assert "compteur inchangé" in body


def test_pdf_pages_and_text() -> None:
    reader = PdfReader(BytesIO(render_pdf(make_report(), "fr")))
    assert len(reader.pages) == 4
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Détail par appareil" in text
    assert "TV" in text


def test_pdf_shows_flat_note() -> None:
    reader = PdfReader(BytesIO(render_pdf(_flat_report(), "fr")))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Actifs" in text
    assert "compteur inchangé" in text
