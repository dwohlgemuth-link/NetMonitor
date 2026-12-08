"""Erzeugt die Bildschirmfotos und PDF-Seitenbilder unter docs/images aus erfundenen Beispieldaten.

    .venv\\Scripts\\python scripts\\make_previews.py [zielordner]

Es werden weder echte Messdaten gelesen noch eigene Einstellungen geändert.
"""

import math
import os
import queue
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = tempfile.mkdtemp(prefix="netmonitor-preview-")
os.environ["NETMONITOR_DATA"] = DATA

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from netmonitor import (  # noqa: E402
    __version__, autostart, config, contract, i18n, pdf_report, theme, ui, update_ui, updater,
)
from netmonitor.db import Database  # noqa: E402
from netmonitor.detector import Probe  # noqa: E402
from netmonitor.export_ui import ExportDialog  # noqa: E402
from netmonitor.i18n import tr  # noqa: E402


def sample_settings(language: str) -> dict:
    return {
        "language": language, "router_ip": "192.168.1.1", "provider": "Example Cable",
        "tariff": "Cable 500", "access_type": "DOCSIS 3.1",
        "contract": {"down": {"max": 500, "normal": 400, "min": 300},
                     "up": {"max": 50, "normal": 40, "min": 15}},
        "ookla_consent": True, "mode": "direct",
        "speedtest_schedule": {"mode": "fixed", "minutes": 60, "min": 30, "max": 60},
    }


def probes(rng, lost_wan=0) -> dict:
    def ping(base, spread, lost=0):
        rtts = tuple(max(1, base + rng.random() * spread) for _ in range(3 - lost))
        return Probe(3, len(rtts), sum(rtts) / len(rtts) if rtts else None, rtts=rtts)

    return {"router": ping(1, 1.5), "wan": ping(12, 6, lost_wan), "wan2": ping(17, 7, lost_wan),
            "dns": Probe(1, 1, None, dns_ms=7 + rng.random() * 4)}


SPEEDTESTS = ((3, 468, 44), (2, 372, 43), (1, 491, 46), (0.05, 487, 45))  # Stunden zurück, Down, Up
HOURS = 4


def fill(db, now: float):
    rng = random.Random(7)
    outages = (range(-9600, -9570), range(-2100, -2076))
    losses = {-12000, -11997, -6300, -1500, -1497, -900, -420, -417}
    loaded = [range(round(-hours * 3600), round(-hours * 3600) + 30) for hours, _, _ in SPEEDTESTS]
    for offset in range(-HOURS * 3600, 0, 3):
        lost = 3 if any(offset in o for o in outages) else 1 if offset in losses else 0
        values = probes(rng, lost)
        if -1300 < offset < -1240:
            values["wan"] = Probe(3, 3, 115 + 20 * math.sin(offset), rtts=(120, 118, 125))
        under_load = any(offset in span for span in loaded)
        if under_load:
            values["wan"] = Probe(3, 3, 38 + rng.random() * 9, rtts=(37, 41, 44))
        db.add_samples(now + offset, values, under_load, "direct")
    for start, end in ((-9600, -9570), (-2100, -2076)):
        db.close_incident(db.open_incident("wan", now + start, "direct"), now + end)
    for start in (-12000, -6300, -1500, -900, -420):
        db.add_micro(now + start, now + start + 6, "direct", "both")
    db.add_events([
        (now - 2100, "down", tr("Beide externen Ziele ohne Antwort")),
        (now - 2076, "ok", tr("Externe Ziele wieder erreichbar") + tr(" (nach {duration})").format(duration="24 s")),
        (now - 1300, "warn", tr("Erhöhte Latenz {where}: {value}").format(where=tr("WAN"), value="118 ms")),
        (now - 1240, "ok", tr("Latenz wieder normal: {value}").format(value="14 ms")),
    ], "direct")
    for hours, down, up in SPEEDTESTS:
        db.add_speedtest(dict(
            ts=now - hours * 3600, mode="direct", ok=1, down_mbps=down, up_mbps=up, ping_ms=12.0, jitter_ms=1.3,
            down_loaded_ms=38.0, up_loaded_ms=24.0, trigger="automatisch", medium="LAN",
            status=contract.evaluate(down, up, config.CONTRACT, "direct", "LAN")))


class FakeMonitor:
    reset_generation = 0

    def __init__(self):
        self.notifications = queue.SimpleQueue()

    def snapshot(self):
        return {"ts": time.time(), "probes": probes(random.Random(3)), "category": None, "confirmed": None,
                "loss": None}


class FakeSpeedtest:
    version = 1
    running = False

    def __init__(self):
        self.next_due = time.time() + 1834

    def paused(self):
        return False


def settle(app):
    for _ in range(6):
        app.processEvents()


class _Pages(pdf_report._Document):
    """Zeichnet den PDF-Bericht statt in eine Datei in Bilder, eines je Seite."""

    SCALE = 0.2  # Pixel je Zehntelpunkt

    def __init__(self, path, title):
        self.title, self.page, self.landscape, self.y = title, 1, False, pdf_report.TOP
        self.images, self.p, self.writer = [], QPainter(), self
        self._open()

    def _open(self):
        image = QImage(round(self.page_width * self.SCALE), round(self.page_height * self.SCALE),
                       QImage.Format_RGB32)
        image.fill(QColor("white"))
        self.images.append(image)
        self.p.begin(image)
        self.p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.p.scale(self.SCALE, self.SCALE)

    def setPageOrientation(self, orientation):
        pass  # die Größe ergibt sich aus self.landscape

    def newPage(self):
        self.p.end()
        self._open()

    def close(self):
        self.footer()
        self.p.end()


def report_pages(db, now: float) -> list:
    created = []

    def document(path, title):
        created.append(_Pages(path, title))
        return created[-1]

    original, pdf_report._Document = pdf_report._Document, document
    try:
        pdf_report.render(pdf_report.collect(db, now - HOURS * 3600, now, now=now), "")
    finally:
        pdf_report._Document = original
    return created[0].images


def main(target: Path):
    target.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    theme.apply_theme(app)
    autostart.is_enabled = lambda: False
    config.DATA_DIR = Path(r"C:\Users\you\AppData\Local\NetMonitor")
    update_ui.UpdateController.check = lambda self, manual=True: None
    current = updater.Release(f"v{__version__}", __version__, "", updater.RELEASES_URL, None, None)

    for language, suffix in (("en", ""), ("de", ".de")):
        settings = config.Settings(Path(DATA) / f"settings-{language}.json")
        settings.update(sample_settings(language))
        i18n.set_language(language)
        config.apply(settings.data())
        db = Database(Path(DATA) / f"preview-{language}.db")
        fill(db, time.time())
        window = ui.MainWindow(db, settings, FakeMonitor(), FakeSpeedtest())
        window.timer.stop()
        window.updates.release, window.updates.checked = current, True
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.setMaximumSize(4000, 4000)
        window.resize(1280, 980)
        window.show()
        window.tray.hide()
        settle(app)
        window._last_graph = window._last_tables = 0
        window.refresh()
        settle(app)
        # Maus über der jüngsten Speedtest-Marke: der Tooltip zeigt deren Messwerte
        graph = window.graph
        begin, end = graph.window()
        mark = max(graph.tests, key=lambda t: t["ts"])
        graph._hover_x = graph.LEFT + (mark["ts"] - begin) / (end - begin) * (graph.width() - graph.LEFT - graph.RIGHT)
        graph.update()
        settle(app)
        window.grab().save(str(target / f"dashboard{suffix}.png"))
        graph._hover_x = None

        dialog = ExportDialog(window, db)
        dialog.setAttribute(Qt.WA_DontShowOnScreen)
        dialog.show()
        settle(app)
        dialog.grab().save(str(target / f"export{suffix}.png"))
        dialog.hide()

        pages = report_pages(db, time.time())
        pages[0].save(str(target / f"report{suffix}.png"))
        next(p for p in pages if p.width() > p.height()).save(str(target / f"report-chart{suffix}.png"))

        window.open_settings()
        view = window.settings_view
        page = view.findChild(QScrollArea).widget()
        window.resize(1000, page.sizeHint().height() + 70)
        settle(app)
        window.grab().save(str(target / f"settings{suffix}.png"))
        window.resize(760, 560)
        settle(app)
        if len(sys.argv) > 2:  # zusätzliche Prüfaufnahmen kleiner Fenster
            window.grab().save(str(target / f"settings-small{suffix}.png"))
            window.close_settings()
            window.resize(900, 720)
            window._last_graph = window._last_tables = 0
            window.refresh()
            settle(app)
            window.grab().save(str(target / f"dashboard-small{suffix}.png"))
            notes = "## NetMonitor 9.0.0\n\n- First example change\n- Second example change\n" * 3
            window.updates.release = updater.Release("v9.0.0", "9.0.0", notes, updater.RELEASES_URL, None, None)
            popup = update_ui.UpdateDialog(window.updates, window)
            popup.setAttribute(Qt.WA_DontShowOnScreen)
            popup.show()
            settle(app)
            popup.grab().save(str(target / f"update-popup{suffix}.png"))
            popup.hide()
            window.open_settings()
            window.updates.skip()
            window.updates.changed.emit()
            window.settings_view.findChild(QScrollArea).verticalScrollBar().setValue(100000)
            settle(app)
            window.grab().save(str(target / f"updates-small{suffix}.png"))
            window.close_settings()
        window.quitting = True
        window.hide()
        db.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "images")
