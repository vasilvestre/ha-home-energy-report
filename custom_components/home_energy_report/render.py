"""HTML report rendered from the stored JSON."""

from __future__ import annotations

import base64
import datetime as dt
import html
from typing import Any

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

CSS = """
:root {
  color-scheme: light dark;
  --bg: #f4f6f8;
  --card: #ffffff;
  --text: #263238;
  --muted: #607d8b;
  --border: #e0e6ea;
  --accent: #1565c0;
  --good: #2e7d32;
  --bad: #c62828;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #12181c;
    --card: #1c2429;
    --text: #eceff1;
    --muted: #90a4ae;
    --border: #37474f;
    --accent: #64b5f6;
  }
  img { background: #fff; }
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 16px;
  background: var(--bg);
  color: var(--text);
  font: 15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
header {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 18px;
}
h1 { margin: 0; font-size: 1.5rem; }
h2 { margin: 0 0 10px; font-size: 1.05rem; }
.sub { margin: 2px 0 0; color: var(--muted); }
.actions { display: flex; gap: 8px; align-items: center; }
select, a.button {
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--card);
  color: var(--text);
  padding: 8px 12px;
  font: inherit;
}
a.button { text-decoration: none; color: var(--accent); font-weight: 600; }
main { display: grid; gap: 14px; max-width: 1100px; margin: 0 auto; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
.card {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 14px;
}
.card .value { font-size: 1.5rem; font-weight: 700; }
.card .label { color: var(--muted); font-size: .82rem; }
.good { color: var(--good); }
.bad { color: var(--bad); }
.chart { width: 100%; height: auto; display: block; border-radius: 8px; }
.two { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
table { width: 100%; border-collapse: collapse; font-size: .88rem; }
th, td { padding: 7px 8px; border-bottom: 1px solid var(--border); text-align: right; }
th:first-child, td:first-child { text-align: left; }
thead th { color: var(--muted); font-weight: 600; }
.scroll { overflow-x: auto; }
.heatmaps { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }
.muted { color: var(--muted); }
ul.notes { margin: 0; padding-left: 20px; }
ul.notes li { margin: 4px 0; }
footer { max-width: 1100px; margin: 18px auto 0; color: var(--muted); font-size: .8rem; }
@media (max-width: 480px) {
  body { padding: 10px; }
  h1 { font-size: 1.25rem; }
  .card .value { font-size: 1.25rem; }
}
"""


def _img(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _generated(value: str) -> str:
    try:
        return dt.datetime.fromisoformat(value).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return value


def render_html(
    report: dict[str, Any],
    lang: str,
    month_urls: dict[str, str],
    pdf_url: str,
) -> str:
    """Render a standalone HTML report with embedded charts."""
    from . import charts

    esc = html.escape
    month = report["month"]
    grid = report["grid"]
    currency = report["currency"]
    title = t(lang, "Rapport énergie", "Energy report")
    month_text = month_label(month, lang)

    options = "".join(
        f'<option value="{esc(url)}"{" selected" if item == month else ""}>'
        f"{esc(month_label(item, lang))}</option>"
        for item, url in month_urls.items()
    )

    delta = grid["delta_pct"]
    delta_class = "good" if delta is not None and delta < 0 else ("bad" if delta else "")
    delta_text = fmt_delta(delta, lang)

    cards = f"""
    <section class="cards">
      <div class="card"><div class="value">{fmt_kwh(grid["kwh"], lang)}</div>
        <div class="label">{t(lang, "Consommation du mois", "Month consumption")}</div></div>
      <div class="card"><div class="value">{fmt_money(grid["cost"], currency, lang)}</div>
        <div class="label">{t(lang, "Coût du mois", "Month cost")}</div></div>
      <div class="card"><div class="value">{fmt_price(grid["avg_price"], currency, lang)}</div>
        <div class="label">{t(lang, "Prix moyen", "Average price")}</div></div>
      <div class="card"><div class="value {delta_class}">{delta_text}</div>
        <div class="label">{t(lang, "vs mois précédent", "vs previous month")}</div></div>
    </section>
    """

    comparisons = f"""
    <section class="card">
      <h2>{t(lang, "Comparaisons", "Comparisons")}</h2>
      <div class="scroll"><table>
        <thead><tr>
          <th></th><th>{t(lang, "kWh", "kWh")}</th><th>{t(lang, "Coût", "Cost")}</th>
        </tr></thead>
        <tbody>
          <tr><td>{t(lang, "Mois précédent", "Previous month")}</td>
            <td>{fmt_kwh(grid["prev_kwh"], lang)}</td>
            <td>{fmt_money(grid["prev_cost"], currency, lang)}</td></tr>
          <tr><td>{t(lang, "Même mois l'an dernier", "Same month last year")}</td>
            <td>{fmt_kwh(grid["last_year_kwh"], lang)}</td>
            <td>{fmt_money(grid["last_year_cost"], currency, lang)}</td></tr>
          <tr><td>{t(lang, "Moyenne 12 mois", "12-month average")}</td>
            <td>{fmt_kwh(grid["avg12_kwh"], lang)}</td>
            <td>{fmt_money(grid["avg12_cost"], currency, lang)}</td></tr>
        </tbody>
      </table></div>
    </section>
    """

    devices = report["devices"]
    if devices:
        rows = "".join(
            f"<tr><td>{esc(device['name'])}</td>"
            f"<td>{fmt_kwh(device['kwh'], lang)}</td>"
            f"<td>{fmt_money(device['cost'], currency, lang)}</td>"
            f"<td>{fmt_num(device['share_pct'], lang)} %</td>"
            f"<td>{fmt_kwh(device['prev_kwh'], lang)}</td>"
            f"<td>{device.get('active_days', device.get('days_with_data', 0))}/{len(grid['days'])}</td></tr>"
            for device in devices
        )
        table = f"""
        <section class="card">
          <h2>{t(lang, "Détail par appareil", "Per-device detail")}</h2>
          <div class="scroll"><table>
            <thead><tr>
              <th>{t(lang, "Appareil", "Device")}</th>
              <th>{t(lang, "kWh", "kWh")}</th>
              <th>{t(lang, "Coût estimé", "Estimated cost")}</th>
              <th>{t(lang, "Part", "Share")}</th>
              <th>{t(lang, "Mois précédent", "Previous month")}</th>
              <th>{t(lang, "Jours actifs", "Active days")}</th>
            </tr></thead>
            <tbody>{rows}</tbody>
          </table></div>
        </section>
        """
        heatmap_max = _heatmap_max(devices)
        heatmaps = "".join(
            f'<div class="card"><img class="chart" alt="{esc(device["name"])}" '
            f'src="{_img(charts.png_heatmap(device, lang, heatmap_max))}"></div>'
            for device in devices
        )
        hourly = f"""
        <section class="card">
          <h2>{t(lang, "Profils et heatmaps horaires", "Hourly profiles and heatmaps")}</h2>
          <img class="chart" alt="" src="{_img(charts.png_profiles(report, lang))}">
          <div class="heatmaps" style="margin-top:12px">{heatmaps}</div>
        </section>
        """
    else:
        table = ""
        hourly = ""

    notes = describe_notes(report, lang)
    notes_html = (
        "<ul class=\"notes\">"
        + "".join(f"<li>{esc(line)}</li>" for line in notes)
        + "</ul>"
        if notes
        else ""
    )

    untracked = report["untracked"]
    untracked_html = ""
    if devices:
        untracked_html = (
            f'<p class="muted">{t(lang, "Non mesuré", "Untracked")} : '
            f'{fmt_kwh(untracked["kwh"], lang)} · '
            f'{fmt_money(untracked["cost"], currency, lang)}</p>'
        )

    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} — {esc(month_text)}</title>
<style>{CSS}</style>
</head>
<body>
<header>
  <div>
    <h1>{esc(title)}</h1>
    <p class="sub">{esc(month_text)}</p>
  </div>
  <div class="actions">
    <select aria-label="{esc(t(lang, "Choisir le mois", "Choose month"))}"
      onchange="location.href=this.value">{options}</select>
    <a class="button" href="{esc(pdf_url)}">PDF</a>
  </div>
</header>
<main>
  {cards}
  {comparisons}
  <section class="card">
    <h2>{t(lang, "Jour par jour", "Day by day")}</h2>
    <img class="chart" alt="" src="{_img(charts.png_daily(report, lang))}">
  </section>
  <section class="card">
    <h2>{t(lang, "Tendance sur 13 mois", "13-month trend")}</h2>
    <img class="chart" alt="" src="{_img(charts.png_months(report, lang))}">
  </section>
  {table}
  {untracked_html}
  {hourly}
  <section class="card">
    <h2>{t(lang, "Notes", "Notes")}</h2>
    {notes_html}
  </section>
</main>
<footer>
  {esc(t(lang, "Données : Energy dashboard (compteur global et appareils).", "Data: Energy dashboard (grid meter and devices)."))}
  {esc(t(lang, "Généré le", "Generated"))} {esc(_generated(report["generated_at"]))}.
</footer>
</body>
</html>
"""


def _heatmap_max(devices: list[dict[str, Any]]) -> float | None:
    values = [
        value
        for device in devices
        for row in device.get("heatmap", [])
        for value in row
        if value is not None
    ]
    return max(values) if values else None
