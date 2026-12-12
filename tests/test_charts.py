"""Chart rendering, including empty and missing data."""

from __future__ import annotations

from helpers import make_report

from custom_components.home_energy_report import charts

PNG = b"\x89PNG\r\n\x1a\n"


def test_all_charts_render_png() -> None:
    report = make_report()
    outputs = (
        charts.png_daily(report, "fr"),
        charts.png_months(report, "fr"),
        charts.png_devices(report, "fr"),
        charts.png_profiles(report, "fr"),
    )
    for data in outputs:
        assert data.startswith(PNG)
        assert len(data) > 500


def test_heatmap_renders_none_cells() -> None:
    device = {
        "name": "Vide",
        "heatmap": [[None] * 24 for _ in range(7)],
        "profile": [None] * 24,
    }
    data = charts.png_heatmap(device, "fr", None)
    assert data.startswith(PNG)


def test_charts_without_devices_do_not_crash() -> None:
    report = make_report(devices=[])
    assert charts.png_devices(report, "fr").startswith(PNG)
    assert charts.png_profiles(report, "fr").startswith(PNG)


def test_charts_without_cost() -> None:
    report = make_report(grid_cost_rows=[])
    data = charts.png_daily(report, "fr")
    assert data.startswith(PNG)
