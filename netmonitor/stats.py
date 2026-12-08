"""Statistische Kennzahlen der Ping-Messungen (ohne Datenbank, testbar).

Perzentile nach dem Nearest-Rank-Verfahren. Jitter mit dem Schätzer aus RFC 3550,
Abschnitt 6.4.1: J = J + (|D| - J) / 16. RFC 3550 definiert D für RTP-Laufzeiten;
hier ist D die Differenz aufeinanderfolgender ICMP-Umlaufzeiten.
"""

import math
from statistics import median

from . import config

PING_TARGETS = ("router", "wan", "wan2")
JITTER_MIN_DIFFERENCES = 16  # darunter ist der Schätzer noch nicht eingeschwungen


def percentile(ordered: list, percent: float):
    return ordered[max(0, math.ceil(percent / 100 * len(ordered)) - 1)] if ordered else None


def jitter(series) -> float | None:
    """Mittelwert des RFC-3550-Schätzers über [(zeit, (rtt, ...)), ...]."""
    estimate, previous, last_ts, values = 0.0, None, None, []
    for ts, rtts in series:
        if last_ts is not None and ts - last_ts > config.GAP_SECONDS:
            estimate, previous = 0.0, None
        last_ts = ts
        for rtt in rtts:
            if previous is not None:
                estimate += (abs(rtt - previous) - estimate) / 16
                values.append(estimate)
            previous = rtt
    if len(values) < JITTER_MIN_DIFFERENCES:
        return None
    values = values[JITTER_MIN_DIFFERENCES - 1:]  # Einschwingen ab Startwert 0 nicht mitteln
    return sum(values) / len(values)


def summarize(rows) -> dict:
    """rows: Messzeilen mit ts, target, rtts (Text) und loss_pct -> {ziel: Kennzahlen}."""
    result = {}
    for target in PING_TARGETS:
        series, sent, lost, replies = [], 0, 0, []
        for row in rows:
            if row["target"] != target:
                continue
            rtts = tuple(float(v) for v in (row["rtts"] or "").split(",") if v)
            series.append((row["ts"], rtts))
            replies.extend(rtts)
            sent += config.PINGS_PER_CYCLE
            lost += round(row["loss_pct"] / 100 * config.PINGS_PER_CYCLE)
        replies.sort()
        result[target] = {
            "sent": sent,
            "lost": lost,
            "loss_pct": 100 * lost / sent if sent else None,
            "median": median(replies) if replies else None,
            "p95": percentile(replies, 95),
            "p99": percentile(replies, 99),
            "jitter": jitter(series),
        }
    return result
