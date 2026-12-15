# Home Energy Report

[![Validate](https://github.com/vasilvestre/ha-home-energy-report/actions/workflows/validate.yml/badge.svg)](https://github.com/vasilvestre/ha-home-energy-report/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/vasilvestre/ha-home-energy-report)](https://github.com/vasilvestre/ha-home-energy-report/releases)

Monthly energy report for Home Assistant. It adds an **Energy report** panel to
the sidebar and writes a PDF every month.

The report shows:

- grid consumption and cost for the month;
- the previous month, the same month last year, and the 12-month average;
- per-device consumption, estimated cost, and share;
- daily bars, a 13-month trend, hourly profiles, and a weekday by hour heatmap;
- data-quality notes (missing days, meter resets, devices added mid-month).

## Requirements

- Home Assistant 2026.11 or later on Home Assistant OS.
- The Energy dashboard configured with a grid source.
- Long-term statistics (the recorder).

The integration reads the same sources as the Energy dashboard. Add your Linky
meter and your smart plugs there first.

## Install

1. Open **Settings > Devices & services > Marketplace**.
2. Add this repository as a custom repository:
   `https://github.com/vasilvestre/ha-home-energy-report`.
3. Install **Home Energy Report** and restart Home Assistant.
4. Add the integration from **Settings > Devices & services**.
5. Open the **Energy report** panel in the sidebar.

The integration generates the previous month at setup and then on the first day
of each month at 06:00.

## Options

Choose a `notify` service for the monthly summary. Leave it empty to use a
persistent notification.

## Services

`home_energy_report.generate`

| Field | Description |
|---|---|
| `month` | Month in `YYYY-MM` format. Defaults to the previous month. |

`home_energy_report.backfill`

| Field | Description |
|---|---|
| `months` | Number of months to generate, from 1 to 36. Defaults to 12. |

Example:

```yaml
action: home_energy_report.backfill
data:
  months: 12
```

## PDF

The PDF is written to `/share/home_energy_report/YYYY-MM.pdf` on Home Assistant
OS. Read it with Samba, the File editor, or any add-on that can open `/share`.
The monthly notification includes the path.

The file is also available in the panel through the **PDF** button, behind the
normal Home Assistant login. The HTML report is never public.

## Cost model

The grid cost comes from the cost statistic configured in the Energy dashboard.
If the grid source has no cost statistic, the integration uses
`number_energy_price`, then `entity_energy_price`.

Devices have no cost statistic in Home Assistant. The integration estimates
their cost with the month average price:

```
device cost = device kWh * (grid cost / grid kWh)
```

That estimate is exact only for a flat tariff. It does not split subscription
fees or peak/off-peak prices.

The grid meter from Enedis is daily, so the global report has no hourly detail.
Hourly profiles and heatmaps come from per-device statistics.

## Data

Reports are stored as JSON in `<config>/home_energy_report/`. Delete a JSON file
to force a rebuild from the recorder statistics with
`home_energy_report.generate`.

The integration uses the `energy`, `recorder`, `http`, `frontend`, and
`panel_custom` components. It adds `fpdf2` to the Home Assistant Python
environment and uses the Pillow copy already bundled with Home Assistant to
draw the charts. This keeps every architecture working, including aarch64.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
.venv/bin/ruff check .
```

The suite has unit tests for the pure aggregation and rendering code, and
functional tests that load the integration in a Home Assistant test instance.
The functional tests use an in-memory recorder and skip the frontend
dependencies, which the test harness does not ship. CI runs `hassfest` and the
HACS validation in addition to the tests.

## License

MIT. See `LICENSE`.
