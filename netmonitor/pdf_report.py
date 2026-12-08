"""Technischer Messbericht als PDF, vollständig mit QPainter gezeichnet (Text und Graphen als Vektoren).

Text und Tabellen stehen auf A4 hoch, die Verläufe auf A4 quer. Tabellenspalten richten
sich nach ihrem Inhalt und brechen um, es wird nie ein Wort gekürzt.

collect() liest alle Werte aus der Datenbank und darf in einem Hintergrund-Thread laufen,
render() zeichnet daraus das Dokument.
"""

import math
import time
from datetime import datetime

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontMetricsF, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen,
)

from . import __version__, config, contract, icons, report, stats
from .detector import CATEGORIES, LossTracker, cause
from .graph import nice_step
from .grouping import group_incidents
from .i18n import N_, tr
from .report import fmt_duration, fmt_number, fmt_time

# Maße in Zehntelpunkten
SHORT, LONG = 5953, 8419  # A4
MARGIN, TOP, FOOT = 420, 400, 620

INK = "#15171a"
MUTED = "#5d6167"
RULE = "#d8dade"
SHADE = "#f3f4f6"
ACCENT = "#2b4d7a"
CRITICAL = "#c23b3b"
WARNING = "#c58a12"
SERIES = {"router": "#2a78d6", "wan": "#0f8a5f", "wan2": "#b87700"}
SPEEDTEST = "#6a55c9"
WRAP = int(Qt.TextWordWrap | Qt.AlignTop)
KEEP = " "  # geschütztes Leerzeichen: Zeitangaben und Werte brechen nicht um

DEPTHS = (("compact", N_("Kompakt")), ("standard", N_("Standard")), ("detailed", N_("Detailliert")))
TICKS = (10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800, 432000, 604800)
CHART_POINTS = 1400
MAX_WINDOWS = 120       # Detailfenster je Bericht, bei mehr die neuesten
MAX_BLOCK_CHARTS = 20
MAX_BLOCK_FIGURES = 40  # Standard: Kennzahlen für Blöcke mit Totalausfall und die längsten übrigen


# --- Daten ------------------------------------------------------------------
def detail_step(span: float, depth: str) -> float | None:
    """Länge eines Detailfensters in Sekunden, None = die Übersicht genügt."""
    if depth == "standard":
        return None if span <= 6 * 3600 else 6 * 3600 if span <= 2 * 86400 else 86400
    if depth == "detailed":
        if span <= 2 * 3600:
            return None
        if span <= 12 * 3600:
            return 2 * 3600
        return 3 * 3600 if span <= 2 * 86400 else 6 * 3600 if span <= 7 * 86400 else 86400
    return None


def detail_windows(since: float, until: float, depth: str) -> list[tuple]:
    """Fenster an vollen Uhrzeiten (ab Mitternacht gezählt), auf den Zeitraum zugeschnitten."""
    step = detail_step(until - since, depth)
    if step is None:
        return []
    start = datetime.fromtimestamp(since).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    start += math.floor((since - start) / step) * step
    windows = []
    while start < until:
        a, b = max(since, start), min(until, start + step)
        if b - a >= 60:
            windows.append((a, b))
        start += step
    return windows


def _chart_data(db, since, until, mode, title) -> dict:
    bucket = max(config.CYCLE_SECONDS, (until - since) / CHART_POINTS)
    return {"since": since, "until": until, "bucket": bucket, "title": title,
            "series": db.series(since, bucket, until, mode)}


def _span_title(a: float, b: float) -> str:
    pattern = tr("%d.%m.%Y %H:%M")
    return tr("{a} bis {b}").format(a=fmt_time(a, pattern), b=fmt_time(b, pattern))


def collect(db, since: float, until: float, mode: str | None = None, now: float | None = None,
            depth: str = "standard") -> dict:
    now = now or time.time()
    incidents = report.period_incidents(db, since, until, mode, now)
    blocks = list(reversed(group_incidents(incidents, now)))  # chronologisch
    for number, block in enumerate(blocks, 1):
        end = now if block["running"] else block["end_ts"]
        block["number"], block["stop"] = number, end
        block["loss"] = None if block["family"] == "dns" else db.loss_between(block["target"], block["start_ts"], end)

    ranked = sorted(blocks, key=lambda b: (b["outage_s"], b["duration_s"]), reverse=True)
    if depth == "compact":
        with_figures = set()
    elif depth == "detailed":
        with_figures = {b["number"] for b in blocks}
    else:
        with_figures = ({b["number"] for b in ranked if b["interruptions"]}
                        | {b["number"] for b in ranked[:MAX_BLOCK_FIGURES]})
    for block in blocks:
        if block["number"] in with_figures:
            block["metrics"] = report.metrics_of(db, block["start_ts"], block["stop"])
            block["dns"] = db.dns_counts(block["start_ts"], block["stop"])

    metrics, dns = [], []
    for current, label in config.MODES.items():
        if mode not in (None, current):
            continue
        values = report.metrics_of(db, since, until, current)
        if report.has_samples(values):
            metrics.append((label, values))
            dns.append((label, db.dns_counts(since, until, current)))

    overview = _chart_data(db, since, until, mode, tr("Gesamtübersicht: ") + _span_title(since, until))
    windows = [_chart_data(db, a, b, mode, _span_title(a, b)) for a, b in detail_windows(since, until, depth)]
    windows = [w for w in windows if any(w["series"].values())]  # Zeiten ohne Messung auslassen
    skipped = max(0, len(windows) - MAX_WINDOWS)
    block_charts = []
    if depth == "detailed":
        for block in sorted(ranked[:MAX_BLOCK_CHARTS], key=lambda b: b["start_ts"]):
            margin = max(120.0, (300 - block["duration_s"]) / 2)
            a, b = max(since, block["start_ts"] - margin), min(until, block["stop"] + margin)
            title = tr("Störungsblock {number}: {cause}").format(
                number=block["number"], cause=block["cause"].split(":")[0]) + " · " + _span_title(a, b)
            chart = _chart_data(db, a, b, mode, title)
            if any(chart["series"].values()):
                block_charts.append(chart)

    marks = db.speedtest_marks(since, until, mode)
    tests = [t for t in marks if since <= t["ts"] <= until]
    return {
        "since": since, "until": until, "mode": mode, "now": now, "depth": depth,
        "overview": db.sample_overview(since, until, mode),
        "incidents": incidents, "blocks": blocks, "metrics": metrics, "dns": dns,
        "chart": overview, "windows": windows[skipped:], "skipped_windows": skipped, "block_charts": block_charts,
        "tests": tests, "marks": marks,
        "environment": report._environment_lines(db, since, until, mode, tests),
        "terms": config.CONTRACT,
        "warning": report.early_timeout_warning(db, since, until, mode),
    }


# --- Seiten, Text, Tabellen ---------------------------------------------------
class _Table:
    """Vermessene Tabelle: Spaltenbreiten aus dem Inhalt, Zellen mehrzeilig, nichts gekürzt."""

    PAD = 90
    LINE = 55  # Luft über und unter dem Zelltext

    def __init__(self, doc, headers: list, rows: list, right=(), wrap=()):
        self.doc, self.right = doc, set(right)
        self.headers = headers
        # Nur Spalten in `wrap` dürfen an Leerzeichen umbrechen.
        self.rows = [[v if c in wrap else v.replace(" ", KEEP) for c, v in enumerate(row)] for row in rows]
        for size in (7.8, 7.2, 6.6, 6.0):
            self.size = size
            plain, bold = QFontMetricsF(doc.font(size)), QFontMetricsF(doc.font(size, True))
            least, wanted = [], []
            for c, title in enumerate(headers):
                column = [row[c] for row in self.rows]
                least.append(max([bold.horizontalAdvance(w) for w in title.split(" ")]
                                 + [plain.horizontalAdvance(w) for v in column for w in v.split(" ")]) + self.PAD)
                wanted.append(max([bold.horizontalAdvance(title)]
                                  + [plain.horizontalAdvance(v) for v in column]) + self.PAD)
            if sum(least) <= doc.width:
                break
        if sum(wanted) <= doc.width:
            self.widths = [w * doc.width / sum(wanted) for w in wanted]
        else:
            growth = [w - m for w, m in zip(wanted, least)]
            spare = doc.width - sum(least)
            self.widths = [m + spare * g / max(1.0, sum(growth)) for m, g in zip(least, growth)]
        self.head_height = self._height(headers, True)
        self.heights = [self._height(row, False) for row in self.rows]

    def _height(self, values, bold) -> float:
        metrics = QFontMetricsF(self.doc.font(self.size, bold))
        return max(metrics.boundingRect(QRectF(0, 0, w - self.PAD + 4, 100000), WRAP, v).height()
                   for v, w in zip(values, self.widths)) + 2 * self.LINE

    @property
    def height(self) -> float:
        return self.head_height + sum(self.heights)

    def _line(self, values, height, color, bold):
        x = self.doc.left
        for c, (value, width) in enumerate(zip(values, self.widths)):
            self.doc.use(self.size, color, bold)
            side = Qt.AlignRight if c in self.right else Qt.AlignLeft
            self.doc.p.drawText(QRectF(x + self.PAD / 2, self.doc.y + self.LINE, width - self.PAD + 4, height),
                                WRAP | int(side), value)
            x += width

    def _head(self):
        self.doc.p.fillRect(QRectF(self.doc.left, self.doc.y, self.doc.width, self.head_height), QColor(SHADE))
        self._line(self.headers, self.head_height, MUTED, True)
        self.doc.y += self.head_height

    def draw(self):
        self.doc.room(self.head_height + sum(self.heights[:2]))
        self._head()
        for row, height in zip(self.rows, self.heights):
            if self.doc.room(height):
                self._head()  # der Kopf steht auf jeder Seite
            self._line(row, height, INK, False)
            self.doc.y += height
            self.doc.rule(self.doc.y - 4, RULE, 4)
        self.doc.y += 90


class _Document:
    """Seiten in beiden Ausrichtungen, Schreibposition, Kopf- und Fußzeile."""

    HEADING = 530  # Platz einer Abschnittsüberschrift
    left = MARGIN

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
        self.landscape = False
        self.y = TOP

    @property
    def page_width(self) -> float:
        return LONG if self.landscape else SHORT

    @property
    def page_height(self) -> float:
        return SHORT if self.landscape else LONG

    @property
    def right(self) -> float:
        return self.page_width - MARGIN

    @property
    def width(self) -> float:
        return self.page_width - 2 * MARGIN

    @property
    def bottom(self) -> float:
        return self.page_height - FOOT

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

    def text(self, x, baseline, value, size=9.0, color=INK, bold=False, right=False):
        metrics = self.use(size, color, bold)
        if right:
            x -= metrics.horizontalAdvance(value)
        self.p.drawText(QPointF(x, baseline), value)

    def rule(self, y, color=RULE, thickness=6):
        self.p.fillRect(QRectF(self.left, y, self.width, thickness), QColor(color))

    def room(self, height: float) -> bool:
        """Neue Seite beginnen, falls `height` nicht mehr passt; True nach einem Umbruch."""
        if self.y + height <= self.bottom:
            return False
        self.new_page(self.landscape)
        return True

    def new_page(self, landscape: bool = False):
        self.footer()
        self.landscape = landscape
        self.writer.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
        self.writer.newPage()
        self.page += 1
        self.y = TOP
        icons.draw_brand(self.p, QRectF(self.left, self.y, 170, 170), small=True)
        self.text(self.left + 240, self.y + 118, self.title, 8.5, MUTED)
        self.rule(self.y + 260)
        self.y += 420

    def footer(self):
        self.rule(self.page_height - 470)
        self.text(self.left, self.page_height - 320, f"NetMonitor {__version__} · " + tr(
            "Private Messdokumentation, kein Nachweis nach § 57 Abs. 4 TKG"), 7.5, MUTED)
        self.text(self.right, self.page_height - 320, tr("Seite {page}").format(page=self.page), 7.5, MUTED,
                  right=True)

    def close(self):
        self.footer()
        self.p.end()

    def section(self, title: str, keep: float = 600):
        """Überschrift, die mit mindestens `keep` ihres Inhalts auf derselben Seite bleibt."""
        if self.landscape:
            self.new_page(False)
        full = self.bottom - TOP - 420 - self.HEADING
        self.room(self.HEADING + min(keep, full))
        self.y += 140
        self.text(self.left, self.y + 120, title, 12, ACCENT, True)
        self.y += 190
        self.rule(self.y, ACCENT, 8)
        self.y += 130

    def table(self, headers, rows, right=(), wrap=()) -> _Table:
        return _Table(self, headers, rows, right, wrap)

    def table_section(self, title: str, headers, rows, right=(), wrap=(), before: float = 0) -> _Table:
        """Überschrift samt Tabelle: Kurze Tabellen bleiben ganz zusammen, lange beginnen mit Zeilen."""
        if self.landscape:
            self.new_page(False)
        table = self.table(headers, rows, right, wrap)
        keep = table.height if table.height < 2600 else table.head_height + sum(table.heights[:4])
        self.section(title, before + keep)
        return table

    def text_height(self, value: str, width: float, size: float) -> float:
        return QFontMetricsF(self.font(size)).boundingRect(QRectF(0, 0, width, 100000), WRAP, value).height()

    def paragraph(self, value: str, size=8.5, color=MUTED, gap=60, indent=0):
        height = self.text_height(value, self.width - indent, size)
        self.room(height)
        self.use(size, color)
        self.p.drawText(QRectF(self.left + indent, self.y, self.width - indent, height + 20), WRAP, value)
        self.y += height + gap

    def pairs_height(self, rows, label_width=1500) -> float:
        return sum(self.text_height(value, self.width - label_width, 9) + 45 for _, value in rows)

    def pairs(self, rows: list, label_width=1500):
        """Zweispaltige Angaben (Bezeichnung, Wert)."""
        for label, value in rows:
            height = self.text_height(value, self.width - label_width, 9)
            self.room(height + 50)
            metrics = self.use(9, MUTED)
            self.p.drawText(QPointF(self.left, self.y + metrics.ascent()), label)
            self.use(9, INK)
            self.p.drawText(QRectF(self.left + label_width, self.y, self.width - label_width, height + 20),
                            WRAP, value)
            self.y += height + 45


# --- Abschnitte ---------------------------------------------------------------
def _header(doc: _Document, data: dict):
    icons.draw_brand(doc.p, QRectF(doc.left, doc.y, 520, 520))
    doc.text(doc.left + 690, doc.y + 230, "NetMonitor", 19, INK, True)
    doc.text(doc.left + 690, doc.y + 450, tr("Technischer Messbericht Internetanschluss"), 10.5, MUTED)
    doc.text(doc.right, doc.y + 200, tr("Erstellt am {time}").format(
        time=fmt_time(data["now"], tr("%d.%m.%Y %H:%M"))), 8.5, MUTED, right=True)
    doc.text(doc.right, doc.y + 350, f"NetMonitor {__version__}", 8.5, MUTED, right=True)
    doc.y += 660
    doc.rule(doc.y, ACCENT, 14)
    doc.y += 160
    doc.pairs([
        (tr("Berichtszeitraum"), _span_title(data["since"], data["until"])
         + f" ({report.span_text(data['since'], data['until'])})"),
        (tr("Verbindungsmodus"), report.mode_name(data["mode"])),
    ])
    if data["warning"]:
        doc.y += 60
        doc.paragraph(data["warning"], 9, CRITICAL, 40)


def _overview(doc: _Document, data: dict):
    terms, overview = data["terms"], data["overview"]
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
    rows.append((tr("Messziele"), f"Router {config.ROUTER_IP}, WAN {config.WAN_IP} / {config.WAN2_IP}, "
                                  f"DNS {config.dns_server()}"))
    measured = (tr("keine Messungen") if overview["first"] is None else tr("{a} bis {b}").format(
        a=fmt_time(overview["first"]), b=fmt_time(overview["last"])))
    rows += [(tr("Erste bis letzte Messung"), measured),
             (tr("Tatsächlich überwacht"), fmt_duration(overview["seconds"])),
             (tr("Davon unter eigenen Speedtests"), fmt_duration(overview["loaded_seconds"]))]
    doc.section(tr("Vertrag und System"), doc.pairs_height(rows))
    doc.pairs(rows)

    doc.section(tr("Messumgebung"), 900)
    for line in data["environment"]:
        doc.paragraph(line.strip(), 8.5, INK, 40, indent=180 if line.startswith("  ") else 0)


def _seconds(incident: dict, now: float) -> float:
    return max(0.0, (now if incident["end_ts"] is None else incident["end_ts"]) - incident["start_ts"])


def _figures(doc: _Document, data: dict):
    incidents, now = data["incidents"], data["now"]
    doc.section(tr("Kennzahlen"), 1900)
    tiles = [(tr("WAN-Totalausfälle"), "wan"), (tr("Lokale Abbrüche"), "local"),
             (tr("DNS-Ausfälle"), "dns"), (tr("Verlustintervalle"), "micro")]
    width = (doc.width - 3 * 100) / 4
    for n, (label, category) in enumerate(tiles):
        group = [i for i in incidents if i["category"] == category]
        x = doc.left + n * (width + 100)
        doc.p.fillRect(QRectF(x, doc.y, width, 620), QColor(SHADE))
        doc.text(x + 110, doc.y + 160, label, 8, MUTED)
        doc.text(x + 110, doc.y + 400, str(len(group)), 17, INK, True)
        doc.text(x + 110, doc.y + 540, tr("zusammen {time}").format(
            time=fmt_duration(sum(_seconds(i, now) for i in group))), 8, MUTED)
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
    doc.table([tr("Ziel"), tr("Modus"), tr("Paketverlust"), tr("verloren / gesendet"), tr("Median ms"),
               "P95 ms", "P99 ms", tr("Jitter ms")], rows, right=range(2, 8)).draw()
    rows = [[config.dns_server(), label, fmt_number(100 * lost / sent, 2) + " %", f"{lost} / {sent}"]
            for label, (lost, sent) in data["dns"] if sent]
    if rows:
        doc.table([tr("DNS-Auflösung"), tr("Modus"), tr("Fehlerrate"), tr("fehlgeschlagen / Prüfungen")],
                  rows, right=(2, 3)).draw()
    doc.paragraph(tr("Ohne Messzyklen während eigener Speedtests. Median, P95 und P99 nach Nearest-Rank,"
                     " Jitter nach RFC 3550 (6.4.1) auf aufeinanderfolgende Umlaufzeiten."))


# --- Verläufe (quer) -----------------------------------------------------------
def _time_ticks(since: float, until: float) -> tuple[list, str]:
    """Höchstens zwölf Marken an runden Uhrzeiten und das passende Zeitformat."""
    span = until - since
    step = next((s for s in TICKS if span / s <= 12), TICKS[-1])
    midnight = datetime.fromtimestamp(since).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    tick = midnight + math.ceil((since - midnight) / step) * step
    ticks = []
    while tick <= until:
        ticks.append(tick)
        tick += step
    if step < 60:
        pattern = "%H:%M:%S"
    elif span <= 86400:
        pattern = "%H:%M"
    elif step < 86400:
        pattern = tr("%d.%m. %H:%M")
    else:
        pattern = "%d.%m." if tr("%d.%m. %H:%M").startswith("%d") else "%m-%d"
    return ticks, pattern


def _legend(doc: _Document):
    x, p = doc.left, doc.p
    entries = [(SERIES[t], config.target_label(t), "line") for t in SERIES]
    entries += [(SPEEDTEST, tr("Speedtest (Down / Up Mbit/s)"), "dash"), (CRITICAL, tr("Totalausfall"), "area"),
                (WARNING, tr("Beeinträchtigung"), "area"), (CRITICAL, tr("Paketverlust"), "tick")]
    for color, label, kind in entries:
        if kind == "line":
            p.fillRect(QRectF(x, doc.y + 55, 130, 28), QColor(color))
        elif kind == "dash":
            p.setPen(QPen(QColor(color), 14, Qt.DashLine))
            p.drawLine(QPointF(x + 65, doc.y), QPointF(x + 65, doc.y + 135))
        elif kind == "tick":
            for offset in (20, 60, 100):
                p.fillRect(QRectF(x + offset, doc.y + 30, 18, 80), QColor(color))
        else:
            fill = QColor(color)
            fill.setAlpha(70)
            p.fillRect(QRectF(x, doc.y + 20, 120, 100), fill)
        doc.text(x + 180, doc.y + 100, label, 7.5, MUTED)
        x += 180 + doc.use(7.5).horizontalAdvance(label) + 260
    doc.y += 230


def _chart(doc: _Document, data: dict, chart: dict, height: float):
    """Ein Verlauf über die volle Seitenbreite: Ping oben, darunter eine Verlustspur je Ziel."""
    p = doc.p
    since, until, now = chart["since"], chart["until"], data["now"]
    span = max(1.0, until - since)
    doc.text(doc.left, doc.y + 130, chart["title"], 9.5, INK, True)
    note = tr("Je Punkt der höchste Wert aus {interval}.").format(interval=fmt_duration(chart["bucket"]))
    if not any(chart["series"].values()):
        note = tr("Für diesen Zeitraum liegen keine Rohmessungen vor.")
    doc.text(doc.right, doc.y + 130, note, 7.5, MUTED, right=True)

    lane = 110
    lanes = len(config.TARGETS) * lane
    plot = QRectF(doc.left + 640, doc.y + 260, doc.width - 660, height - 260 - lanes - 330)

    def x_of(t):
        return plot.left() + (t - since) / span * plot.width()

    highest = max((v for t in SERIES for _, v, _ in chart["series"][t] if v is not None), default=0)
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
    bottom = plot.bottom() + lanes + 110
    ticks, pattern = _time_ticks(since, until)
    for tick in ticks:
        p.fillRect(QRectF(x_of(tick), plot.bottom(), 4, lanes + 60), QColor(RULE))
        label = fmt_time(tick, pattern)
        width = doc.use(7.5).horizontalAdvance(label)
        doc.text(min(max(x_of(tick) - width / 2, doc.left), doc.right - width), bottom + 60, label, 7.5, MUTED)

    tests = [t for t in data["marks"] if t["ts"] <= until and t["end_ts"] >= since]
    load = QColor(SPEEDTEST)
    load.setAlpha(30)
    for test in tests:
        a, b = max(since, test["ts"]), min(until, test["end_ts"])
        if b > a:
            p.fillRect(QRectF(x_of(a), plot.top(), x_of(b) - x_of(a), plot.height()), load)
    line = QColor(SPEEDTEST)
    line.setAlpha(170)
    free = plot.left()  # Beschriftungen nur, solange sie sich nicht überdecken
    for test in tests:
        if not since <= test["ts"] <= until:
            continue
        x = x_of(test["ts"])
        p.setPen(QPen(line, 7, Qt.DashLine))
        p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
        if test["ok"]:
            label = f"{test['down_mbps']:.0f} / {test['up_mbps']:.0f}"
            width = doc.use(7, SPEEDTEST).horizontalAdvance(label)
            if x + 30 >= free and x + 30 + width <= plot.right():
                doc.text(x + 30, plot.top() + 80, label, 7, SPEEDTEST)
                free = x + 60 + width

    p.save()
    p.setClipRect(plot.adjusted(-5, -20, 5, 20))
    for target in SERIES:
        path, last = QPainterPath(), None
        for t, v, _ in chart["series"][target]:
            if v is None:
                last = None
                continue
            point = QPointF(x_of(t), y_of(v))
            if last is None or t - last > max(chart["bucket"] * 2.5, 10):
                path.moveTo(point)
                path.lineTo(point + QPointF(1, 0))  # ein einzelner Wert bleibt sichtbar
            else:
                path.lineTo(point)
            last = t
        p.setPen(QPen(QColor(SERIES[target]), 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.restore()

    width = max(8.0, plot.width() * chart["bucket"] / span)
    names = {"router": "Router", "wan": config.WAN_IP, "wan2": config.WAN2_IP, "dns": "DNS"}
    for row, target in enumerate(config.TARGETS):
        y = plot.bottom() + 60 + row * lane
        doc.text(plot.left() - 70, y + 62, names[target], 7, MUTED, right=True)
        p.fillRect(QRectF(plot.left(), y + 40, plot.width(), 4), QColor(RULE))
        for t, _, loss in chart["series"][target]:
            if loss > 0 and since <= t <= until:
                color = QColor(CRITICAL)
                color.setAlpha(int(110 + 145 * min(1.0, loss / 100)))
                p.fillRect(QRectF(x_of(t) - width / 2, y + 5, width, 75), color)
    doc.y += height


def _charts(doc: _Document, data: dict):
    def page(title):
        doc.new_page(True)
        doc.text(doc.left, doc.y + 120, title, 12, ACCENT, True)
        doc.y += 200
        _legend(doc)

    page(tr("Ping- und Paketverlust-Verlauf"))
    _chart(doc, data, data["chart"], doc.bottom - doc.y)
    for title, charts in ((tr("Detail-Zeitfenster"), data["windows"]),
                          (tr("Störungsblöcke im Detail"), data["block_charts"])):
        half = 0.0
        for index, chart in enumerate(charts):
            if index % 2 == 0:  # zwei Fenster je Seite
                page(title)
                half = (doc.bottom - doc.y - 60) / 2
            _chart(doc, data, chart, half)
            doc.y += 60


# --- Störungen und Speedtests ---------------------------------------------------
def _causes(doc: _Document, data: dict):
    incidents, now = data["incidents"], data["now"]
    rows = []
    for category in CATEGORIES:
        for mode in dict.fromkeys([*config.MODES, *(i["mode"] for i in incidents)]):
            group = [i for i in incidents if i["category"] == category and i["mode"] == mode]
            if group:
                lengths = [_seconds(i, now) for i in group]
                rows.append([cause(category), config.MODES[mode], str(len(group)), fmt_duration(sum(lengths)),
                             fmt_duration(max(lengths))])
    if not rows:
        doc.section(tr("Vorfälle nach Ursache"))
        doc.paragraph(tr("Keine Störungen im Zeitraum."), 9, INK)
        return
    doc.table_section(tr("Vorfälle nach Ursache"),
                      [tr("Ursache"), tr("Modus"), tr("Anzahl"), tr("Gesamtdauer"), tr("Längster")], rows,
                      right=(2, 3, 4), wrap=(0,)).draw()


def _blocks(doc: _Document, data: dict):
    blocks = data["blocks"]
    if not blocks:
        return
    pattern = tr("%d.%m. %H:%M:%S")
    rows = []
    for b in blocks:
        severe = bool(b["interruptions"])
        rows.append([
            str(b["number"]), fmt_time(b["start_ts"], pattern),
            tr("läuft") if b["running"] else fmt_time(b["end_ts"], pattern),
            fmt_duration(b["duration_s"]),
            fmt_duration(b["outage_s"]) if severe else "–",
            str(b["interruptions"]) if severe else "–",
            str(b["loss_intervals"]) if b["loss_intervals"] else "–",
            "–" if b["loss"] is None else f"{b['loss']:.0f} %",
            b["cause"].split(":")[0],
            config.MODES[b["mode"]],
        ])
    doc.table_section(
        tr("Störungsblöcke"),
        [tr("Nr."), tr("Beginn"), tr("Ende"), tr("Dauer"), tr("Totalausfall"), tr("Ausfälle"),
         tr("Verlust-Intervalle"), tr("Verlust"), tr("Störung"), tr("Modus")],
        rows, right=range(3, 8), wrap=(8,)).draw()
    doc.paragraph(tr("Vorfälle gleicher Art mit höchstens 60 s Abstand sind zu einem Block zusammengefasst."
                     " Intervalle: Messzyklen mit Paketverlust ohne Totalausfall."))

    outages = [i for i in data["incidents"] if CATEGORIES[i["category"]][1]]
    if outages:
        full = tr("%d.%m.%Y %H:%M:%S")
        doc.table_section(
            tr("Totalausfälle im Einzelnen"), [tr("Beginn"), tr("Ende"), tr("Dauer"), tr("Ursache"), tr("Modus")],
            [[fmt_time(i["start_ts"], full), tr("läuft") if i["end_ts"] is None else fmt_time(i["end_ts"], full),
              fmt_duration(_seconds(i, data["now"])), cause(i["category"]), config.MODES[i["mode"]]]
             for i in outages], right=(2,), wrap=(3,)).draw()


def _block_figures(doc: _Document, data: dict):
    chosen = [b for b in data["blocks"] if "metrics" in b]
    rows = []
    for b in chosen:
        first = [str(b["number"]), fmt_time(b["start_ts"], tr("%d.%m. %H:%M:%S"))]
        for target in stats.PING_TARGETS:
            m = b["metrics"][target]
            if not m["sent"]:
                continue
            rows.append([*first, report.target_short(target), f"{m['lost']} / {m['sent']}",
                         fmt_number(m["loss_pct"], 2) + " %", fmt_number(m["median"], 1),
                         fmt_number(m["p95"], 1), fmt_number(m["p99"], 1), fmt_number(m["jitter"], 2)])
            first = ["", ""]
        lost, sent = b["dns"]
        if sent:
            rows.append([*first, "DNS", f"{lost} / {sent}", fmt_number(100 * lost / sent, 2) + " %",
                         "–", "–", "–", "–"])
    if not rows:
        return
    doc.table_section(
        tr("Kennzahlen je Störungsblock"),
        [tr("Nr."), tr("Beginn"), tr("Ziel"), tr("verloren / gesendet"), tr("Verlust"), tr("Median ms"),
         "P95 ms", "P99 ms", tr("Jitter ms")], rows, right=range(3, 9)).draw()
    if len(chosen) < len(data["blocks"]):
        doc.paragraph(tr("Kennzahlen für {count} von {total} Blöcken (alle mit Totalausfall und die längsten"
                         " übrigen). Alle Blöcke enthält die Detailtiefe „Detailliert“ und der CSV-Export.").format(
            count=len(chosen), total=len(data["blocks"])))


def _rating_rows(tests: list, terms: dict) -> list:
    """Bewertung nach den Kriterien der Bundesnetzagentur, wie im Textbericht."""
    title = tr("Vertragsbewertung")
    if not contract.has_terms(terms):
        return [(title, tr("Keine Vertragsdatenraten hinterlegt (Einstellungen > Anbieter & Tarif)."))]
    rated = [t for t in tests if t["ok"] and contract.comparable(t["mode"], t["medium"], t["vpn"])]
    if not rated:
        return [(title, tr("Keine bewertbare Messung (bewerteter Modus, LAN, ohne VPN)."))]
    rows = [(title, tr("{rated} von {count} Messungen bewertbar (bewerteter Modus, LAN, ohne VPN)").format(
        rated=len(rated), count=len(tests)))]
    for direction, name in (("down", "Download"), ("up", "Upload")):
        parts = report.criteria_lines(rated, direction, terms)
        if parts:
            rows.append((tr("Bewertung {name}").format(name=name), " ".join(p.strip() + "." for p in parts)))
    return rows


def _speedtests(doc: _Document, data: dict):
    tests = data["tests"]
    if not tests:
        doc.section(tr("Speedtests"))
        doc.paragraph(tr("Keine Speedtests im Zeitraum."), 9, INK)
        return
    good = [t for t in tests if t["ok"]]
    summary = [(tr("Messungen"), tr("{count}, davon {failed} fehlgeschlagen").format(
        count=len(tests), failed=len(tests) - len(good)))]
    # Wie im Textbericht zählen nur bewertbare Messungen; gibt es keine, alle erfolgreichen.
    rated = [t for t in good if contract.comparable(t["mode"], t["medium"], t["vpn"])]
    for direction, name in (("down", "Download"), ("up", "Upload")):
        values = [t[f"{direction}_mbps"] for t in rated or good]
        if values:
            text = tr("niedrigster {low}, Mittel {mean}, höchster {high} Mbit/s").format(
                low=fmt_number(min(values)), mean=fmt_number(sum(values) / len(values)),
                high=fmt_number(max(values)))
            summary.append((name, f"{text} ({tr('bewertbare Messungen') if rated else tr('alle Messungen')})"))
    summary += _rating_rows(tests, data["terms"])
    servers = sorted({t["server"] for t in good if t.get("server")})
    if servers:
        summary.append((tr("Messserver"), ", ".join(servers)))
    if doc.landscape:
        doc.new_page(False)
    table = doc.table_section(
        tr("Speedtests"),
        [tr("Zeit"), "Down", "Up", tr("Idle-Ping"), tr("Jitter"), tr("Last Down"), tr("Last Up"),
         tr("Verlust"), tr("Medium"), tr("Vertragsbewertung"), tr("Modus")],
        [[fmt_time(t["ts"], tr("%d.%m. %H:%M:%S")), fmt_number(t["down_mbps"]), fmt_number(t["up_mbps"]),
          fmt_number(t["ping_ms"]), fmt_number(t["jitter_ms"], 1), fmt_number(t["down_loaded_ms"]),
          fmt_number(t["up_loaded_ms"]),
          "–" if t.get("packet_loss") is None else fmt_number(t["packet_loss"], 1) + " %",
          " ".join(v for v in (tr(t["medium"]) if t["medium"] else "", t.get("ip_version") or "") if v) or "–",
          contract.status_text(t["status"]), config.MODES[t["mode"]]]
         for t in tests], right=range(1, 8), wrap=(8, 9), before=doc.pairs_height(summary) + 60)
    doc.pairs(summary)
    doc.y += 60
    table.draw()
    doc.paragraph(tr("Datenraten in Mbit/s, Pingzeiten in ms. Messungen mit der Ookla Speedtest CLI, orientierend."))


def _method(doc: _Document, data: dict):
    texts = [
        tr("Alle {cycle:g} s je {pings} ICMP-Echo-Anfragen an Router und zwei externe Ziele sowie eine DNS-Abfrage."
           " Eine Anfrage gilt nach {ms} ms ohne Antwort als verloren. Ein WAN-Totalausfall liegt vor, wenn beide"
           " externen Ziele in mindestens zwei aufeinanderfolgenden Messzyklen nicht antworten, während der Router"
           " erreichbar ist. Paketverlust ohne Totalausfall wird getrennt geführt, anhaltend ab {pct:g} % in 60 s."
           ).format(cycle=config.CYCLE_SECONDS, pings=config.PINGS_PER_CYCLE, ms=config.PING_TIMEOUT_MS,
                    pct=LossTracker.OPEN_PCT),
        tr("Dieser Bericht ist eine private technische Dokumentation und kein Nachweis im Sinne von § 57 Abs. 4 TKG."
           " Den Nachweis für Minderung oder außerordentliche Kündigung erbringt die Desktop-App der"
           " Breitbandmessung der Bundesnetzagentur (https://breitbandmessung.de) mit Messung per LAN-Kabel."),
    ]
    if data["skipped_windows"]:
        texts.append(tr("{count} ältere Detail-Zeitfenster wurden ausgelassen; die Gesamtübersicht zeigt den"
                        " vollen Zeitraum.").format(count=data["skipped_windows"]))
    if doc.landscape:
        doc.new_page(False)
    doc.section(tr("Messverfahren und Einordnung"), sum(doc.text_height(t, doc.width, 8.5) + 100 for t in texts))
    for text in texts:
        doc.paragraph(text, 8.5, INK, 100)


def render(data: dict, path: str):
    doc = _Document(path, tr("Technischer Messbericht Internetanschluss"))
    try:
        _header(doc, data)
        _overview(doc, data)
        _figures(doc, data)
        _charts(doc, data)
        _causes(doc, data)
        _blocks(doc, data)
        _block_figures(doc, data)
        _speedtests(doc, data)
        _method(doc, data)
    finally:
        doc.close()
