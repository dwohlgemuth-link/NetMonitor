"""Erzeugt App-Icon, Installer-Grafiken und GitHub-Banner aus dem gezeichneten Markenzeichen.

    .venv\\Scripts\\python scripts\\make_art.py

Die Ergebnisse liegen im Repository und müssen nur nach Änderungen am Zeichen neu erzeugt werden:
netmonitor/assets/app.ico und app.png, installer/wizard-*.bmp und docs/images/banner.png.
Aufbau und Maße folgen installer/make-art.ps1 aus Sonos Windows Bridge.
"""

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QBrush, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
    QRadialGradient,
)

from netmonitor.icons import draw_brand  # noqa: E402

ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
DPI_STEPS = (100, 125, 150, 175, 200)


def brand_image(size: int) -> QImage:
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    draw_brand(painter, QRectF(0, 0, size, size), small=size <= 24)
    painter.end()
    return image


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def dib_bytes(image: QImage) -> bytes:
    """Unkomprimierter 32-Bit-Eintrag: Zeilen von unten nach oben, danach eine leere Maske."""
    image = image.convertToFormat(QImage.Format_ARGB32)
    size, stride = image.width(), image.bytesPerLine()
    pixels = bytes(image.constBits())
    rows = b"".join(pixels[y * stride:y * stride + size * 4] for y in reversed(range(size)))
    mask = bytes((size + 31) // 32 * 4 * size)
    return struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(rows) + len(mask), 0, 0, 0, 0) + rows + mask


def write_ico(target: Path):
    # Jede Größe wird neu gezeichnet. Wie üblich nur 256 px als PNG, alle kleineren unkomprimiert,
    # damit Explorer, Installer und Dialoge sie überall lesen.
    images = [(png_bytes if size == 256 else dib_bytes)(brand_image(size)) for size in ICO_SIZES]
    offset = 6 + 16 * len(images)
    entries = b""
    for size, image in zip(ICO_SIZES, images):
        side = 0 if size == 256 else size
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    target.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + entries + b"".join(images))


def color(hex_color: str, alpha: int = 255) -> QColor:
    result = QColor(hex_color)
    result.setAlpha(alpha)
    return result


def render(width: int, height: int, scale: float, samples: int, paint) -> QImage:
    """In logischen Einheiten auf einer überabgetasteten Fläche zeichnen und verkleinern."""
    w, h = int(width * scale), int(height * scale)
    image = QImage(w * samples, h * samples, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.white)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    painter.scale(w * samples / width, h * samples / height)
    paint(painter)
    painter.end()
    return image.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB888)


def glow(painter, x, y, radius, hex_color, alpha):
    light = QRadialGradient(QPointF(x, y), radius)
    light.setColorAt(0, color(hex_color, alpha))
    light.setColorAt(1, color(hex_color, 0))
    painter.fillRect(QRectF(x - radius, y - radius, 2 * radius, 2 * radius), QBrush(light))


def background(painter, width, height):
    """Dunkler Grund mit schrägem Verlauf und zwei weichen Lichtern."""
    fill = QLinearGradient(0, 0, width * 0.35, height)
    fill.setColorAt(0, color("#1e2024"))
    fill.setColorAt(1, color("#101114"))
    painter.fillRect(QRectF(0, 0, width, height), QBrush(fill))
    size = max(width, height)
    glow(painter, width * 0.10, height * 0.12, size * 0.55, "#5b86b8", 40)
    glow(painter, width * 0.96, height * 0.94, size * 0.55, "#2d6cdf", 28)


def icon_card(painter, x, y, size, icon_size, radius, line):
    """Karte mit feiner Lichtkante und dem freistehenden Zeichen in der Mitte."""
    glow(painter, x + size / 2, y + size / 2, size * 0.85, "#6c9ad0", 40)
    rect = QRectF(x, y, size, size)
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    fill = QLinearGradient(rect.topLeft(), QPointF(x + size * 0.58, y + size))
    fill.setColorAt(0, color("#2b2e33"))
    fill.setColorAt(1, color("#1a1b1f"))
    painter.fillPath(path, QBrush(fill))
    edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    edge.setColorAt(0, color("#ffffff", 80))
    edge.setColorAt(1, color("#ffffff", 22))
    painter.setPen(QPen(QBrush(edge), line))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(path)
    at = (size - icon_size) / 2
    draw_brand(painter, QRectF(x + at, y + at, icon_size, icon_size))


def text(painter, content, pixels, ink, rect, align=Qt.AlignLeft, bold=False):
    font = QFont("Segoe UI")
    font.setPixelSize(pixels)
    font.setWeight(QFont.DemiBold if bold else QFont.Normal)
    font.setHintingPreference(QFont.PreferNoHinting)
    painter.setFont(font)
    painter.setPen(ink)
    painter.drawText(rect, align | Qt.AlignVCenter | Qt.TextDontClip, content)


def wizard_large(painter):
    """Seitenbild der Willkommens- und Abschlussseite."""
    background(painter, 164, 314)
    icon_card(painter, 32, 62, 100, 64, 20, 0.8)
    text(painter, "NetMonitor", 17, color("#ffffff", 240), QRectF(0, 206, 164, 26), Qt.AlignHCenter, True)


def wizard_small(painter):
    """Kopfbild oben rechts: dunkle Kachel mit dem Zeichen auf weißem Grund."""
    painter.fillRect(QRectF(0, 0, 55, 55), Qt.white)
    path = QPainterPath()
    path.addRoundedRect(QRectF(1.5, 1.5, 52, 52), 11, 11)
    painter.fillPath(path, color("#222529"))
    draw_brand(painter, QRectF(9.5, 9.5, 36, 36))


def banner(painter):
    background(painter, 1280, 640)
    icon_card(painter, 104, 170, 300, 176, 44, 1)
    left = 488
    text(painter, "NetMonitor", 66, color("#ffffff"), QRectF(left, 150, 740, 90), bold=True)
    text(painter, "Internet Outage & Speed Monitoring", 29, color("#ffffff", 200), QRectF(left, 254, 740, 40))
    text(painter, "with Evidence for Your Provider", 29, color("#ffffff", 200), QRectF(left, 294, 740, 40))
    pills = ("24/7 Ping & DNS Checks", "Ookla Speed Tests", "BNetzA Contract Rating", "CSV & Support Report")
    for index, label in enumerate(pills):
        x = left + (index % 2) * 316
        y = 376 + (index // 2) * 62
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, y, 300, 48), 24, 24)
        painter.fillPath(path, color("#ffffff", 16))
        painter.setPen(QPen(color("#ffffff", 42), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color("#7fb0e6"))
        painter.drawEllipse(QRectF(x + 22, y + 21, 6, 6))
        text(painter, label, 20, color("#ffffff", 228), QRectF(x + 40, y - 1, 256, 48))


def main():
    app = QGuiApplication.instance() or QGuiApplication([])
    write_ico(ROOT / "netmonitor" / "assets" / "app.ico")
    brand_image(256).save(str(ROOT / "netmonitor" / "assets" / "app.png"))  # Logo der Benachrichtigungen
    for step in DPI_STEPS:
        suffix = "" if step == 100 else f"-{step}"
        for name, width, height, paint in (("large", 164, 314, wizard_large), ("small", 55, 55, wizard_small)):
            render(width, height, step / 100, 4, paint).save(str(ROOT / "installer" / f"wizard-{name}{suffix}.bmp"))
    render(1280, 640, 1, 2, banner).save(str(ROOT / "docs" / "images" / "banner.png"))
    print("App-Icon, Installer-Grafiken und Banner geschrieben.")
    del app


if __name__ == "__main__":
    main()
