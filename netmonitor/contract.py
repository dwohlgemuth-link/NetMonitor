"""Bewertung gemessener Datenraten gegen die Vertragswerte (TKG / Bundesnetzagentur).

Kriterien nach Allgemeinverfügung Vfg. 99/2021 (Festnetz). Die Auswertung hier ist
nur orientierend: Den Nachweis nach § 57 Abs. 4 TKG erbringt allein die
Messkampagne mit der Breitbandmessung-Desktop-App.
"""

from datetime import datetime

from . import config
from .i18n import N_, tr

# Diese Texte stehen so in der Datenbank; übersetzt wird erst bei der Anzeige.
OK = N_("Vertragswerte erfüllt")
BELOW_NORMAL = N_("Unter Normalwert")
BELOW_MIN = N_("Unter Mindestwert")
NOT_RATED = N_("Ohne Vertragsbewertung")
FAILED = N_("Speedtest fehlgeschlagen")
INVALID_VALUES = N_("Speedtest CLI lieferte unmögliche Werte")


def status_text(status: str) -> str:
    if status.startswith(FAILED):
        return tr(FAILED) + status[len(FAILED):]
    return tr(status)


def has_terms(contract: dict) -> bool:
    return any(contract[d][k] for d in ("down", "up") for k in ("max", "normal", "min"))


def rate(value: float, levels: dict) -> str:
    if value < levels["min"]:
        return BELOW_MIN
    if value < levels["normal"]:
        return BELOW_NORMAL
    return OK


def comparable(mode: str, medium: str | None, vpn=None) -> bool:
    """Nur Messungen direkt am Router per LAN und ohne VPN sagen etwas über den Anschluss aus."""
    return mode in config.RATED_MODES and medium != "WLAN" and not vpn


def evaluate(down: float, up: float, contract: dict, mode: str, medium=None, vpn=None) -> str:
    if not comparable(mode, medium, vpn) or not has_terms(contract):
        return NOT_RATED
    ratings = (rate(down, contract["down"]), rate(up, contract["up"]))
    for level in (BELOW_MIN, BELOW_NORMAL):
        if level in ratings:
            return level
    return OK


def criteria(tests: list[dict], direction: str, contract: dict) -> dict:
    """Die drei Kriterien der Vfg. 99/2021 auf die vorhandenen Messungen angewendet.

    tests: erfolgreiche, vergleichbare Messungen; direction: "down" oder "up".
    """
    levels = contract[direction]
    days: dict = {}
    for test in tests:
        day = datetime.fromtimestamp(test["ts"]).date()
        days.setdefault(day, []).append(test[f"{direction}_mbps"])
    values = [v for day in days.values() for v in day]
    return {
        "days": len(days),
        "count": len(values),
        "days_reaching_90_max": sum(max(day) >= 0.9 * levels["max"] for day in days.values()),
        "share_normal": sum(v >= levels["normal"] for v in values) / len(values) if values else None,
        "days_below_min": sum(min(day) < levels["min"] for day in days.values()),
    }
