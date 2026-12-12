"""Localized text and number formatting shared by HTML and PDF renderers."""

from __future__ import annotations

import datetime as dt
from typing import Any

MONTHS_EN_SHORT = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
MONTHS_FR_SHORT = (
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)
WEEKDAYS_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAYS_FR = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")


def t(lang: str, fr: str, en: str) -> str:
    """Return the French text when lang is French, else English."""
    return fr if lang == "fr" else en


def fmt_num(value: float | None, lang: str, digits: int = 1) -> str:
    """Format a number with a space thousands separator and a local decimal comma."""
    if value is None:
        return "—"
    text = f"{value:,.{digits}f}"
    text = text.replace(",", " ")
    if lang == "fr":
        text = text.replace(".", ",")
    return text


def fmt_kwh(value: float | None, lang: str, digits: int = 1) -> str:
    return f"{fmt_num(value, lang, digits)} kWh"


def fmt_money(value: float | None, currency: str, lang: str) -> str:
    if value is None:
        return "—"
    if currency == "EUR":
        return f"{fmt_num(value, lang, 2)} €"
    return f"{fmt_num(value, lang, 2)} {currency}"


def fmt_price(value: float | None, currency: str, lang: str) -> str:
    if value is None:
        return "—"
    if currency == "EUR":
        return f"{fmt_num(value, lang, 3)} €/kWh"
    return f"{fmt_num(value, lang, 3)} {currency}/kWh"


def fmt_delta(value: float | None, lang: str) -> str:
    if value is None:
        return "—"
    sign = "+" if value >= 0 else ""
    return f"{sign}{fmt_num(value, lang, 1)} %"


def fmt_date(value: str, lang: str) -> str:
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        return value
    if lang == "fr":
        return parsed.strftime("%d/%m/%Y")
    return parsed.isoformat()


def month_label(month: str, lang: str, short: bool = False) -> str:
    year, mon = (int(part) for part in month.split("-"))
    names = (
        MONTHS_FR_SHORT if short else (
            "janvier",
            "février",
            "mars",
            "avril",
            "mai",
            "juin",
            "juillet",
            "août",
            "septembre",
            "octobre",
            "novembre",
            "décembre",
        )
    ) if lang == "fr" else (
        MONTHS_EN_SHORT
        if short
        else (
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        )
    )
    name = names[mon - 1]
    if short:
        return f"{name} {str(year)[2:]}"
    return f"{name} {year}"


def describe_notes(report: dict[str, Any], lang: str) -> list[str]:
    """Turn note codes into human sentences."""
    lines: list[str] = []
    for note in report.get("notes", []):
        code = note.get("code")
        if code == "grid_missing_days":
            days = note.get("days", 0)
            lines.append(
                t(
                    lang,
                    f"{days} jour(s) sans donnée du compteur global pour ce mois.",
                    f"{days} day(s) without grid data this month.",
                )
            )
        elif code == "resets":
            count = note.get("count", 0)
            lines.append(
                t(
                    lang,
                    f"{count} remise(s) à zéro détectée(s), les valeurs négatives sont ignorées.",
                    f"{count} meter reset(s) detected, negative changes are ignored.",
                )
            )
        elif code == "grid_daily_only":
            lines.append(
                t(
                    lang,
                    "Le compteur global est journalier (données Enedis), sans détail horaire.",
                    "The grid meter is daily only (Enedis data), with no hourly detail.",
                )
            )
        elif code == "device_cost_estimate":
            lines.append(
                t(
                    lang,
                    "Le coût par appareil est estimé avec le prix moyen du mois "
                    "(coût global divisé par les kWh).",
                    "Per-device cost is estimated with the month average price "
                    "(grid cost divided by kWh).",
                )
            )
        elif code == "no_devices":
            lines.append(
                t(
                    lang,
                    "Aucun appareil individuel n'est configuré dans l'Energy dashboard.",
                    "No individual device is configured in the Energy dashboard.",
                )
            )
        elif code == "device_started":
            lines.append(
                t(
                    lang,
                    f"{note.get('name')} : données disponibles depuis le "
                    f"{fmt_date(str(note.get('date')), lang)} seulement.",
                    f"{note.get('name')}: data available only since "
                    f"{fmt_date(str(note.get('date')), lang)}.",
                )
            )
        elif code == "device_no_hourly":
            lines.append(
                t(
                    lang,
                    f"{note.get('name')} : pas de statistiques horaires, "
                    "le profil et la heatmap sont vides.",
                    f"{note.get('name')}: no hourly statistics, "
                    "the profile and heatmap are empty.",
                )
            )
        elif code == "device_flat":
            lines.append(
                t(
                    lang,
                    f"{note.get('name')} : compteur inchangé sur "
                    f"{note.get('days', 0)} jour(s), données possiblement incomplètes.",
                    f"{note.get('name')}: meter unchanged for "
                    f"{note.get('days', 0)} day(s), data may be incomplete.",
                )
            )
        elif code == "device_sum_exceeds_grid":
            lines.append(
                t(
                    lang,
                    "La somme des appareils dépasse le compteur global, "
                    "les données sont probablement partielles.",
                    "Device totals exceed the grid meter, the data is probably partial.",
                )
            )
    return lines
