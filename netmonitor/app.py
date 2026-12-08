"""Programmstart: Einzelinstanz, Threads, Fenster."""

import ctypes
import hashlib
import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import __version__, appid, config, i18n, net
from .db import Database
from .monitor import Monitor
from .speedtest import SpeedtestRunner
from .icons import brand_icon
from .theme import apply_qt_language, apply_theme
from .ui import MainWindow

# Name je Datenordner: eine Testinstanz mit eigenem Ordner stört die laufende Überwachung nicht.
INSTANCE_NAME = "NetMonitor-" + hashlib.sha256(str(config.DATA_DIR).lower().encode()).hexdigest()[:12]


class IsoFormatter(logging.Formatter):
    """Zeitstempel nach ISO 8601 mit Zeitzonenversatz."""

    def formatTime(self, record, datefmt=None):
        return datetime.fromtimestamp(record.created).astimezone().isoformat(timespec="milliseconds")


def setup_logging():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(config.LOG_PATH, maxBytes=500_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(IsoFormatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    sys.excepthook = lambda *info: logging.error("Unbehandelter Fehler", exc_info=info)


def load_settings() -> config.Settings:
    """Einstellungen laden und anwenden; beim ersten Start das Gateway erkennen."""
    settings = config.Settings()
    i18n.set_language(settings.get("language"))
    if settings.first_run:
        gateway = net.default_gateway()
        if gateway:
            settings.set("router_ip", gateway)
    config.apply(settings.data())
    return settings


def send_to_running_instance(message: bytes) -> bool:
    probe = QLocalSocket()
    probe.connectToServer(INSTANCE_NAME)
    if not probe.waitForConnected(500):
        return False
    probe.write(message)
    probe.waitForBytesWritten(1000)
    probe.disconnectFromServer()
    return True


def main() -> int:
    quitting = "--quit" in sys.argv  # Installer/Deinstaller: laufende Überwachung sauber beenden
    if not quitting:
        setup_logging()
    # Eigene Taskleisten-Kennung, sonst gruppiert Windows das Fenster unter "Python".
    appid.use()
    app = QApplication(sys.argv)
    app.setApplicationName("NetMonitor")
    app.setWindowIcon(brand_icon())  # bis das Hauptfenster den Status anzeigt
    apply_theme(app)
    app.setQuitOnLastWindowClosed(False)

    if send_to_running_instance(b"quit" if quitting else b"show"):
        return 0  # läuft schon
    if quitting:
        return 0
    QLocalServer.removeServer(INSTANCE_NAME)
    server = QLocalServer()
    server.listen(INSTANCE_NAME)
    # Daran erkennen Installer und Deinstaller, dass NetMonitor läuft (bis zum Prozessende gehalten).
    ctypes.windll.kernel32.CreateMutexW(None, False, "NetMonitor.Running")

    appid.register()  # "NetMonitor" mit Logo im Kopf der Windows-Benachrichtigungen
    settings = load_settings()
    apply_qt_language(app, i18n.language())
    db = Database()
    monitor = Monitor(db, settings)
    speedtest = SpeedtestRunner(db, settings, monitor)
    window = MainWindow(db, settings, monitor, speedtest)

    def second_start():
        client = server.nextPendingConnection()
        if client.bytesAvailable() == 0:
            client.waitForReadyRead(1000)
        if bytes(client.readAll()) == b"quit":
            window.quit()
        else:
            window.show_window()
        client.deleteLater()

    server.newConnection.connect(second_start)
    # Abmelden/Herunterfahren darf nicht am "in den Tray minimieren" hängen bleiben.
    app.commitDataRequest.connect(lambda _: setattr(window, "quitting", True))

    monitor.start()
    speedtest.start()
    logging.info("NetMonitor %s gestartet", __version__)
    if "--minimized" not in sys.argv:
        window.show()
        window.refresh()
        QTimer.singleShot(800, window.ask_consent)

    code = app.exec()

    speedtest.stop()
    monitor.stop()
    monitor.join(timeout=8)
    speedtest.join(timeout=5)
    if not monitor.is_alive() and not speedtest.is_alive():
        db.close()
    logging.info("NetMonitor beendet")
    return code
