"""Hintergrund-Thread: misst im eingestellten Intervall alle Ziele, zeitlich gestaffelt."""

import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from logging.handlers import RotatingFileHandler

from . import config, environment, net
from .detector import CATEGORIES, LINE, IncidentDetector, LossTracker, Probe, cause, classify
from .i18n import N_, tr
from .journal import EventJournal, OutageNotifier

log = logging.getLogger(__name__)


PING_TARGETS = 3  # Router und zwei externe Ziele
_echoes = ThreadPoolExecutor(max_workers=PING_TARGETS * config.PINGS_PER_CYCLE, thread_name_prefix="echo")


def ping_spacing() -> float:
    """Abstand zweier Sendungen. Auch der letzte Ping muss noch innerhalb des Takts auslaufen können."""
    room = config.CYCLE_SECONDS - net.api_timeout(config.PING_TIMEOUT_MS) / 1000 - 0.1
    return min(config.PING_SPACING_S, max(0.05, room / (PING_TARGETS * config.PINGS_PER_CYCLE - 1)))


def ping_series(ip: str, position: int = 0) -> Probe:
    """Die Pings eines Ziels. Nie zwei gleichzeitig: Die Ziele wechseln sich reihum ab."""
    started, spacing = time.monotonic(), ping_spacing()

    def echo(number):
        slot = number * PING_TARGETS + position
        time.sleep(max(0.0, started + slot * spacing - time.monotonic()))
        return net.ping(ip, config.PING_TIMEOUT_MS)

    replies = [latency for latency in _echoes.map(echo, range(config.PINGS_PER_CYCLE)) if latency is not None]
    average = sum(replies) / len(replies) if replies else None
    return Probe(config.PINGS_PER_CYCLE, len(replies), average, rtts=tuple(replies))


def clear_log():
    """Leert das Protokoll samt der älteren, rotierten Dateien."""
    for handler in logging.getLogger().handlers:
        if isinstance(handler, RotatingFileHandler):
            with handler.lock:
                if handler.stream:
                    handler.stream.seek(0)
                    handler.stream.truncate()
            for number in range(1, handler.backupCount + 1):
                config.LOG_PATH.with_name(f"{config.LOG_PATH.name}.{number}").unlink(missing_ok=True)


class Monitor(threading.Thread):
    def __init__(self, db, settings):
        super().__init__(name="monitor", daemon=True)
        self.db = db
        self.settings = settings
        self.detector = IncidentDetector()
        self.loss = LossTracker()
        self.journal = EventJournal()
        self.notifier = OutageNotifier()
        self.notifications = queue.SimpleQueue()  # (art, titel, text) für die Oberfläche
        self.speedtest_running = threading.Event()
        self._speedtest_ended = 0.0
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._latest = None
        self._last_ts = None
        self._open_ids = {"outage": None, "loss": None}
        self._outage_start = None  # Beginn des offenen Totalausfalls
        self._micro_id = None      # Verlustintervall, das im letzten Zyklus lief
        self._micro_lost = set()   # in diesem Intervall betroffene externe Ziele
        self._mode = settings.get("mode")
        self.reset_generation = 0  # zählt hoch, sobald die Messdaten gelöscht wurden
        self._reset_requested = threading.Event()
        self._dns = net.DnsCheck(config.dns_server(), config.DNS_NAMES)
        self._generation = config.generation
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ping")
        self._env_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="umgebung")
        self._env_future = None
        self._env_last = None

    def snapshot(self):
        """Letzter Messzyklus für die Oberfläche (oder None)."""
        with self._lock:
            return self._latest

    def disturbed(self) -> bool:
        """Läuft gerade ein Ausfall oder starker Paketverlust?"""
        latest = self.snapshot()
        if latest is None:
            return False
        return any(
            category and (CATEGORIES[category][1] or category.startswith("loss"))
            for category in (latest["category"], latest["confirmed"], latest["loss"])
        )

    def speedtest_finished(self):
        self._speedtest_ended = time.monotonic()
        self.speedtest_running.clear()

    def stop(self):
        self._stop_event.set()

    def request_reset(self):
        """Alle Messdaten löschen; erledigt der Mess-Thread selbst vor dem nächsten Zyklus."""
        self._reset_requested.set()

    def _clear_data(self):
        self._reset_requested.clear()
        for part in (self.detector, self.loss):
            part.reset(0, "")
        self.journal.reset()
        self.notifier.reset()
        self._open_ids = {"outage": None, "loss": None}
        self._outage_start = self._micro_id = None
        self._last_ts = None
        self._env_last = None
        with self._lock:
            self._latest = None
        while not self.notifications.empty():
            self.notifications.get()
        self.db.clear_all()
        clear_log()
        self.db.add_events([(time.time(), "info", tr("Messdaten zurückgesetzt"))], self._mode)
        self.reset_generation += 1
        log.info("Messdaten zurückgesetzt")

    def _probe_dns(self) -> Probe:
        time.sleep(ping_spacing() / 2)  # zwischen zwei Pings statt gleichzeitig mit dem ersten
        started = time.perf_counter()
        ok = self._dns.check(config.DNS_TIMEOUT_S)
        dns_ms = (time.perf_counter() - started) * 1000
        return Probe(1, int(ok), None, resolved=ok, dns_ms=dns_ms if ok else None)

    def _check_environment(self, due: bool):
        """Adapter, LAN/WLAN und IPv4/IPv6 im Hintergrund erfassen und Änderungen protokollieren."""
        if self._env_future is None:
            if due:
                self._env_future = self._env_pool.submit(environment.check)
            return
        if not self._env_future.done():
            return
        info, self._env_future = self._env_future.result(), None
        self.db.add_environment(time.time(), self._mode, info)
        if info != self._env_last:
            text = environment.describe(info)
            log.info("Messumgebung: %s", text)
            self.db.add_events([(time.time(), "info", tr("Messumgebung: {text}").format(text=text))], self._mode)
            self._env_last = info

    def _apply(self, events, mode, kind="outage"):
        for event in events:
            if event[0] == "open":
                _, category, start_ts = event
                if category in LINE or category == "partial":
                    self.db.drop_micro(start_ts)  # geht in diesem Vorfall auf
                    self._micro_id = None
                    self._outage_start = start_ts
                self._open_ids[kind] = self.db.open_incident(category, start_ts, mode)
                log.info("Vorfall begonnen: %s", cause(category))
            elif self._open_ids[kind] is not None:
                _, end_ts, note = event
                if kind == "outage" and self._outage_start is not None:
                    self.db.drop_micro(self._outage_start, end_ts)
                    self._outage_start = None
                self.db.close_incident(self._open_ids[kind], end_ts, note)
                self._open_ids[kind] = None
                log.info("Vorfall beendet %s", note)

    def _reset_all(self, ts, note):
        self._apply(self.detector.reset(ts, note), self._mode)
        self._apply(self.loss.reset(ts, note), self._mode, "loss")
        self.journal.reset()
        self.notifier.reset()
        self._micro_id = None

    def _count_micro(self, ts, mode, probes, category, loaded):
        """Verlustintervall: Router fehlerfrei, aber mindestens ein externes Paket verloren.

        Das ist Paketverlust, kein Ausfall. Nicht während eines eigenen Speedtests und
        nicht, wenn der Zyklus schon zu einem Totalausfall oder einer Teilstörung gehört.
        """
        router, wan, wan2 = probes["router"], probes["wan"], probes["wan2"]
        confirmed = self.detector.current
        lost = {ip for ip, p in ((config.WAN_IP, wan), (config.WAN2_IP, wan2)) if p.received < p.sent}
        partial = confirmed == "partial" and category == "partial"
        if partial:  # die Teilstörung läuft weiter: zwischenzeitlich Gezähltes geht in ihr auf
            self.db.drop_micro(self._outage_start)
        if loaded or not lost or router.received < router.sent or partial or confirmed in LINE:
            self._micro_id = None
            return
        if self._micro_id is None:
            self._micro_lost = set()
        self._micro_lost |= lost
        note = "both" if len(self._micro_lost) == 2 else f"only:{next(iter(self._micro_lost))}"
        end = ts + config.CYCLE_SECONDS
        if self._micro_id is None:
            self._micro_id = self.db.add_micro(ts, end, mode, note)
        else:
            self.db.extend_micro(self._micro_id, end, note)
        if category not in ("local", "wan"):  # Totalverlust meldet das Ereignis-Log selbst
            text = tr("Paketverlust WAN: {a} {lost_a} von {sent}, {b} {lost_b} von {sent} Pings verloren")
            self.db.add_events([(ts, "warn", text.format(
                a=config.WAN_IP, lost_a=wan.sent - wan.received, b=config.WAN2_IP,
                lost_b=wan2.sent - wan2.received, sent=wan.sent))], mode)

    def _reconfigure(self, ts):
        """Neue Ziele oder Schwellenwerte: laufende Vorfälle sauber beenden."""
        self._generation = config.generation
        self._reset_all(ts, N_("Einstellungen geändert"))
        self._dns = net.DnsCheck(config.dns_server(), config.DNS_NAMES)

    def _interrupted(self, ts):
        """Messlücke (Standby o. Ä.): alles Offene endet mit der letzten Messung, nicht erst jetzt."""
        since = datetime.fromtimestamp(self._last_ts)
        self._reset_all(self._last_ts + config.CYCLE_SECONDS, N_("Messung unterbrochen"))
        self.db.add_events(
            [(ts, "info", tr("Messung war seit {time} unterbrochen (z. B. Standby)").format(
                time=f"{since:%H:%M:%S}"))], self._mode)

    def cycle(self):
        if self._reset_requested.is_set():
            self._clear_data()
        ts = time.time()
        if self._last_ts is not None and ts - self._last_ts > config.GAP_SECONDS:
            self._interrupted(ts)
        loaded = self.speedtest_running.is_set()
        futures = {
            "router": self._pool.submit(ping_series, config.ROUTER_IP, 0),
            "wan": self._pool.submit(ping_series, config.WAN_IP, 1),
            "wan2": self._pool.submit(ping_series, config.WAN2_IP, 2),
            "dns": self._pool.submit(self._probe_dns),
        }
        probes = {name: future.result() for name, future in futures.items()}
        # Auch ein während des Zyklus gestarteter/beendeter Speedtest zählt als Last.
        loaded = (
            loaded
            or self.speedtest_running.is_set()
            or time.monotonic() - self._speedtest_ended < 6
        )

        mode = self.settings.get("mode")
        if config.generation != self._generation:
            self._reconfigure(ts)
        if mode != self._mode:
            self._reset_all(ts, N_("Verbindungsmodus gewechselt"))
            self._mode = mode
            self.db.add_events([(ts, "info", tr("Verbindungsmodus: {mode}").format(mode=config.MODES[mode]))], mode)
        self._last_ts = ts

        # Eine bereits tote Leitung kann ein Speedtest nicht auslasten: Der Ausfall läuft weiter.
        if loaded and self.detector.current in LINE and not (probes["wan"].received or probes["wan2"].received):
            loaded = False

        category = classify(*probes.values(), loaded)
        if loaded:  # eigene Last: laufende Vorfälle hier beenden, nichts Neues werten
            self._apply(self.detector.reset(ts, N_("eigener Speedtest gestartet")), mode)
            self.journal.reset()
        else:
            self._apply(self.detector.update(ts, category), mode)
        confirmed = self.detector.current
        self._count_micro(ts, mode, probes, category, loaded)

        # Totalausfälle und eigene Last gehören nicht in die Verlustbewertung.
        if confirmed in LINE:
            self._apply(self.loss.reset(ts, N_("in Totalausfall übergegangen")), mode, "loss")
        elif loaded:
            self._apply(self.loss.reset(ts, N_("eigener Speedtest gestartet")), mode, "loss")
        else:
            self._apply(self.loss.update(ts, *probes.values()), mode, "loss")
        for incident_id in self._open_ids.values():
            if incident_id is not None:
                self.db.touch_incident(incident_id, ts)
        self.db.add_samples(ts, probes, loaded, mode)

        entries = [] if loaded else self.journal.update(ts, category, probes, self.loss.current)
        if entries:
            self.db.add_events(entries, mode)
        message = self.notifier.update(
            ts, confirmed if confirmed in LINE else None,
            probes["wan"].received > 0 or probes["wan2"].received > 0, self._outage_start)
        if message:
            self.notifications.put(message)
            log.info("Benachrichtigung: %s: %s", message[1], message[2])

        with self._lock:
            self._latest = {
                "ts": ts,
                "probes": probes,
                "category": category,
                "confirmed": confirmed,
                "loss": self.loss.current,
            }

    def run(self):
        self.db.close_dangling_incidents()
        self.db.purge_samples()
        self.db.add_events([(time.time(), "info", tr("Überwachung gestartet"))], self._mode)
        next_purge = time.monotonic() + 86400
        cycles = 0
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                self.cycle()
                self._check_environment(cycles % 100 == 0)  # ca. alle 5 min
                cycles += 1
                if started > next_purge:
                    self.db.purge_samples()
                    next_purge = started + 86400
            except Exception:  # die Überwachung darf nie sterben
                log.exception("Fehler im Messzyklus")
            self._stop_event.wait(max(0.0, config.CYCLE_SECONDS - (time.monotonic() - started)))

        self._reset_all(time.time(), N_("App wurde beendet"))
        self.db.add_events([(time.time(), "info", tr("Überwachung beendet"))], self._mode)
        self._pool.shutdown(wait=False)
        self._env_pool.shutdown(wait=False)
