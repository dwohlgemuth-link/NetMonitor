"""Ping-Verlauf: schlanker, selbst gezeichneter Liniengraph mit Hover-Anzeige.

Eigene Speedtests sind als senkrechte Linie mit Marke eingezeichnet, die Zeit unter Last ist
hinterlegt; beim Überfahren der Linie stehen die Messwerte des Tests im Tooltip.

Innerhalb des gewählten Zeitraums zoomt das Mausrad stufenlos, Ziehen verschiebt den
Ausschnitt, Doppelklick zeigt wieder alles. Steht der Ausschnitt am rechten Rand, läuft
er mit den neuen Messwerten mit.
"""

import math
from bisect import bisect_left

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import config, contract, theme
from .detector import CATEGORIES
from .i18n import tr
from .report import fmt_number, fmt_time

SURFACE = theme.CARD
GRID = "#2c2c30"
INK = theme.INK
MUTED = "#94948e"
CRITICAL = "#d64545"
WARNING = "#d99a1e"
SERIES = {"router": "#3987e5", "wan": "#199e70", "wan2": "#c98500"}
SPEEDTEST = "#9085e9"  # eigene Speedtests: weder Messreihe noch Störung
MARK_RADIUS = 7.0      # Marke am oberen Rand; zugleich Fangbereich der Maus
MIN_SPAN = 60.0      # kleinster Ausschnitt in Sekunden
ZOOM_STEP = 0.8      # Ausschnitt je Raste des Mausrads
PAN_STEP = 0.1       # Verschiebung je Raste beim seitlichen Scrollen


def lane_labels() -> dict:
    return {"router": "Router", "wan": config.WAN_IP, "wan2": config.WAN2_IP, "dns": "DNS"}


def nice_step(maximum: float) -> float:
    raw = maximum / 4
    magnitude = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 2.5, 5, 10):
        if raw <= factor * magnitude:
            return factor * magnitude
    return 10 * magnitude


class PingGraph(QWidget):
    view_changed = Signal()  # Ausschnitt geändert: passende Daten nachladen

    LEFT, TOP, RIGHT, BOTTOM = 70, 38, 16, 92
    LANE = 13  # Zeilenabstand der Verlustspuren

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(210)  # reicht auch mit zweizeiliger Legende
        self.setMouseTracking(True)
        self.data = {t: [] for t in config.TARGETS}
        self.incidents = []
        self.tests = []
        self.start = 0.0
        self.end = 3600.0
        self.bucket = 3.0
        self._hover_x = None
        self._span = None       # None = ganzer Zeitraum
        self._view_end = None   # None = läuft am rechten Rand mit
        self._drag = None       # (Maus-x, Beginn des Ausschnitts beim Anfassen)

    def set_data(self, data, incidents, start, end, bucket, tests=()):
        """tests: eigene Speedtests aus Database.speedtest_marks."""
        self.data, self.incidents, self.tests = data, incidents, list(tests)
        self.start, self.end, self.bucket = start, end, bucket
        self.update()

    def set_range(self, start: float, end: float):
        """Gewählter Zeitraum, innerhalb dessen gezoomt werden kann."""
        self.start, self.end = start, end

    # --- Ausschnitt ---------------------------------------------------------
    @property
    def zoomed(self) -> bool:
        return self._span is not None

    def window(self) -> tuple[float, float]:
        """Sichtbarer Ausschnitt (Beginn, Ende)."""
        if self._span is None:
            return self.start, self.end
        end = self.end if self._view_end is None else self._view_end
        begin = max(self.start, min(end, self.end) - self._span)
        return begin, begin + self._span

    def _show(self, begin: float, span: float):
        full = self.end - self.start
        if span >= full * 0.999:
            self.reset_view()
            return
        span = max(min(MIN_SPAN, full), span)
        begin = min(max(begin, self.start), self.end - span)
        self._span = span
        self._view_end = None if begin + span >= self.end - span * 0.005 else begin + span
        self._changed()

    def reset_view(self):
        if self._span is None:
            return
        self._span = self._view_end = self._drag = None
        self._changed()

    def zoom(self, steps: float, anchor: float | None = None):
        """steps > 0 vergrößert; anchor (Zeitpunkt) bleibt dabei an seiner Stelle."""
        begin, end = self.window()
        span = end - begin
        anchor = (begin + end) / 2 if anchor is None else anchor
        new_span = max(min(MIN_SPAN, self.end - self.start), span * ZOOM_STEP ** steps)
        self._show(anchor - (anchor - begin) / span * new_span, new_span)

    def pan(self, seconds: float):
        if self._span is not None:
            self._show(self.window()[0] + seconds, self._span)

    def _changed(self):
        self.setCursor(Qt.OpenHandCursor if self.zoomed else Qt.ArrowCursor)
        self.update()
        self.view_changed.emit()

    def _plot_width(self) -> float:
        return max(1.0, self.width() - self.LEFT - self.RIGHT)

    def _time_at(self, x: float) -> float:
        begin, end = self.window()
        fraction = min(1.0, max(0.0, (x - self.LEFT) / self._plot_width()))
        return begin + fraction * (end - begin)

    # --- Maus ---------------------------------------------------------------
    def wheelEvent(self, event):
        delta = event.angleDelta()
        sideways = delta.x() or (delta.y() if event.modifiers() & Qt.ShiftModifier else 0)
        if sideways and self.zoomed:
            begin, end = self.window()
            self.pan(-sideways / 120 * PAN_STEP * (end - begin))
        elif delta.y() > 0 or (delta.y() < 0 and self.zoomed):
            self.zoom(delta.y() / 120, self._time_at(event.position().x()))
        else:
            event.ignore()  # volle Ansicht: die Seite darf weiterscrollen
            return
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.zoomed:
            self._drag = (event.position().x(), self.window()[0])
            self.setCursor(Qt.ClosedHandCursor)

    def mouseReleaseEvent(self, event):
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        self.reset_view()

    def mouseMoveEvent(self, event):
        self._hover_x = event.position().x()
        if self._drag is not None and self.zoomed:
            x, begin = self._drag
            self._show(begin - (self._hover_x - x) / self._plot_width() * self._span, self._span)
        self.update()

    def leaveEvent(self, event):
        self._hover_x = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.setBrush(QColor(SURFACE))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.setFont(QFont("Segoe UI", 8))
        labels = lane_labels()  # linker Rand richtet sich nach der längsten Zieladresse
        self.LEFT = max(70, max(p.fontMetrics().horizontalAdvance(t) for t in labels.values()) + 16)
        legend, lines = self._legend_layout(p.fontMetrics())
        top = self.TOP + (lines - 1) * 17
        plot = QRectF(self.LEFT, top, self.width() - self.LEFT - self.RIGHT,
                      self.height() - top - self.BOTTOM)
        if plot.width() < 50 or plot.height() < 50:
            return
        begin, end = self.window()
        span = end - begin

        def x_of(t):
            return plot.left() + (t - begin) / span * plot.width()

        highest = max((v for s in self.data.values() for t, v, _ in s if v is not None and begin <= t <= end),
                      default=0)
        step = nice_step(max(40.0, highest * 1.1))
        y_max = step * math.ceil(max(40.0, highest * 1.1) / step)

        def y_of(v):
            return plot.bottom() - v / y_max * plot.height()

        # Vorfälle als hinterlegte Bereiche
        for inc in self.incidents:
            a = max(begin, inc["start_ts"])
            b = min(end, inc["end_ts"] if inc["end_ts"] is not None else self.end)
            if b <= a:
                continue
            color = QColor(CRITICAL if CATEGORIES[inc["category"]][1] else WARNING)
            color.setAlpha(55)
            p.fillRect(QRectF(x_of(a), plot.top(), max(2.0, x_of(b) - x_of(a)), plot.height()), color)

        # Raster und Achsen
        value = 0.0
        while value <= y_max + 1e-6:
            y = y_of(value)
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(MUTED))
            self._label_left(p, y, f"{value:g} ms")
            value += step
        ticks = 6
        pattern = "%H:%M:%S" if span <= 600 else "%H:%M" if span <= 7200 else tr("%d.%m. %H:%M")
        for i in range(ticks + 1):
            t = begin + span * i / ticks
            width = 80
            x = min(max(x_of(t) - width / 2, 0), self.width() - width)
            p.drawText(QRectF(x, self.height() - 18, width, 16), Qt.AlignCenter, fmt_time(t, pattern))
        if config.HIGH_PING_MS <= y_max:
            p.setPen(QPen(QColor(WARNING), 1, Qt.DashLine))
            y = y_of(config.HIGH_PING_MS)
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

        # Eigene Speedtests: Zeit unter Last hinterlegt, Beginn als senkrechte Linie
        marks = [(x_of(t["ts"]), t) for t in self.tests if begin <= t["ts"] <= end]
        load = QColor(SPEEDTEST)
        load.setAlpha(34)
        for test in self.tests:
            a, b = max(begin, test["ts"]), min(end, test.get("end_ts", test["ts"]))
            if b > a:
                p.fillRect(QRectF(x_of(a), plot.top(), x_of(b) - x_of(a), plot.height()), load)
        line = QColor(SPEEDTEST)
        line.setAlpha(150)
        p.setPen(QPen(line, 1, Qt.DotLine))
        for x, _ in marks:
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

        # Linien; Lücken (Verlust, Standby) unterbrechen die Linie
        p.save()
        p.setClipRect(plot.adjusted(-1, -2, 1, 2))
        for target, points in self.data.items():
            if target not in SERIES:
                continue
            path = QPainterPath()
            last = None
            for t, v, _ in points:
                if v is None:
                    last = None
                    continue
                point = QPointF(x_of(t), y_of(v))
                if last is None or t - last > max(self.bucket * 2.5, 10):
                    path.moveTo(point)
                else:
                    path.lineTo(point)
                last = t
            p.setPen(QPen(QColor(SERIES[target]), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.restore()

        # Spuren für Paketverlust, eine je Ziel
        lane_top = plot.bottom() + 16
        for row, target in enumerate(config.TARGETS):
            y = lane_top + row * self.LANE
            p.setPen(QColor(MUTED))
            self._label_left(p, y + 2.5, labels[target])
            p.fillRect(QRectF(plot.left(), y + 2, plot.width(), 1), QColor(GRID))
            width = max(2.0, plot.width() * self.bucket / span)
            for t, _, loss in self.data[target]:
                if loss > 0 and begin <= t <= end:
                    color = QColor(CRITICAL)
                    color.setAlpha(int(90 + 165 * min(1.0, loss / 100)))
                    p.fillRect(QRectF(x_of(t) - width / 2, y - 1, width, 7), color)

        for x, test in marks:  # Marken liegen über den Messlinien
            self._draw_mark(p, x, plot.top() + 1, test["ok"])
        self._draw_legend(p, legend)

        if self._drag is None and self._hover_x is not None and plot.left() <= self._hover_x <= plot.right():
            self._draw_tooltip(p, plot, x_of, span)

    def _draw_mark(self, p, x: float, y: float, ok):
        """Kleine runde Marke mit Tachozeiger; fehlgeschlagene Tests nur als Ring."""
        p.save()
        p.setPen(QPen(QColor(SPEEDTEST), 1.3))
        p.setBrush(QColor(SURFACE))
        p.drawEllipse(QPointF(x, y), MARK_RADIUS, MARK_RADIUS)
        if ok:
            p.setPen(QPen(QColor(SPEEDTEST), 1.3, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(x - 3.8, y - 3.2, 7.6, 7.6), 0, 180 * 16)
            p.drawLine(QPointF(x, y + 0.9), QPointF(x + 2.4, y - 2.0))
        p.restore()

    def test_at(self, x: float, x_of) -> dict | None:
        """Der Speedtest, dessen Linie oder Marke der Maus am nächsten liegt."""
        begin, end = self.window()
        near = [(abs(x_of(t["ts"]) - x), t) for t in self.tests if begin <= t["ts"] <= end]
        near = [pair for pair in near if pair[0] <= MARK_RADIUS]
        return min(near, key=lambda pair: pair[0])[1] if near else None

    def _legend_layout(self, metrics):
        """[(art, farbe, text, x, zeile)] und Zahl der Zeilen bei der aktuellen Breite."""
        entries = [("line", SERIES[t], config.target_label(t)) for t in SERIES]
        entries += [("dash", WARNING, tr("Schwelle {ms} ms").format(ms=config.HIGH_PING_MS)),
                    ("mark", SPEEDTEST, "Speedtest"),
                    ("tick", CRITICAL, tr("Paketverlust")), ("area", CRITICAL, tr("Totalausfall")),
                    ("area", WARNING, tr("Beeinträchtigung"))]
        placed, x, line = [], float(self.LEFT), 0
        for kind, color, text in entries:
            width = metrics.horizontalAdvance(text)
            if x > self.LEFT and x + 20 + width > self.width() - self.RIGHT:
                x, line = float(self.LEFT), line + 1
            placed.append((kind, color, text, x, line))
            x += width + 42
        return placed, line + 1

    def _label_left(self, p, center: float, text: str):
        """Achsenbeschriftung, deren Versalmitte auf der Höhe `center` liegt."""
        metrics = p.fontMetrics()
        baseline = center + metrics.capHeight() / 2.0
        p.drawText(QPointF(self.LEFT - 8 - metrics.horizontalAdvance(text), baseline), text)

    def _draw_legend(self, p, placed):
        """Muster sitzen auf der Versalmitte: cy = Grundlinie - Versalhöhe / 2."""
        cap = p.fontMetrics().capHeight()
        for kind, color, text, x, line in placed:
            baseline = round(20 + line * 17 + cap / 2.0)
            middle = baseline - cap / 2.0
            if kind == "mark":
                self._draw_mark(p, x + 7, middle, True)
            elif kind == "dash":
                p.setPen(QPen(QColor(color), 1.5, Qt.DashLine))
                p.drawLine(QPointF(x, middle), QPointF(x + 14, middle))
            elif kind == "line":
                p.fillRect(QRectF(x, middle - 1.5, 14, 3), QColor(color))
            elif kind == "tick":
                for offset in (2, 6, 10):
                    p.fillRect(QRectF(x + offset, middle - 4, 2, 8), QColor(color))
            else:
                fill = QColor(color)
                fill.setAlpha(110)
                p.fillRect(QRectF(x + 1, middle - 5, 12, 10), fill)
            p.setPen(QColor(INK if kind == "line" else MUTED))
            p.drawText(QPointF(x + 20, baseline), text)

    def _draw_tooltip(self, p, plot, x_of, span):
        t = self.window()[0] + (self._hover_x - plot.left()) / plot.width() * span
        rows, stamp = [], None
        for target, points in self.data.items():
            if target not in SERIES:
                continue
            times = [pt[0] for pt in points]
            i = bisect_left(times, t)
            near = [j for j in (i - 1, i) if 0 <= j < len(points)]
            if not near:
                continue
            j = min(near, key=lambda k: abs(times[k] - t))
            if abs(times[j] - t) > max(self.bucket * 2, span / plot.width() * 3):
                continue
            stamp, value, loss = times[j], points[j][1], points[j][2]
            text = tr("keine Antwort") if value is None else f"{value:.0f} ms"
            if loss > 0:
                text += " · " + tr("{loss:.0f} % Verlust").format(loss=loss)
            rows.append((target, f"{config.target_label(target)}: {text}"))
        test = self.test_at(self._hover_x, x_of)
        extra = speedtest_lines(test) if test else []
        if not rows and not extra:
            return
        p.setPen(QPen(QColor(MUTED), 1))
        p.drawLine(QPointF(self._hover_x, plot.top()), QPointF(self._hover_x, plot.bottom()))
        metrics = p.fontMetrics()
        width = max([metrics.horizontalAdvance(r[1]) + 16 for r in rows]
                    + [metrics.horizontalAdvance(text) for text in extra]
                    + [metrics.horizontalAdvance(fmt_time(stamp)) if rows else 0]) + 22
        height = (24 + 16 * len(rows) if rows else 8) + (16 * len(extra) + (8 if rows else 0) if extra else 0)
        x = self._hover_x + 12
        if x + width > plot.right():
            x = self._hover_x - 12 - width
        box = QRectF(x, plot.top() + 6, width, height)
        p.setBrush(QColor("#262624"))
        p.setPen(QPen(QColor("#45453f"), 1))
        p.drawRoundedRect(box, 6, 6)
        if rows:
            p.setPen(QColor(MUTED))
            p.drawText(QPointF(box.left() + 10, box.top() + 16), fmt_time(stamp))
        cap = p.fontMetrics().capHeight()
        for n, (target, text) in enumerate(rows):
            y = box.top() + 32 + n * 16
            p.fillRect(QRectF(box.left() + 10, y - cap / 2.0 - 1.5, 10, 3), QColor(SERIES[target]))
            p.setPen(QColor(INK))
            p.drawText(QPointF(box.left() + 26, y), text)
        top = box.top() + (32 + 16 * len(rows) if rows else 16)
        if extra and rows:
            p.setPen(QPen(QColor("#45453f"), 1))
            p.drawLine(QPointF(box.left() + 10, top - 12), QPointF(box.right() - 10, top - 12))
            top += 4
        for n, text in enumerate(extra):
            p.setPen(QColor(SPEEDTEST if n == 0 else INK))
            p.drawText(QPointF(box.left() + 10, top + n * 16), text)


def speedtest_lines(test: dict) -> list[str]:
    """Tooltip eines Speedtests: Uhrzeit, Datenraten, Ping unter Last."""
    first = tr("Speedtest um {time}").format(time=fmt_time(test["ts"], "%H:%M:%S"))
    if not test["ok"]:
        status = contract.status_text(test["status"])
        return [first, status if len(status) <= 60 else status[:59] + "…"]
    return [
        first,
        tr("Download {down} · Upload {up} Mbit/s").format(
            down=fmt_number(test["down_mbps"]), up=fmt_number(test["up_mbps"])),
        tr("Ping unter Last: Download {down} · Upload {up} ms").format(
            down=fmt_number(test["down_loaded_ms"]), up=fmt_number(test["up_loaded_ms"])),
        tr("Idle-Ping {ping} ms").format(ping=fmt_number(test["ping_ms"])),
    ]
