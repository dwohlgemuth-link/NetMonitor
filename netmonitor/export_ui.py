"""Dialog "Bericht & Daten exportieren": Zeitraum und Verbindungsmodus wählen, dann PDF, Text oder CSV."""

import logging
import threading
import time
from datetime import datetime

from PySide6.QtCore import QDateTime, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QTextCharFormat
from PySide6.QtWidgets import (
    QButtonGroup, QCalendarWidget, QDateTimeEdit, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLayout, QPushButton, QVBoxLayout, QWidget,
)

from . import config, icons, pdf_report, report, theme
from .i18n import N_, tr

log = logging.getLogger(__name__)

QUICK = ((N_("Letzte 24 Stunden"), 86400), (N_("Letzte 7 Tage"), 7 * 86400), (N_("Gesamter Zeitraum"), None))
FORMATS = (("pdf", N_("PDF-Bericht")), ("txt", N_("Textbericht")), ("csv", N_("CSV-Daten")))
DEPTH_HINTS = {
    "compact": N_("Eine Querformat-Seite mit der Gesamtübersicht; Tabellen ohne Kennzahlen je Block."),
    "standard": N_("Gesamtübersicht und, ab 6 Stunden, Detail-Zeitfenster im Querformat; alle Tabellen."),
    "detailed": N_("Feinere Zeitfenster, ein Diagramm je größerem Störungsblock und Kennzahlen für jeden Block."),
}
HINTS = {
    "txt": N_("Ausführlicher Störungsbericht als Text, zum Speichern oder zum Einfügen in eine Support-Anfrage."),
    "csv": N_("Tabelle für Excel und andere Programme."),
}
TABLES = (  # in der Reihenfolge der Reiter im Hauptfenster
    ("stoerungen", N_("Störungen mit Kennzahlen"), report.export_blocks_csv),
    ("ereignisse", N_("Live-Ereignisse"), report.export_events_csv),
    ("speedtests", N_("Speedtests"), report.export_speedtests_csv),
)
WIDTH = 520


def _segments(entries, checked, chosen) -> tuple[QHBoxLayout, QButtonGroup]:
    """Zusammenhängende Umschalter; entries: [(Schlüssel, Beschriftung)]."""
    layout = QHBoxLayout()
    layout.setSpacing(0)
    buttons = QButtonGroup()
    for n, (key, label) in enumerate(entries):
        button = QPushButton(label, objectName="segment")
        button.setProperty("side", "left" if n == 0 else "right" if n == len(entries) - 1 else "mid")
        button.setProperty("key", key)
        button.setCheckable(True)
        button.setChecked(key == checked)
        button.setAutoDefault(False)
        button.clicked.connect(lambda _, k=key: chosen(k))
        buttons.addButton(button)
        layout.addWidget(button, 1)
    return layout, buttons


class ExportDialog(QDialog):
    def __init__(self, parent, db, table: int = 0):
        super().__init__(parent)
        self.db = db
        self.format = "pdf"
        self.depth = "standard"
        self.saved_path = None
        self._job = None
        self.setWindowTitle(tr("Bericht & Daten exportieren"))
        theme.dark_title_bar(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.setSizeConstraint(QLayout.SetFixedSize)

        head = QHBoxLayout()
        head.setSpacing(14)
        logo = QLabel()
        logo.setPixmap(icons.brand_icon().pixmap(40, 40))
        head.addWidget(logo, 0, Qt.AlignVCenter)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(QLabel(tr("Bericht & Daten exportieren"), objectName="heading"))
        titles.addWidget(QLabel(tr("Zeitraum und Format wählen"), objectName="muted"))
        head.addLayout(titles)
        head.addStretch()
        root.addLayout(head)

        root.addWidget(QLabel(tr("Zeitraum"), objectName="section"))
        quick = QHBoxLayout()
        quick.setSpacing(8)
        self.quick_buttons = []
        for label, seconds in QUICK:
            button = QPushButton(tr(label))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, s=seconds: self.choose_range(s))
            quick.addWidget(button, 1)
            self.quick_buttons.append(button)
        root.addLayout(quick)

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        form.setColumnStretch(1, 1)

        def date_field():
            field = QDateTimeEdit()
            field.setDisplayFormat("dd.MM.yyyy  HH:mm" if tr("%d.%m.%Y %H:%M").startswith("%d")
                                   else "yyyy-MM-dd  HH:mm")
            field.setCalendarPopup(True)
            calendar = QCalendarWidget()
            calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
            calendar.setGridVisible(False)
            plain = QTextCharFormat()  # Wochenenden nicht in Warnrot
            plain.setForeground(QColor(theme.INK))
            for day in (Qt.Saturday, Qt.Sunday):
                calendar.setWeekdayTextFormat(day, plain)
            field.setCalendarWidget(calendar)
            field.dateTimeChanged.connect(lambda _: self._update_summary())
            return field

        self.start_field, self.end_field = date_field(), date_field()
        self.mode_box = theme.combo_box()
        self.mode_box.addItem(tr("Alle Modi"), None)
        for key, name in config.MODES.items():
            self.mode_box.addItem(name, key)
        self.mode_box.currentIndexChanged.connect(lambda _: self._update_summary())
        for row, (label, field) in enumerate(((tr("Von"), self.start_field), (tr("Bis"), self.end_field),
                                              (tr("Verbindungsmodus"), self.mode_box))):
            form.addWidget(QLabel(label, objectName="muted"), row, 0)
            form.addWidget(field, row, 1)
        root.addLayout(form)
        self.summary = QLabel("", objectName="muted")
        self.summary.setFixedWidth(WIDTH)
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        root.addWidget(QFrame(objectName="divider"))
        root.addWidget(QLabel(tr("Format"), objectName="section"))
        segments, self.format_buttons = _segments(
            [(key, tr(label)) for key, label in FORMATS], self.format, self.choose_format)
        root.addLayout(segments)
        self.hint = QLabel("", objectName="muted")
        self.hint.setFixedWidth(WIDTH)
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(34)
        self.hint.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        root.addWidget(self.hint)

        # Auswahl der CSV-Tabelle; behält ihren Platz, damit der Dialog beim Umschalten nicht springt.
        self.table_box = theme.combo_box()
        for _, label, _ in TABLES:
            self.table_box.addItem(tr(label))
        self.table_box.setCurrentIndex(table)
        self.copy_button = QPushButton(tr("In Zwischenablage kopieren"))
        self.copy_button.setAutoDefault(False)
        self.copy_button.clicked.connect(self.copy_text)
        options = QWidget()
        options.setFixedHeight(theme.CONTROL_HEIGHT)
        line = QHBoxLayout(options)
        line.setContentsMargins(0, 0, 0, 0)
        self.depth_row = QWidget()
        depth_line = QHBoxLayout(self.depth_row)
        depth_line.setContentsMargins(0, 0, 0, 0)
        depth_line.setSpacing(12)
        depth_line.addWidget(QLabel(tr("Diagramme"), objectName="muted"))
        depths, self.depth_buttons = _segments(
            [(key, tr(label)) for key, label in pdf_report.DEPTHS], self.depth, self.choose_depth)
        depth_line.addLayout(depths, 1)
        line.addWidget(self.depth_row, 1)
        line.addWidget(self.table_box, 1)
        line.addWidget(self.copy_button)
        line.addStretch()
        root.addWidget(options)

        self.status = QLabel("", objectName="muted")
        self.status.setFixedWidth(WIDTH)
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.open_button = QPushButton(tr("Datei öffnen"), objectName="link")
        self.open_button.setAutoDefault(False)
        self.open_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.saved_path)))
        self.open_button.hide()
        buttons.addWidget(self.open_button)
        buttons.addStretch()
        close = QPushButton(tr("Schließen"))
        close.setMinimumWidth(120)
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.save_button = QPushButton(tr("Speichern unter …"), objectName="primary")
        self.save_button.setMinimumWidth(150)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        buttons.addWidget(self.save_button)
        root.addLayout(buttons)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self.choose_format(self.format)
        self.choose_range(86400)

    # --- Auswahl --------------------------------------------------------------
    def choose_range(self, seconds: float | None):
        """seconds=None: alles ab dem ältesten Eintrag."""
        now = time.time()
        first = self.db.first_timestamp() if seconds is None else now - seconds
        for field, value in ((self.start_field, first or now - 86400), (self.end_field, now)):
            field.blockSignals(True)
            field.setDateTime(QDateTime.fromSecsSinceEpoch(int(value)))
            field.blockSignals(False)
        self._update_summary()

    def choose_format(self, key: str):
        self.format = key
        for button in self.format_buttons.buttons():
            button.setChecked(button.property("key") == key)
        self.hint.setText(tr(DEPTH_HINTS[self.depth] if key == "pdf" else HINTS[key]))
        self.depth_row.setVisible(key == "pdf")
        self.table_box.setVisible(key == "csv")
        self.copy_button.setVisible(key == "txt")
        self._show_status("")

    def choose_depth(self, key: str):
        self.depth = key
        for button in self.depth_buttons.buttons():
            button.setChecked(button.property("key") == key)
        self.choose_format("pdf")

    def period(self) -> tuple[float, float]:
        """Die Felder zeigen Minuten; die Endminute zählt vollständig mit."""
        start = self.start_field.dateTime().toSecsSinceEpoch()
        end = self.end_field.dateTime().toSecsSinceEpoch()
        return float(start - start % 60), min(time.time(), float(end - end % 60 + 59.999))

    def mode(self) -> str | None:
        return self.mode_box.currentData()

    def _update_summary(self):
        since, until = self.period()
        valid = until > since
        if valid:
            incidents = len(self.db.incidents(since, until=until, mode=self.mode()))
            tests = len(self.db.speedtests(since, until=until, mode=self.mode()))
            monitored = self.db.sample_overview(since, until, self.mode())["seconds"]
            self.summary.setText(tr("Im Zeitraum: {time} überwacht, {incidents} Vorfälle, {tests} Speedtests").format(
                time=report.fmt_duration(monitored), incidents=incidents, tests=tests))
        else:
            self.summary.setText(tr("„Bis“ muss nach „Von“ liegen."))
        self.save_button.setEnabled(valid and self._job is None)
        self.copy_button.setEnabled(valid and self._job is None)
        self._show_status("")

    def _show_status(self, text: str, path: str | None = None):
        self.status.setText(text)
        self.status.setVisible(bool(text))
        self.saved_path = path
        self.open_button.setVisible(path is not None)

    # --- Ausgabe ----------------------------------------------------------------
    def default_name(self) -> str:
        since, until = self.period()
        stem = TABLES[self.table_box.currentIndex()][0] if self.format == "csv" else "bericht"
        return (f"netmonitor_{tr(stem)}_{datetime.fromtimestamp(since):%Y-%m-%d}"
                f"_{datetime.fromtimestamp(until):%Y-%m-%d}.{self.format}")

    def save(self):
        filters = {"pdf": "PDF (*.pdf)", "txt": tr("Textdatei (*.txt)"), "csv": "CSV (*.csv)"}
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Bericht & Daten exportieren"), self.default_name(), filters[self.format])
        if path:
            self.export(path)

    def export(self, path: str):
        """Gewähltes Format nach `path` schreiben, ohne das Fenster anzuhalten."""
        since, until = self.period()
        mode, kind = self.mode(), self.format
        if kind == "pdf":
            depth = self.depth
            self._run(lambda: pdf_report.collect(self.db, since, until, mode, depth=depth),
                      lambda data: pdf_report.render(data, path), path)
        elif kind == "txt":
            def write():
                text = report.support_report(self.db, since=since, until=until, mode=mode)
                with open(path, "w", encoding="utf-8-sig") as handle:
                    handle.write(text)
            self._run(write, None, path)
        else:
            table = TABLES[self.table_box.currentIndex()][2]
            self._run(lambda: table(self.db, path, since=since, until=until, mode=mode), None, path)

    def copy_text(self):
        since, until = self.period()
        mode = self.mode()
        self._run(lambda: report.support_report(self.db, since=since, until=until, mode=mode),
                  lambda text: QGuiApplication.clipboard().setText(text), None)

    def _run(self, work, finish, path: str | None):
        """work() läuft im Hintergrund, finish(Ergebnis) danach im Oberflächen-Thread."""
        outcome = []

        def task():
            try:
                outcome.append((True, work()))
            except Exception as error:  # die Meldung gehört in den Dialog, nicht ins Nichts
                log.exception("Export fehlgeschlagen")
                outcome.append((False, error))

        self._job = (outcome, finish, path)
        self.save_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self._show_status(tr("Wird erstellt …"))
        threading.Thread(target=task, daemon=True, name="export").start()
        self._timer.start(80)

    def _poll(self):
        outcome, finish, path = self._job
        if not outcome:
            return
        self._timer.stop()
        self._job = None
        ok, value = outcome[0]
        if ok and finish:
            try:
                finish(value)
            except OSError as error:
                ok, value = False, error
        self.save_button.setEnabled(True)
        self.copy_button.setEnabled(True)
        if not ok:
            self._show_status(tr("Speichern fehlgeschlagen: {error}").format(error=value))
        elif path:
            self._show_status(tr("Gespeichert: {path}").format(path=path), path)
        else:
            self._show_status(tr("Bericht in der Zwischenablage"))

    @property
    def busy(self) -> bool:
        return self._job is not None

    def reject(self):
        if not self.busy:  # sonst ginge das PDF verloren, das erst am Ende gezeichnet wird
            super().reject()
