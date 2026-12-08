"""Update-Prüfung, Update-Fenster, Release-Notes und Installation (Oberfläche).

Der Zustand liegt im UpdateController und überlebt den Neuaufbau der Oberfläche beim
Sprachwechsel; alle Texte werden erst beim Anzeigen übersetzt.
"""

import logging
import queue
import threading
import time
import webbrowser

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout,
)

from . import __version__, icons, theme, updater
from .dialogs import ReleaseNotesDialog
from .i18n import tr

UPDATE_STATES = ("available", "rebuilt")
FIRST_CHECK_MS = 5000          # kurz nach dem Start
CHECK_INTERVAL_S = 6 * 3600    # danach regelmäßig
RETRY_S = 5 * 60               # nach einem Fehlschlag, etwa wenn die Leitung gerade weg ist
TICK_MS = 60 * 1000


class UpdateController(QObject):
    changed = Signal()
    found = Signal()  # ein Update soll jetzt angeboten werden

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.release = None
        self.rebuilt = False
        self.checked = False   # gab es schon eine erfolgreiche Prüfung?
        self.failed = False
        self.busy = None       # None | "check" | "install"
        self.dismissed = False  # "Später erinnern": bis zur nächsten Prüfung
        self.progress = 0.0
        self.step = None       # None | "downloading" | "installing" | "failed"
        self.error = ""
        self.next_check = 0.0  # Uhrzeit, damit auch Standby-Zeiten mitzählen
        self._results = queue.SimpleQueue()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)
        self._schedule = QTimer(self)
        self._schedule.timeout.connect(self.tick)

    # --- Zustand ------------------------------------------------------------
    def state(self) -> str:
        return updater.state(self.release, self.rebuilt, self.settings.get("skipped_version"),
                             self.settings.get("skipped_build"))

    @property
    def available(self) -> bool:
        return self.state() in UPDATE_STATES

    @property
    def pending(self) -> bool:
        return self.available and not self.dismissed

    @property
    def has_skipped(self) -> bool:
        return bool(self.settings.get("skipped_version"))

    def title(self) -> str:
        if not self.available:
            return ""
        text = (tr("Version {version} ist verfügbar") if self.state() == "available"
                else tr("Aktualisierter Build von Version {version} ist verfügbar"))
        return text.format(version=self.release.version)

    def status_text(self) -> str:
        if self.busy == "check":
            return tr("Suche nach Updates …")
        if self.failed:
            return tr("Installiert: {current} · GitHub: Prüfung fehlgeschlagen, bitte später erneut "
                      "versuchen").format(current=__version__)
        if not self.checked:
            return tr("Installiert: {current} · GitHub: noch nicht geprüft").format(current=__version__)
        text = {
            "none": tr("Installiert: {current} · GitHub: noch kein Release"),
            "current": tr("Installiert: {current} · GitHub: {latest} (aktuell)"),
            "available": tr("Installiert: {current} · GitHub: {latest} verfügbar!"),
            "rebuilt": tr("Installiert: {current} · GitHub: {latest} (aktualisierter Build verfügbar!)"),
            "skipped": tr("Installiert: {current} · GitHub: {latest} (übersprungen)"),
        }[self.state()]
        return text.format(current=__version__, latest=self.release.version if self.release else "")

    def progress_text(self) -> str:
        if self.step == "downloading":
            return tr("Update wird heruntergeladen …")
        if self.step == "installing":
            return tr("Installer gestartet. Die App wird beendet und danach neu gestartet.")
        if self.step == "failed":
            return tr("Installation nicht möglich: {error}").format(error=self.error)
        return ""

    # --- Zeitplan -----------------------------------------------------------
    def start_schedule(self):
        QTimer.singleShot(FIRST_CHECK_MS, self, lambda: self.check(manual=False))
        self.next_check = time.time() + CHECK_INTERVAL_S
        self._schedule.start(TICK_MS)

    def stop_schedule(self):
        self._schedule.stop()

    def tick(self):
        if time.time() >= self.next_check:
            self.check(manual=False)

    # --- Aktionen -----------------------------------------------------------
    def check(self, manual: bool = True):
        """manual=False: Hintergrundprüfung beim Start und alle sechs Stunden."""
        if self.busy or not (manual or self.settings.get("update_check")):
            return
        self._start("check", lambda: updater.check())

    def install(self):
        if self.release is None or self.busy:
            return
        # Portabel (oder Release ohne Installer): das Herunterladen übernimmt der Browser.
        if not (updater.is_installed() and self.release.installable):
            self.view()
            return
        release = self.release
        self.progress, self.step, self.dismissed = 0.0, "downloading", False
        self._start("install", lambda: updater.install(
            release, lambda percent: self._results.put(("progress", percent))))
        self.found.emit()  # Fortschritt zeigen, auch wenn aus den Einstellungen gestartet

    def view(self):
        webbrowser.open(self.release.page_url if self.release else updater.RELEASES_URL)

    def later(self):
        self.dismissed = True
        self.changed.emit()

    def skip(self):
        """Genau diese Version mit diesem Build nicht mehr anbieten; neu hochgeladene gelten wieder."""
        if self.release is None or self.busy:
            return
        self.settings.update({"skipped_version": self.release.version, "skipped_build": self.release.build})
        self.changed.emit()

    def reset_skipped(self):
        self.settings.update({"skipped_version": "", "skipped_build": ""})
        self.dismissed = False
        self.changed.emit()
        if self.available:
            self.found.emit()

    def load_notes(self) -> str:
        """Vollständige Release-Notes, frisch von GitHub (läuft in einem Hintergrund-Thread).

        Ist GitHub nicht erreichbar, gilt der Stand der letzten Prüfung.
        """
        cached = self.release.notes if self.release else ""
        try:
            release = updater.fetch(self.release.tag if self.release else None)
        except Exception as error:  # Netzfehler dürfen die App nie stören
            logging.warning("Release-Notes: %s", error)
            return cached or tr("Die Release-Notes konnten nicht geladen werden.")
        return (release.notes if release else "") or tr("Keine Release-Notes.")

    def show_notes(self, parent):
        dialog = ReleaseNotesDialog(parent, self.load_notes, can_install=self.available and not self.busy)
        dialog.exec()
        if dialog.install_wanted:
            self.install()

    # --- Hintergrundarbeit ----------------------------------------------------
    def _start(self, kind: str, job):
        self.busy = kind

        def work():
            try:
                self._results.put((kind, job()))
            except Exception as error:  # Netzfehler dürfen die App nie stören
                self._results.put((kind + "_failed", error))

        threading.Thread(target=work, daemon=True, name=f"update-{kind}").start()
        self._timer.start(150)
        self.changed.emit()

    def poll(self):
        while True:
            try:
                kind, value = self._results.get_nowait()
            except queue.Empty:
                return
            if kind == "progress":
                self.progress = value
            else:
                self.busy = None
                self._timer.stop()
                self._finish(kind, value)
            self.changed.emit()
            if self.pending and kind in ("check", "install_failed"):
                self.found.emit()

    def _finish(self, kind: str, value):
        if kind == "check":
            self.release, self.rebuilt = value
            self.checked, self.failed, self.dismissed, self.step = True, False, False, None
            self.next_check = time.time() + CHECK_INTERVAL_S
        elif kind == "check_failed":
            logging.warning("Update-Prüfung: %s", value)
            self.failed = True
            self.next_check = time.time() + RETRY_S
        elif kind == "install":
            self.step = "installing"
        else:  # install_failed; auch eine abgelehnte Rückfrage von Windows landet hier
            logging.warning("Update-Installation: %s", value)
            self.step, self.error, self.dismissed = "failed", str(value), False


class UpdateDialog(QDialog):
    """Eigenes Fenster für ein gefundenes Update; Schließen heißt "Später erinnern"."""

    def __init__(self, controller: UpdateController, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr("NetMonitor-Update"))
        brand = icons.brand_icon()
        self.setWindowIcon(brand)
        theme.dark_title_bar(self)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(560, screen.width()), min(460, screen.height()))
        self.resize(min(660, screen.width() - 40), min(620, screen.height() - 60))

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(16)
        logo = QLabel()
        logo.setFixedSize(48, 48)
        logo.setPixmap(brand.pixmap(48, 48))
        head.addWidget(logo, 0, Qt.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(6)
        self.title = QLabel("", objectName="heading")
        self.title.setWordWrap(True)
        self.versions = QLabel("", objectName="muted")
        self.versions.setWordWrap(True)
        column.addWidget(self.title)
        column.addWidget(self.versions)
        head.addLayout(column, 1)
        root.addLayout(head)

        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self._notes_shown = None
        root.addWidget(self.notes, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        root.addWidget(self.progress)
        self.text = QLabel("", objectName="body")
        self.text.setWordWrap(True)
        root.addWidget(self.text)

        skip = QVBoxLayout()
        skip.setSpacing(4)
        self.skip_button = QPushButton(tr("Dieses Update überspringen"), objectName="link")
        self.skip_button.setCursor(Qt.PointingHandCursor)
        self.skip_button.setAutoDefault(False)
        self.skip_button.clicked.connect(controller.skip)
        hint = QLabel(tr("Hinweis: Das Überspringen von Updates erfolgt auf eigene Gefahr – wichtige "
                         "Fehlerbehebungen oder Stabilitätsverbesserungen fehlen dadurch möglicherweise."),
                      objectName="muted")
        hint.setWordWrap(True)
        skip.addWidget(self.skip_button, 0, Qt.AlignLeft)
        skip.addWidget(hint)
        root.addLayout(skip)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch()
        self.later_button = QPushButton(tr("Später erinnern"))
        self.view_button = QPushButton(tr("Auf GitHub ansehen"))
        self.install_button = QPushButton(tr("Jetzt installieren"), objectName="primary")
        self.later_button.clicked.connect(self.reject)
        self.view_button.clicked.connect(controller.view)
        self.install_button.clicked.connect(controller.install)
        for button in (self.later_button, self.view_button, self.install_button):
            button.setMinimumWidth(140)
            button.setAutoDefault(False)
            buttons.addWidget(button)
        # Das Fenster kommt ungefragt: Eingabetaste darf nichts installieren. Der Fokus liegt auch nicht
        # im Text, sonst springen die Release-Notes zum ersten Link.
        self.later_button.setDefault(True)
        self.later_button.setFocus()
        root.addLayout(buttons)

        controller.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        controller = self.controller
        if not controller.pending:
            self.hide()
            return
        self.title.setText(controller.title())
        self.versions.setText(controller.status_text())
        notes = controller.release.notes or tr("Keine Release-Notes.")
        if notes != self._notes_shown:  # sonst springt die Leseposition bei jeder Änderung
            self._notes_shown = notes
            self.notes.setMarkdown(notes)
        self.progress.setVisible(controller.step == "downloading")
        self.progress.setValue(round(controller.progress))
        self.text.setText(controller.progress_text())
        self.text.setVisible(bool(self.text.text()))
        idle = not controller.busy and controller.step != "installing"
        self.install_button.setEnabled(idle)
        self.skip_button.setEnabled(idle)

    def reject(self):
        """Schaltfläche, Escape und Fensterkreuz: bis zur nächsten Prüfung zurückstellen."""
        super().reject()
        self.controller.later()
