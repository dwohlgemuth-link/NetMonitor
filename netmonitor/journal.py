"""Live-Ereignisse (jeder Zustandswechsel) und Logik der Benachrichtigungen."""

from datetime import datetime

from . import config
from .i18n import N_, tr
from .report import fmt_duration

LOST = {
    "local": N_("Router {router} und externe Ziele ohne Antwort"),
    "wan": N_("Beide externen Ziele ohne Antwort"),
    "dns": N_("DNS-Auflösung ohne Antwort"),
    "partial": N_("Ein externes Ziel ohne Antwort, das andere erreichbar"),
}
BACK = {
    "local": N_("Router wieder erreichbar"),
    "wan": N_("Externe Ziele wieder erreichbar"),
    "dns": N_("DNS-Auflösung wieder erreichbar"),
    "partial": N_("Beide externen Ziele wieder erreichbar"),
}
LATENCY = {"lat_local": (("router",), N_("lokal")), "lat_wan": (("wan", "wan2"), N_("WAN"))}
LOSS = {"loss_local": N_("lokal"), "loss_wan": N_("WAN")}


def _recovered(previous: str, new: str | None) -> bool:
    """Ist das alte Problem wirklich behoben, oder nur von einem schwereren verdeckt?"""
    if previous == "local":
        return new != "local"
    if previous == "wan":
        return new != "local"
    if previous in ("dns", "partial"):
        return new not in ("local", "wan")
    return new is None


def _latency(probes, category) -> str:
    values = [probes[t].latency_ms for t in LATENCY[category][0] if probes[t].latency_ms is not None]
    return f"{min(values):.0f} ms" if values else tr("keine Antwort")


class EventJournal:
    """update() liefert Einträge (zeit, schwere, text); schwere: down | warn | ok | info."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._state = None
        self._since = 0.0
        self._loss = None

    def update(self, ts, category, probes, loss) -> list[tuple]:
        entries = []
        previous = self._state
        if category != previous:
            if previous and _recovered(previous, category):
                after = tr(" (nach {duration})").format(duration=fmt_duration(ts - self._since))
                if previous in LATENCY:
                    text = tr("Latenz wieder normal: {value}").format(value=_latency(probes, previous))
                    entries.append((ts, "ok", text + after))
                else:
                    entries.append((ts, "ok", tr(BACK[previous]) + after))
            if category in LATENCY:
                text = tr("Erhöhte Latenz {where}: {value}").format(
                    where=tr(LATENCY[category][1]), value=_latency(probes, category))
                entries.append((ts, "warn", text))
            elif category:
                entries.append((ts, "warn" if category == "partial" else "down",
                                tr(LOST[category]).format(router=config.ROUTER_IP)))
            self._state, self._since = category, ts
        if loss != self._loss:
            if self._loss:
                entries.append((ts, "ok", tr("Paketverlust {where} wieder normal").format(
                    where=tr(LOSS[self._loss]))))
            if loss:
                entries.append((ts, "warn", tr("Anhaltender Paketverlust {where} beginnt").format(
                    where=tr(LOSS[loss]))))
            self._loss = loss
        return entries


class OutageNotifier:
    """Eine Meldung beim bestätigten Totalausfall, eine Entwarnung, sobald die Leitung wieder da ist.

    Entwarnt wird nach STABLE_CYCLES Messzyklen in Folge mit Antwort eines externen Ziels,
    also wenige Sekunden nach der Rückkehr. Fällt die Leitung vorher wieder aus, bleibt es
    bei der einen Ausfallmeldung, und die Entwarnung nennt alle Ausfälle zusammen.
    """

    STABLE_CYCLES = 2

    def __init__(self):
        self.reset()

    def reset(self):
        self._active = False      # Ausfall gemeldet, Entwarnung steht aus
        self._down_since = None   # Beginn des laufenden Ausfalls
        self._first = 0.0         # Beginn des ersten Ausfalls dieser Meldung
        self._up_since = None     # erste Antwort seit dem Ausfall
        self._answered = 0        # Zyklen mit Antwort in Folge
        self._count = 0
        self._total = 0.0

    def update(self, ts: float, outage: str | None, reachable: bool = True, started: float | None = None):
        """-> (art, titel, text) | None

        outage: bestätigter Totalausfall ("local"/"wan") oder None; started: dessen Beginn.
        reachable: hat in diesem Zyklus mindestens ein externes Ziel geantwortet?
        """
        if outage:
            self._up_since, self._answered = None, 0
            if self._down_since is None:
                self._down_since = ts if started is None else started
                self._count += 1
            if self._active:
                return None
            self._active, self._first = True, self._down_since
            text = (N_("Keine Verbindung zum Router seit {time} Uhr") if outage == "local"
                    else N_("Keine Verbindung ins Internet seit {time} Uhr"))
            return "down", tr("Totalausfall"), tr(text).format(time=_clock(self._first))
        if not self._active:
            return None
        if self._down_since is not None:  # der Ausfall endet mit diesem Zyklus
            self._total += ts - self._down_since
            self._down_since = None
        if not reachable:
            self._up_since, self._answered = None, 0
            return None
        if self._up_since is None:
            self._up_since = ts
        self._answered += 1
        if self._answered < self.STABLE_CYCLES:
            return None
        if self._count == 1:
            text = tr("Ausfalldauer: {total} ({start} bis {end} Uhr)").format(
                total=fmt_duration(self._total), start=_clock(self._first),
                end=_clock(self._first + self._total))
        else:
            text = tr("Ausfalldauer: {total} in {count} Ausfällen seit {start} Uhr").format(
                total=fmt_duration(self._total), count=self._count, start=_clock(self._first))
        self.reset()
        return "ok", tr("Verbindung wiederhergestellt"), text


def _clock(ts: float) -> str:
    return f"{datetime.fromtimestamp(ts):%H:%M:%S}"
