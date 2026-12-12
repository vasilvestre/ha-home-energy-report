"""Four-page A4 PDF report, rendered with fpdf2 around the Pillow charts."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fpdf import FPDF
from PIL import Image

from . import charts
from .text import (
    describe_notes,
    fmt_delta,
    fmt_kwh,
    fmt_money,
    fmt_num,
    fmt_price,
    month_label,
    t,
)

FONT_DIR = Path(__file__).parent / "fonts"
PAGE_WIDTH = 210
MARGIN = 14
CONTENT = PAGE_WIDTH - 2 * MARGIN


class _Report(FPDF):
    def __init__(self, report: dict[str, Any], lang: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.report = report
        self.lang = lang
        self.set_margins(MARGIN, MARGIN, MARGIN)
        self.set_auto_page_break(True, 16)
        self.add_font("DejaVu", "", str(FONT_DIR / "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", str(FONT_DIR / "DejaVuSans-Bold.ttf"))
        self.set_font("DejaVu", "", 10)

    def header(self) -> None:
        self.set_font("DejaVu", "B", 14)
        self.set_text_color(21, 101, 192)
        self.cell(0, 8, "Home Energy Report")
        self.set_font("DejaVu", "", 10)
        self.set_text_color(38, 50, 56)
        self.set_xy(PAGE_WIDTH - MARGIN - 60, 14)
        self.cell(60, 8, month_label(self.report["month"], self.lang), align="R")
        self.set_draw_color(207, 216, 220)
        self.line(MARGIN, 24, PAGE_WIDTH - MARGIN, 24)
        self.set_y(30)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("DejaVu", "", 7)
        self.set_text_color(120, 144, 156)
        self.cell(
            0,
            6,
            f"{t(self.lang, 'Rapport énergie', 'Energy report')} · {self.page_no()}/{{nb}}",
            align="C",
        )


def _image(pdf: FPDF, data: bytes, x: float, y: float, width: float) -> None:
    pdf.image(Image.open(io.BytesIO(data)), x=x, y=y, w=width)


def _truncate(value: str, limit: int = 28) -> str:
    return value if len(value) <= limit else f"{value[: limit - 1]}…"


def _summary(pdf: _Report, report: dict[str, Any], lang: str) -> None:
    grid = report["grid"]
    currency = report["currency"]
    cards = (
        (t(lang, "Consommation", "Consumption"), fmt_kwh(grid["kwh"], lang)),
        (t(lang, "Coût", "Cost"), fmt_money(grid["cost"], currency, lang)),
        (t(lang, "Prix moyen", "Average price"), fmt_price(grid["avg_price"], currency, lang)),
        (t(lang, "vs mois précédent", "vs previous month"), fmt_delta(grid["delta_pct"], lang)),
    )
    x = MARGIN
    y = 32
    width = (CONTENT - 12) / 4
    for label, value in cards:
        pdf.set_fill_color(245, 247, 249)
        pdf.set_draw_color(224, 230, 234)
        pdf.rect(x, y, width, 24, "DF")
        pdf.set_xy(x + 3, y + 4)
        pdf.set_font("DejaVu", "B", 12)
        pdf.set_text_color(38, 50, 56)
        pdf.cell(width - 6, 8, value)
        pdf.set_xy(x + 3, y + 14)
        pdf.set_font("DejaVu", "", 7)
        pdf.set_text_color(96, 125, 139)
        pdf.cell(width - 6, 5, label)
        x += width + 4

    lines: list[str] = []
    if grid["prev_kwh"] is not None:
        lines.append(
            f"{t(lang, 'Mois précédent', 'Previous month')} : "
            f"{fmt_kwh(grid['prev_kwh'], lang)} · "
            f"{fmt_money(grid['prev_cost'], currency, lang)}"
        )
    if grid["last_year_kwh"] is not None:
        lines.append(
            f"{t(lang, 'Même mois l’an dernier', 'Same month last year')} : "
            f"{fmt_kwh(grid['last_year_kwh'], lang)} · "
            f"{fmt_money(grid['last_year_cost'], currency, lang)}"
        )
    if grid["avg12_kwh"] is not None:
        lines.append(
            f"{t(lang, 'Moyenne 12 mois', '12-month average')} : "
            f"{fmt_kwh(grid['avg12_kwh'], lang)} · "
            f"{fmt_money(grid['avg12_cost'], currency, lang)}"
        )
    if (report.get("untracked", {}).get("kwh") or 0) > 0:
        lines.append(
            f"{t(lang, 'Non mesuré', 'Untracked')} : "
            f"{fmt_kwh(report['untracked']['kwh'], lang)} · "
            f"{fmt_money(report['untracked']['cost'], currency, lang)}"
        )
    pdf.set_y(60)
    pdf.set_font("DejaVu", "", 9)
    pdf.set_text_color(38, 50, 56)
    pdf.multi_cell(0, 5, "\n".join(lines))
    _image(pdf, charts.png_daily(report, lang), MARGIN, pdf.get_y() + 4, CONTENT)


def _devices_page(pdf: _Report, report: dict[str, Any], lang: str) -> None:
    devices = report.get("devices", [])
    pdf.set_font("DejaVu", "B", 16)
    pdf.set_text_color(38, 50, 56)
    pdf.cell(0, 8, t(lang, "Détail par appareil", "Device detail"))
    pdf.ln(12)

    if not devices:
        pdf.set_font("DejaVu", "", 10)
        pdf.multi_cell(
            0,
            5,
            t(
                lang,
                "Aucun appareil individuel n’est configuré dans le tableau de bord Énergie.",
                "No individual device is configured in the Energy dashboard.",
            ),
        )
        return

    widths = (52, 28, 32, 20, 28, 22)
    headers = (
        t(lang, "Appareil", "Device"),
        "kWh",
        t(lang, "Coût", "Cost"),
        t(lang, "Part", "Share"),
        t(lang, "Mois préc.", "Prev. month"),
        t(lang, "Actifs", "Active"),
    )
    pdf.set_font("DejaVu", "B", 8)
    pdf.set_fill_color(232, 240, 254)
    pdf.set_text_color(21, 101, 192)
    for width, title in zip(widths, headers, strict=True):
        pdf.cell(width, 7, title, border="B", fill=True, align="L" if title == headers[0] else "R")
    pdf.ln()

    currency = report["currency"]
    pdf.set_font("DejaVu", "", 8)
    pdf.set_text_color(38, 50, 56)
    for index, device in enumerate(devices):
        pdf.set_fill_color(248, 250, 251) if index % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        share = (
            f"{fmt_num(device['share_pct'], lang, 1)} %"
            if device["share_pct"] is not None
            else "—"
        )
        cells = (
            _truncate(str(device.get("name", ""))),
            fmt_num(device["kwh"], lang, 1),
            fmt_money(device["cost"], currency, lang),
            share,
            fmt_num(device["prev_kwh"], lang, 1),
            str(device.get("active_days", device.get("days_with_data", 0))),
        )
        aligns = ("L", "R", "R", "R", "R", "R")
        for width, value, align in zip(widths, cells, aligns, strict=True):
            pdf.cell(width, 6.5, value, border="B", fill=True, align=align)
        pdf.ln()

    y = pdf.get_y() + 4
    _image(pdf, charts.png_devices(report, lang), MARGIN, y, CONTENT)
    _image(pdf, charts.png_profiles(report, lang), MARGIN, y + 82, CONTENT)


def _heatmaps(pdf: _Report, report: dict[str, Any], lang: str) -> None:
    pdf.set_font("DejaVu", "B", 16)
    pdf.set_text_color(38, 50, 56)
    pdf.cell(0, 8, t(lang, "Profils horaires", "Hourly profiles"))
    pdf.ln(12)
    devices = [
        device
        for device in report.get("devices", [])
        if device.get("hourly_days") and device.get("heatmap")
    ]
    if not devices:
        pdf.set_font("DejaVu", "", 10)
        pdf.multi_cell(
            0,
            5,
            t(
                lang,
                "Pas encore de statistiques horaires pour les appareils.",
                "No hourly statistics for the devices yet.",
            ),
        )
        return
    values = [value for device in devices for row in device["heatmap"] for value in row if value]
    vmax = max(values, default=1.0)
    width = (CONTENT - 6) / 2
    for index, device in enumerate(devices[:6]):
        column, row = index % 2, index // 2
        _image(
            pdf,
            charts.png_heatmap(device, lang, vmax),
            MARGIN + column * (width + 6),
            44 + row * 58,
            width,
        )
    pdf.set_y(222)
    pdf.set_font("DejaVu", "", 8)
    pdf.set_text_color(96, 125, 139)
    pdf.multi_cell(
        0,
        4,
        t(
            lang,
            f"Échelle commune : 0 à {fmt_num(vmax, lang, 2)} kWh/h. "
            "Chaque case est la moyenne de l’heure sur le mois.",
            f"Shared scale: 0 to {fmt_num(vmax, lang, 2)} kWh/h. "
            "Each cell is the month average for that hour.",
        ),
    )


def _months_page(pdf: _Report, report: dict[str, Any], lang: str) -> None:
    pdf.set_font("DejaVu", "B", 16)
    pdf.set_text_color(38, 50, 56)
    pdf.cell(0, 8, t(lang, "13 derniers mois", "Last 13 months"))
    pdf.ln(12)
    _image(pdf, charts.png_months(report, lang), MARGIN, pdf.get_y(), CONTENT)
    pdf.set_y(124)
    pdf.set_font("DejaVu", "B", 12)
    pdf.cell(0, 7, t(lang, "Notes", "Notes"))
    pdf.ln(9)
    pdf.set_font("DejaVu", "", 8)
    pdf.set_text_color(38, 50, 56)
    notes = describe_notes(report, lang)
    pdf.multi_cell(0, 4.5, "\n".join(f"• {note}" for note in notes) if notes else "—")
    pdf.ln(3)
    pdf.set_font("DejaVu", "", 7)
    pdf.set_text_color(120, 144, 156)
    pdf.multi_cell(
        0,
        4,
        t(
            lang,
            "Sources : tableau de bord Énergie et statistiques du recorder. "
            "Le coût par appareil est estimé au prix moyen du mois.",
            "Sources: Energy dashboard and recorder statistics. "
            "Device costs are estimated at the month average price.",
        ),
    )


def render_pdf(report: dict[str, Any], lang: str = "fr") -> bytes:
    pdf = _Report(report, lang)
    pdf.alias_nb_pages()
    pdf.add_page()
    _summary(pdf, report, lang)
    pdf.add_page()
    _devices_page(pdf, report, lang)
    pdf.add_page()
    _heatmaps(pdf, report, lang)
    pdf.add_page()
    _months_page(pdf, report, lang)
    return bytes(pdf.output())
