"""Selbst gezeichnete Vektor-Symbole (QPainter) für Fenster, Tabellen, Dialoge und Tray."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget

GOOD = "#2fa56a"
AMBER = "#d99a1e"
RED = "#d64545"
NEUTRAL = "#8b8e94"
BLUE = "#5a94d8"
STATE_COLORS = {"ok": GOOD, "warn": AMBER, "down": RED, "idle": NEUTRAL}


def _canvas(size: int, ratio: float = 2.0):
    """Zeichenfläche in einem 16er-Raster, für scharfe Darstellung doppelt aufgelöst."""
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 16, size / 16)
    return pixmap, painter


def _pen(color, width: float) -> QPen:
    return QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


STROKE = 1.5                          # Strichstärke aller Symbole im 16er-Raster
CIRCLE = QRectF(1.8, 1.8, 12.4, 12.4)  # gemeinsamer Außenkreis


@lru_cache(maxsize=64)
def pixmap(kind: str, color: str, size: int = 14) -> QPixmap:
    """kind: dot | ring | ok | warn | error | clock | info | gauge"""
    result, p = _canvas(size, 3.0)
    if kind == "dot":
        halo = QColor(color)
        halo.setAlpha(60)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(CIRCLE)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(4.5, 4.5, 7, 7))
    elif kind == "gauge":
        p.setPen(_pen(color, STROKE))
        p.drawArc(QRectF(1.8, 3.1, 12.4, 12.4), -35 * 16, 250 * 16)
        p.drawLine(QPointF(8, 9.3), QPointF(11, 6.3))
    elif kind == "warn":
        p.setPen(_pen(color, STROKE))
        p.drawPolygon(QPolygonF([QPointF(8, 2.4), QPointF(14.5, 13.6), QPointF(1.5, 13.6)]))
        p.drawLine(QPointF(8, 6.8), QPointF(8, 9.4))
        p.drawPoint(QPointF(8, 11.6))
    else:
        p.setPen(_pen(color, STROKE))
        p.drawEllipse(CIRCLE)
        if kind == "ok":
            p.drawPolyline(QPolygonF([QPointF(5, 8.2), QPointF(7.1, 10.3), QPointF(11, 6)]))
        elif kind == "error":
            p.drawLine(QPointF(5.7, 5.7), QPointF(10.3, 10.3))
            p.drawLine(QPointF(10.3, 5.7), QPointF(5.7, 10.3))
        elif kind == "clock":
            p.drawPolyline(QPolygonF([QPointF(8, 4.8), QPointF(8, 8), QPointF(10.4, 9.5)]))
        elif kind == "info":
            p.drawLine(QPointF(8, 7.4), QPointF(8, 11.2))
            p.drawPoint(QPointF(8, 4.9))
    p.end()
    return result


def cap_offset(metrics) -> float:
    """Abstand der Versalmitte unter der Zeilenmitte bei vertikal zentriertem Text.

    Grundlinie = Zeilenmitte - Zeilenhöhe / 2 + Oberlänge; Versalmitte = Grundlinie - Versalhöhe / 2.
    """
    return (metrics.ascent() - metrics.descent() - metrics.capHeight()) / 2.0


def icon_size(metrics) -> QSize:
    """Symbolfeld für Tabellen und Schaltflächen: oben Luft, die Qt beim Zentrieren mitrechnet."""
    return QSize(14, 14 + max(0, round(2 * cap_offset(metrics))))


def icon(kind: str, color: str, size: QSize) -> QIcon:
    glyph = pixmap(kind, color, 14)
    ratio = glyph.devicePixelRatio()
    field = QPixmap(int(size.width() * ratio), int(size.height() * ratio))
    field.setDevicePixelRatio(ratio)
    field.fill(Qt.transparent)
    painter = QPainter(field)
    painter.drawPixmap(0, size.height() - 14, glyph)
    painter.end()
    return QIcon(field)


def draw_brand(painter: QPainter, rect: QRectF, small: bool = False):
    """Markenzeichen: Pulslinie zwischen zwei Knotenpunkten auf blauer Kachel (64er-Raster).

    small: kräftigere Striche, damit die Linie auch bei 16 bis 24 Pixeln klar bleibt.
    """
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(rect.topLeft())
    painter.scale(rect.width() / 64, rect.height() / 64)
    tile = QLinearGradient(0, 0, 64, 64)
    tile.setColorAt(0, QColor("#6b9bd3"))
    tile.setColorAt(1, QColor("#2b4d7a"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(tile))
    painter.drawRoundedRect(QRectF(0, 0, 64, 64), 14, 14)
    if small:
        points, width, node = ((10, 33), (20, 33), (27, 15), (37, 50), (44, 33), (54, 33)), 6.4, 5.4
    else:
        points, width, node = ((11, 33), (21, 33), (27.5, 17), (36.5, 48), (43, 33), (53, 33)), 4.6, 4.8
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(_pen("#ffffff", width))
    painter.drawPath(path)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#ffffff"))
    for x, y in (points[0], points[-1]):
        painter.drawEllipse(QPointF(x, y), node, node)
    painter.restore()


def brand_icon() -> QIcon:
    """Programmsymbol der Marke (dieselbe Datei wie in EXE, Verknüpfungen und Installer)."""
    return QIcon(str(Path(__file__).parent / "assets" / "app.ico"))


def app_icon(state: str, size: int = 64) -> QIcon:
    """Statussymbol für Tray, Fenster und Taskleiste: Messkurve auf dunkler Kachel, Status als Rahmen und Eckpunkt.

    Bei Störungen ändert sich auch die Form der Kurve, nicht nur die Farbe.
    """
    result, p = _canvas(size, 1.0)  # gezeichnet im 16er-Raster
    color = QColor(STATE_COLORS[state])
    p.setPen(QPen(color, 1.1))
    p.setBrush(QColor("#15181d"))
    p.drawRoundedRect(QRectF(0.7, 0.7, 14.6, 14.6), 3.4, 3.4)
    path = QPainterPath(QPointF(2.6, 9.2))
    points = {
        "ok": [(5, 9.2), (6.6, 4.6), (8.8, 11.8), (10.2, 9.2), (13.4, 9.2)],
        "warn": [(4.6, 9.2), (6, 6.4), (7.4, 11), (8.8, 7), (10.2, 10.6), (11.4, 9.2), (13.4, 9.2)],
        "down": [(6, 9.2)],
        "idle": [(13.4, 9.2)],
    }[state]
    for x, y in points:
        path.lineTo(x, y)
    if state == "down":  # unterbrochene Linie
        path.moveTo(10, 9.2)
        path.lineTo(13.4, 9.2)
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(color, 1.5))
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(QRectF(10.6, 2.6, 2.8, 2.8))
    p.end()
    return QIcon(result)


class Badge(QFrame):
    """Symbol plus Text; mit objectName als hinterlegte Statusmarke.

    Das Symbol wird selbst gezeichnet, damit seine Mitte auf der Versalmitte des Textes liegt.
    """

    def __init__(self, name: str = "inline"):
        super().__init__(objectName=name)
        framed = name != "inline"
        layout = QHBoxLayout(self)
        layout.setContentsMargins(*((13, 0, 15, 0) if framed else (0, 0, 0, 0)))
        layout.setSpacing(8 if framed else 6)
        if framed:
            self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        else:
            self.setFixedHeight(18)
        self._slot = QWidget()  # hält den Platz für das Symbol frei
        self._slot.setFixedSize(14, 14)
        self.label = QLabel()
        self._symbol = None
        layout.addWidget(self._slot, 0, Qt.AlignVCenter)
        layout.addWidget(self.label, 0, Qt.AlignVCenter)
        if framed:
            layout.setAlignment(Qt.AlignCenter)
        else:
            layout.addStretch()

    def show_state(self, kind: str | None, color: str, text: str):
        self._symbol = pixmap(kind, color) if kind else None
        self._slot.setVisible(kind is not None)
        self.label.setText(text)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._symbol is None:
            return
        painter = QPainter(self)
        painter.setFont(self.label.font())
        metrics = painter.fontMetrics()
        line = self.label.geometry()
        baseline = line.y() + (line.height() - metrics.height()) // 2 + metrics.ascent()
        center = baseline - metrics.capHeight() / 2.0
        painter.drawPixmap(self._slot.x(), round(center - 7), self._symbol)
