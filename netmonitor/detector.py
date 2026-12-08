"""Reine Logik der Ausfallerkennung (ohne Netzwerk und Datenbank, testbar)."""

from dataclasses import dataclass

from . import config
from .i18n import N_, tr


@dataclass
class Probe:
    """Ergebnis eines Messzyklus für ein Ziel."""

    sent: int
    received: int
    latency_ms: float | None
    resolved: bool = True   # nur für das DNS-Ziel relevant
    dns_ms: float | None = None
    rtts: tuple = ()        # Umlaufzeiten der beantworteten Pings in ms

    @property
    def loss_pct(self) -> float:
        return 100.0 * (self.sent - self.received) / self.sent if self.sent else 100.0

    @property
    def status(self) -> str:
        if not self.resolved:
            return "dns_fail"
        if not self.received:
            return "timeout"
        if self.latency_ms is not None and self.latency_ms > config.HIGH_PING_MS:
            return "high"
        return "ok"


# Kategorie -> (Ursachentext, ist Totalausfall). Reihenfolge = Rang für die Blocküberschrift.
CATEGORIES = {
    "local": (N_("Lokal-Abbruch (LAN/WLAN): Router {router} und externe Ziele ohne Antwort"), True),
    "wan": (N_("WAN-Totalausfall: {wan} und {wan2} ohne Antwort, Router erreichbar"), True),
    "dns": (N_("DNS-Ausfall: externe IP-Ziele erreichbar, Namensauflösung ohne Antwort"), True),
    "loss_local": (N_("Lokaler Paketverlust (LAN/WLAN): Pings an {router} gehen verloren"), False),
    "loss_wan": (N_("WAN-Paketverlust / Degradierung (anhaltend): Router stabil, externe Pakete teilweise verloren"),
                 False),
    # Wird nicht vom IncidentDetector erzeugt, sondern direkt je Messzyklus erfasst.
    "micro": (N_("WAN-Paketverlust (Einzelintervall): Router stabil, externe Pakete teilweise verloren"), False),
    "partial": (N_("WAN-Degradierung: eines von zwei externen Zielen ohne Antwort, Internet erreichbar"), False),
    "lat_local": (N_("Erhöhte Latenz lokal (LAN/WLAN): Ping über {high} ms"), False),
    "lat_wan": (N_("Erhöhte Latenz WAN: Ping über {high} ms"), False),
}


def cause(category: str) -> str:
    """Ursachentext in der Oberflächensprache mit den konfigurierten Zielen."""
    return tr(CATEGORIES[category][0]).format(
        router=config.ROUTER_IP, wan=config.WAN_IP, wan2=config.WAN2_IP, high=config.HIGH_PING_MS)


def note_is_both(note: str) -> bool:
    """Hinweis eines Verlustintervalls: waren beide Ziele betroffen? (auch ältere Einträge)"""
    return note == "both" or note.startswith("beide") or "bestätigt" in note


def note_text(note: str) -> str:
    if note == "both":
        return tr("beide Ziele betroffen")
    if note.startswith("only:"):
        return tr("nur {ip} betroffen").format(ip=note[5:])
    return tr(note) if note else ""


SEVERITY = ["local", "wan", "dns", "lat_local", "lat_wan", "partial"]
LINE = ("local", "wan")  # Totalausfälle der Leitung: kein externes Ziel antwortet


def classify(router: Probe, wan: Probe, wan2: Probe, dns: Probe,
             speedtest_running: bool = False) -> str | None:
    """Ordnet einen Messzyklus einer Kategorie zu (None = keine Auffälligkeit).

    Messzyklen während eines eigenen Speedtests werden nie als Störung gewertet.
    """
    if speedtest_running:
        return None
    internet_alive = wan.received > 0 or wan2.received > 0
    if not router.received and not internet_alive:
        return "local"
    if not internet_alive:
        return "wan"  # beide unabhängigen Ziele zu 100 % ohne Antwort
    if not dns.resolved:
        return "dns"
    if not wan.received or not wan2.received:
        return "partial"
    if router.received and router.latency_ms > config.HIGH_PING_MS:
        return "lat_local"
    if min(wan.latency_ms, wan2.latency_ms) > config.HIGH_PING_MS:
        return "lat_wan"
    return None


def _is_outage(category: str | None) -> bool:
    return category is not None and CATEGORIES[category][1]


class LossTracker:
    """Anhaltender Paketverlust über die letzte Minute, unabhängig von Totalausfällen.

    Einzelne verlorene Pakete erreichen nie die Ausfallschwelle, stören aber
    Videocalls und Spiele. Ereignisse wie beim IncidentDetector.
    """

    OPEN_PCT = 8.0   # bei 3 s Intervall: ab 5 von 60 Pings verloren
    CLOSE_PCT = 3.0

    def __init__(self):
        self.current: str | None = None
        self._window: list[tuple] = []  # (ts, verloren_router, verloren_wan, verloren_wan2)
        self._last_ts: float | None = None

    def update(self, ts: float, router: Probe, wan: Probe, wan2: Probe, dns: Probe | None = None) -> list[tuple]:
        events = []
        if self._last_ts is not None and ts - self._last_ts > config.GAP_SECONDS:
            events += self.reset(self._last_ts + config.CYCLE_SECONDS, N_("Messung unterbrochen"))
        self._last_ts = ts
        self._window.append(
            (ts, router.sent - router.received, wan.sent - wan.received, wan2.sent - wan2.received))
        size = max(5, round(60 / config.CYCLE_SECONDS))  # Zyklen der letzten Minute
        del self._window[:-size]

        total = size * config.PINGS_PER_CYCLE
        router_pct, wan_pct, wan2_pct = (
            100.0 * sum(row[i] for row in self._window) / total for i in (1, 2, 3))
        # Nach außen müssen beide Ziele verlieren, sonst liegt es am einzelnen Server.
        levels = {"loss_local": router_pct, "loss_wan": min(wan_pct, wan2_pct)}

        if self.current and levels[self.current] < self.CLOSE_PCT:
            columns = (1,) if self.current == "loss_local" else (2, 3)
            last = max((row[0] for row in self._window if any(row[c] for c in columns)), default=ts - 60)
            events.append(("close", last + config.CYCLE_SECONDS, ""))
            self.current = None
        if self.current is None:
            for category, columns in (("loss_local", (1,)), ("loss_wan", (2, 3))):
                if levels[category] >= self.OPEN_PCT:
                    self.current = category
                    start = next(row[0] for row in self._window if any(row[c] for c in columns))
                    events.append(("open", category, start))
                    break
        return events

    def reset(self, end_ts: float, note: str) -> list[tuple]:
        events = [("close", end_ts, note)] if self.current is not None else []
        self.current = None
        self._window.clear()
        return events


class IncidentDetector:
    """Entprellt die Kategorien zu Vorfällen.

    Ein Totalausfall beginnt erst nach `confirm` unmittelbar aufeinanderfolgenden
    Ausfall-Zyklen und endet mit dem ersten Zyklus, in dem wieder etwas ankommt.
    So wird kein Zyklus mit Verbindung als Ausfallzeit gezählt. Ein DNS-Ausfall bei
    erreichbaren Zielen ist eine eigene Störung und bestätigt keinen Leitungsausfall.

    update() liefert Ereignisse:
      ("open",  kategorie, startzeit)
      ("close", endzeit, hinweis)
    """

    def __init__(self, confirm: int = config.CONFIRM_CYCLES, gap_seconds: float | None = None):
        self.confirm = confirm
        self.gap_seconds = gap_seconds
        self.current: str | None = None
        self._pending: list[tuple[float, str]] = []
        self._last_ts: float | None = None

    def update(self, ts: float, category: str | None) -> list[tuple]:
        events = []
        if self._last_ts is not None and ts - self._last_ts > (self.gap_seconds or config.GAP_SECONDS):
            events += self.reset(self._last_ts + config.CYCLE_SECONDS, N_("Messung unterbrochen"))
        self._last_ts = ts

        # Leitungsausfall: vorbei, sobald ein externes Ziel antwortet (auch wenn DNS noch klemmt).
        over = (self.current in LINE and category not in LINE) or (
            _is_outage(self.current) and not _is_outage(category))
        if over:
            events.append(("close", ts, ""))
            self.current = None
            self._pending.clear()
        if category == self.current:
            self._pending.clear()
            return events
        if category is None:
            # Ende einer Beeinträchtigung: ebenfalls erst nach Bestätigung.
            if self._pending and self._pending[-1][1] is not None:
                self._pending.clear()
        elif self._pending:
            previous = self._pending[-1][1]
            if previous != category and not (previous in LINE and category in LINE):
                self._pending.clear()

        self._pending.append((ts, category))
        if len(self._pending) >= self.confirm:
            since = self._pending[0][0]
            if self.current is not None:
                events.append(("close", since, ""))
            worst = None if category is None else min((c for _, c in self._pending), key=SEVERITY.index)
            self.current = worst
            if worst is not None:
                events.append(("open", worst, since))
            self._pending.clear()
        return events

    def reset(self, end_ts: float, note: str) -> list[tuple]:
        events = [("close", end_ts, note)] if self.current is not None else []
        self.current = None
        self._pending.clear()
        return events
