"""Charts rendered with Pillow, shared by the HTML panel and the PDF report.

Matplotlib has no musllinux aarch64 wheel for Python 3.14, so Home Assistant OS
on a Raspberry Pi cannot install it. Pillow is already a Home Assistant
dependency, and fpdf2 draws the PDF around these images.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .text import WEEKDAYS_EN, WEEKDAYS_FR, fmt_kwh, fmt_num, month_label, t

FONT_DIR = Path(__file__).parent / "fonts"
WIDTH = 1200
HEIGHT = 520
INK = (38, 50, 56)
MUTED = (96, 125, 139)
GRID = (207, 216, 220)
BLUE = (21, 101, 192)
ORANGE = (239, 108, 0)
EMPTY = (238, 242, 244)
PALETTE = (
    (46, 125, 50),
    (106, 27, 154),
    (0, 131, 143),
    (198, 40, 40),
    (239, 108, 0),
    (78, 52, 46),
    (55, 71, 79),
    (173, 20, 87),
)


SCALE = 2  # Retina screens upscale a 1x PNG and make text and lines blurry.


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default()


class _ScaledDraw:
    """Multiply shape coordinates and widths by SCALE."""

    def __init__(self, draw: ImageDraw.ImageDraw, scale: int) -> None:
        self._draw = draw
        self._scale = scale

    def _scale_points(self, xy):
        if xy and isinstance(xy[0], (tuple, list)):
            return [(x * self._scale, y * self._scale) for x, y in xy]
        return [value * self._scale for value in xy]

    def line(self, points, fill=None, width=1, joint=None) -> None:
        self._draw.line(
            self._scale_points(points),
            fill=fill,
            width=width * self._scale,
            joint=joint,
        )

    def rectangle(self, xy, fill=None, outline=None, width=1) -> None:
        self._draw.rectangle(
            self._scale_points(xy),
            fill=fill,
            outline=outline,
            width=width * self._scale,
        )

    def ellipse(self, xy, fill=None, outline=None, width=1) -> None:
        self._draw.ellipse(
            self._scale_points(xy),
            fill=fill,
            outline=outline,
            width=width * self._scale,
        )

    def rounded_rectangle(
        self, xy, radius=0, fill=None, outline=None, width=1
    ) -> None:
        self._draw.rounded_rectangle(
            self._scale_points(xy),
            radius=radius * self._scale,
            fill=fill,
            outline=outline,
            width=width * self._scale,
        )


class _Chart:
    def __init__(self, width: int = WIDTH, height: int = HEIGHT) -> None:
        self.width = width
        self.height = height
        self.img = Image.new("RGB", (width * SCALE, height * SCALE), "white")
        self._draw = ImageDraw.Draw(self.img)
        self.draw = _ScaledDraw(self._draw, SCALE)

    def text(
        self,
        xy: tuple[float, float],
        value: str,
        size: int = 14,
        color: tuple[int, int, int] = INK,
        bold: bool = False,
        anchor: str = "la",
    ) -> None:
        x, y = xy
        self._draw.text(
            (x * SCALE, y * SCALE),
            value,
            font=_font(size * SCALE, bold),
            fill=color,
            anchor=anchor,
        )

    def width_of(self, value: str, size: int = 14, bold: bool = False) -> int:
        box = self._draw.textbbox((0, 0), value, font=_font(size * SCALE, bold))
        return (box[2] - box[0]) // SCALE

    def png(self) -> bytes:
        buffer = io.BytesIO()
        self.img.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def _nice_max(value: float) -> float:
    if not value or value <= 0 or math.isnan(value):
        return 1.0
    exponent = math.floor(math.log10(value))
    base = 10**exponent
    for multiple in (1, 2, 2.5, 5, 10):
        if value <= multiple * base:
            return multiple * base
    return 10 * base


def _color(ratio: float) -> tuple[int, int, int]:
    ratio = max(0.0, min(1.0, ratio))
    stops = ((255, 255, 204), (65, 182, 196), (8, 29, 88))
    if ratio <= 0.5:
        start, end, factor = stops[0], stops[1], ratio * 2
    else:
        start, end, factor = stops[1], stops[2], (ratio - 0.5) * 2
    return tuple(int(start[i] + (end[i] - start[i]) * factor) for i in range(3))


def _short(name: str, limit: int = 26) -> str:
    return name if len(name) <= limit else f"{name[: limit - 1]}…"


def _frame(
    chart: _Chart,
    title: str,
    subtitle: str | None = None,
    right_margin: int = 30,
) -> tuple[float, float, float, float]:
    chart.text((24, 16), title, 24, INK, bold=True)
    if subtitle:
        chart.text((24, 50), subtitle, 14, MUTED)
    left, top = 90, 100
    right, bottom = chart.width - right_margin, chart.height - 70
    chart.draw.line([(left, top), (left, bottom)], fill=GRID, width=1)
    chart.draw.line([(left, bottom), (right, bottom)], fill=GRID, width=1)
    return left, top, right, bottom


def _y_axis(
    chart: _Chart,
    plot: tuple[float, float, float, float],
    maximum: float,
    lang: str,
) -> None:
    left, top, right, bottom = plot
    step = maximum / 4 if maximum else 0
    digits = max(0, math.ceil(-math.log10(step))) if step > 0 else 0
    for index in range(5):
        value = maximum * index / 4
        y = bottom - (bottom - top) * index / 4
        chart.draw.line([(left, y), (right, y)], fill=GRID, width=1)
        chart.text((left - 10, y), fmt_num(value, lang, digits), 13, MUTED, anchor="rm")


def _price_varies(values: list[float], costs: list[float | None]) -> bool:
    prices = [
        cost / value
        for value, cost in zip(values, costs, strict=False)
        if cost is not None and value > 0
    ]
    return len(prices) > 1 and max(prices) > min(prices) * 1.2


def _legend(chart: _Chart, lang: str, report: dict[str, Any]) -> None:
    symbol = "€" if report.get("currency") == "EUR" else str(report.get("currency", "€"))
    x = chart.width - 210
    chart.draw.rectangle([x, 50, x + 14, 62], fill=BLUE)
    chart.text((x + 20, 56), "kWh", 13, MUTED, anchor="lm")
    chart.draw.line([(x + 76, 56), (x + 92, 56)], fill=ORANGE, width=4)
    chart.text((x + 98, 56), symbol, 13, MUTED, anchor="lm")


def _cost_overlay(
    chart: _Chart,
    plot: tuple[float, float, float, float],
    costs: list[float | None],
    lang: str,
    radius: float = 3.0,
) -> None:
    left, top, right, bottom = plot
    cost_max = _nice_max(max((cost for cost in costs if cost is not None), default=0.0))
    step = cost_max / 4
    digits = max(0, math.ceil(-math.log10(step))) if step > 0 else 0
    for index in range(5):
        y = bottom - (bottom - top) * index / 4
        chart.text(
            (right + 10, y),
            fmt_num(cost_max * index / 4, lang, digits),
            13,
            ORANGE,
            anchor="lm",
        )
    count = max(1, len(costs))
    slot = (right - left) / count
    previous: tuple[float, float] | None = None
    for index, cost in enumerate(costs):
        if cost is None:
            previous = None
            continue
        x = left + slot * index + slot / 2
        y = bottom - (bottom - top) * (cost / cost_max)
        if previous is not None:
            chart.draw.line([previous, (x, y)], fill=ORANGE, width=3)
        chart.draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=ORANGE)
        previous = (x, y)


def _daily(report: dict[str, Any], lang: str) -> _Chart:
    chart = _Chart()
    days = report["grid"].get("days", [])
    values = [day.get("kwh") or 0.0 for day in days]
    costs = [day.get("cost") for day in days]
    show_cost = _price_varies(values, costs)
    plot = _frame(
        chart,
        t(lang, "Consommation journalière", "Daily consumption"),
        month_label(report["month"], lang),
        right_margin=90 if show_cost else 30,
    )
    if show_cost:
        _legend(chart, lang, report)
    left, top, right, bottom = plot
    maximum = _nice_max(max(values, default=0.0))
    _y_axis(chart, plot, maximum, lang)

    count = max(1, len(values))
    slot = (right - left) / count
    bar_width = max(3.0, slot * 0.62)
    for index, value in enumerate(values):
        x = left + slot * index + slot / 2
        y = bottom - (bottom - top) * (value / maximum)
        chart.draw.rectangle([x - bar_width / 2, y, x + bar_width / 2, bottom], fill=BLUE)

    step = max(1, count // 8)
    for index in range(0, count, step):
        x = left + slot * index + slot / 2
        chart.text((x, bottom + 10), str(index + 1), 12, MUTED, anchor="ma")

    if show_cost:
        _cost_overlay(chart, plot, costs, lang)
    return chart


def _months(report: dict[str, Any], lang: str) -> _Chart:
    chart = _Chart()
    months = report.get("months", [])
    values = [item.get("kwh") or 0.0 for item in months]
    costs = [item.get("cost") for item in months]
    show_cost = _price_varies(values, costs)
    plot = _frame(
        chart,
        t(lang, "13 derniers mois", "Last 13 months"),
        t(
            lang,
            "kWh et coût par mois" if show_cost else "kWh par mois",
            "kWh and cost per month" if show_cost else "kWh per month",
        ),
        right_margin=90 if show_cost else 30,
    )
    if show_cost:
        _legend(chart, lang, report)
    left, top, right, bottom = plot
    maximum = _nice_max(max(values, default=0.0))
    _y_axis(chart, plot, maximum, lang)

    count = max(1, len(values))
    slot = (right - left) / count
    bar_width = min(60.0, slot * 0.62)
    for index, value in enumerate(values):
        x = left + slot * index + slot / 2
        y = bottom - (bottom - top) * (value / maximum)
        chart.draw.rectangle([x - bar_width / 2, y, x + bar_width / 2, bottom], fill=BLUE)
        label = month_label(months[index]["month"], lang, short=True)
        chart.text((x, bottom + 10), label, 11, MUTED, anchor="ma")

    if show_cost:
        _cost_overlay(chart, plot, costs, lang, radius=4.0)
    return chart


def _devices(report: dict[str, Any], lang: str) -> _Chart:
    chart = _Chart()
    chart.text(
        (24, 16),
        t(lang, "Consommation par appareil", "Consumption by device"),
        24,
        INK,
        bold=True,
    )
    chart.text((24, 50), month_label(report["month"], lang), 14, MUTED)
    devices = report.get("devices", [])
    if not devices:
        chart.text(
            (chart.width / 2, chart.height / 2),
            t(lang, "Aucun appareil suivi", "No tracked device"),
            18,
            MUTED,
            anchor="mm",
        )
        return chart

    left, top, right, bottom = 260, 100, chart.width - 60, chart.height - 60
    maximum = _nice_max(max((device.get("kwh") or 0.0 for device in devices), default=0.0))
    for index in range(5):
        x = left + (right - left) * index / 4
        chart.draw.line([(x, top), (x, bottom)], fill=GRID, width=1)
        chart.text((x, bottom + 10), fmt_num(maximum * index / 4, lang, 0), 12, MUTED, anchor="ma")

    row_height = (bottom - top) / len(devices)
    bar_height = min(46.0, row_height * 0.56)
    for index, device in enumerate(devices):
        y = top + row_height * index + (row_height - bar_height) / 2
        name = _short(str(device.get("name", "")))
        chart.text((left - 14, y + bar_height / 2), name, 15, INK, anchor="rm")
        value = device.get("kwh") or 0.0
        width = (right - left) * (value / maximum)
        if width > 0:
            chart.draw.rounded_rectangle(
                [left, y, left + width, y + bar_height],
                radius=4,
                fill=PALETTE[index % len(PALETTE)],
            )
        chart.text(
            (left + width + 10, y + bar_height / 2),
            fmt_kwh(value, lang),
            13,
            MUTED,
            anchor="lm",
        )
    return chart


def _profiles(report: dict[str, Any], lang: str) -> _Chart:
    chart = _Chart()
    chart.text(
        (24, 16),
        t(lang, "Profil horaire moyen", "Average hourly profile"),
        24,
        INK,
        bold=True,
    )
    devices = [
        device
        for device in report.get("devices", [])
        if device.get("hourly_days") and device.get("profile")
    ]
    if not devices:
        chart.text(
            (chart.width / 2, chart.height / 2),
            t(lang, "Pas encore de statistiques horaires", "No hourly statistics yet"),
            18,
            MUTED,
            anchor="mm",
        )
        return chart

    for index, device in enumerate(devices[:6]):
        column, row = index % 3, index // 3
        x = 90 + column * 340
        y = 55 + row * 24
        chart.draw.rectangle([x, y - 5, x + 10, y + 5], fill=PALETTE[index % len(PALETTE)])
        chart.text((x + 16, y), _short(str(device.get("name", "")), 24), 12, MUTED, anchor="lm")

    left, top, right, bottom = 80, 120, chart.width - 40, chart.height - 70
    maximum = _nice_max(
        max(
            (value or 0.0 for device in devices for value in device["profile"]),
            default=0.0,
        )
    )
    _y_axis(chart, (left, top, right, bottom), maximum, lang)
    for index in range(0, 24, 3):
        x = left + (right - left) * index / 23
        chart.text((x, bottom + 10), str(index), 12, MUTED, anchor="ma")

    for index, device in enumerate(devices[:6]):
        color = PALETTE[index % len(PALETTE)]
        points = [
            (left + (right - left) * hour / 23, bottom - (bottom - top) * ((value or 0) / maximum))
            for hour, value in enumerate(device["profile"][:24])
        ]
        if len(points) > 1:
            chart.draw.line(points, fill=color, width=3, joint="curve")
        for x, y in points:
            chart.draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=color)
    return chart


def _heatmap(device: dict[str, Any], lang: str, vmax: float | None = None) -> _Chart:
    chart = _Chart(720, 420)
    chart.text((20, 12), _short(str(device.get("name", "")), 34), 20, INK, bold=True)
    chart.text((20, 40), t(lang, "kWh par heure", "kWh per hour"), 12, MUTED)

    left, top = 78, 72
    cell_width = (chart.width - left - 20) / 24
    cell_height = 36.0
    heatmap = device.get("heatmap") or [[None] * 24 for _ in range(7)]
    values = [value for row in heatmap for value in row if value is not None]
    upper = vmax if vmax and vmax > 0 else _nice_max(max(values, default=0.0))
    weekdays = WEEKDAYS_FR if lang == "fr" else WEEKDAYS_EN

    for day in range(7):
        chart.text(
            (left - 8, top + cell_height * day + cell_height / 2),
            weekdays[day],
            12,
            MUTED,
            anchor="rm",
        )
        for hour in range(24):
            value = heatmap[day][hour] if day < len(heatmap) and hour < len(heatmap[day]) else None
            color = EMPTY if value is None else _color(value / upper)
            x = left + cell_width * hour
            y = top + cell_height * day
            chart.draw.rectangle([x, y, x + cell_width, y + cell_height], fill=color, outline="white")

    for hour in (0, 6, 12, 18, 23):
        chart.text(
            (left + cell_width * hour + cell_width / 2, top + cell_height * 7 + 8),
            str(hour),
            11,
            MUTED,
            anchor="ma",
        )

    bar_x = chart.width - 230
    bar_y = chart.height - 30
    bar_width = 190
    for index in range(60):
        x = bar_x + bar_width * index / 60
        chart.draw.rectangle(
            [x, bar_y, x + bar_width / 60 + 1, bar_y + 12],
            fill=_color(index / 59),
        )
    chart.text((bar_x, bar_y - 6), "0", 10, MUTED, anchor="lm")
    chart.text(
        (bar_x + bar_width, bar_y - 6),
        f"{fmt_num(upper, lang, 2)} kWh/h",
        10,
        MUTED,
        anchor="rm",
    )
    return chart


def png_daily(report: dict[str, Any], lang: str) -> bytes:
    return _daily(report, lang).png()


def png_months(report: dict[str, Any], lang: str) -> bytes:
    return _months(report, lang).png()


def png_devices(report: dict[str, Any], lang: str) -> bytes:
    return _devices(report, lang).png()


def png_profiles(report: dict[str, Any], lang: str) -> bytes:
    return _profiles(report, lang).png()


def png_heatmap(device: dict[str, Any], lang: str, vmax: float | None = None) -> bytes:
    return _heatmap(device, lang, vmax).png()
