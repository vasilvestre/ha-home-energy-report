"""Constants for Home Energy Report."""

DOMAIN = "home_energy_report"
NAME = "Home Energy Report"
VERSION = "0.1.0"

PANEL_URL_PATH = "energy-report"
PANEL_ICON = "mdi:file-chart-outline"
VIEW_BASE = "/home_energy_report"
REPORT_VIEW = f"{VIEW_BASE}/report"
PDF_VIEW = f"{VIEW_BASE}/pdf"
PANEL_VIEW = f"{VIEW_BASE}/panel.js"

STORAGE_DIR = "home_energy_report"
SHARE_DIR = "/share/home_energy_report"

CONF_NOTIFY_SERVICE = "notify_service"
DEFAULT_MONTHS_BACK = 12
MAX_MONTHS_BACK = 36
