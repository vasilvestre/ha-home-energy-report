"""HTML and PDF smoke tests."""

from __future__ import annotations

from helpers import make_report

from custom_components.home_energy_report.pdf import render_pdf
from custom_components.home_energy_report.render import render_html


def test_html_report() -> None:
    report = make_report()
    body = render_html(
        report,
        "fr",
        ["2026-11"],
        "/home_energy_report/pdf/2026-11",
    )
    assert body.startswith("<!doctype html>")
    assert 'lang="fr"' in body
    assert "Rapport énergie" in body
    assert "300,0 kWh" in body
    assert "PDF" in body


def test_pdf_report() -> None:
    data = render_pdf(make_report(), "fr")
    assert data.startswith(b"%PDF")
    assert len(data) > 8000
