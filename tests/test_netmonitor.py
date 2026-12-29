"""Tests: .venv\\Scripts\\python -m unittest discover -s tests"""

import ast
import copy
import os
import queue
import random
import sys
import tempfile
import time
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Tests dürfen nie in den echten Datenordner schreiben.
os.environ["NETMONITOR_DATA"] = tempfile.mkdtemp(prefix="netmonitor-test-")

from netmonitor import __version__, config, contract, detector, environment, i18n, net, report, stats, updater  # noqa: E402
from netmonitor.db import Database  # noqa: E402
from netmonitor.detector import IncidentDetector, LossTracker, Probe, classify  # noqa: E402
from netmonitor.grouping import group_incidents  # noqa: E402
from netmonitor.journal import OutageNotifier  # noqa: E402
from netmonitor.monitor import Monitor  # noqa: E402
from netmonitor.speedtest import interval_seconds, parse_result  # noqa: E402

EXAMPLE = {
    "router_ip": "192.168.1.1", "provider": "Beispielnetz", "tariff": "Kabel 1000",
    "contract": {"down": {"max": 1000, "normal": 850, "min": 600}, "up": {"max": 75, "normal": 55, "min": 15}},
    "modes": [{"key": "direct", "name": "Direkt-LAN", "rated": True},
              {"key": "repeater", "name": "Repeater", "rated": False}],
}


PACING = config.PING_SPACING_S
_no_pauses = mock.patch.object(config, "PING_SPACING_S", 0.0)


def configure(language="de", **changes):
    i18n.set_language(language)
    config.apply({**copy.deepcopy(config.DEFAULT_SETTINGS), **copy.deepcopy(EXAMPLE), **changes})


def setUpModule():
    configure()
    _no_pauses.start()  # simulierte Zyklen sollen nicht auf echte Sendeabstände warten


def tearDownModule():
    _no_pauses.stop()


OK = Probe(3, 3, 12.0)
DEAD = Probe(3, 0, None)
SLOW = Probe(3, 3, 250.0)
NO_DNS = Probe(1, 0, None, resolved=False)
DNS_OK = Probe(1, 1, None, dns_ms=8.0)


class ClassifyTest(unittest.TestCase):
    def test_causes(self):
        self.assertIsNone(classify(OK, OK, OK, DNS_OK))
        self.assertEqual(classify(DEAD, DEAD, DEAD, NO_DNS), "local")
        self.assertEqual(classify(OK, DEAD, DEAD, NO_DNS), "wan")
        self.assertEqual(classify(OK, DEAD, DEAD, DNS_OK), "wan")
        self.assertEqual(classify(OK, OK, OK, NO_DNS), "dns")
        self.assertEqual(classify(SLOW, OK, OK, DNS_OK), "lat_local")
        self.assertEqual(classify(OK, SLOW, SLOW, DNS_OK), "lat_wan")

    def test_one_provider_alone_is_never_a_line_fault(self):
        self.assertEqual(classify(OK, DEAD, OK, DNS_OK), "partial")
        self.assertEqual(classify(OK, OK, DEAD, DNS_OK), "partial")
        self.assertIsNone(classify(OK, SLOW, OK, DNS_OK))
        self.assertEqual(classify(OK, DEAD, OK, NO_DNS), "dns")

    def test_router_ignoring_ping_is_no_outage(self):
        self.assertIsNone(classify(DEAD, OK, OK, DNS_OK))

    def test_own_speedtest_load_is_never_an_incident(self):
        self.assertIsNone(classify(OK, SLOW, SLOW, DNS_OK, speedtest_running=True))
        self.assertIsNone(classify(OK, DEAD, DEAD, NO_DNS, speedtest_running=True))


class DetectorTest(unittest.TestCase):
    def run_cycles(self, categories, detector=None):
        detector = detector or IncidentDetector(confirm=2, gap_seconds=20)
        events = []
        for index, category in enumerate(categories):
            events += detector.update(1000 + index * 3, category)
        return events

    def test_single_blip_is_ignored(self):
        self.assertEqual(self.run_cycles([None, "wan", None, "wan", None]), [])

    def test_outage_has_exact_start_and_end(self):
        events = self.run_cycles([None, "wan", "wan", "wan", None, None])
        self.assertEqual(events, [("open", "wan", 1003), ("close", 1012, "")])

    def test_cause_change_splits_incident(self):
        events = self.run_cycles(["local", "local", "wan", "wan", None, None])
        self.assertEqual(events, [
            ("open", "local", 1000), ("close", 1006, ""), ("open", "wan", 1006),
            ("close", 1012, "")])

    def test_one_dead_cycle_next_to_degradation_is_no_total_outage(self):
        self.assertEqual(self.run_cycles(["wan", "lat_wan", None, None]), [])
        self.assertEqual(self.run_cycles(["partial", "wan", None, None]), [])
        events = self.run_cycles(["partial", "wan", "wan", None])
        self.assertEqual(events, [("open", "wan", 1003), ("close", 1009, "")])

    def test_outage_ends_with_first_reply(self):
        events = self.run_cycles(["wan", "wan", "lat_wan", None, None])
        self.assertEqual(events, [("open", "wan", 1000), ("close", 1006, "")])

    def test_degradation_needs_confirmation_to_end(self):
        events = self.run_cycles(["partial", "partial", None, "partial", None, None])
        self.assertEqual(events, [("open", "partial", 1000), ("close", 1012, "")])

    def test_dns_trouble_never_confirms_a_line_outage(self):
        self.assertEqual(self.run_cycles(["wan", "dns", None, None]), [])
        self.assertEqual(self.run_cycles(["dns", "wan", None, None]), [])

    def test_line_outage_ends_although_dns_still_fails(self):
        events = self.run_cycles(["wan", "wan", "dns", "dns", None])
        self.assertEqual(events, [("open", "wan", 1000), ("close", 1006, ""), ("open", "dns", 1006),
                                  ("close", 1012, "")])

    def test_standby_gap_is_not_counted(self):
        detector = IncidentDetector(confirm=2, gap_seconds=20)
        detector.update(1000, "wan")
        detector.update(1003, "wan")
        events = detector.update(5000, None)
        self.assertEqual(events, [("close", 1006, "Messung unterbrochen")])


class LossTrackerTest(unittest.TestCase):
    def run_cycles(self, wan_probes, router=OK):
        tracker, events = LossTracker(), []
        for index, probe in enumerate(wan_probes):
            events += tracker.update(1000 + index * 3, router, probe, probe)
        return events

    def test_scattered_wan_loss_opens_and_closes(self):
        lossy = Probe(3, 2, 20.0)
        events = self.run_cycles([OK, lossy, OK, lossy, lossy, lossy, lossy] + [OK] * 25)
        self.assertEqual(events[0], ("open", "loss_wan", 1003))
        self.assertEqual(events[1], ("close", 1021, ""))

    def test_single_blip_is_no_loss_phase(self):
        self.assertEqual(self.run_cycles([OK, DEAD, OK, OK]), [])


class OutageTimingTest(unittest.TestCase):
    """6 s Ausfall, sofortige Rückkehr, erneuter kurzer Ausfall: Zeiten und Meldungen auf die Sekunde."""

    def setUp(self):
        configure()
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        self.settings = config.Settings(Path(self.tmp.name) / "settings.json")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def run_line(self, replies, dns=None):
        """replies: Antworten je externem Ziel und Zyklus; liefert [(Zyklusbeginn, Art, Titel, Text)]."""
        monitor = Monitor(self.db, self.settings)
        clock, messages = {"now": 1000.0, "index": 0}, []
        monitor._dns.check = lambda *_: True if dns is None else dns[clock["index"]]

        def fake_ping(ip, *_):
            received = 3 if ip == config.ROUTER_IP else replies[clock["index"]]
            return Probe(3, received, 10.0 if received else None)

        with mock.patch("netmonitor.monitor.ping_series", fake_ping), \
                mock.patch("netmonitor.monitor.time.time", lambda: clock["now"]):
            for index in range(len(replies)):
                clock["index"] = index
                monitor.cycle()
                while not monitor.notifications.empty():
                    messages.append((clock["now"], *monitor.notifications.get()))
                clock["now"] += 3
        return messages

    def outages(self):
        return [(i["start_ts"], i["end_ts"]) for i in reversed(self.db.incidents()) if i["category"] == "wan"]

    def test_two_short_outages(self):
        messages = self.run_line([3, 0, 0, 3, 3, 0, 0, 3, 3, 3])
        self.assertEqual(self.outages(), [(1003, 1009), (1015, 1021)])
        self.assertEqual([m[:2] for m in messages], [(1006, "down"), (1012, "ok"), (1018, "down"), (1024, "ok")])
        clock = lambda ts: time.strftime("%H:%M:%S", time.localtime(ts))
        for (_, _, _, down), (_, _, title, ok), start in zip(messages[::2], messages[1::2], (1003, 1015)):
            self.assertIn(f"seit {clock(start)} Uhr", down)
            self.assertEqual(title, "Verbindung wiederhergestellt")
            self.assertEqual(ok, f"Ausfalldauer: 6 s ({clock(start)} bis {clock(start + 6)} Uhr)")

    def test_one_dead_cycle_followed_by_dns_trouble_is_no_outage(self):
        """So entstanden Fehlalarme: ein toter Zyklus, danach Antworten bei noch klemmendem DNS."""
        messages = self.run_line([3, 0, 2, 3, 3], dns=[True, False, False, True, True])
        self.assertEqual((self.outages(), messages), ([], []))
        self.assertEqual(self.db.downtime_since(0, 2000)[0], 0)


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        folder = Path(self.tmp.name)
        self.db = Database(folder / "test.db")
        self.settings = config.Settings(folder / "settings.json")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_monitor_cycle_writes_incident_and_report(self):
        """Kompletter Zyklus mit simuliertem WAN-Ausfall."""
        import netmonitor.monitor as module
        monitor = Monitor(self.db, self.settings)
        state = {"wan_up": False}
        original = module.ping_series
        module.ping_series = lambda ip, *_: (
            Probe(3, 3, 1.0) if ip == config.ROUTER_IP or state["wan_up"] else Probe(3, 0, None))
        monitor._dns.check = lambda *_: state["wan_up"]
        try:
            monitor.cycle()
            monitor.cycle()
            self.assertIsNone(self.db.incidents()[0]["end_ts"])
            state["wan_up"] = True
            monitor.cycle()
        finally:
            module.ping_series = original
        incident = self.db.incidents()[0]
        self.assertEqual(incident["category"], "wan")
        self.assertIsNotNone(incident["end_ts"])
        self.assertEqual(incident["mode"], "direct")
        text = report.support_report(self.db)
        self.assertIn("WAN-Totalausfall", text)
        path = Path(self.tmp.name) / "x.csv"
        report.export_blocks_csv(self.db, str(path))
        self.assertIn("WAN-Totalausfall", path.read_text(encoding="utf-8-sig"))
        texts = [e["text"] for e in reversed(self.db.events())]
        self.assertEqual(texts[0], "Beide externen Ziele ohne Antwort")
        self.assertTrue(texts[1].startswith("Externe Ziele wieder erreichbar"))
        report.export_events_csv(self.db, str(path))
        self.assertIn("Beide externen Ziele", path.read_text(encoding="utf-8-sig"))

    def run_monitor(self, wan_replies, router_replies=None, wan2_replies=None):
        """Lässt den Monitor Zyklen im 3-s-Takt mit vorgegebenen Antwortzahlen laufen.

        Ohne wan2_replies verhält sich 8.8.8.8 wie 1.1.1.1.
        """
        monitor = Monitor(self.db, self.settings)
        monitor._dns.check = lambda *_: True
        clock = {"now": 1000.0}

        def fake_ping(ip, *_):
            received = clock[ip]
            return Probe(3, received, 10.0 if received else None)

        with mock.patch("netmonitor.monitor.ping_series", fake_ping), \
                mock.patch("netmonitor.monitor.time.time", lambda: clock["now"]):
            for index, replies in enumerate(wan_replies):
                clock[config.WAN_IP] = replies
                clock[config.WAN2_IP] = wan2_replies[index] if wan2_replies else replies
                clock[config.ROUTER_IP] = router_replies[index] if router_replies else 3
                monitor.cycle()
                clock["now"] += 3
        return [(i["category"], i["start_ts"], i["duration_s"])
                for i in reversed(self.db.incidents()) if i["category"] != "loss_wan"]

    def test_cloudflare_alone_dead_is_not_counted_as_line_outage(self):
        found = self.run_monitor([3, 0, 0, 0, 3, 3], wan2_replies=[3] * 6)
        self.assertEqual([f[0] for f in found], ["partial"])
        self.assertEqual(self.db.downtime_since(0, 2000)[0], 0)

    def test_loss_interval_notes_affected_targets(self):
        self.run_monitor([3, 2, 3, 2, 3, 3], wan2_replies=[3, 3, 3, 1, 3, 2])
        notes = [i["note"] for i in reversed(self.db.incidents())]
        self.assertEqual([detector.note_text(n) for n in notes],
                         ["nur 1.1.1.1 betroffen", "beide Ziele betroffen", "nur 8.8.8.8 betroffen"])

    def test_single_lost_ping_is_packet_loss_not_outage(self):
        self.assertEqual(self.run_monitor([3, 2, 3, 3]), [("micro", 1003, 3)])
        self.assertEqual(self.db.downtime_since(0, 2000)[0], 0)
        self.assertIn("1.1.1.1 1 von 3", self.db.events()[0]["text"])

    def test_heavy_but_partial_loss_is_never_a_total_outage(self):
        found = self.run_monitor([2, 1, 2, 1, 2, 1])
        self.assertEqual([f[0] for f in found], ["micro"])
        self.assertEqual(self.db.downtime_since(0, 2000)[0], 0)

    def test_single_dead_cycle_counts_once(self):
        self.assertEqual(self.run_monitor([3, 0, 3, 3]), [("micro", 1003, 3)])

    def test_consecutive_lossy_cycles_are_one_interval(self):
        self.assertEqual(self.run_monitor([3, 2, 1, 3]), [("micro", 1003, 6)])

    def test_full_outage_is_not_counted_twice(self):
        self.assertEqual(self.run_monitor([3, 0, 0, 0, 3, 3]), [("wan", 1003, 9)])
        self.assertEqual(self.db.downtime_since(0, 2000)[0], 9)

    def test_lossy_cycle_between_outages_is_not_counted_as_outage(self):
        self.assertEqual(self.run_monitor([0, 0, 2, 0, 0, 3]),
                         [("wan", 1000, 6), ("micro", 1006, 3), ("wan", 1009, 6)])

    def test_partial_loss_before_outage_ends_at_outage_start(self):
        self.assertEqual(self.run_monitor([2, 0, 0, 3, 3]), [("micro", 1000, 3), ("wan", 1003, 6)])

    def test_own_speedtest_is_not_counted(self):
        monitor = Monitor(self.db, self.settings)
        monitor._dns.check = lambda *_: False
        monitor.speedtest_running.set()
        with mock.patch("netmonitor.monitor.ping_series", lambda ip, *_: DEAD):
            for _ in range(4):
                monitor.cycle()
        self.assertEqual(self.db.incidents(), [])
        self.assertEqual(self.db.ping_rows(0, 1e12), [])
        self.assertEqual(self.db.sample_overview(0)["loaded"], 4)

    def test_unstable_router_is_not_blamed_on_the_line(self):
        self.assertEqual(self.run_monitor([2, 3], router_replies=[2, 3]), [])

    def test_reset_clears_everything(self):
        monitor = Monitor(self.db, self.settings)
        incident = self.db.open_incident("wan", 100.0, "direct")
        self.db.close_incident(incident, 106.0)
        self.db.add_samples(100.0, {"wan": DEAD}, False, "direct")
        self.db.add_speedtest(dict(ts=100.0, mode="direct", ok=0, status="x", trigger="manuell"))
        monitor.request_reset()
        monitor._clear_data()
        self.assertEqual(self.db.incidents(), [])
        self.assertEqual(self.db.speedtests(), [])
        self.assertEqual(self.db.monitored_seconds(0), 0)
        self.assertEqual([e["text"] for e in self.db.events()], ["Messdaten zurückgesetzt"])
        self.assertEqual(monitor.reset_generation, 1)

    def test_dangling_incident_is_closed(self):
        incident = self.db.open_incident("local", 100.0, "repeater")
        self.db.touch_incident(incident, 130.0)
        self.db.close_dangling_incidents()
        self.assertEqual(self.db.incidents()[0]["duration_s"], 30.0)


def incident(category, start, end, mode="direct"):
    return {"category": category, "start_ts": start, "end_ts": end, "mode": mode}


class GroupingTest(unittest.TestCase):
    def test_flapping_line_becomes_one_block(self):
        items = [incident("wan", 100 + i * 12, 106 + i * 12) for i in range(9)]
        items.append(incident("loss_wan", 130, 250))
        blocks = group_incidents(items, now=1000)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["category"], "wan")
        self.assertEqual(blocks[0]["interruptions"], 9)
        self.assertEqual(blocks[0]["outage_s"], 54)
        self.assertEqual(blocks[0]["loss_intervals"], 0)
        self.assertEqual(blocks[0]["duration_s"], 150)

    def test_gap_type_and_mode_separate_blocks(self):
        items = [
            incident("wan", 100, 106), incident("wan", 167, 173),       # 61 s Abstand
            incident("local", 174, 180), incident("wan", 175, 181, "repeater"),
        ]
        self.assertEqual(len(group_incidents(items, now=1000)), 4)

    def test_running_incident(self):
        block = group_incidents([incident("wan", 100, None)], now=130)[0]
        self.assertTrue(block["running"])
        self.assertEqual(block["outage_s"], 30)


class RandomLineTest(unittest.TestCase):
    """Zufällige Leitungsverläufe durch den echten Monitor, gegen eine unabhängige Zählung geprüft."""

    # Zustand -> (Antworten Router, WAN, WAN2, DNS in Ordnung)
    STATES = {"ok": (3, 3, 3, True), "wan_dead": (3, 0, 0, False), "all_dead": (0, 0, 0, False),
              "one_dead": (3, 0, 3, True), "lossy": (3, 2, 3, True), "dns": (3, 3, 3, False),
              "router_lossy": (2, 3, 3, True), "dead_dns_ok": (3, 0, 0, True)}

    def setUp(self):
        configure()

    def timeline(self, seed, length=300):
        """[(Zeit, Zustand, Speedtest läuft)] mit Läufen von 1 bis 5 Zyklen und Standby-Lücken."""
        rng = random.Random(seed)
        cycles, now = [], 1000.0
        while len(cycles) < length:
            state = rng.choice(["ok", "ok", "ok", *self.STATES])
            loaded = rng.random() < 0.08
            if rng.random() < 0.03:
                now += 600
            for _ in range(rng.randint(1, 5)):
                cycles.append((now, state, loaded))
                now += 3
        return cycles

    def expected(self, cycles):
        """-> (Leitungsausfälle [(Beginn, Ende)], Zyklen {Zeit: effektiv unter Speedtest})."""
        outages, loaded_at, run, previous = [], {}, [], None

        def finish(end):
            if len(run) >= 2:
                outages.append((run[0], end))
            run.clear()

        for ts, state, loaded in cycles:
            if previous is not None and ts - previous > 20:
                finish(previous + 3)
            _, wan, wan2, _ = self.STATES[state]
            dead = not wan and not wan2
            if loaded and dead and len(run) >= 2:
                loaded = False  # ein bestätigter Ausfall läuft während eines Speedtests weiter
            loaded_at[ts] = loaded
            if dead and not loaded:
                run.append(ts)
            else:
                finish(ts)
            previous = ts
        finish(None)
        return outages, loaded_at

    def replay(self, cycles, db, settings):
        monitor = Monitor(db, settings)
        monitor._speedtest_ended = -1e9
        current, messages = {}, []

        def ping(ip, *_):
            router, wan, wan2, _ = self.STATES[current["state"]]
            received = router if ip == config.ROUTER_IP else wan if ip == config.WAN_IP else wan2
            return Probe(3, received, 10.0 if received else None, rtts=(10,) * received)

        monitor._dns.check = lambda *_: self.STATES[current["state"]][3]
        with mock.patch("netmonitor.monitor.ping_series", ping), \
                mock.patch("netmonitor.monitor.time.time", lambda: current["ts"]):
            for ts, state, loaded in cycles:
                current.update(ts=ts, state=state)
                (monitor.speedtest_running.set if loaded else monitor.speedtest_running.clear)()
                monitor._speedtest_ended = -1e9
                monitor.cycle()
                while not monitor.notifications.empty():
                    messages.append((ts, monitor.notifications.get()[0]))
        return messages

    def test_counting_matches_an_independent_oracle(self):
        for seed in range(12):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as folder:
                db = Database(Path(folder) / "z.db")
                try:
                    self.check(seed, db, config.Settings(Path(folder) / "settings.json"))
                finally:
                    db.close()

    def check(self, seed, db, settings):
        cycles = self.timeline(seed)
        messages = self.replay(cycles, db, settings)
        outages, loaded_at = self.expected(cycles)
        incidents = list(reversed(db.incidents()))
        end_of_run = cycles[-1][0] + 3

        # Leitungsausfälle: auf die Sekunde (ein Ursachenwechsel local/wan ist derselbe Ausfall)
        found = []
        for i in incidents:
            if i["category"] in ("local", "wan"):
                if found and found[-1][1] == i["start_ts"]:
                    found[-1] = (found[-1][0], i["end_ts"])
                else:
                    found.append((i["start_ts"], i["end_ts"]))
        self.assertEqual(found, outages)

        # Keine Zeit wird zweimal als Ausfall gezählt
        hard = [(i["start_ts"], i["end_ts"] or end_of_run) for i in incidents
                if i["category"] in ("local", "wan", "dns")]
        for (_, end), (start, _) in zip(hard, hard[1:]):
            self.assertLessEqual(end, start)

        # Verlustintervalle: genau die Zyklen mit externem Verlust bei fehlerfreiem Router,
        # die nicht schon in einem Leitungsausfall oder einer Teilstörung stecken
        covered = [(i["start_ts"], i["end_ts"] or end_of_run) for i in incidents
                   if i["category"] in ("local", "wan", "partial")]
        wanted = set()
        for ts, state, _ in cycles:
            router, wan, wan2, _ = self.STATES[state]
            if not loaded_at[ts] and router == 3 and (wan < 3 or wan2 < 3) \
                    and not any(a <= ts < b for a, b in covered):
                wanted.add(ts)
        micro = [(i["start_ts"], i["end_ts"]) for i in incidents if i["category"] == "micro"]
        self.assertEqual({ts for ts, _, _ in cycles if any(a <= ts < b for a, b in micro)}, wanted)
        self.assertEqual(sum(b - a for a, b in micro), 3 * len(wanted))

        # Verlustquoten in Datenbank und Kennzahlen: jedes verlorene Paket genau einmal
        totals = db.loss_stats(0)
        summary = stats.summarize(db.ping_rows(0, 1e12))
        for column, target in enumerate(("router", "wan", "wan2")):
            counted = [self.STATES[s][column] for ts, s, _ in cycles if not loaded_at[ts]]
            expected = (sum(3 - n for n in counted), 3 * len(counted))
            self.assertEqual(totals["direct", target], expected)
            self.assertEqual((summary[target]["lost"], summary[target]["sent"]), expected)
        failed = [not self.STATES[s][3] for ts, s, _ in cycles if not loaded_at[ts]]
        self.assertEqual(db.dns_counts(0, 1e12), (sum(failed), len(failed)))

        # Meldungen: jede Ausfallmeldung beim zweiten toten Zyklus, abwechselnd mit der Entwarnung
        for ts, kind in messages:
            if kind == "down":
                self.assertIn(ts - 3, [start for start, _ in outages])
        for (_, first), (_, second) in zip(messages, messages[1:]):
            if first == "ok":
                self.assertEqual(second, "down")

        # Tageswert und Blöcke zählen dieselben Sekunden wie die Vorfälle
        seconds = sum(b - a for a, b in hard)
        self.assertAlmostEqual(db.downtime_since(0, end_of_run)[0], seconds)
        self.assertAlmostEqual(sum(b["outage_s"] for b in group_incidents(incidents, end_of_run)), seconds)


class PacingTest(unittest.TestCase):
    """Kein Burst: Pings und DNS-Abfrage eines Zyklus gehen nacheinander auf die Leitung."""

    def run_cycle(self, answer_after, cycle_seconds=3.0):
        configure()
        sent, started = [], []

        def ping(ip, timeout_ms):
            sent.append((time.perf_counter(), ip))
            time.sleep(answer_after)
            return None

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(config, "PING_SPACING_S", PACING), \
                mock.patch.object(config, "CYCLE_SECONDS", cycle_seconds), \
                mock.patch.object(net, "ping", ping):
            db = Database(Path(folder) / "p.db")
            try:
                monitor = Monitor(db, config.Settings(Path(folder) / "settings.json"))
                monitor._dns.check = lambda *_: bool(sent.append((time.perf_counter(), "dns"))) or True
                started = time.perf_counter()
                monitor.cycle()
                took = time.perf_counter() - started
                self.stored = db._read("SELECT target, ts FROM samples")
                self.series = db.series(0, cycle_seconds)
            finally:
                db.close()
        return sorted(sent), took

    def test_nothing_is_sent_at_the_same_time_and_targets_take_turns(self):
        sent, _ = self.run_cycle(0.01)
        pings = [(at, ip) for at, ip in sent if ip != "dns"]
        self.assertEqual([ip for _, ip in pings], [config.ROUTER_IP, config.WAN_IP, config.WAN2_IP] * 3)
        for (first, _), (second, _) in zip(pings, pings[1:]):
            self.assertGreater(second - first, 0.12)
        dns = next(at for at, ip in sent if ip == "dns")
        self.assertGreater(min(abs(dns - at) for at, _ in pings), 0.05)

    def test_all_targets_of_a_cycle_share_one_timestamp(self):
        """Sonst lägen Linien, Verlustbalken und Tooltip im Ping-Verlauf nicht untereinander."""
        self.run_cycle(0.01)
        self.assertEqual({row["target"] for row in self.stored}, set(config.TARGETS))
        self.assertEqual(len({row["ts"] for row in self.stored}), 1)
        self.assertEqual(len({points[0][0] for points in self.series.values()}), 1)

    def test_a_dead_line_does_not_stretch_the_cycle(self):
        for cycle_seconds in (2.0, 3.0):
            dead = net.api_timeout(config.PING_TIMEOUT_MS) / 1000
            _, took = self.run_cycle(dead, cycle_seconds)
            self.assertLess(took, cycle_seconds)


class PingTimeoutTest(unittest.TestCase):
    def test_api_gets_enough_time_for_the_windows_timer_grid(self):
        for wanted in (500, 800, 1000, 1500):
            self.assertGreaterEqual(net.api_timeout(wanted) - 500, wanted)

    def test_a_dead_target_is_really_waited_for(self):
        """192.0.2.1 (Dokumentationsnetz) antwortet nie."""
        for _ in range(4):
            started = time.perf_counter()
            self.assertIsNone(net.ping("192.0.2.1", 800))
            if time.perf_counter() - started < 0.005:
                self.skipTest("keine Route ins Netz")
            self.assertGreaterEqual(time.perf_counter() - started, 0.8)

    def test_pings_of_one_cycle_do_not_add_up(self):
        from netmonitor.monitor import ping_series

        def slow(ip, timeout_ms):
            time.sleep(1.0)

        with mock.patch.object(net, "ping", slow):
            started = time.perf_counter()
            probe = ping_series("192.0.2.1")
        self.assertEqual((probe.sent, probe.received), (3, 0))
        self.assertLess(time.perf_counter() - started, 2.2)

    def test_reports_warn_about_measurements_of_the_old_method(self):
        configure()
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "m.db")
            try:
                db.add_samples(1_800_000_000.0, {"router": OK}, False, "direct")
                period = dict(since=1_799_999_000.0, until=1_800_001_000.0, now=1_800_001_000.0)
                self.assertNotIn("ACHTUNG", report.support_report(db, **period))
                db._write("UPDATE samples SET method = NULL")
                self.assertIn("ACHTUNG", report.support_report(db, **period))
            finally:
                db.close()


class AuditRegressionTest(unittest.TestCase):
    def setUp(self):
        configure()
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "a.db")
        self.monitor = Monitor(self.db, config.Settings(Path(self.tmp.name) / "settings.json"))
        self.monitor._dns.check = lambda *_: self.dns
        self.dns, self.wan, self.now = True, 3, 1000.0

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def cycle(self, wan=3, dns=True, at=None, loaded=False):
        self.wan, self.dns = wan, dns
        self.now = self.now if at is None else at
        (self.monitor.speedtest_running.set if loaded else self.monitor.speedtest_running.clear)()
        self.monitor._speedtest_ended = -1e9

        def ping(ip, *_):
            received = 3 if ip == config.ROUTER_IP else self.wan
            return Probe(3, received, 10.0 if received else None)

        with mock.patch("netmonitor.monitor.ping_series", ping), \
                mock.patch("netmonitor.monitor.time.time", lambda: self.now):
            self.monitor.cycle()
        self.now += 3

    def found(self, category):
        return [(i["start_ts"], i["end_ts"]) for i in reversed(self.db.incidents()) if i["category"] == category]

    def test_standby_is_not_counted_even_if_a_speedtest_starts_on_wake(self):
        self.cycle(wan=0)
        self.cycle(wan=0)
        self.cycle(at=5000.0, loaded=True)
        self.assertEqual(self.found("wan"), [(1000, 1006)])

    def test_manual_speedtest_does_not_cut_a_running_outage(self):
        self.cycle(wan=0)
        self.cycle(wan=0)
        self.cycle(wan=0, loaded=True)
        self.cycle(wan=0, loaded=True)
        self.cycle()
        self.assertEqual(self.found("wan"), [(1000, 1012)])

    def test_dns_outage_keeps_the_packet_loss_records(self):
        for wan in (3, 3, 2, 3, 2):
            self.cycle(wan=wan, dns=False)
        self.assertEqual(self.found("micro"), [(1006, 1009), (1012, 1015)])

    def test_loss_after_a_partial_disruption_is_not_dropped(self):
        monitor_ping = {config.WAN_IP: [0, 0, 2, 2], config.WAN2_IP: [3, 3, 3, 3]}
        for index in range(4):
            with mock.patch("netmonitor.monitor.ping_series", lambda ip, *_: Probe(
                    3, monitor_ping.get(ip, [3] * 4)[index], 10.0)), \
                    mock.patch("netmonitor.monitor.time.time", lambda: 1000.0 + 3 * index):
                self.monitor.cycle()
        self.assertEqual(self.found("partial"), [(1000, 1006)])
        self.assertEqual(self.found("micro"), [(1006, 1012)])

    def test_incident_ending_at_the_period_start_is_not_counted(self):
        self.db.close_incident(self.db.open_incident("wan", 100.0, "direct"), 106.0)
        self.assertEqual(report.period_incidents(self.db, 106.0, 200.0, None, 1000.0), [])

    def test_missing_contract_values_produce_no_criteria(self):
        terms = {"down": {"max": 1000, "normal": 0, "min": 0}, "up": {"max": 0, "normal": 0, "min": 0}}
        tests = [{"ts": 1000.0, "down_mbps": 950.0, "up_mbps": 40.0}]
        self.assertEqual(len(report.criteria_lines(tests, "down", terms)), 1)
        self.assertEqual(report.criteria_lines(tests, "up", terms), [])


class NotifierTest(unittest.TestCase):
    def feed(self, pattern):
        """pattern: je Zyklus "X" bestätigter Ausfall, "." Antwort, "-" tot aber unbestätigt."""
        notifier, messages = OutageNotifier(), []
        for index, state in enumerate(pattern):
            message = notifier.update(1000 + index * 3, "wan" if state == "X" else None, state == ".")
            if message:
                messages.append((index, *message))
        return messages

    def test_all_clear_after_two_answered_cycles(self):
        messages = self.feed("XX......")
        self.assertEqual([m[:3] for m in messages],
                         [(0, "down", "Totalausfall"), (3, "ok", "Verbindung wiederhergestellt")])
        self.assertIn("Ausfalldauer: 6 s", messages[1][3])

    def test_a_single_answer_between_outages_is_not_yet_the_all_clear(self):
        messages = self.feed("XX.XX.-..")
        self.assertEqual([m[:2] for m in messages], [(0, "down"), (8, "ok")])
        self.assertIn("Ausfalldauer: 12 s in 2 Ausfällen", messages[1][3])


class ScheduleTest(unittest.TestCase):
    def test_intervals(self):
        base = {"minutes": 7, "min": 20, "max": 5}
        self.assertIsNone(interval_seconds(dict(base, mode="off")))
        self.assertEqual(interval_seconds(dict(base, mode="fixed")), 420)
        for _ in range(50):
            self.assertTrue(300 <= interval_seconds(dict(base, mode="random")) <= 1200)


class SpeedtestParseTest(unittest.TestCase):
    def test_result(self):
        line = ('{"type":"result","ping":{"latency":13.1,"jitter":1.2},'
                '"download":{"bandwidth":117000000,"latency":{"iqm":41}},'
                '"upload":{"bandwidth":8900000,"latency":{"iqm":21}},"server":{"name":"A"},'
                '"interface":{"internalIp":"2001:db8::1","isVpn":false}}')
        result = parse_result(line, "")
        self.assertAlmostEqual(result["down_mbps"], 936.0)
        self.assertAlmostEqual(result["up_mbps"], 71.2)
        self.assertEqual((result["ip_version"], result["vpn"]), ("IPv6", 0))

    def test_error(self):
        with self.assertRaisesRegex(RuntimeError, "Cannot open socket"):
            parse_result("", '{"type":"log","level":"error","message":"Cannot open socket"}')


class ImpossibleSpeedTest(unittest.TestCase):
    """Die CLI lieferte schon -2^63 als Datenrate."""

    def test_new_result_is_rejected(self):
        line = ('{"type":"result","download":{"bandwidth":1000},'
                '"upload":{"bandwidth":-9223372036854775808}}')
        with self.assertRaises(RuntimeError):
            parse_result(line, "")

    def test_stored_result_is_marked_failed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            db = Database(path)
            db.add_speedtest({"ts": 1.0, "mode": "direct", "trigger": "manuell", "ok": 1,
                              "status": contract.OK, "down_mbps": 120.0, "up_mbps": -7.4e13})
            db.close()
            db = Database(path)
            row = db.speedtests()[0]
            db.close()
        self.assertEqual((row["ok"], row["down_mbps"], row["up_mbps"]), (0, 120.0, None))
        self.assertTrue(row["status"].startswith(contract.FAILED))


class TableSpeedTest(unittest.TestCase):
    """Eine sichtbare, volle Tabelle darf die Oberfläche nicht blockieren (war: 50 s je Aktualisierung)."""

    def test_filling_a_visible_table_is_fast(self):
        from PySide6.QtWidgets import QApplication, QHeaderView, QTableWidgetItem

        from netmonitor import theme

        app = QApplication.instance() or QApplication([])
        table = theme.Table(["Zeit", "Ereignis", "Modus"], 1)
        table.resize(900, 400)
        table.show()
        app.processEvents()
        started = time.perf_counter()
        table.setRowCount(1000)
        for row in range(1000):
            for column in range(3):
                table.setItem(row, column, QTableWidgetItem(f"Eintrag {row} {column}"))
        table.fit()
        app.processEvents()
        duration = time.perf_counter() - started
        modes = [table.horizontalHeader().sectionResizeMode(c) for c in range(3)]
        table.close()
        self.assertNotIn(QHeaderView.ResizeToContents, modes)
        self.assertLess(duration, 2.0)


class ContractTest(unittest.TestCase):
    def test_rating_against_product_sheet(self):
        terms = config.CONTRACT
        self.assertEqual(contract.evaluate(938, 71, terms, "direct", "LAN"), contract.OK)
        self.assertEqual(contract.evaluate(898, 35, terms, "direct", "LAN"), contract.BELOW_NORMAL)
        self.assertEqual(contract.evaluate(599, 71, terms, "direct", "LAN"), contract.BELOW_MIN)
        self.assertEqual(contract.evaluate(300, 40, terms, "repeater", "LAN"), contract.NOT_RATED)
        self.assertEqual(contract.evaluate(300, 40, terms, "direct", "WLAN"), contract.NOT_RATED)

    def test_bnetza_criteria_per_day(self):
        day = 86400
        tests = [{"ts": d * day + 43200, "down_mbps": v} for d, v in ((0, 950), (0, 500), (2, 860), (4, 899))]
        result = contract.criteria(tests, "down", config.CONTRACT)
        self.assertEqual((result["days"], result["days_reaching_90_max"], result["days_below_min"]), (3, 1, 1))
        self.assertEqual(result["share_normal"], 0.75)


class ReportTest(unittest.TestCase):
    def test_support_report_documents_measurement_conditions(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "r.db")
            try:
                now = 1_800_000_000.0
                db.add_environment(now - 60, "direct", {"adapter": "Realtek", "medium": "LAN",
                                                 "link_speed": "1 Gbps", "ipv4": True, "ipv6": True})
                db.add_micro(now - 30, now - 27, "direct", "nur 1.1.1.1")
                text = report.support_report(db, now=now)
            finally:
                db.close()
        for part in ("TKG", "Breitbandmessung", "RFC 6673", "IPv6", "LAN", "600", "4. AUSFALL UND PAKETVERLUST", "Build", "RFC 3550", "Jitter"):
            self.assertIn(part, text)
        self.assertRegex(text, r"Erstellt: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}")


class StatsTest(unittest.TestCase):
    def test_percentiles_loss_and_jitter(self):
        rows = [{"ts": 1000 + i * 3, "target": "wan", "rtts": "10,20,10", "loss_pct": 0.0} for i in range(10)]
        rows.append({"ts": 1030, "target": "wan", "rtts": "100", "loss_pct": 200 / 3})
        result = stats.summarize(rows)["wan"]
        self.assertEqual((result["sent"], result["lost"], result["median"]), (33, 2, 10))
        self.assertEqual((result["p95"], result["p99"]), (20, 100))
        self.assertGreater(result["jitter"], 5)
        self.assertIsNone(stats.summarize(rows[:2])["wan"]["jitter"])
        self.assertIsNone(stats.summarize(rows)["router"]["median"])

    def test_percentile_nearest_rank(self):
        values = list(range(1, 101))
        self.assertEqual((stats.percentile(values, 95), stats.percentile(values, 99)), (95, 99))


class EnvironmentTest(unittest.TestCase):
    def test_adapter_details(self):
        info = environment.parse_adapter(
            '{"InterfaceDescription":"Realtek","PhysicalMediaType":"802.3","LinkSpeed":"1 Gbps",'
            '"DriverVersion":"1.2","LocalIPv4":"192.168.1.10","Gateway":"192.168.1.1"}')
        self.assertEqual((info["medium"], info["link_speed"], info["gateway"]),
                         ("LAN", "1 Gbit/s", "192.168.1.1"))
        self.assertEqual(environment.parse_adapter("")["driver"], "unbekannt")


class ConfigTest(unittest.TestCase):
    def tearDown(self):
        configure()

    def test_new_users_start_neutral(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = config.Settings(Path(folder) / "settings.json")
            self.assertTrue(settings.first_run)
            data = settings.data()
        self.assertEqual((data["provider"], data["tariff"], data["language"], data["mode"]), ("", "", "auto", "direct"))
        self.assertFalse(contract.has_terms(data["contract"]))
        config.apply(data)
        self.assertEqual(contract.evaluate(10, 1, config.CONTRACT, "direct", "LAN"), contract.NOT_RATED)
        self.assertIn("Keine Vertragsdatenraten", "\n".join(report._connection_lines(config.CONTRACT)))
        self.assertEqual(data["router_ip"], config.FALLBACK_ROUTER)

    def test_changed_targets_bump_generation(self):
        before = config.generation
        configure(provider="Andere")
        self.assertEqual(config.generation, before)
        configure(wan_ip="9.9.9.9")
        self.assertEqual(config.generation, before + 1)
        self.assertEqual(config.target_label("wan"), "Quad9 9.9.9.9")
        self.assertIn("9.9.9.9", detector.cause("wan"))

    def test_broken_values_fall_back(self):
        configure(router_ip="kein router", cycle_seconds=0, high_ping_ms="x", retention_raw_days=-5)
        self.assertEqual((config.ROUTER_IP, config.CYCLE_SECONDS, config.HIGH_PING_MS, config.RAW_DAYS),
                         (config.FALLBACK_ROUTER, 2, 100, 1))
        self.assertEqual(config.MODES["geloescht"], "geloescht")

    def test_longer_interval_scales_gap_and_monitored_time(self):
        configure(cycle_seconds=10)
        self.assertEqual(config.GAP_SECONDS, 50)
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "i.db")
            try:
                db.add_samples(100.0, {"router": OK}, False, "direct")
                configure()
                db.add_samples(110.0, {"router": OK}, True, "direct")
                overview = db.sample_overview(0)
            finally:
                db.close()
        self.assertEqual((overview["seconds"], overview["loaded_seconds"]), (13, 3))

    def test_gateway_is_detected_or_none(self):
        gateway = net.default_gateway()
        if gateway is not None:
            self.assertRegex(gateway, r"^\d{1,3}(\.\d{1,3}){3}$")


class LanguageTest(unittest.TestCase):
    def tearDown(self):
        configure()

    def test_every_marked_text_has_an_english_version(self):
        keys = set()
        for path in (ROOT / "netmonitor").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "N_")
                        and node.args and isinstance(node.args[0], ast.Constant)):
                    keys.add(node.args[0].value)
        self.assertEqual(sorted(keys - set(i18n.EN)), [])

    def test_english_report_and_csv(self):
        configure("en")
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "e.db")
            try:
                now = 1_800_000_000.0
                db.add_samples(now - 30, {t: OK for t in ("router", "wan", "wan2")}, False, "direct")
                db.add_micro(now - 30, now - 27, "direct", "both")
                db.add_speedtest(dict(ts=now - 20, mode="direct", ok=1, status=contract.OK, down_mbps=900.0,
                                      up_mbps=60.0, trigger="manuell", medium="LAN"))
                text = report.support_report(db, now=now)
                path = Path(folder) / "e.csv"
                report.export_speedtests_csv(db, str(path))
                table = path.read_text(encoding="utf-8-sig")
            finally:
                db.close()
        for part in ("INTERNET CONNECTION FAULT REPORT", "Meets contract", "Beispielnetz", "RFC 6673"):
            self.assertIn(part, text)
        for german in ("Vertragswerte", "Störung", "Messung", "betroffen"):
            self.assertNotIn(german, text)
        self.assertIn("900.0,60.0", table)
        self.assertIn("Meets contract", table)
        self.assertIn("manual", table)


class UpdaterTest(unittest.TestCase):
    BASE = "https://github.com/dwohlgemuth-link/NetMonitor/releases/"
    HASH = "a" * 64
    COMMIT = "c" * 40

    def data(self, tag="v1.1.0", url=None, digest=None):
        return {"tag_name": tag, "body": "Neu", "html_url": self.BASE + "tag/" + tag, "assets": [{
            "name": f"NetMonitor-{tag}-win-x64-Setup.exe", "size": 10, "updated_at": "2026-01-01T00:00:00Z",
            "browser_download_url": url or self.BASE + "download/x-win-x64-Setup.exe",
            "digest": f"sha256:{self.HASH}" if digest is None else digest}]}

    def release(self, *args, **kwargs):
        return updater.parse_release(self.data(*args, **kwargs))

    def state(self, release, rebuilt=False, skipped=("", "")):
        return updater.state(release, rebuilt, *skipped, current="1.0.0")

    def test_only_newer_versions_are_offered(self):
        self.assertEqual(self.state(None), "none")
        self.assertEqual(self.state(self.release("v1.1.0")), "available")
        self.assertEqual(self.state(self.release("v1.0.0")), "current")
        self.assertEqual(self.state(self.release("v0.9.0")), "current")
        self.assertIsNone(self.release("nightly"))
        self.assertIsNone(updater.parse_release(dict(self.data(), prerelease=True)))

    def test_installed_copy_detects_rebuild_by_setup_hash(self):
        release = self.release("v1.0.0")
        self.assertTrue(updater.is_rebuilt(release, "1.0.0", "b" * 64, None))
        # Der Hash entscheidet; ein abweichender Commit ändert daran nichts.
        self.assertFalse(updater.is_rebuilt(release, "1.0.0", self.HASH.upper(), "d" * 40, lambda tag: self.COMMIT))
        self.assertFalse(updater.is_rebuilt(release, "0.9.0", "b" * 64, None))

    def test_portable_copy_detects_rebuild_by_tag_commit(self):
        release = self.release("v1.0.0")
        asked = []

        def remote(tag):
            asked.append(tag)
            return self.COMMIT

        self.assertTrue(updater.is_rebuilt(release, "1.0.0", None, "d" * 40, remote))
        self.assertFalse(updater.is_rebuilt(release, "1.0.0", None, self.COMMIT, remote))
        self.assertEqual(asked, ["v1.0.0", "v1.0.0"])
        self.assertFalse(updater.is_rebuilt(release, "1.0.0", None, None, remote))  # Start aus dem Quelltext
        self.assertFalse(updater.is_rebuilt(release, "1.0.0", None, "d" * 40, lambda tag: None))

    def test_skipping_hides_exactly_this_build(self):
        release = self.release("v1.1.0")
        skipped = (release.version, release.build)
        self.assertEqual(self.state(release, skipped=skipped), "skipped")
        self.assertEqual(self.state(self.release("v1.1.0", digest="sha256:" + "e" * 64), skipped=skipped),
                         "available")
        self.assertEqual(self.state(self.release("v1.2.0"), skipped=skipped), "available")
        self.assertEqual(self.release(digest="").build, "2026-01-01T00:00:00Z")

    def test_build_commit_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "build-commit.txt"
            self.assertIsNone(updater.build_commit(path))
            path.write_text(self.COMMIT + "\r\n", encoding="ascii")
            self.assertEqual(updater.build_commit(path), self.COMMIT)

    def test_install_needs_trusted_url_and_digest(self):
        self.assertTrue(self.release().installable)
        self.assertFalse(self.release(url="https://example.org/x.exe").installable)
        self.assertFalse(self.release(digest="").installable)

    def test_checksum_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "setup.exe"
            path.write_bytes(b"abc")
            self.assertTrue(updater.verify(
                path, "BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD"))
            self.assertFalse(updater.verify(path, self.HASH))


class UpdateControllerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SettingsViewTest.setUpClass()

    def tearDown(self):
        i18n.set_language("de")

    def finish(self, controller):
        for _ in range(200):
            controller.poll()
            if not controller.busy:
                return
            time.sleep(0.01)
        self.fail("Hintergrundarbeit nicht beendet")

    def controller(self, folder):
        from netmonitor.update_ui import UpdateController
        return UpdateController(config.Settings(Path(folder) / "settings.json"))

    def test_status_popup_state_skip_and_reset(self):
        release = updater.parse_release(UpdaterTest().data("v9.0.0"))
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(updater, "check", return_value=(release, False)):
            i18n.set_language("de")
            controller = self.controller(folder)
            self.assertIn("noch nicht geprüft", controller.status_text())
            found = []
            controller.found.connect(lambda: found.append(True))
            controller.check()
            self.finish(controller)
            self.assertEqual(controller.status_text(), f"Installiert: {__version__} · GitHub: 9.0.0 verfügbar!")
            self.assertTrue(controller.pending)
            controller.later()
            self.assertFalse(controller.pending)
            controller.check()
            self.finish(controller)
            self.assertTrue(controller.pending)  # nächste Prüfung zeigt den Hinweis wieder
            self.assertEqual(found, [True, True])     # jede Prüfung bietet das Update an
            controller.skip()
            self.assertTrue(controller.has_skipped)
            self.assertFalse(controller.pending)
            self.assertIn("(übersprungen)", controller.status_text())
            i18n.set_language("en")
            self.assertEqual(controller.status_text(), f"Installed: {__version__} · GitHub: 9.0.0 (skipped)")
            controller.reset_skipped()
            self.assertTrue(controller.pending)
            self.assertEqual(controller.title(), "Version 9.0.0 is available")

    def test_failed_check_and_failed_install(self):
        release = updater.parse_release(UpdaterTest().data("v9.0.0"))
        with tempfile.TemporaryDirectory() as folder, self.assertLogs(level="WARNING"):
            controller = self.controller(folder)
            with mock.patch.object(updater, "check", side_effect=OSError("offline")):
                controller.check()
                self.finish(controller)
            self.assertIn("Prüfung fehlgeschlagen", controller.status_text())
            controller.release = release
            with mock.patch.object(updater, "is_installed", return_value=True), \
                    mock.patch.object(updater, "install", side_effect=ValueError("kaputt")):
                controller.install()
                self.finish(controller)
            self.assertEqual(controller.progress_text(), "Installation nicht möglich: kaputt")

    def test_schedule_checks_every_six_hours_and_retries_after_a_failure(self):
        from netmonitor import update_ui
        with tempfile.TemporaryDirectory() as folder:
            controller = self.controller(folder)
            with mock.patch.object(updater, "check", return_value=(None, False)) as check:
                controller.start_schedule()
                controller.stop_schedule()
                controller.tick()
                check.assert_not_called()  # die erste Prüfung läuft über den Starttimer
                controller.next_check = time.time() - 1
                controller.tick()
                self.finish(controller)
                check.assert_called_once()
                self.assertAlmostEqual(controller.next_check - time.time(), 6 * 3600, delta=5)
            with mock.patch.object(updater, "check", side_effect=OSError("offline")), \
                    self.assertLogs(level="WARNING"):
                controller.check()
                self.finish(controller)
            self.assertAlmostEqual(controller.next_check - time.time(), update_ui.RETRY_S, delta=5)

    def test_portable_copy_opens_the_release_page(self):
        release = updater.parse_release(UpdaterTest().data("v9.0.0"))
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(updater, "is_installed", return_value=False), \
                mock.patch("webbrowser.open") as browser, mock.patch.object(updater, "install") as install:
            controller = self.controller(folder)
            controller.release = release
            controller.install()
            browser.assert_called_once_with(release.page_url)
            install.assert_not_called()

    def test_automatic_check_can_be_switched_off(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(updater, "check") as check:
            controller = self.controller(folder)
            controller.settings.set("update_check", False)
            controller.check(manual=False)
            self.assertIsNone(controller.busy)
            check.assert_not_called()

    def test_release_notes_fall_back_to_the_last_check(self):
        release = updater.parse_release(UpdaterTest().data("v9.0.0"))
        with tempfile.TemporaryDirectory() as folder:
            controller = self.controller(folder)
            controller.release = release
            with mock.patch.object(updater, "fetch", side_effect=OSError("offline")), \
                    self.assertLogs(level="WARNING"):
                self.assertEqual(controller.load_notes(), "Neu")
            with mock.patch.object(updater, "fetch", return_value=None):
                self.assertEqual(controller.load_notes(), "Keine Release-Notes.")


class SettingsViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def view(self):
        from netmonitor.settings_view import SettingsView
        from netmonitor.update_ui import UpdateController
        data = {**copy.deepcopy(config.DEFAULT_SETTINGS), **copy.deepcopy(EXAMPLE)}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        updates = UpdateController(config.Settings(Path(folder.name) / "settings.json"))
        return SettingsView(data, updates), data

    def test_unchanged_settings_survive_saving(self):
        view, data = self.view()
        self.assertEqual(view.validate(), [])
        values = view.values()
        for key, value in values.items():
            self.assertEqual(value, data[key], key)

    def test_invalid_input_is_rejected(self):
        view, _ = self.view()
        saved = []
        view.saved.connect(lambda *args: saved.append(args))
        view.router.setText("fritz.box")
        view.dns_names.setText("kein name!")
        view.rates["down", "min"].setValue(900)
        view.save()
        self.assertEqual(saved, [])
        self.assertEqual(len(view.error.text().split(" · ")), 3)
        view.router.setText("1.1.1.1")
        self.assertIn("verschiedene Adressen", " ".join(view.validate()) or view.error.text())

    def test_modes_can_be_added_and_removed(self):
        view, _ = self.view()
        view.add_mode_button.click()
        view.mode_rows[-1]["name"].setText("Powerline")
        view._remove_mode_row(view.mode_rows[0])
        values = view.values()
        self.assertEqual([m["key"] for m in values["modes"]], ["repeater", "mode1"])
        self.assertEqual(values["mode"], "repeater")


class MainWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SettingsViewTest.setUpClass()

    def tearDown(self):
        configure()

    def test_saving_settings_rebuilds_the_window_in_the_new_language(self):
        from netmonitor import autostart, ui

        class Idle:
            reset_generation = version = 0
            running = False
            next_due = None
            notifications = queue.SimpleQueue()

            def snapshot(self):
                return None

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(autostart, "is_enabled", return_value=False), \
                mock.patch.object(autostart, "set_enabled") as set_autostart, \
                mock.patch.object(ui.UpdateController, "check"):
            settings = config.Settings(Path(folder) / "settings.json")
            settings.update(copy.deepcopy(EXAMPLE) | {"language": "de"})
            db = Database(Path(folder) / "w.db")
            window = ui.MainWindow(db, settings, Idle(), Idle())
            try:
                # Ohne Messwerte grau, in Fenster und Tray dasselbe Statussymbol.
                self.assertEqual(window.windowIcon().cacheKey(), window.icons["idle"].cacheKey())
                self.assertEqual(window.tray.icon().cacheKey(), window.icons["idle"].cacheKey())
                self.assertEqual(window.export_button.text(), "Bericht && Daten exportieren")
                window.open_settings()
                view = window.settings_view
                view.language.setCurrentIndex(view.language.findData("en"))
                view.wan.setText("9.9.9.9")
                view.autostart.setChecked(True)
                view.save()
                self.assertIsNone(window.settings_view)
                self.assertEqual(window.export_button.text(), "Export report && data")
                self.assertEqual(window.tabs.tabText(0), "Grouped disruptions")
                self.assertEqual(config.WAN_IP, "9.9.9.9")
                self.assertEqual(config.Settings(settings.path).get("language"), "en")
                set_autostart.assert_called_once_with(True)
                window.open_settings()
                window.close_settings()
            finally:
                window.timer.stop()
                window.updates.stop_schedule()
                window.tray.hide()
                window.deleteLater()
                db.close()


class ExportTest(unittest.TestCase):
    """Zeitraum und Verbindungsmodus gelten für alle Ausgaben; Speedtests stehen im Verlauf."""

    @classmethod
    def setUpClass(cls):
        SettingsViewTest.setUpClass()

    def setUp(self):
        configure()
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.db = Database(self.folder / "export.db")
        self.now = time.time()
        # Zwei Tage zurück: ein Ausfall im WLAN. Letzte Stunde: ein Ausfall und ein Speedtest direkt per LAN.
        self.old = self.now - 2 * 86400
        for start, mode in ((self.old, "repeater"), (self.now - 1800, "direct")):
            for offset in range(0, 300, 3):
                loaded = mode == "direct" and 90 <= offset < 120
                probes = {target: Probe(3, 3, 10.0, rtts=(9, 10, 11)) for target in ("router", "wan", "wan2")}
                probes["dns"] = Probe(1, 1, None, dns_ms=5.0)
                self.db.add_samples(start + offset, probes, loaded, mode)
            incident = self.db.open_incident("wan", start + 30, mode)
            self.db.close_incident(incident, start + 60)
        self.db.add_speedtest(dict(
            ts=self.now - 1800 + 90, mode="direct", ok=1, down_mbps=480.0, up_mbps=45.0, ping_ms=12.0,
            jitter_ms=1.0, down_loaded_ms=38.0, up_loaded_ms=24.0, trigger="manuell", medium="LAN",
            status=contract.NOT_RATED))

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
        configure()

    def csv_rows(self, export, **period):
        path = self.folder / "x.csv"
        export(self.db, str(path), **period)
        return path.read_text(encoding="utf-8-sig").splitlines()[1:]

    def test_period_and_mode_limit_every_output(self):
        recent = {"since": self.now - 3600, "until": self.now}
        self.assertEqual(len(self.csv_rows(report.export_speedtests_csv, **recent)), 1)
        self.assertEqual(self.csv_rows(report.export_speedtests_csv, since=self.old - 60, until=self.old + 600), [])
        self.assertEqual(sum("Repeater" in row for row in self.csv_rows(report.export_blocks_csv, **recent)), 0)
        everything = {"since": self.db.first_timestamp(), "until": self.now}
        self.assertGreater(len(self.csv_rows(report.export_blocks_csv, **everything)),
                           len(self.csv_rows(report.export_blocks_csv, **recent)))
        wireless = report.support_report(self.db, mode="repeater", **everything)
        self.assertIn("Verbindungsmodus: Repeater", wireless)
        self.assertIn("Keine Speedtests im Zeitraum.", wireless)
        self.assertNotIn("[Direkt-LAN]", wireless)

    def test_incidents_are_cut_to_the_period(self):
        incidents = report.period_incidents(self.db, self.old + 40, self.old + 50, None, self.now)
        self.assertEqual([(i["start_ts"], i["end_ts"]) for i in incidents], [(self.old + 40, self.old + 50)])

    def test_speedtest_mark_covers_the_load_and_its_tooltip_names_the_values(self):
        from netmonitor.graph import speedtest_lines

        mark, = self.db.speedtest_marks(self.now - 3600, self.now)
        self.assertAlmostEqual(mark["end_ts"] - mark["ts"], 27, delta=0.1)
        text = "\n".join(speedtest_lines(mark))
        for expected in ("480", "45", "38", "24"):
            self.assertIn(expected, text)

    def test_pdf_report_is_written(self):
        from netmonitor import pdf_report

        data = pdf_report.collect(self.db, self.db.first_timestamp(), self.now)
        self.assertEqual(len(data["blocks"]), 2)
        self.assertEqual([label for label, _ in data["metrics"]], list(config.MODES.values())[:2])
        path = self.folder / "bericht.pdf"
        pdf_report.render(data, str(path))
        content = path.read_bytes()
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertGreater(len(content), 10000)
        empty = pdf_report.collect(self.db, self.now - 86400 * 40, self.now - 86400 * 39)
        pdf_report.render(empty, str(path))  # leerer Zeitraum ergibt ebenfalls ein Dokument

    def test_dialog_quick_ranges_and_exports(self):
        from netmonitor.export_ui import ExportDialog

        dialog = ExportDialog(None, self.db, table=2)
        since, until = dialog.period()
        self.assertAlmostEqual(until - since, 86400, delta=120)
        dialog.choose_range(None)
        self.assertLessEqual(dialog.period()[0], self.old)
        for kind in ("pdf", "txt", "csv"):
            dialog.choose_format(kind)
            path = self.folder / f"out.{kind}"
            dialog.export(str(path))
            deadline = time.time() + 20
            while dialog.busy and time.time() < deadline:
                time.sleep(0.05)
                dialog._poll() if dialog.busy else None
            self.assertTrue(path.exists() and path.stat().st_size > 100, kind)
            self.assertEqual(dialog.saved_path, str(path))
        self.assertIn("speedtests", dialog.default_name())
        dialog.end_field.setDateTime(dialog.start_field.dateTime().addSecs(-3600))
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.deleteLater()


class UpdatePopupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SettingsViewTest.setUpClass()

    def tearDown(self):
        configure()

    def test_popup_waits_for_the_window_and_closing_it_means_later(self):
        from netmonitor import autostart, ui

        class Idle:
            reset_generation = version = 0
            running = False
            next_due = None
            notifications = queue.SimpleQueue()

            def snapshot(self):
                return None

        release = updater.parse_release(UpdaterTest().data("v9.0.0"))
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(autostart, "is_enabled", return_value=False), \
                mock.patch.object(ui.QSystemTrayIcon, "isSystemTrayAvailable", return_value=True), \
                mock.patch.object(ui.UpdateController, "start_schedule"):
            settings = config.Settings(Path(folder) / "settings.json")
            settings.update(copy.deepcopy(EXAMPLE) | {"language": "de", "tray_hint_shown": True})
            db = Database(Path(folder) / "p.db")
            window = ui.MainWindow(db, settings, Idle(), Idle())
            app = SettingsViewTest.app
            try:
                updates = window.updates
                updates.release, updates.checked = release, True
                with mock.patch.object(window.tray, "showMessage") as message:
                    updates.found.emit()  # Fenster liegt noch im Infobereich
                    updates.found.emit()
                    self.assertIsNone(window.update_popup)
                    message.assert_called_once()
                window.show()
                app.processEvents()
                popup = window.update_popup
                self.assertTrue(popup.isVisible())
                self.assertEqual(popup.title.text(), "Version 9.0.0 ist verfügbar")
                self.assertEqual(popup.notes.toPlainText(), "Neu")
                self.assertIs(window.centralWidget(), window.stack)  # keine Leiste im Hauptfenster

                window.close()  # in den Infobereich: Popup verschwindet, bleibt aber offen vorgemerkt
                self.assertFalse(popup.isVisible())
                self.assertTrue(updates.pending)
                window.show()
                app.processEvents()
                self.assertTrue(popup.isVisible())

                popup.close()  # Fensterkreuz
                self.assertFalse(popup.isVisible())
                self.assertFalse(updates.pending)

                updates.dismissed = False  # nächste Prüfung
                updates.found.emit()
                self.assertTrue(popup.isVisible())
                popup.skip_button.click()
                self.assertFalse(popup.isVisible())
                self.assertTrue(updates.has_skipped)
            finally:
                window.timer.stop()
                window.quitting = True
                window.tray.hide()
                window.hide()
                window.deleteLater()
                db.close()


class GraphZoomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SettingsViewTest.setUpClass()

    def graph(self):
        from netmonitor.graph import PingGraph
        graph = PingGraph()
        graph.set_range(10000, 13600)
        return graph

    def test_zoom_keeps_the_anchor_and_can_be_reset(self):
        graph = self.graph()
        changes = []
        graph.view_changed.connect(lambda: changes.append(graph.zoomed))
        self.assertEqual(graph.window(), (10000, 13600))
        graph.zoom(3, anchor=11000)
        begin, end = graph.window()
        self.assertAlmostEqual(end - begin, 3600 * 0.8 ** 3)
        self.assertAlmostEqual((11000 - begin) / (end - begin), 1000 / 3600)
        graph.reset_view()
        self.assertEqual(graph.window(), (10000, 13600))
        self.assertEqual(changes, [True, False])

    def test_limits_and_zooming_back_out(self):
        graph = self.graph()
        graph.zoom(100)
        begin, end = graph.window()
        self.assertAlmostEqual(end - begin, 60)
        graph.zoom(-100)
        self.assertFalse(graph.zoomed)

    def test_panning_stays_inside_the_range_and_follows_the_live_edge(self):
        graph = self.graph()
        graph.zoom(4)
        span = 3600 * 0.8 ** 4
        graph.pan(-99999)
        self.assertEqual(graph.window()[0], 10000)
        graph.set_range(10060, 13660)  # Zeit läuft: der alte Ausschnitt bleibt im Zeitraum
        self.assertEqual(graph.window()[0], 10060)
        graph.pan(99999)
        graph.set_range(10120, 13720)  # am rechten Rand läuft er mit
        self.assertAlmostEqual(graph.window()[1], 13720)
        self.assertAlmostEqual(graph.window()[0], 13720 - span)


class AppIdTest(unittest.TestCase):
    def test_name_and_logo_are_registered(self):
        import winreg

        from netmonitor import appid
        app_id = "DWohlgemuthLink.NetMonitor.UnitTest"
        path = f"{appid.KEY}\\{app_id}"
        try:
            appid.register(app_id, overwrite=True)
            appid.register(app_id, Path("C:/other.png"), overwrite=False)  # vorhandenes bleibt
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                self.assertEqual(winreg.QueryValueEx(key, "DisplayName")[0], "NetMonitor")
                self.assertEqual(winreg.QueryValueEx(key, "IconUri")[0], str(appid.LOGO))
        finally:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
        self.assertTrue(appid.LOGO.exists())
        installer = (Path(appid.__file__).parent.parent / "installer" / "NetMonitor.iss").read_text("utf-8-sig")
        self.assertIn(appid.APP_ID, installer)


class NoSymbolsTest(unittest.TestCase):
    def test_sources_contain_no_emoji_or_symbol_characters(self):
        allowed = set("§°©®")
        found = []
        for path in sorted((Path(__file__).resolve().parent.parent / "netmonitor").glob("*.py")):
            for char in set(path.read_text(encoding="utf-8")):
                symbol = unicodedata.category(char) == "So" or 0x2190 <= ord(char) <= 0x2BFF \
                    or ord(char) >= 0x1F000 or char in "•×✓✖"
                if symbol and char not in allowed:
                    found.append(f"{path.name}: U+{ord(char):04X}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
