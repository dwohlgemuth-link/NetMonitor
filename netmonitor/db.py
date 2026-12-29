"""SQLite-Speicher. Eine Verbindung, per Lock für alle Threads geschützt."""

import sqlite3
import threading
import time
from pathlib import Path

from . import config, contract
from .detector import CATEGORIES, cause
from .i18n import N_, tr

# 2: Ping-Zeitlimit wird eingehalten; ältere Messungen (ohne Wert) zählen zu viel Verlust.
METHOD = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts REAL NOT NULL, target TEXT NOT NULL, status TEXT NOT NULL,
    latency_ms REAL, loss_pct REAL NOT NULL, dns_ms REAL,
    during_speedtest INTEGER NOT NULL DEFAULT 0, mode TEXT NOT NULL, rtts TEXT, interval REAL,
    method INTEGER
);
CREATE INDEX IF NOT EXISTS samples_ts ON samples(ts);

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY, start_ts REAL NOT NULL, end_ts REAL,
    last_seen_ts REAL NOT NULL, duration_s REAL, category TEXT NOT NULL,
    cause TEXT NOT NULL, mode TEXT NOT NULL, note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS incidents_start ON incidents(start_ts);

CREATE TABLE IF NOT EXISTS speedtests (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, mode TEXT NOT NULL, ok INTEGER NOT NULL,
    status TEXT NOT NULL, down_mbps REAL, up_mbps REAL, ping_ms REAL, jitter_ms REAL,
    down_loaded_ms REAL, up_loaded_ms REAL, packet_loss REAL, server TEXT, url TEXT,
    trigger TEXT NOT NULL, medium TEXT, link_speed TEXT, ip_version TEXT, vpn INTEGER
);
CREATE INDEX IF NOT EXISTS speedtests_ts ON speedtests(ts);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, severity TEXT NOT NULL,
    text TEXT NOT NULL, mode TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_ts ON events(ts);

CREATE TABLE IF NOT EXISTS environment (
    ts REAL NOT NULL, mode TEXT NOT NULL, adapter TEXT, medium TEXT, link_speed TEXT,
    ipv4 INTEGER NOT NULL, ipv6 INTEGER NOT NULL, driver TEXT, local_ipv4 TEXT, gateway TEXT
);
"""


class Database:
    def __init__(self, path=config.DB_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.path = str(path)
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA)
            for table, added in (
                    ("speedtests", (("medium", "TEXT"), ("link_speed", "TEXT"),
                                    ("ip_version", "TEXT"), ("vpn", "INTEGER"))),
                    ("samples", (("rtts", "TEXT"), ("interval", "REAL"), ("method", "INTEGER"))),
                    ("environment", (("driver", "TEXT"), ("local_ipv4", "TEXT"), ("gateway", "TEXT")))):
                columns = {row[1] for row in self._conn.execute(f"PRAGMA table_info({table})")}
                for name, kind in added:
                    if name not in columns:
                        self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            # Bis 1.1.0 gespeicherte Überläufe der CLI (negative Datenraten) verfälschen jede Auswertung.
            self._conn.execute(
                "UPDATE speedtests SET ok = 0, status = ?,"
                " down_mbps = CASE WHEN down_mbps >= 0 THEN down_mbps END,"
                " up_mbps = CASE WHEN up_mbps >= 0 THEN up_mbps END"
                " WHERE down_mbps < 0 OR up_mbps < 0",
                (f"{contract.FAILED}: {tr(contract.INVALID_VALUES)}",))
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.close()

    def _write(self, sql, args=()):
        with self._lock, self._conn:
            return self._conn.execute(sql, args)

    def _read(self, sql, args=()):
        with self._lock:
            return [dict(row) for row in self._conn.execute(sql, args).fetchall()]

    def clear_all(self):
        """Alle Messdaten unwiderruflich löschen, auch aus den freien Seiten der Datei."""
        with self._lock:
            with self._conn:
                for table in ("samples", "incidents", "speedtests", "events", "environment"):
                    self._conn.execute(f"DELETE FROM {table}")
            self._conn.execute("VACUUM")
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # --- Messwerte ---------------------------------------------------------
    def add_samples(self, ts, probes: dict, during_speedtest: bool, mode: str):
        rows = [
            (ts, target, p.status, p.latency_ms, p.loss_pct, p.dns_ms, int(during_speedtest), mode,
             ",".join(f"{v:g}" for v in p.rtts), config.CYCLE_SECONDS, METHOD)
            for target, p in probes.items()
        ]
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO samples (ts, target, status, latency_ms, loss_pct, dns_ms, during_speedtest,"
                " mode, rtts, interval, method) VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)

    def series(self, since: float, bucket_s: float, until: float = 1e12, mode: str | None = None):
        """Verdichtete Zeitreihen: {ziel: [(zeit, max_latenz | None, verlust_%)]}."""
        rows = self._read(
            "SELECT target, CAST(ts / ? AS INTEGER) AS b, MAX(latency_ms) AS lat,"
            " AVG(loss_pct) AS loss FROM samples WHERE ts >= ? AND ts <= ? AND (? IS NULL OR mode = ?)"
            " GROUP BY target, b ORDER BY b",
            (bucket_s, since, until, mode, mode),
        )
        result = {t: [] for t in config.TARGETS}
        for r in rows:
            result[r["target"]].append(((r["b"] + 0.5) * bucket_s, r["lat"], r["loss"]))
        return result

    def monitored_seconds(self, since: float) -> float:
        return self.sample_overview(since)["seconds"]

    def loss_stats(self, since: float, until: float = 1e12, mode: str | None = None):
        """{(modus, ziel): (verloren, gesendet)} ohne Messungen während eines Speedtests.

        Bei Ping-Zielen sind das Echo-Anfragen, beim DNS-Ziel ganze Prüfungen.
        """
        rows = self._read(
            "SELECT mode, target, COUNT(*) AS n, SUM(loss_pct) AS loss FROM samples"
            " WHERE ts >= ? AND ts <= ? AND (? IS NULL OR mode = ?) AND during_speedtest = 0"
            " GROUP BY mode, target",
            (since, until, mode, mode),
        )
        result = {}
        for r in rows:
            sent = r["n"] * (1 if r["target"] == "dns" else config.PINGS_PER_CYCLE)
            result[r["mode"], r["target"]] = (round(r["loss"] / 100 * sent / r["n"]), sent)
        return result

    def early_timeouts_until(self, since: float, until: float = 1e12, mode: str | None = None) -> float | None:
        """Letzte Messung im Zeitraum, die noch mit dem zu kurzen Ping-Zeitlimit entstand."""
        return self._read(
            "SELECT MAX(ts) AS last FROM samples WHERE ts >= ? AND ts <= ? AND target = 'router'"
            " AND (? IS NULL OR mode = ?) AND method IS NULL", (since, until, mode, mode))[0]["last"]

    def purge_samples(self):
        self._write("DELETE FROM samples WHERE ts < ?", (time.time() - config.RAW_DAYS * 86400,))
        for table in ("events", "environment"):
            self._write(f"DELETE FROM {table} WHERE ts < ?", (time.time() - config.EVENT_DAYS * 86400,))

    def loss_between(self, target: str, start: float, end: float) -> float | None:
        """Verlust in % ohne eigene Speedtests; "wan" fasst beide externen Ziele zusammen."""
        targets = ("wan", "wan2") if target == "wan" else (target, target)
        return self._read(
            "SELECT AVG(loss_pct) AS loss FROM samples"
            " WHERE ts >= ? AND ts < ? AND target IN (?, ?) AND during_speedtest = 0",
            (start - 0.5, end - 0.5, *targets),
        )[0]["loss"]

    def ping_rows(self, start: float, end: float, mode: str | None = None):
        """Rohmessungen der Ping-Ziele im Fenster, ohne Zeiten mit eigenem Speedtest."""
        return self._read(
            "SELECT ts, target, rtts, loss_pct FROM samples"
            " WHERE ts >= ? AND ts < ? AND during_speedtest = 0 AND target != 'dns'"
            " AND (? IS NULL OR mode = ?) ORDER BY ts",
            (start - 0.5, end - 0.5, mode, mode),
        )

    def iter_ping_rows(self, start: float, end: float, mode: str | None = None):
        """Wie ping_rows, aber zeilenweise: lange Zeiträume passen so nicht komplett in den Speicher.

        Eigene Verbindung, damit die Messung währenddessen ungehindert weiterschreibt.
        """
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield from connection.execute(
                "SELECT ts, target, rtts, loss_pct FROM samples"
                " WHERE ts >= ? AND ts < ? AND during_speedtest = 0 AND target != 'dns'"
                " AND (? IS NULL OR mode = ?) ORDER BY ts",
                (start - 0.5, end - 0.5, mode, mode),
            )
        finally:
            connection.close()

    def dns_counts(self, start: float, end: float, mode: str | None = None) -> tuple[int, int]:
        """(fehlgeschlagene, alle) DNS-Prüfungen im Fenster, ohne Zeiten mit eigenem Speedtest."""
        row = self._read(
            "SELECT COUNT(*) AS n, COALESCE(SUM(loss_pct), 0) AS loss FROM samples"
            " WHERE ts >= ? AND ts < ? AND target = 'dns' AND during_speedtest = 0 AND (? IS NULL OR mode = ?)",
            (start - 0.5, end - 0.5, mode, mode))[0]
        return round(row["loss"] / 100), row["n"]

    def first_timestamp(self) -> float | None:
        """Ältester Eintrag überhaupt: Rohwerte werden früher gelöscht als Vorfälle und Speedtests."""
        row = self._read(
            "SELECT MIN(first) AS first FROM (SELECT MIN(ts) AS first FROM samples"
            " UNION ALL SELECT MIN(start_ts) FROM incidents UNION ALL SELECT MIN(ts) FROM speedtests)"
        )[0]
        return row["first"]

    def sample_overview(self, since: float, until: float = 1e12, mode: str | None = None):
        """Erste und letzte Messung, überwachte Zeit und Anteil mit eigenem Speedtest."""
        return self._read(
            "SELECT MIN(ts) AS first, MAX(ts) AS last, COUNT(*) AS cycles,"
            " COALESCE(SUM(during_speedtest), 0) AS loaded,"
            f" COALESCE(SUM(COALESCE(interval, {config.LEGACY_CYCLE_SECONDS})), 0) AS seconds,"
            f" COALESCE(SUM(during_speedtest * COALESCE(interval, {config.LEGACY_CYCLE_SECONDS})), 0)"
            " AS loaded_seconds"
            " FROM samples WHERE ts >= ? AND ts <= ? AND target = 'router' AND (? IS NULL OR mode = ?)",
            (since, until, mode, mode),
        )[0]

    def add_environment(self, ts: float, mode: str, info: dict):
        self._write(
            "INSERT INTO environment (ts, mode, adapter, medium, link_speed, ipv4, ipv6,"
            " driver, local_ipv4, gateway) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (ts, mode, info["adapter"], info["medium"], info["link_speed"], info["ipv4"], info["ipv6"],
             info.get("driver"), info.get("local_ipv4"), info.get("gateway")),
        )

    def environments(self, since: float = 0, until: float = 1e12, mode: str | None = None):
        return self._read(
            "SELECT * FROM environment WHERE ts >= ? AND ts <= ? AND (? IS NULL OR mode = ?) ORDER BY ts",
            (since, until, mode, mode))

    # --- Live-Ereignisse ---------------------------------------------------
    def add_events(self, entries: list[tuple], mode: str):
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO events (ts, severity, text, mode) VALUES (?,?,?,?)",
                [(*entry, mode) for entry in entries],
            )

    def events(self, limit: int = -1, since: float = 0, until: float = 1e12, mode: str | None = None):
        return self._read(
            "SELECT * FROM events WHERE ts >= ? AND ts <= ? AND (? IS NULL OR mode = ?)"
            " ORDER BY ts DESC, id DESC LIMIT ?", (since, until, mode, mode, limit))

    # --- Vorfälle ----------------------------------------------------------
    def open_incident(self, category: str, start_ts: float, mode: str) -> int:
        return self._write(
            "INSERT INTO incidents (start_ts, last_seen_ts, category, cause, mode)"
            " VALUES (?,?,?,?,?)",
            (start_ts, start_ts, category, cause(category), mode),
        ).lastrowid

    def touch_incident(self, incident_id: int, ts: float):
        self._write("UPDATE incidents SET last_seen_ts = ? WHERE id = ?", (ts, incident_id))

    def close_incident(self, incident_id: int, end_ts: float, note: str = ""):
        self._write(
            "UPDATE incidents SET end_ts = ?, duration_s = MAX(0, ? - start_ts), note = ?"
            " WHERE id = ?",
            (end_ts, end_ts, note, incident_id),
        )

    def add_micro(self, start_ts: float, end_ts: float, mode: str, note: str = "") -> int:
        with self._lock:  # die Oberfläche darf den halb angelegten Eintrag nicht sehen
            incident_id = self.open_incident("micro", start_ts, mode)
            self.close_incident(incident_id, end_ts, note)
        return incident_id

    def extend_micro(self, incident_id: int, end_ts: float, note: str | None = None):
        self._write(
            "UPDATE incidents SET end_ts = ?, last_seen_ts = ?, duration_s = ? - start_ts,"
            " note = COALESCE(?, note) WHERE id = ?",
            (end_ts, end_ts, end_ts, note, incident_id),
        )

    def drop_micro(self, start_ts: float, end_ts: float | None = None):
        """Verlustintervalle entfernen, die in einem größeren Vorfall aufgehen (sonst doppelt gezählt)."""
        self._write(
            "DELETE FROM incidents WHERE category = 'micro' AND start_ts >= ? AND start_ts < ?",
            (start_ts - 0.5, 1e12 if end_ts is None else end_ts - 0.5),
        )
        # Ein Intervall, das in den Vorfall hineinreicht, endet an dessen Beginn.
        self._write(
            "UPDATE incidents SET end_ts = ?, duration_s = ? - start_ts"
            " WHERE category = 'micro' AND start_ts < ? AND end_ts > ?",
            (start_ts, start_ts, start_ts - 0.5, start_ts),
        )

    def close_dangling_incidents(self):
        """Nach Absturz/Neustart offene Vorfälle sauber abschließen."""
        self._write(
            "UPDATE incidents SET end_ts = last_seen_ts, duration_s = last_seen_ts - start_ts,"
            " note = ? WHERE end_ts IS NULL", (N_("App wurde währenddessen beendet"),)
        )

    def incidents(self, since: float = 0, limit: int = -1, until: float = 1e12, mode: str | None = None):
        return self._read(
            "SELECT * FROM incidents WHERE COALESCE(end_ts, 1e12) >= ? AND start_ts <= ?"
            " AND (? IS NULL OR mode = ?) ORDER BY start_ts DESC LIMIT ?",
            (since, until, mode, mode, limit),
        )

    def downtime_since(self, since: float, now: float):
        """(Ausfallsekunden, Anzahl Vorfälle) ab 'since'; Latenzphasen zählen nicht als Ausfall."""
        seconds, count = 0.0, 0
        for inc in self.incidents(since):
            count += 1
            if CATEGORIES[inc["category"]][1]:
                end = inc["end_ts"] if inc["end_ts"] is not None else now
                seconds += max(0.0, end - max(inc["start_ts"], since))
        return seconds, count

    # --- Speedtests --------------------------------------------------------
    def add_speedtest(self, record: dict):
        keys = ", ".join(record)
        marks = ", ".join("?" * len(record))
        self._write(f"INSERT INTO speedtests ({keys}) VALUES ({marks})", tuple(record.values()))

    def speedtests(self, since: float = 0, limit: int = -1, until: float = 1e12, mode: str | None = None):
        return self._read(
            "SELECT * FROM speedtests WHERE ts >= ? AND ts <= ? AND (? IS NULL OR mode = ?)"
            " ORDER BY ts DESC LIMIT ?", (since, until, mode, mode, limit)
        )

    def speedtest_marks(self, since: float, until: float = 1e12, mode: str | None = None):
        """Speedtests für den Verlauf, aufsteigend; end_ts = letzte Messung unter dieser Last.

        ts ist der Beginn eines Tests. Ein Test, der kurz vor dem Fenster begann, zählt mit.
        """
        tests = list(reversed(self.speedtests(since - 180, until=until, mode=mode)))
        for n, test in enumerate(tests):
            stop = test["ts"] + 180
            if n + 1 < len(tests):
                stop = min(stop, tests[n + 1]["ts"] - 0.1)
            last = self._read(
                "SELECT MAX(ts) AS last FROM samples WHERE ts >= ? AND ts <= ? AND during_speedtest = 1"
                " AND target = 'router'", (test["ts"] - 1, stop))[0]["last"]
            test["end_ts"] = max(test["ts"], last or test["ts"])
        return [t for t in tests if t["end_ts"] >= since]
