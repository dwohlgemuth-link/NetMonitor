"""Erzeugt die Bildschirmfotos unter docs/images aus erfundenen Beispieldaten.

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
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from netmonitor import __version__, autostart, config, contract, i18n, theme, ui, update_ui, updater  # noqa: E402
from netmonitor.db import Database  # noqa: E402
from netmonitor.detector import Probe  # noqa: E402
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


def fill(db, now: float):
    rng = random.Random(7)
    outage = range(-2100, -2076)
    losses = {-1500, -1497, -900, -420, -417}
    for offset in range(-3600, 0, 3):
        lost = 3 if offset in outage else 1 if offset in losses else 0
        values = probes(rng, lost)
        if -1300 < offset < -1240:
            values["wan"] = Probe(3, 3, 115 + 20 * math.sin(offset), rtts=(120, 118, 125))
        db.add_samples(now + offset, values, False, "direct")
    incident = db.open_incident("wan", now - 2100, "direct")
    db.close_incident(incident, now - 2076)
    for start in (-1500, -900, -420):
        db.add_micro(now + start, now + start + 6, "direct", "both")
    db.add_events([
        (now - 2100, "down", tr("Beide externen Ziele ohne Antwort")),
        (now - 2076, "ok", tr("Externe Ziele wieder erreichbar") + tr(" (nach {duration})").format(duration="24 s")),
        (now - 1300, "warn", tr("Erhöhte Latenz {where}: {value}").format(where=tr("WAN"), value="118 ms")),
        (now - 1240, "ok", tr("Latenz wieder normal: {value}").format(value="14 ms")),
    ], "direct")
    for hours, down, up in ((3, 468, 44), (2, 372, 43), (1, 491, 46), (0.05, 487, 45)):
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
        window.grab().save(str(target / f"dashboard{suffix}.png"))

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
