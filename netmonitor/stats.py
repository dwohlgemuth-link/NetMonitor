"""Statistische Kennzahlen der Ping-Messungen (ohne Datenbank, testbar).

Perzentile nach dem Nearest-Rank-Verfahren. Jitter mit dem Schätzer aus RFC 3550,
Abschnitt 6.4.1: J = J + (|D| - J) / 16. RFC 3550 definiert D für RTP-Laufzeiten;
hier ist D die Differenz aufeinanderfolgender ICMP-Umlaufzeiten.
"""

import math
from collections import Counter

from . import config

PING_TARGETS = ("router", "wan", "wan2")
JITTER_MIN_DIFFERENCES = 16  # darunter ist der Schätzer noch nicht eingeschwungen


def percentile(ordered: list, percent: float):
    return ordered[max(0, math.ceil(percent / 100 * len(ordered)) - 1)] if ordered else None


class _Jitter:
    """Laufender RFC-3550-Schätzer samt Mittelwert, ohne die Messreihe aufzubewahren."""

    def __init__(self):
        self.estimate, self.previous, self.last_ts = 0.0, None, None
        self.count, self.total = 0, 0.0

    def add(self, ts, rtts):
        if self.last_ts is not None and ts - self.last_ts > config.GAP_SECONDS:
            self.previous = None  # keine Differenz über die Lücke hinweg
        self.last_ts = ts
        for rtt in rtts:
            if self.previous is not None:
                self.estimate += (abs(rtt - self.previous) - self.estimate) / 16
                self.count += 1
                if self.count >= JITTER_MIN_DIFFERENCES:  # Einschwingen ab Startwert 0 nicht mitteln
                    self.total += self.estimate
            self.previous = rtt

    def value(self) -> float | None:
        if self.count < JITTER_MIN_DIFFERENCES:
            return None
        return self.total / (self.count - JITTER_MIN_DIFFERENCES + 1)


def jitter(series) -> float | None:
    """Mittelwert des RFC-3550-Schätzers über [(zeit, (rtt, ...)), ...]."""
    running = _Jitter()
    for ts, rtts in series:
        running.add(ts, rtts)
    return running.value()


def _ranked(histogram: list, rank: int):
    """Wert an der Stelle rank (ab 1) der sortierten Messwerte; histogram: [(wert, anzahl)] sortiert."""
    seen = 0
    for value, count in histogram:
        seen += count
        if seen >= rank:
            return value
    return None


def summarize(rows) -> dict:
    """rows: Messzeilen mit ts, target, rtts (Text) und loss_pct -> {ziel: Kennzahlen}.

    Liest die Zeilen nur einmal, darf also auch ein Generator über Monate sein.
    """
    sent = dict.fromkeys(PING_TARGETS, 0)
    lost = dict.fromkeys(PING_TARGETS, 0)
    replies = {target: Counter() for target in PING_TARGETS}
    running = {target: _Jitter() for target in PING_TARGETS}
    for row in rows:
        target = row["target"]
        if target not in sent:
            continue
        rtts = tuple(float(v) for v in (row["rtts"] or "").split(",") if v)
        running[target].add(row["ts"], rtts)
        replies[target].update(rtts)
        sent[target] += config.PINGS_PER_CYCLE
        lost[target] += round(row["loss_pct"] / 100 * config.PINGS_PER_CYCLE)

    result = {}
    for target in PING_TARGETS:
        histogram = sorted(replies[target].items())
        n = sum(replies[target].values())

        def nearest(percent):
            return _ranked(histogram, max(1, math.ceil(percent / 100 * n))) if n else None

        result[target] = {
            "sent": sent[target],
            "lost": lost[target],
            "loss_pct": 100 * lost[target] / sent[target] if sent[target] else None,
            "median": (_ranked(histogram, (n + 1) // 2) + _ranked(histogram, n // 2 + 1)) / 2 if n else None,
            "p95": nearest(95),
            "p99": nearest(99),
            "jitter": running[target].value(),
        }
    return result
