"""Technischer Messbericht als PDF, vollständig mit QPainter gezeichnet (Text und Graph als Vektoren).

collect() liest alle Werte aus der Datenbank und darf in einem Hintergrund-Thread laufen,
render() zeichnet daraus das Dokument.
"""

import math
import time

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen,
)

from . import __version__, config, contract, environment, icons, report, stats
from .detector import CATEGORIES, LossTracker
from .graph import nice_step
from .grouping import group_incidents
from .i18n import tr
from .report import fmt_duration, fmt_number, fmt_time

# Maße in Zehntelpunkten: A4 = 5953 x 8419
PAGE_W, PAGE_H = 5953, 8419
LEFT, RIGHT = 420, PAGE_W - 420
TOP, BOTTOM = 400, PAGE_H - 620
WIDTH = RIGHT - LEFT

INK = "#15171a"
MUTED = "#5d6167"
RULE = "#d8dade"
SHADE = "#f3f4f6"
ACCENT = "#2b4d7a"
CRITICAL = "#c23b3b"
WARNING = "#c58a12"
SERIES = {"router": "#2a78d6", "wan": "#0f8a5f", "wan2": "#b87700"}
SPEEDTEST = "#6a55c9"
CHART_POINTS = 900


def collect(db, since: float, until: float, mode: str | None = None, now: float | None = None) -> dict:
    now = now or time.time()
    incidents = report.period_incidents(db, since, until, mode, now)
    blocks = group_incidents(incidents, now)
    for block in blocks:
        end = now if block["running"] else block["end_ts"]
        block["loss"] = None if block["family"] == "dns" else db.loss_between(block["target"], block["start_ts"], end)
    metrics = []
    for current, label in config.MODES.items():
        if mode not in (None, current):
            continue
        values = report.metrics_of(db, since, until, current)
        if report.has_samples(values):
            metrics.append((label, values))
    bucket = max(config.CYCLE_SECONDS, (until - since) / CHART_POINTS)
    series = db.series(since, bucket, until, mode)
    checks = db.environments(since, until, mode) or db.environments(0, until, mode)
    return {
        "since": since, "until": until, "mode": mode, "now": now,
        "overview": db.sample_overview(since, until, mode),
        "incidents": incidents, "blocks": blocks, "metrics": metrics,
        "series": series, "bucket": bucket,
        "tests": db.speedtest_marks(since, until, mode),
        "environment": checks[-1] if checks else None,
        "os": environment.windows_version(),
        "terms": config.CONTRACT,
    }


class _Document:
    """Seiten, Schreibposition, Kopf- und Fußzeile."""

    def __init__(self, path: str, title: str):
        self.writer = QPdfWriter(path)
        self.writer.setTitle(title)
        self.writer.setCreator(f"NetMonitor {__version__}")
        self.writer.setResolution(1200)
        self.writer.setPageSize(QPageSize(QPageSize.A4))
        self.writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Point)
        self.p = QPainter()
        if not self.p.begin(self.writer):
            raise OSError(tr("Die PDF-Datei kann nicht geschrieben werden (ist sie noch geöffnet?)."))
        self.p.setRenderHint(QPainter.Antialiasing)
        self.p.scale(1200 / 720, 1200 / 720)
        self.title = title
        self.page = 1
        self.y = TOP

    def font(self, size: float, bold: bool = False) -> QFont:
        font = QFont("Segoe UI")
        font.setPixelSize(round(size * 10))
        font.setHintingPreference(QFont.PreferNoHinting)
        if bold:
            font.setWeight(QFont.DemiBold)
        return font

    def use(self, size: float, color: str = INK, bold: bool = False) -> QFontMetricsF:
        font = self.font(size, bold)
        self.p.setFont(font)
        self.p.setPen(QColor(color))
        return QFontMetricsF(font)

    def text(self, x, baseline, value, size=9.0, color=INK, bold=False, width=None, right=False):
        metrics = self.use(size, color, bold)
        if width is not None:
            value = metrics.elidedText(value, Qt.ElideRight, width)
        if right:
            x -= metrics.horizontalAdvance(value)
        self.p.drawText(QPointF(x, baseline), value)

    def rule(self, y, color=RULE, thickness=6, left=LEFT, right=RIGHT):
        self.p.fillRect(QRectF(left, y, right - left, thickness), QColor(color))

    def room(self, height: float) -> bool:
        """Neue Seite beginnen, falls `height` nicht mehr passt; True nach einem Umbruch."""
        if self.y + height <= BOTTOM:
            return False
        self.new_page()
        return True

    def new_page(self):
        self.footer()
        self.writer.newPage()
        self.page += 1
        self.y = TOP
        icons.draw_brand(self.p, QRectF(LEFT, self.y, 170, 170), small=True)
        self.text(LEFT + 240, self.y + 118, self.title, 8.5, MUTED)
        self.rule(self.y + 260)
        self.y += 470

    def footer(self):
        self.rule(PAGE_H - 470)
        self.text(LEFT, PAGE_H - 320, f"NetMonitor {__version__} · " + tr(
            "Private Messdokumentation, kein Nachweis nach § 57 Abs. 4 TKG"), 7.5, MUTED)
        self.text(RIGHT, PAGE_H - 320, tr("Seite {page}").format(page=self.page), 7.5, MUTED, right=True)

    def close(self):
        self.footer()
        self.p.end()

    def section(self, title: str, need: float = 700):
        self.room(need)
        self.y += 180
        self.text(LEFT, self.y + 120, title, 12, ACCENT, True)
        self.y += 190
        self.rule(self.y, ACCENT, 8)
        self.y += 130

    def paragraph(self, value: str, size=8.5, color=MUTED, gap=60):
        metrics = self.use(size, color)
        flags = int(Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop)
        box = metrics.boundingRect(QRectF(0, 0, WIDTH, 100000), flags, value)
        self.room(box.height())
        self.use(size, color)
        self.p.drawText(QRectF(LEFT, self.y, WIDTH, box.height() + 20), flags, value)
        self.y += box.height() + gap

    def pairs(self, rows: list, label_width=1500):
        """Zweispaltige Angaben (Bezeichnung, Wert)."""
        for label, value in rows:
            metrics = self.use(9, INK)
            flags = int(Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop)
            height = metrics.boundingRect(QRectF(0, 0, WIDTH - label_width, 100000), flags, value).height()
            self.room(height + 50)
            self.text(LEFT, self.y + metrics.ascent(), label, 9, MUTED)
            self.use(9, INK)
            self.p.drawText(QRectF(LEFT + label_width, self.y, WIDTH - label_width, height + 20), flags, value)
            self.y += height + 45

    def table(self, columns: list, rows: list):
        """columns: (Überschrift, Anteil, rechtsbündig). Der Kopf wiederholt sich je Seite."""
        total = sum(share for _, share, _ in columns)
        widths = [WIDTH * share / total for _, share, _ in columns]

        def line(values, y, color, bold):
            x = LEFT
            for value, width, (_, _, right) in zip(values, widths, columns):
                self.text(x + width - 50 if right else x + 50, y + 135, value, 7.8, color, bold,
                          width=width - 100, right=right)
                x += width

        def head():
            self.p.fillRect(QRectF(LEFT, self.y, WIDTH, 200), QColor(SHADE))
            line([title for title, _, _ in columns], self.y, MUTED, True)
            self.y += 210

        self.room(620)
        head()
        for values in rows:
            if self.room(200):
                head()
            line(values, self.y, INK, False)
            self.rule(self.y + 195, RULE, 4)
            self.y += 205
        self.y += 80


def _header(doc: _Document, data: dict):
    icons.draw_brand(doc.p, QRectF(LEFT, doc.y, 520, 520))
    doc.text(LEFT + 690, doc.y + 230, "NetMonitor", 19, INK, True)
    doc.text(LEFT + 690, doc.y + 450, tr("Technischer Messbericht Internetanschluss"), 10.5, MUTED)
    doc.text(RIGHT, doc.y + 200, tr("Erstellt am {time}").format(time=fmt_time(data["now"], tr("%d.%m.%Y %H:%M"))),
             8.5, MUTED, right=True)
    doc.text(RIGHT, doc.y + 350, f"NetMonitor {__version__}", 8.5, MUTED, right=True)
    doc.y += 660
    doc.rule(doc.y, ACCENT, 14)
    doc.y += 160
    pattern = tr("%d.%m.%Y %H:%M")
    doc.pairs([
        (tr("Berichtszeitraum"), tr("{a} bis {b}").format(
            a=fmt_time(data["since"], pattern), b=fmt_time(data["until"], pattern))
         + f" ({report.span_text(data['since'], data['until'])})"),
        (tr("Verbindungsmodus"), report.mode_name(data["mode"])),
    ])


def _overview(doc: _Document, data: dict):
    terms, check, overview = data["terms"], data["environment"], data["overview"]
    unknown = tr("unbekannt")
    doc.section(tr("Vertrag und System"))
    rows = [(tr("Anbieter und Tarif"), " ".join(p for p in (config.PROVIDER, config.TARIFF) if p)
             or tr("nicht angegeben"))]
    if config.ACCESS_TYPE:
        rows.append((tr("Anschlussart"), config.ACCESS_TYPE))
    if config.ROUTER_MODEL:
        rows.append((tr("Router"), config.ROUTER_MODEL))
    if contract.has_terms(terms):
        for direction, name in (("down", "Download"), ("up", "Upload")):
            rows.append((tr("{name} laut Vertrag").format(name=name), tr(
                "maximal {max:g}, normalerweise {normal:g}, minimal {min:g} Mbit/s").format(**terms[direction])))
    else:
        rows.append((tr("Vertragsdatenraten"), tr("nicht angegeben")))
    rows.append((tr("Betriebssystem"), data["os"]))
    if check:
        rows += [
            (tr("Netzwerkadapter"), f"{tr(check['adapter'])} ({tr(check['medium'])})"),
            (tr("Verbindungsgeschwindigkeit"), tr(check["link_speed"])),
            (tr("Lokale IPv4 / Gateway"), f"{tr(check['local_ipv4'] or 'unbekannt')} / "
                                          f"{tr(check['gateway'] or 'unbekannt')}"),
            (tr("Treiberversion"), tr(check["driver"]) if check["driver"] else unknown),
        ]
    rows.append((tr("Messziele"), f"Router {config.ROUTER_IP}, WAN {config.WAN_IP} / {config.WAN2_IP}, "
                                  f"DNS {config.dns_server()}"))
    measured = (tr("keine Messungen") if overview["first"] is None else tr("{a} bis {b}").format(
        a=fmt_time(overview["first"]), b=fmt_time(overview["last"])))
    rows += [(tr("Erste bis letzte Messung"), measured),
             (tr("Tatsächlich überwacht"), fmt_duration(overview["seconds"])),
             (tr("Davon unter eigenen Speedtests"), fmt_duration(overview["loaded_seconds"]))]
    doc.pairs(rows)


def _figures(doc: _Document, data: dict):
    doc.section(tr("Kennzahlen"), 1400)
    incidents, now = data["incidents"], data["now"]

    def total(category):
        group = [i for i in incidents if i["category"] == category]
        seconds = sum(max(0.0, (now if i["end_ts"] is None else i["end_ts"]) - i["start_ts"]) for i in group)
        return len(group), seconds

    tiles = [(tr("WAN-Totalausfälle"), "wan"), (tr("Lokale Abbrüche"), "local"),
             (tr("DNS-Ausfälle"), "dns"), (tr("Verlustintervalle"), "micro")]
    width = (WIDTH - 3 * 100) / 4
    for n, (label, category) in enumerate(tiles):
        count, seconds = total(category)
        x = LEFT + n * (width + 100)
        doc.p.fillRect(QRectF(x, doc.y, width, 620), QColor(SHADE))
        doc.text(x + 110, doc.y + 160, label, 8, MUTED, width=width - 200)
        doc.text(x + 110, doc.y + 400, str(count), 17, INK, True)
        doc.text(x + 110, doc.y + 540, tr("zusammen {time}").format(time=fmt_duration(seconds)), 8, MUTED,
                 width=width - 200)
    doc.y += 750

    if not data["metrics"]:
        doc.paragraph(tr("Für diesen Zeitraum liegen keine Rohmessungen vor."))
        return
    rows = []
    for label, metrics in data["metrics"]:
        for target in stats.PING_TARGETS:
            m = metrics[target]
            if m["sent"]:
                rows.append([
                    report.target_short(target), label, fmt_number(m["loss_pct"], 2) + " %",
                    f"{m['lost']} / {m['sent']}", fmt_number(m["median"], 1), fmt_number(m["p95"], 1),
                    fmt_number(m["p99"], 1), fmt_number(m["jitter"], 2),
                ])
    doc.table([(tr("Ziel"), 24, False), (tr("Modus"), 17, False), (tr("Paketverlust"), 13, True),
               (tr("verloren / gesendet"), 18, True), (tr("Median ms"), 11, True), ("P95 ms", 9, True),
               ("P99 ms", 9, True), (tr("Jitter ms"), 10, True)], rows)
    doc.paragraph(tr("Ohne Messzyklen während eigener Speedtests. Median, P95 und P99 nach Nearest-Rank,"
                     " Jitter nach RFC 3550 (6.4.1) auf aufeinanderfolgende Umlaufzeiten."))


def _chart(doc: _Document, data: dict):
    height = 2900
    doc.section(tr("Ping-Verlauf"), height + 900)
    p = doc.p
    since, until, now = data["since"], data["until"], data["now"]
    span = max(1.0, until - since)
    plot = QRectF(LEFT + 420, doc.y + 330, WIDTH - 440, height - 830)

    def x_of(t):
        return plot.left() + (t - since) / span * plot.width()

    # Legende, bei Bedarf zweizeilig
    x, row = LEFT, doc.y
    entries = [(SERIES[t], config.target_label(t), "line") for t in SERIES]
    entries += [(SPEEDTEST, "Speedtest", "dash"), (CRITICAL, tr("Totalausfall"), "area"),
                (WARNING, tr("Beeinträchtigung"), "area"), (CRITICAL, tr("Paketverlust"), "tick")]
    for color, label, kind in entries:
        width = 180 + doc.use(7.5).horizontalAdvance(label)
        if x > LEFT and x + width > RIGHT:
            x, row = LEFT, row + 190
        if kind == "line":
            p.fillRect(QRectF(x, row + 55, 130, 28), QColor(color))
        elif kind == "dash":
            p.setPen(QPen(QColor(color), 14, Qt.DashLine))
            p.drawLine(QPointF(x + 65, row), QPointF(x + 65, row + 135))
        elif kind == "tick":
            for offset in (20, 60, 100):
                p.fillRect(QRectF(x + offset, row + 30, 18, 80), QColor(color))
        else:
            fill = QColor(color)
            fill.setAlpha(70)
            p.fillRect(QRectF(x, row + 20, 120, 100), fill)
        doc.text(x + 180, row + 100, label, 7.5, MUTED)
        x += width + 220
    plot.setTop(row + 330)

    highest = max((v for t in SERIES for _, v, _ in data["series"][t] if v is not None), default=0)
    step = nice_step(max(40.0, highest * 1.1))
    y_max = step * math.ceil(max(40.0, highest * 1.1) / step)

    def y_of(v):
        return plot.bottom() - v / y_max * plot.height()

    for incident in data["incidents"]:
        end = now if incident["end_ts"] is None else incident["end_ts"]
        a, b = max(since, incident["start_ts"]), min(until, end)
        if b <= a:
            continue
        color = QColor(CRITICAL if CATEGORIES[incident["category"]][1] else WARNING)
        color.setAlpha(55)
        p.fillRect(QRectF(x_of(a), plot.top(), max(8.0, x_of(b) - x_of(a)), plot.height()), color)

    value = 0.0
    while value <= y_max + 1e-6:
        y = y_of(value)
        p.fillRect(QRectF(plot.left(), y, plot.width(), 4), QColor(RULE))
        doc.text(plot.left() - 70, y + 28, f"{value:g} ms", 7.5, MUTED, right=True)
        value += step
    pattern = "%H:%M:%S" if span <= 600 else "%H:%M" if span <= 86400 else tr("%d.%m. %H:%M")
    for i in range(7):
        t = since + span * i / 6
        label = fmt_time(t, pattern)
        width = doc.use(7.5).horizontalAdvance(label)
        doc.text(min(max(x_of(t) - width / 2, LEFT), RIGHT - width), plot.bottom() + 430, label, 7.5, MUTED)

    marks = QColor(SPEEDTEST)
    marks.setAlpha(170)
    p.setPen(QPen(marks, 7, Qt.DashLine))
    for test in data["tests"]:
        if since <= test["ts"] <= until:
            p.drawLine(QPointF(x_of(test["ts"]), plot.top()), QPointF(x_of(test["ts"]), plot.bottom()))

    p.save()
    p.setClipRect(plot.adjusted(-5, -20, 5, 20))
    for target in SERIES:
        path, last = QPainterPath(), None
        for t, v, _ in data["series"][target]:
            if v is None:
                last = None
                continue
            point = QPointF(x_of(t), y_of(v))
            if last is None or t - last > max(data["bucket"] * 2.5, 10):
                path.moveTo(point)
                path.lineTo(point + QPointF(1, 0))  # ein einzelner Wert bleibt sichtbar
            else:
                path.lineTo(point)
            last = t
        p.setPen(QPen(QColor(SERIES[target]), 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.restore()

    # Verlustspur: je Intervall der höchste Verlust über alle Ziele
    lane = plot.bottom() + 110
    doc.text(plot.left() - 70, lane + 70, tr("Verlust"), 7.5, MUTED, right=True)
    p.fillRect(QRectF(plot.left(), lane + 45, plot.width(), 4), QColor(RULE))
    width = max(8.0, plot.width() * data["bucket"] / span)
    for points in data["series"].values():
        for t, _, loss in points:
            if loss > 0 and since <= t <= until:
                color = QColor(CRITICAL)
                color.setAlpha(int(110 + 145 * min(1.0, loss / 100)))
                p.fillRect(QRectF(x_of(t) - width / 2, lane, width, 100), color)

    doc.y += height
    note = tr("Je Punkt der höchste Wert aus {interval}; Verlustspur über alle Ziele einschließlich DNS.").format(
        interval=fmt_duration(data["bucket"]))
    if not any(data["series"].values()):
        note = tr("Für diesen Zeitraum liegen keine Rohmessungen vor.")
    doc.paragraph(note)


def _blocks(doc: _Document, data: dict):
    doc.section(tr("Störungsblöcke"))
    if not data["blocks"]:
        doc.paragraph(tr("Keine Störungen im Zeitraum."), 9, INK)
        return
    pattern = tr("%d.%m. %H:%M:%S")
    rows = []
    for b in reversed(data["blocks"]):
        severe = bool(b["interruptions"])
        rows.append([
            fmt_time(b["start_ts"], pattern),
            tr("läuft") if b["running"] else fmt_time(b["end_ts"], pattern),
            fmt_duration(b["duration_s"]),
            fmt_duration(b["outage_s"]) if severe else "–",
            str(b["loss_intervals"]) if b["loss_intervals"] else "–",
            "–" if b["loss"] is None else f"{b['loss']:.0f} %",
            b["cause"].split(":")[0],
            config.MODES[b["mode"]],
        ])
    doc.table([(tr("Beginn"), 13, False), (tr("Ende"), 13, False), (tr("Dauer"), 9, True),
               (tr("Totalausfall"), 13, True), (tr("Intervalle"), 9, True), (tr("Verlust"), 7, True),
               (tr("Störung"), 32, False), (tr("Modus"), 11, False)], rows)
    doc.paragraph(tr("Vorfälle gleicher Art mit höchstens 60 s Abstand sind zu einem Block zusammengefasst."
                     " Intervalle: Messzyklen mit Paketverlust ohne Totalausfall."))


def _speedtests(doc: _Document, data: dict):
    doc.section(tr("Speedtests"))
    tests = [t for t in data["tests"] if data["since"] <= t["ts"] <= data["until"]]
    if not tests:
        doc.paragraph(tr("Keine Speedtests im Zeitraum."), 9, INK)
        return
    good = [t for t in tests if t["ok"]]
    rows = [(tr("Messungen"), tr("{count}, davon {failed} fehlgeschlagen").format(
        count=len(tests), failed=len(tests) - len(good)))]
    for direction, name in (("down", "Download"), ("up", "Upload")):
        values = [t[f"{direction}_mbps"] for t in good]
        if values:
            rows.append((name, tr("niedrigster {low}, Mittel {mean}, höchster {high} Mbit/s").format(
                low=fmt_number(min(values)), mean=fmt_number(sum(values) / len(values)),
                high=fmt_number(max(values)))))
    doc.pairs(rows)
    doc.y += 60
    doc.table(
        [(tr("Zeit"), 15, False), ("Down", 8, True), ("Up", 8, True), (tr("Idle-Ping"), 9, True),
         (tr("Last Down"), 12, True), (tr("Last Up"), 9, True), (tr("Medium"), 11, False),
         (tr("Vertragsbewertung"), 24, False), (tr("Modus"), 12, False)],
        [[fmt_time(t["ts"], tr("%d.%m. %H:%M:%S")), fmt_number(t["down_mbps"]), fmt_number(t["up_mbps"]),
          fmt_number(t["ping_ms"]), fmt_number(t["down_loaded_ms"]), fmt_number(t["up_loaded_ms"]),
          tr(t["medium"]) if t["medium"] else "–", contract.status_text(t["status"]), config.MODES[t["mode"]]]
         for t in tests])
    doc.paragraph(tr("Datenraten in Mbit/s, Pingzeiten in ms. Messungen mit der Ookla Speedtest CLI, orientierend."))


def _method(doc: _Document):
    doc.section(tr("Messverfahren und Einordnung"), 1600)
    doc.paragraph(tr(
        "Alle {cycle:g} s je {pings} ICMP-Echo-Anfragen an Router und zwei externe Ziele sowie eine DNS-Abfrage."
        " Eine Anfrage gilt nach {ms} ms ohne Antwort als verloren. Ein WAN-Totalausfall liegt vor, wenn beide"
        " externen Ziele in mindestens zwei aufeinanderfolgenden Messzyklen nicht antworten, während der Router"
        " erreichbar ist. Paketverlust ohne Totalausfall wird getrennt geführt, anhaltend ab {pct:g} % in 60 s."
    ).format(cycle=config.CYCLE_SECONDS, pings=config.PINGS_PER_CYCLE, ms=config.PING_TIMEOUT_MS,
             pct=LossTracker.OPEN_PCT), 8.5, INK, 100)
    doc.paragraph(tr(
        "Dieser Bericht ist eine private technische Dokumentation und kein Nachweis im Sinne von § 57 Abs. 4 TKG."
        " Den Nachweis für Minderung oder außerordentliche Kündigung erbringt die Desktop-App der"
        " Breitbandmessung der Bundesnetzagentur (https://breitbandmessung.de) mit Messung per LAN-Kabel."
    ), 8.5, INK)


def render(data: dict, path: str):
    doc = _Document(path, tr("Technischer Messbericht Internetanschluss"))
    try:
        _header(doc, data)
        _overview(doc, data)
        _figures(doc, data)
        _chart(doc, data)
        _blocks(doc, data)
        _speedtests(doc, data)
        _method(doc)
    finally:
        doc.close()
