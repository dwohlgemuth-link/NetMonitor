"""Oberfläche und System-Tray."""

import queue
import time
from datetime import datetime

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
    QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QSystemTrayIcon, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget,
)

from . import autostart, config, contract, i18n, icons, report, theme
from .detector import CATEGORIES, cause
from .dialogs import Dialog
from .graph import PingGraph
from .grouping import group_incidents
from .i18n import N_, tr
from .icons import AMBER, GOOD, NEUTRAL, RED, STATE_COLORS, Badge
from .report import fmt_duration, fmt_number, fmt_time
from .settings_view import SettingsView
from .update_ui import UpdateController, UpdateDialog

EVENT_STYLE = {"down": ("error", RED), "warn": ("warn", AMBER), "ok": ("ok", GOOD),
               "info": ("ring", NEUTRAL)}
SPEED_STYLE = {contract.OK: ("ok", GOOD), contract.BELOW_NORMAL: ("warn", AMBER),
               contract.BELOW_MIN: ("error", RED), contract.NOT_RATED: ("ring", NEUTRAL)}
SHORT_TIME = N_("%d.%m. %H:%M:%S")
SPEED_LABEL = N_("Speedtest jetzt")
COMPACT_BELOW = 940  # Fensterhöhe, unter der Abstände und Schriftgrößen enger werden


def overall_state(snapshot) -> str:
    if snapshot is None or time.time() - snapshot["ts"] > config.GAP_SECONDS:
        return "idle"
    if snapshot.get("confirmed") in ("local", "wan", "dns"):
        return "down"
    if snapshot["category"] or snapshot.get("loss") or any(
            p.status != "ok" or p.loss_pct for p in snapshot["probes"].values()):
        return "warn"
    return "ok"


def state_text(snapshot, state: str) -> str:
    """Ein Totalausfall wird erst benannt, wenn er bestätigt ist."""
    if state == "idle":
        return tr("Warte auf Messwerte")
    confirmed, category = snapshot.get("confirmed"), snapshot["category"]
    if category and not CATEGORIES[category][1]:
        confirmed = confirmed or category
    found = confirmed or snapshot.get("loss")
    if found:
        return cause(found)
    return tr("Keine Auffälligkeiten") if state == "ok" else tr("Paketverlust oder erhöhte Latenz")


def speed_label() -> str:
    return " " + tr(SPEED_LABEL)  # Leerzeichen: Abstand zum Symbol


def report_label() -> str:
    if config.PROVIDER:
        return tr("{provider}-Support-Bericht kopieren").format(provider=config.PROVIDER)
    return tr("Support-Bericht kopieren")


def group(*widgets) -> QWidget:
    """Zusammengehörige Bedienelemente, die gemeinsam umbrechen."""
    box = QWidget()
    box.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    for widget in widgets:
        layout.addWidget(widget)
    return box


def card(title: str):
    frame = QFrame(objectName="card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 14, 18, 14)
    layout.setSpacing(4)
    heading = QLabel(title, objectName="muted")
    value = QLabel("–", objectName="value")
    detail = QLabel("", objectName="muted")
    detail.setWordWrap(True)
    detail.setAlignment(Qt.AlignTop | Qt.AlignLeft)
    layout.addWidget(heading)
    layout.addWidget(value)
    layout.addWidget(detail)
    layout.addStretch()
    return frame, value, detail


class MainWindow(QMainWindow):
    def __init__(self, db, settings, monitor, speedtest):
        super().__init__()
        self.db, self.settings = db, settings
        self.monitor, self.speedtest = monitor, speedtest
        self.quitting = False
        self.range_seconds = 3600
        self.icons = {state: icons.app_icon(state) for state in STATE_COLORS}
        self._tray_state = None
        self._last_graph = 0.0
        self._last_tables = 0.0
        self._seen_speedtest = -1
        self._seen_reset = monitor.reset_generation
        self._signatures = {}
        self._loss_cache = {}
        self.updates = UpdateController(settings, self)
        self.updates.found.connect(self._offer_update)
        self.update_popup = None
        self._announced_update = None
        self.settings_view = None

        self.setWindowTitle("NetMonitor")
        self.brand = icons.brand_icon()  # für allgemeine Hinweise; Fenster und Tray zeigen den Status
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(760, screen.width()), min(480, screen.height()))
        self._compact = False
        self.resize(min(1280, screen.width() - 20), min(980, screen.height() - 40))
        theme.dark_title_bar(self)
        self.graph_timer = QTimer(self)  # bündelt viele Maus-Ereignisse zu einer Abfrage
        self.graph_timer.setSingleShot(True)
        self.graph_timer.setInterval(60)
        self.graph_timer.timeout.connect(self._refresh_graph)
        self._build()
        self._reflow()
        self._build_tray()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.updates.start_schedule()
        self.refresh()

    # --- Aufbau ------------------------------------------------------------
    def _build(self):
        root = QWidget()
        scroll = QScrollArea(objectName="page")
        scroll.setWidgetResizable(True)  # Inhalt füllt das Fenster, erst bei Platzmangel wird gescrollt
        scroll.setWidget(root)
        self.stack = QStackedWidget()  # Hauptansicht und Einstellungen
        self.stack.addWidget(scroll)
        self.settings_view = None
        self.setCentralWidget(self.stack)
        layout = QVBoxLayout(root)
        self.page_layout = layout
        layout.setContentsMargins(22, 12, 22, 12)
        layout.setSpacing(11)

        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(QLabel("NetMonitor", objectName="title"))
        header.addSpacing(8)
        self.status_badge = Badge("status")
        self.status_badge.setFixedHeight(theme.CONTROL_HEIGHT)
        self.status_badge.show_state("ring", NEUTRAL, tr("Starte Messung …"))
        header.addWidget(self.status_badge)
        header.addStretch()
        self.mode_label = QLabel(tr("Verbindungsmodus"), objectName="muted")
        header.addWidget(self.mode_label)
        self.mode_box = theme.combo_box()
        self.mode_box.setMinimumWidth(220)
        for key, label in config.MODES.items():
            self.mode_box.addItem(label, key)
        self.mode_box.setCurrentIndex(self.mode_box.findData(self.settings.get("mode")))
        self.mode_box.currentIndexChanged.connect(
            lambda _: self.settings.set("mode", self.mode_box.currentData()))
        header.addWidget(self.mode_box)
        settings_button = QPushButton(tr("Einstellungen"))
        settings_button.clicked.connect(self.open_settings)
        header.addWidget(settings_button)
        layout.addLayout(header)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.card_grid = grid
        self.cards = []
        self.target_cards = {}
        for column, target in enumerate(config.TARGETS):
            frame, value, detail = card(config.target_label(target))
            self.cards.append((frame, value))
            detail.hide()
            status = Badge()
            status.label.setObjectName("muted")
            frame.layout().insertWidget(2, status)
            self.target_cards[target] = (value, status)
            grid.addWidget(frame, 0, column * 3, 1, 3)
        frame, self.down_value, self.down_detail = card(tr("Gestörte Zeit heute"))
        grid.addWidget(frame, 1, 0, 1, 4)
        frame, self.count_value, self.count_detail = card(tr("Störungsblöcke heute"))
        grid.addWidget(frame, 1, 4, 1, 4)
        frame, self.speed_value, self.speed_detail = card(tr("Letzter Speedtest (Down / Up, Mbit/s)"))
        grid.addWidget(frame, 1, 8, 1, 4)
        for label_ in (self.down_value, self.count_value, self.speed_value):
            self.cards.append((label_.parentWidget(), label_))
        for column in range(12):
            grid.setColumnStretch(column, 1)
        for label in (self.down_detail, self.count_detail, self.speed_detail):
            label.setMinimumHeight(34)  # Platz für zwei Zeilen
        layout.addLayout(grid)

        graph_header = QHBoxLayout()
        graph_header.setSpacing(8)
        graph_header.addWidget(QLabel(tr("Ping-Verlauf"), objectName="section"))
        self.zoom_hint = QLabel(tr("Mausrad zoomt · Ziehen verschiebt · Doppelklick zeigt alles"),
                                objectName="muted")
        graph_header.addSpacing(10)
        graph_header.addWidget(self.zoom_hint)
        graph_header.addStretch()
        self.zoom_reset = QPushButton(tr("Zoom zurücksetzen"))
        self.zoom_reset.hide()
        graph_header.addWidget(self.zoom_reset)
        choice = QButtonGroup(self)
        segments = QHBoxLayout()
        segments.setSpacing(0)
        for side, label, seconds in (("left", tr("30 Minuten"), 1800), ("mid", tr("60 Minuten"), 3600),
                                     ("right", tr("24 Stunden"), 86400)):
            button = QPushButton(label, objectName="segment")
            button.setProperty("side", side)
            button.setCheckable(True)
            button.setChecked(seconds == self.range_seconds)
            button.clicked.connect(lambda _, s=seconds: self.set_range(s))
            choice.addButton(button)
            segments.addWidget(button)
        graph_header.addLayout(segments)
        layout.addLayout(graph_header)
        self.graph = PingGraph()
        self.graph.view_changed.connect(self._view_changed)
        self.zoom_reset.clicked.connect(self.graph.reset_view)
        layout.addWidget(self.graph, 3)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setExpanding(False)
        self.block_table = theme.Table(
            [tr(h) for h in (N_("Beginn"), N_("Ende"), N_("Dauer"), N_("Totalausfall"), N_("Ausfälle"),
                             N_("Verlustintervalle"), N_("Verlust"), N_("Störung"), N_("Modus"))],
            7, numeric=range(2, 7), optional=(8, 4, 1))
        self.event_table = theme.Table([tr("Zeit"), tr("Ereignis"), tr("Modus")], 1)
        self.speed_table = theme.Table(
            [tr(h) for h in (N_("Zeit"), N_("Vertragsbewertung"), N_("Down"), N_("Up"), N_("Idle-Ping"),
                             N_("Jitter"), N_("Ping Last Down"), N_("Ping Last Up"), N_("Modus"))],
            1, numeric=range(2, 8), optional=(8, 5, 6, 7))
        for table in (self.block_table, self.event_table, self.speed_table):
            table.ensurePolished()
            table.setIconSize(icons.icon_size(table.fontMetrics()))
        for table, title in ((self.block_table, tr("Zusammengefasste Störungen")),
                             (self.event_table, tr("Live-Ereignisse (24/7)")),
                             (self.speed_table, "Speedtests")):
            table.setMinimumHeight(96)
            page = QWidget()
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(10, 10, 10, 10)
            page_layout.addWidget(table)
            self.tabs.addTab(page, title)
        layout.addWidget(self.tabs, 4)
        layout.addWidget(self._build_controls())

    def _build_controls(self) -> QFrame:
        panel = QFrame(objectName="card")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(13)
        self.panel_layout = layout

        self.speed_button = QPushButton(speed_label())
        self.speed_button.ensurePolished()
        field = icons.icon_size(self.speed_button.fontMetrics())
        self.speed_button.setIcon(icons.icon("gauge", theme.ACCENT, field))
        self.speed_button.setIconSize(field)
        self.speed_button.clicked.connect(self.run_speedtest)
        self.countdown = Badge("countdown")
        self.countdown.setMinimumWidth(310)
        self.countdown.setFixedHeight(theme.CONTROL_HEIGHT)
        automatic = QLabel(tr("Automatik"), objectName="muted")

        schedule = self.settings.get("speedtest_schedule")
        self.schedule_box = theme.combo_box()
        self.schedule_box.setMinimumWidth(200)
        for key, label in (("off", tr("Aus / Manuell")), ("fixed", tr("Festes Intervall")),
                           ("random", tr("Unregelmäßig (Zufall)"))):
            self.schedule_box.addItem(label, key)
        self.schedule_box.setCurrentIndex(max(0, self.schedule_box.findData(schedule["mode"])))

        def spin(value):
            box = QSpinBox()
            box.setRange(1, 60)
            box.setSuffix(" min")
            box.setValue(int(value))
            box.setKeyboardTracking(False)  # erst nach Eingabe übernehmen
            box.setFixedWidth(100)
            return box

        self.fixed_label = QLabel(tr("alle"), objectName="muted")
        self.fixed_spin = spin(schedule["minutes"])
        self.from_label = QLabel(tr("von"), objectName="muted")
        self.min_spin = spin(schedule["min"])
        self.to_label = QLabel(tr("bis"), objectName="muted")
        self.max_spin = spin(schedule["max"])
        self.schedule_box.currentIndexChanged.connect(lambda _: self.schedule_changed())
        self.fixed_spin.valueChanged.connect(lambda _: self.schedule_changed())
        self.min_spin.valueChanged.connect(lambda v: self.max_spin.setValue(max(v, self.max_spin.value())))
        self.max_spin.valueChanged.connect(lambda v: self.min_spin.setValue(min(v, self.min_spin.value())))
        self.min_spin.valueChanged.connect(lambda _: self.schedule_changed())
        self.max_spin.valueChanged.connect(lambda _: self.schedule_changed())
        export = QPushButton(tr("CSV-Export"))
        export.setToolTip(tr("Exportiert die gerade sichtbare Tabelle"))
        export.clicked.connect(self.export_csv)
        self.report_button = QPushButton(report_label())
        self.report_button.clicked.connect(self.copy_report)
        self.reset_button = QPushButton(tr("Daten zurücksetzen"), objectName="danger")
        self.reset_button.clicked.connect(self.confirm_reset)
        self.volume_hint = QLabel("", objectName="muted")
        self.volume_hint.setToolTip(tr(
            "Geschätztes Datenvolumen der Speedtest-Automatik. Während eines Tests ist die Leitung "
            "ausgelastet; Latenz und Paketverlust werden dann nicht bewertet."))

        # Jede Zeile hat zwei Gruppen; bei schmalem Fenster rutscht die zweite darunter.
        self.rows = []
        for left, right in (
            (group(self.speed_button, self.countdown),
             group(automatic, self.schedule_box, self.fixed_label, self.fixed_spin, self.from_label,
                   self.min_spin, self.to_label, self.max_spin)),
            (group(export, self.report_button, self.reset_button), group(self.volume_hint)),
        ):
            row = QBoxLayout(QBoxLayout.LeftToRight)
            row.setSpacing(10)
            row.addWidget(left, 0, Qt.AlignLeft | Qt.AlignVCenter)
            row.addStretch()
            row.addWidget(right, 0, Qt.AlignLeft | Qt.AlignVCenter)
            if self.rows:
                layout.addWidget(QFrame(objectName="divider"))
            layout.addLayout(row)
            self.rows.append((row, left, right))
        self._show_schedule_fields()
        return panel

    # --- Anpassung an die Fenstergröße --------------------------------------
    def _reflow(self):
        available = self.width() - 90  # Seitenränder, Kartenrand, Bildlaufleiste
        narrow = any(left.sizeHint().width() + right.sizeHint().width() + 24 > available
                     for _, left, right in self.rows)
        for row, _, _ in self.rows:
            row.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        self.mode_label.setVisible(self.width() >= 880)
        self.zoom_hint.setVisible(self.width() >= 1080)
        compact = self.height() < COMPACT_BELOW
        if compact != self._compact:
            self._compact = compact
            self._apply_density()

    def _apply_density(self):
        compact = self._compact
        self.page_layout.setContentsMargins(*((14, 10, 14, 10) if compact else (22, 12, 22, 12)))
        self.page_layout.setSpacing(8 if compact else 11)
        self.card_grid.setSpacing(8 if compact else 12)
        self.panel_layout.setContentsMargins(*((14, 9, 14, 9) if compact else (16, 14, 16, 14)))
        self.panel_layout.setSpacing(8 if compact else 13)
        for frame, value in self.cards:
            frame.layout().setContentsMargins(*((12, 8, 12, 8) if compact else (18, 14, 18, 14)))
            frame.layout().setSpacing(1 if compact else 4)
            value.setProperty("compact", compact)
            value.style().unpolish(value)
            value.style().polish(value)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def _build_tray(self):
        self.tray = QSystemTrayIcon(self.icons["idle"], self)
        menu = theme.menu()
        for text, slot in ((tr("Öffnen"), self.show_window), (tr(SPEED_LABEL), self.run_speedtest),
                           (tr("Einstellungen"), self.show_settings)):
            action = QAction(text, menu)
            action.triggered.connect(slot)
            menu.addAction(action)
        menu.addSeparator()
        quit_action = QAction(tr("Beenden (Überwachung stoppen)"), menu)
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self.show_window)
        self.tray.show()

    # --- Einstellungen -----------------------------------------------------
    def open_settings(self):
        if self.settings_view is None:
            view = SettingsView(self.settings.data(), self.updates)
            view.saved.connect(self.apply_settings)
            view.cancelled.connect(self.close_settings)
            self.settings_view = view
            self.stack.addWidget(view)
        self.stack.setCurrentWidget(self.settings_view)

    def show_settings(self):
        self.show_window()
        self.open_settings()

    def close_settings(self):
        view, self.settings_view = self.settings_view, None
        if view is not None:
            self.stack.setCurrentIndex(0)
            self.stack.removeWidget(view)
            view.deleteLater()
        self._reflow()

    def apply_settings(self, values: dict, autostart_wanted: bool):
        # Erst die Datei, dann die aktive Konfiguration; der Mess-Thread bemerkt neue Ziele selbst.
        before = self.settings.data()
        try:
            self.settings.update(values)
        except OSError as error:
            self._error(tr("Einstellungen"), tr("Konnte nicht gespeichert werden: {error}").format(error=error))
            return
        i18n.set_language(values["language"])
        theme.apply_qt_language(QApplication.instance(), i18n.language())
        config.apply(self.settings.data())
        if autostart_wanted != autostart.is_enabled():
            self.set_autostart(autostart_wanted)
        if (values["retention_raw_days"], values["retention_event_days"]) != (
                before["retention_raw_days"], before["retention_event_days"]):
            self.db.purge_samples()
        if values["update_check"] and not before["update_check"]:
            self.updates.check(manual=False)
        self.rebuild()

    def rebuild(self):
        """Oberfläche neu aufbauen, damit Sprache, Ziele und Modi überall stimmen."""
        range_seconds, tab = self.range_seconds, self.tabs.currentIndex()
        self.settings_view = None
        old = self.centralWidget()
        self.takeCentralWidget()
        old.deleteLater()
        self._compact = False
        self.range_seconds = range_seconds
        self._build()
        self.tabs.setCurrentIndex(tab)
        self._reflow()
        self.tray.hide()
        self.tray.deleteLater()
        self._build_tray()
        self._tray_state = None
        self._forget_shown_data()
        self.refresh()
        if self.update_popup is not None:  # in der neuen Sprache neu öffnen
            self.update_popup.hide()
            self.update_popup.deleteLater()
            self.update_popup = None
        self._open_pending_update()

    # --- Updates -----------------------------------------------------------
    def _on_screen(self) -> bool:
        return self.isVisible() and not self.isMinimized()

    def _offer_update(self):
        """Popup, wenn das Fenster zu sehen ist; aus dem Infobereich heraus nur ein Windows-Hinweis."""
        if self._on_screen():
            self._open_pending_update()
            return
        release = self.updates.release
        if self._announced_update != (release.version, release.build):
            self._announced_update = (release.version, release.build)
            self.tray.showMessage(
                tr("Update verfügbar"),
                tr("NetMonitor {version} ist da. Klicken für Details.").format(version=release.version),
                self.brand, 8000)

    def _open_pending_update(self):
        if not (self.updates.pending and self._on_screen()):
            return
        if self.update_popup is None:
            self.update_popup = UpdateDialog(self.updates, self)
        popup = self.update_popup
        popup.refresh()
        popup.show()
        popup.raise_()
        popup.activateWindow()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self, self._open_pending_update)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and not self.isMinimized():
            QTimer.singleShot(0, self, self._open_pending_update)

    # --- Aktionen ----------------------------------------------------------
    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._last_graph = self._last_tables = 0
        self.refresh()

    def closeEvent(self, event):
        if self.quitting or not QSystemTrayIcon.isSystemTrayAvailable():
            self.quit()
            event.accept()
            return
        event.ignore()
        self.hide()
        if self.update_popup is not None:
            self.update_popup.hide()  # nicht zurückgestellt: kommt beim nächsten Öffnen wieder
        if not self.settings.get("tray_hint_shown"):
            self.tray.showMessage(
                tr("NetMonitor läuft weiter"),
                tr("Die Überwachung läuft im Hintergrund. Beenden über Rechtsklick auf das Tray-Symbol."),
                self.brand, 6000)
            self.settings.set("tray_hint_shown", True)

    def quit(self):
        self.quitting = True
        self.tray.hide()
        QGuiApplication.quit()

    def ask_consent(self) -> bool:
        """Die Ookla-Bedingungen muss der Nutzer selbst annehmen."""
        if self.settings.get("ookla_consent"):
            return True
        box = Dialog(
            self, tr("Ookla Speedtest einrichten"), "info", icons.BLUE, tr("Ookla Speedtest einrichten"),
            tr("Für Speedtests nutzt NetMonitor die offizielle Ookla Speedtest CLI. Ookla verlangt, dass du "
               "Lizenz, Nutzungsbedingungen und Datenschutzerklärung akzeptierst. Dabei werden Messdaten "
               "einschließlich IP-Adresse an Ookla übertragen.")
            + "<br><br><a href='https://www.speedtest.net/about/eula'>" + tr("Lizenz (EULA)") + "</a> · "
            + "<a href='https://www.speedtest.net/about/terms'>" + tr("Nutzungsbedingungen") + "</a> · "
            + "<a href='https://www.speedtest.net/about/privacy'>" + tr("Datenschutz") + "</a><br><br>"
            + tr("Die Ausfallüberwachung läuft auch ohne Zustimmung."))
        box.add_button(tr("Später"), default=True)
        accept = box.add_button(tr("Akzeptieren"), "primary")
        box.exec()
        if box.clickedButton() is accept:
            self.settings.set("ookla_consent", True)
            return True
        return False

    def run_speedtest(self):
        if self.ask_consent():
            self.speedtest.request_now()
            self.speed_button.setEnabled(False)
            self.speed_button.setText(" " + tr("Speedtest läuft …"))

    def _show_schedule_fields(self):
        mode = self.schedule_box.currentData()
        for widget in (self.fixed_label, self.fixed_spin):
            widget.setVisible(mode == "fixed")
        for widget in (self.from_label, self.min_spin, self.to_label, self.max_spin):
            widget.setVisible(mode == "random")
        per_run = self._gb_per_run()
        if mode == "off" or not per_run:
            self.volume_hint.setText("")
        else:
            minutes = (self.fixed_spin.value() if mode == "fixed"
                       else (self.min_spin.value() + self.max_spin.value()) / 2)
            per_day = f"{1440 / (minutes + 0.5) * per_run:,.0f}"
            if i18n.language() == "de":
                per_day = per_day.replace(",", ".")
            self.volume_hint.setText(tr("Speedtests ca. {gb} GB/Tag").format(gb=per_day))
        self.volume_hint.setVisible(bool(self.volume_hint.text()))

    def _gb_per_run(self) -> float:
        """Grobe Schätzung: je Richtung rund 12 s mit voller Datenrate."""
        last = self.db.speedtests(limit=1)
        if last and last[0]["ok"]:
            mbps = last[0]["down_mbps"] + last[0]["up_mbps"]
        else:
            mbps = config.CONTRACT["down"]["max"] + config.CONTRACT["up"]["max"]
        return mbps * 12 / 8000

    def schedule_changed(self):
        new = {"mode": self.schedule_box.currentData(), "minutes": self.fixed_spin.value(),
               "min": self.min_spin.value(), "max": self.max_spin.value()}
        self._show_schedule_fields()
        self._reflow()
        if new != self.settings.get("speedtest_schedule"):
            self.settings.set("speedtest_schedule", new)
            self.speedtest.reschedule()
            self._refresh_countdown()

    def reset_dialog(self):
        box = Dialog(
            self, tr("Daten zurücksetzen"), "warn", AMBER, tr("Wirklich alle Messdaten löschen?"),
            tr("Störungen, Live-Ereignisse, Ping-Verlauf, Speedtests und das Protokoll werden "
               "unwiderruflich gelöscht. Deine Einstellungen bleiben erhalten."))
        box.add_button(tr("Abbrechen"), default=True)
        yes = box.add_button(tr("Alles löschen"), "danger")
        return box, yes

    def confirm_reset(self):
        box, yes = self.reset_dialog()
        box.exec()
        if box.clickedButton() is yes:
            self.monitor.request_reset()
            self.speedtest.reschedule()

    def _forget_shown_data(self):
        self._signatures.clear()
        self._loss_cache.clear()
        self._seen_speedtest = -1
        self._last_graph = self._last_tables = 0
        for value, status in self.target_cards.values():
            value.setText("–")
            status.show_state(None, NEUTRAL, "")

    def set_range(self, seconds: int):
        self.range_seconds = seconds
        self.graph.reset_view()
        self._last_graph = 0
        self.refresh()

    def _view_changed(self):
        self.zoom_reset.setVisible(self.graph.zoomed)
        if not self.graph_timer.isActive():
            self.graph_timer.start()

    def set_autostart(self, enabled: bool):
        try:
            autostart.set_enabled(enabled)
        except OSError as error:
            self._error("Autostart", tr("Konnte nicht gespeichert werden: {error}").format(error=error))

    def _error(self, title: str, text: str):
        box = Dialog(self, title, "error", RED, title, text)
        box.add_button("OK", default=True)
        box.exec()

    def export_csv(self):
        name, export = [
            (tr("stoerungen"), report.export_blocks_csv),
            (tr("ereignisse"), report.export_events_csv),
            ("speedtests", report.export_speedtests_csv),
        ][self.tabs.currentIndex()]
        path, _ = QFileDialog.getSaveFileName(
            self, tr("CSV speichern"), f"netmonitor_{name}_{datetime.now():%Y-%m-%d}.csv", "CSV (*.csv)")
        if not path:
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        failure = None
        try:
            export(self.db, path)
        except OSError as error:
            failure = error
        finally:
            QGuiApplication.restoreOverrideCursor()
        if failure:
            self._error(tr("CSV-Export"), tr("Speichern fehlgeschlagen: {error}").format(error=failure))

    def copy_report(self):
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            text = report.support_report(self.db)
        finally:
            QGuiApplication.restoreOverrideCursor()
        QGuiApplication.clipboard().setText(text)
        button = self.report_button
        button.setText(tr("Bericht in der Zwischenablage"))
        QTimer.singleShot(2500, button, lambda: button.setText(report_label()))

    # --- Aktualisierung ----------------------------------------------------
    def _show_notifications(self):
        while True:
            try:
                kind, title, text = self.monitor.notifications.get_nowait()
            except queue.Empty:
                return
            if self.settings.get("notifications"):
                self.tray.showMessage(title, text, self.icons["down" if kind == "down" else "ok"], 5000)

    def refresh(self):
        self._show_notifications()
        snapshot = self.monitor.snapshot()
        state = overall_state(snapshot)
        kind = {"ok": "dot", "warn": "warn", "down": "error", "idle": "ring"}[state]
        text = state_text(snapshot, state)
        if state != self._tray_state:
            self._tray_state = state
            self.tray.setIcon(self.icons[state])
            self.setWindowIcon(self.icons[state])  # auch Titelleiste und Taskleiste
            color = QColor(STATE_COLORS[state])
            rgb = f"{color.red()}, {color.green()}, {color.blue()}"
            self.status_badge.setStyleSheet(
                f"QFrame#status {{ background: rgba({rgb}, 26); border: 1px solid rgba({rgb}, 110);"
                f" border-radius: {theme.RADIUS}px; }}"
                f" QFrame#status QLabel {{ color: {STATE_COLORS[state]}; font-weight: 600; }}")
        self.tray.setToolTip(f"NetMonitor\n{text}"[:127])

        self.speed_button.setEnabled(not self.speedtest.running)
        self.speed_button.setText(" " + tr("Speedtest läuft …") if self.speedtest.running else speed_label())
        self.reset_button.setEnabled(not self.speedtest.running)
        if not self.isVisible():
            return  # im Tray nur Symbol und Benachrichtigungen pflegen
        if self.monitor.reset_generation != self._seen_reset:
            self._seen_reset = self.monitor.reset_generation
            self._forget_shown_data()

        # Die Kurzfassung passt in die Kopfzeile, der volle Text steht im Tooltip.
        self.status_badge.show_state(kind, STATE_COLORS[state], text.split(":")[0])
        self.status_badge.setToolTip(text)
        if snapshot:
            self._refresh_targets(snapshot["probes"])
        self._refresh_countdown()

        if self.speedtest.version != self._seen_speedtest:
            self._seen_speedtest = self.speedtest.version
            self._refresh_speedtests()
            self._refresh_speed_card()
            self._show_schedule_fields()  # Datenvolumen-Schätzung nutzt das letzte Ergebnis

        now = time.monotonic()
        if now - self._last_tables >= 3:
            self._last_tables = now
            self._refresh_tables()
        begin, end = self.graph.window() if self.graph.zoomed else (0, self.range_seconds)
        if now - self._last_graph >= (3 if end - begin <= 3600 else 30):
            self._last_graph = now
            self._refresh_graph()

    def _refresh_countdown(self):
        due = self.speedtest.next_due
        kind, color = "clock", icons.BLUE
        if self.speedtest.running:
            text = tr("Speedtest läuft …")
        elif not self.settings.get("ookla_consent"):
            kind, color, text = "ring", NEUTRAL, tr("Speedtests noch nicht eingerichtet")
        elif due is None:
            kind, color, text = "ring", NEUTRAL, tr("Automatik aus")
        else:
            left = max(0, int(round(due - time.time())))
            clock = f"{left // 60:02d}:{left % 60:02d} min"
            if not self.speedtest.paused():
                text = tr("Nächster Test in {clock} ({time} Uhr)").format(clock=clock, time=fmt_time(due, "%H:%M"))
            else:
                color = AMBER
                text = (tr("Leitung gestört · Test in {clock}").format(clock=clock) if left
                        else tr("Test fällig, wartet auf stabile Leitung"))
        self.countdown.show_state(kind, color, text)

    def _refresh_targets(self, probes):
        for target, probe in probes.items():
            value, badge = self.target_cards[target]
            status = probe.status
            if status == "ok" and probe.loss_pct:
                status = "loss"
            kind, color, label = {
                "ok": ("dot", GOOD, "OK"), "loss": ("warn", AMBER, tr("Paketverlust")),
                "high": ("warn", AMBER, tr("Erhöhte Latenz")), "timeout": ("error", RED, tr("Keine Antwort")),
                "dns_fail": ("error", RED, tr("Auflösung fehlgeschlagen")),
            }[status]
            if target == "dns":
                value.setText("—" if probe.dns_ms is None else f"{probe.dns_ms:.0f} ms")
                server = "Router" if not config.DNS_SERVER else config.DNS_SERVER
                badge.show_state(kind, color, tr("OK · Server: {server}").format(server=server)
                                 if status == "ok" else label)
                continue
            if probe.latency_ms is None:
                value.setText("—")
            else:
                value.setText("< 1 ms" if probe.latency_ms < 1 else f"{probe.latency_ms:.0f} ms")
            # Kurz halten, damit die Kacheln auch auf kleinen Bildschirmen passen.
            loss = tr("{loss:.0f} % Verlust").format(loss=probe.loss_pct)
            badge.show_state(kind, color, {"loss": loss, "timeout": label, "high": label}.get(
                status, f"{label} · {loss}"))

    def _refresh_graph(self):
        now = time.time()
        start = now - self.range_seconds
        self.graph.set_range(start, now)
        begin, end = self.graph.window()
        span = end - begin
        # Je kleiner der Ausschnitt, desto feiner; bis zu einer Stunde jeder Messzyklus einzeln.
        bucket = config.CYCLE_SECONDS if span <= 3600 else max(config.CYCLE_SECONDS, span / 720)
        margin = span if self.graph.zoomed else 0  # Vorrat links und rechts zum Verschieben
        since = max(start, begin - margin)
        self.graph.set_data(self.db.series(since, bucket, end + margin), self.db.incidents(since),
                            start, now, bucket)

    def _block_loss(self, block):
        key = (block["target"], block["start_ts"], block["end_ts"])
        if block["running"]:
            return self.db.loss_between(*key)
        if key not in self._loss_cache:
            self._loss_cache[key] = self.db.loss_between(*key)
        return self._loss_cache[key]

    def _changed(self, name, signature) -> bool:
        if name in self._signatures and self._signatures[name] == signature:
            return False
        self._signatures[name] = signature
        return True

    def _refresh_tables(self):
        now = time.time()
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        seconds, _ = self.db.downtime_since(midnight, now)
        blocks = group_incidents(self.db.incidents(limit=20000), now)
        today = [b for b in blocks if b["end_ts"] >= midnight]
        micro = [i for i in self.db.incidents(midnight)
                 if i["category"] == "micro" and i["start_ts"] >= midnight]
        lossy = sum(i["duration_s"] for i in micro)
        self.down_value.setText(fmt_duration(seconds + lossy))
        self.down_detail.setText(tr("Totalausfall {outage} · Paketverlust-Intervalle {lossy} ({count})").format(
            outage=fmt_duration(seconds), lossy=fmt_duration(lossy), count=len(micro)))
        self.count_value.setText(str(len(today)))
        families = ((tr("lokal"), ("local",)), (tr("WAN"), ("wan",)), ("DNS", ("dns",)),
                    (tr("Latenz"), ("lat_local", "lat_wan")))
        parts = [f"{name}: {sum(b['family'] in f for b in today)}" for name, f in families]
        self.count_detail.setText(" · ".join(parts))

        rows = []
        for b in blocks[:300]:
            severe = bool(b["interruptions"])
            loss = None if b["family"] == "dns" else self._block_loss(b)
            rows.append(([
                fmt_time(b["start_ts"], tr(SHORT_TIME)),
                tr("läuft") if b["running"] else fmt_time(b["end_ts"], "%H:%M:%S"),
                fmt_duration(b["duration_s"]),
                fmt_duration(b["outage_s"]) if severe else "–",
                str(b["interruptions"]) if severe else "–",
                str(b["loss_intervals"]) if b["loss_intervals"] else "–",
                "–" if loss is None else f"{loss:.0f} %",
                b["cause"].split(":")[0],
                config.MODES[b["mode"]],
            ], ("error", RED) if severe else ("warn", AMBER), b["cause"]))
        if self._changed("blocks", rows):
            self._fill(self.block_table, rows, marked=7)

        events = self.db.events(limit=1000)
        if self._changed("events", events[0]["id"] if events else None):
            self._fill(self.event_table, [
                ([fmt_time(e["ts"], tr(SHORT_TIME)), e["text"], config.MODES[e["mode"]]],
                 EVENT_STYLE[e["severity"]])
                for e in events
            ], marked=1)

    def _refresh_speedtests(self):
        self._fill(self.speed_table, [
            ([
                fmt_time(s["ts"], tr(SHORT_TIME)), contract.status_text(s["status"]), fmt_number(s["down_mbps"]),
                fmt_number(s["up_mbps"]), fmt_number(s["ping_ms"]), fmt_number(s["jitter_ms"], 1),
                fmt_number(s["down_loaded_ms"]), fmt_number(s["up_loaded_ms"]),
                config.MODES[s["mode"]],
            ], SPEED_STYLE.get(s["status"], ("error", RED)))
            for s in self.db.speedtests(limit=500)
        ], marked=1)

    def _refresh_speed_card(self):
        last = self.db.speedtests(limit=1)
        if not last:
            self.speed_value.setText("–")
            self.speed_detail.setText(tr("Noch kein Speedtest"))
            return
        s = last[0]
        when = fmt_time(s["ts"], tr("%d.%m. %H:%M"))
        status = contract.status_text(s["status"])
        if not s["ok"]:
            self.speed_value.setText(tr("fehlgeschlagen"))
            self.speed_detail.setText(f"{when} · {status}")
            return
        self.speed_value.setText(f"{s['down_mbps']:.0f} / {s['up_mbps']:.0f}")
        self.speed_detail.setText(f"{status} · {when}\n" + tr("Ping {idle} ms · unter Last {down} / {up} ms").format(
            idle=fmt_number(s["ping_ms"]), down=fmt_number(s["down_loaded_ms"]),
            up=fmt_number(s["up_loaded_ms"])))

    def _fill(self, table, rows, marked: int):
        """rows: (Zelltexte, (Symbol, Farbe)[, Tooltip der markierten Spalte])."""
        table.setRowCount(len(rows))
        for r, (values, (kind, color), *hint) in enumerate(rows):
            for c, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if c in table.numeric:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == marked:
                    item.setIcon(icons.icon(kind, color, table.iconSize()))
                    if hint:
                        item.setToolTip(hint[0])
                table.setItem(r, c, item)
        table.fit()
