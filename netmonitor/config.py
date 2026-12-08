"""Pfade, Konstanten, aktive Konfiguration und die Einstellungsdatei (settings.json).

Die Werte in Großbuchstaben sind die gerade gültige Konfiguration. apply() übernimmt
sie aus den Einstellungen; Module lesen sie erst bei Benutzung.
"""

import copy
import ipaddress
import json
import os
import sys
import threading
from pathlib import Path

from .i18n import tr

FROZEN = getattr(sys, "frozen", False)  # gebaute NetMonitor.exe
APP_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent.parent
# Messdaten liegen nie neben dem Programm, damit Updates und Deinstallation sie nicht anfassen.
DATA_DIR = Path(os.environ.get("NETMONITOR_DATA")
                or Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "NetMonitor")
DB_PATH = DATA_DIR / "netmonitor.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
LOG_PATH = DATA_DIR / "netmonitor.log"
TOOLS_DIR = DATA_DIR / "tools"

REPOSITORY = "dwohlgemuth-link/NetMonitor"
FALLBACK_ROUTER = "192.168.1.1"

PINGS_PER_CYCLE = 3
PING_TIMEOUT_MS = 800
PING_SPACING_S = 0.15       # Abstand zweier Sendungen im Messzyklus, über alle Ziele hinweg
DNS_TIMEOUT_S = 2.5
CONFIRM_CYCLES = 2          # so viele Zyklen in Folge, bis ein Vorfall beginnt/endet
SPEEDTEST_STABLE_S = 15     # so lange störungsfrei, bevor ein automatischer Test startet
LEGACY_CYCLE_SECONDS = 3.0  # Messungen ohne gespeichertes Intervall

TARGETS = ("router", "wan", "wan2", "dns")
KNOWN_HOSTS = {"1.1.1.1": "Cloudflare", "1.0.0.1": "Cloudflare", "8.8.8.8": "Google",
               "8.8.4.4": "Google", "9.9.9.9": "Quad9"}

# Neutrale Vorgaben für neue Nutzer. Leerer Modusname = übersetzter Standardname.
DEFAULT_SETTINGS = {
    "language": "auto",
    "router_ip": FALLBACK_ROUTER,
    "wan_ip": "1.1.1.1",
    "wan2_ip": "8.8.8.8",
    "dns_server": "",               # leer = Router
    "dns_names": ["one.one.one.one", "dns.quad9.net"],
    "cycle_seconds": 3,
    "high_ping_ms": 100,
    "provider": "",
    "tariff": "",
    "router_model": "",
    "access_type": "",
    # Mbit/s laut Produktinformationsblatt; 0 = nicht angegeben, dann keine Vertragsbewertung
    "contract": {"down": {"max": 0, "normal": 0, "min": 0}, "up": {"max": 0, "normal": 0, "min": 0}},
    "modes": [{"key": "direct", "name": "", "rated": True},
              {"key": "wireless", "name": "", "rated": False}],
    "mode": "direct",
    # mode: "off" | "fixed" | "random"; alle Zeiten in Minuten
    "speedtest_schedule": {"mode": "fixed", "minutes": 60, "min": 30, "max": 60},
    "notifications": True,
    "ookla_consent": False,
    "tray_hint_shown": False,
    "retention_raw_days": 30,
    "retention_event_days": 90,
    "update_check": True,
    "skipped_version": "",
    "skipped_build": "",
}


class _ModeNames(dict):
    def __missing__(self, key):  # Vorfälle eines inzwischen gelöschten Modus
        return key


def default_mode_name(key: str) -> str:
    return {"direct": tr("Direkt-LAN"), "wireless": tr("WLAN / Repeater")}.get(key, key)


# --- aktive Konfiguration ----------------------------------------------------
ROUTER_IP = DEFAULT_SETTINGS["router_ip"]
WAN_IP = DEFAULT_SETTINGS["wan_ip"]
WAN2_IP = DEFAULT_SETTINGS["wan2_ip"]
DNS_SERVER = ""
DNS_NAMES = tuple(DEFAULT_SETTINGS["dns_names"])
CYCLE_SECONDS = 3.0
HIGH_PING_MS = 100
GAP_SECONDS = 20.0          # längere Messlücke = PC im Standby o. Ä., kein Ausfall
RAW_DAYS = 30
EVENT_DAYS = 90
PROVIDER = TARIFF = ROUTER_MODEL = ACCESS_TYPE = ""
CONTRACT = copy.deepcopy(DEFAULT_SETTINGS["contract"])
MODES = _ModeNames()
RATED_MODES: set = set()
generation = 0              # zählt hoch, wenn sich die Messkonfiguration ändert
_network = None


def dns_server() -> str:
    return DNS_SERVER or ROUTER_IP


def target_label(target: str) -> str:
    if target == "router":
        return f"Router {ROUTER_IP}"
    if target == "dns":
        return tr("DNS-Auflösung")
    ip = WAN_IP if target == "wan" else WAN2_IP
    return f"{KNOWN_HOSTS.get(ip, 'WAN')} {ip}"


def _ip(value, fallback: str) -> str:
    try:
        return str(ipaddress.IPv4Address(str(value).strip()))
    except ValueError:
        return fallback


def _number(value, low, high, fallback):
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return fallback


def apply(data: dict):
    """Einstellungen (vollständiges Dict) als aktive Konfiguration übernehmen."""
    global ROUTER_IP, WAN_IP, WAN2_IP, DNS_SERVER, DNS_NAMES, CYCLE_SECONDS, HIGH_PING_MS
    global GAP_SECONDS, RAW_DAYS, EVENT_DAYS, PROVIDER, TARIFF, ROUTER_MODEL, ACCESS_TYPE
    global generation, _network
    ROUTER_IP = _ip(data.get("router_ip"), FALLBACK_ROUTER)
    WAN_IP = _ip(data.get("wan_ip"), "1.1.1.1")
    WAN2_IP = _ip(data.get("wan2_ip"), "8.8.8.8")
    DNS_SERVER = _ip(data.get("dns_server"), "") if data.get("dns_server") else ""
    DNS_NAMES = tuple(n for n in data.get("dns_names") or () if n) or tuple(DEFAULT_SETTINGS["dns_names"])
    CYCLE_SECONDS = _number(data.get("cycle_seconds"), 2, 30, 3.0)
    HIGH_PING_MS = int(_number(data.get("high_ping_ms"), 20, 2000, 100))
    GAP_SECONDS = max(20.0, 5 * CYCLE_SECONDS)
    RAW_DAYS = int(_number(data.get("retention_raw_days"), 1, 365, 30))
    EVENT_DAYS = int(_number(data.get("retention_event_days"), 7, 3650, 90))
    PROVIDER, TARIFF, ROUTER_MODEL, ACCESS_TYPE = (
        str(data.get(k) or "").strip() for k in ("provider", "tariff", "router_model", "access_type"))
    for direction in ("down", "up"):
        levels = (data.get("contract") or {}).get(direction) or {}
        CONTRACT[direction].update(
            {k: _number(levels.get(k), 0, 1_000_000, 0) for k in ("max", "normal", "min")})
    MODES.clear()
    RATED_MODES.clear()
    for mode in data.get("modes") or DEFAULT_SETTINGS["modes"]:
        key = mode["key"]
        MODES[key] = mode.get("name") or default_mode_name(key)
        if mode.get("rated"):
            RATED_MODES.add(key)
    network = (ROUTER_IP, WAN_IP, WAN2_IP, DNS_SERVER, DNS_NAMES, CYCLE_SECONDS, HIGH_PING_MS)
    if _network is not None and network != _network:
        generation += 1
    _network = network


apply(DEFAULT_SETTINGS)


class Settings:
    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = path
        self._lock = threading.Lock()
        self._data = copy.deepcopy(DEFAULT_SETTINGS)
        self.first_run = not path.exists()
        try:
            self._data.update(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        keys = [m["key"] for m in self._data.get("modes") or []]
        if not keys:
            self._data["modes"] = copy.deepcopy(DEFAULT_SETTINGS["modes"])
            keys = [m["key"] for m in self._data["modes"]]
        if self._data.get("mode") not in keys:
            self._data["mode"] = keys[0]

    def data(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def get(self, key):
        with self._lock:
            return copy.deepcopy(self._data.get(key))

    def set(self, key, value):
        self.update({key: value})

    def update(self, values: dict):
        with self._lock:
            self._data.update(values)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
