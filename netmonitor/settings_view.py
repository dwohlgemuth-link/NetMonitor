"""Einstellungs-Ansicht: alles Anpassbare ohne Bearbeiten von Dateien."""

import ipaddress
import os
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox,
    QVBoxLayout, QWidget,
)

from . import autostart, config, net, theme
from .i18n import tr

MAX_MODES = 6
DOMAIN = re.compile(r"(?=.{1,253}$)([A-Za-z0-9_]([A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?\.)+[A-Za-z]{2,63}\.?")


def valid_ip(text: str) -> bool:
    try:
        address = ipaddress.IPv4Address(text.strip())
    except ValueError:
        return False
    return not (address.is_unspecified or address.is_multicast)


def parse_names(text: str) -> list[str]:
    return [name.rstrip(".") for name in re.split(r"[\s,;]+", text.strip()) if name]


def new_mode_key(used) -> str:
    number = 1
    while f"mode{number}" in used:
        number += 1
    return f"mode{number}"


def _spin(value, low, high, suffix="", special=None, width=130) -> QSpinBox:
    box = QSpinBox()
    box.setRange(low, high)
    box.setSuffix(suffix)
    if special:
        box.setSpecialValueText(special)  # angezeigt beim kleinsten Wert
    box.setValue(int(value))
    box.setFixedWidth(width)
    box.setFocusPolicy(Qt.StrongFocus)
    box.wheelEvent = lambda event: event.ignore()  # Scrollen der Seite verstellt keine Werte
    return box


def _line(text, placeholder="") -> QLineEdit:
    edit = QLineEdit(str(text or ""))
    edit.setPlaceholderText(placeholder)
    return edit


def _muted(text: str) -> QLabel:
    label = QLabel(text, objectName="muted")
    label.setWordWrap(True)
    return label


class _Card(QFrame):
    """Karte mit Überschrift und zweispaltigem Formular."""

    def __init__(self, title: str, hint: str = ""):
        super().__init__(objectName="card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(18, 16, 18, 18)
        self.box.setSpacing(12)
        self.box.addWidget(QLabel(title, objectName="section"))
        if hint:
            self.box.addWidget(_muted(hint))
        self.form = QGridLayout()
        self.form.setHorizontalSpacing(14)
        self.form.setVerticalSpacing(10)
        self.form.setColumnMinimumWidth(0, 190)
        self.form.setColumnStretch(1, 1)
        self.box.addLayout(self.form)

    def row(self, label: str, *widgets, stretch=False):
        line = self.form.rowCount()
        self.form.addWidget(QLabel(label, objectName="muted"), line, 0)
        holder = QHBoxLayout()
        holder.setSpacing(10)
        for widget in widgets:
            holder.addWidget(widget, 1 if stretch and widget is widgets[0] else 0)
        if not stretch:
            holder.addStretch()
        self.form.addLayout(holder, line, 1)


class SettingsView(QWidget):
    saved = Signal(dict, bool)  # (Einstellungen, Autostart)
    cancelled = Signal()

    def __init__(self, data: dict, updates):
        super().__init__()
        self.data = data
        self.updates = updates  # UpdateController
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea(objectName="page")
        scroll.setWidgetResizable(True)
        page = QWidget()
        scroll.setWidget(page)
        outer.addWidget(scroll, 1)
        center = QHBoxLayout(page)
        center.setContentsMargins(22, 12, 22, 12)
        column = QWidget()
        column.setMaximumWidth(860)
        cards = QVBoxLayout(column)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(12)
        center.addStretch()
        center.addWidget(column, 100)
        center.addStretch()

        cards.addWidget(QLabel(tr("Einstellungen"), objectName="title"))
        cards.addWidget(self._network_card())
        cards.addWidget(self._provider_card())
        cards.addWidget(self._app_card())
        cards.addStretch()

        bar = QHBoxLayout()
        bar.setContentsMargins(22, 10, 22, 12)
        bar.setSpacing(10)
        self.error = QLabel("", objectName="muted")
        self.error.setStyleSheet("color: #e88b8b;")
        self.error.setWordWrap(True)
        bar.addWidget(self.error, 1)
        cancel = QPushButton(tr("Abbrechen"))
        cancel.clicked.connect(self.cancelled.emit)
        self.save_button = QPushButton(tr("Speichern"), objectName="primary")
        self.save_button.clicked.connect(self.save)
        bar.addWidget(cancel)
        bar.addWidget(self.save_button)
        outer.addLayout(bar)

    # --- Netzwerk & Ziele ---------------------------------------------------
    def _network_card(self) -> _Card:
        d = self.data
        card = _Card(tr("Netzwerk & Ziele"))
        self.router = _line(d["router_ip"], "192.168.1.1")
        detect = QPushButton(tr("Gateway automatisch erkennen"))
        detect.clicked.connect(self.detect_gateway)
        card.row(tr("Router / Gateway (IPv4)"), self.router, detect, stretch=True)
        self.wan = _line(d["wan_ip"], "1.1.1.1")
        self.wan2 = _line(d["wan2_ip"], "8.8.8.8")
        card.row(tr("Erstes Internetziel (IPv4)"), self.wan, stretch=True)
        card.row(tr("Zweites Internetziel (IPv4)"), self.wan2, stretch=True)
        self.dns_server = _line(d["dns_server"], tr("leer = Router"))
        card.row(tr("DNS-Server für die Prüfung"), self.dns_server, stretch=True)
        self.dns_names = _line(", ".join(d["dns_names"]), "one.one.one.one, dns.quad9.net")
        card.row(tr("DNS-Prüfnamen"), self.dns_names, stretch=True)
        self.cycle = _spin(d["cycle_seconds"], 2, 30, " s")
        card.row(tr("Ping-Intervall"), self.cycle)
        self.high = _spin(d["high_ping_ms"], 20, 2000, " ms")
        card.row(tr("Latenz-Schwellenwert"), self.high)
        return card

    def detect_gateway(self):
        gateway = net.default_gateway()
        if gateway:
            self.router.setText(gateway)
            self.error.setText("")
        else:
            self.error.setText(tr("Kein Standardgateway gefunden. Besteht eine Netzwerkverbindung?"))

    # --- Anbieter & Tarif ---------------------------------------------------
    def _provider_card(self) -> _Card:
        d = self.data
        card = _Card(tr("Anbieter & Tarif"), tr(
            "Für die Bewertung nach Bundesnetzagentur-Kriterien und den Support-Bericht. Die Werte stehen im "
            "Produktinformationsblatt deines Tarifs. 0 = nicht angegeben, dann wird nicht bewertet."))
        self.provider = _line(d["provider"], tr("Internetanbieter"))
        self.tariff = _line(d["tariff"], tr("Tarifname laut Vertrag"))
        self.router_model = _line(d["router_model"], tr("optional, erscheint im Bericht"))
        self.access_type = _line(d["access_type"], tr("optional, z. B. Kabel, DSL, Glasfaser"))
        card.row(tr("Anbieter"), self.provider, stretch=True)
        card.row(tr("Tarif"), self.tariff, stretch=True)
        card.row(tr("Router-Modell"), self.router_model, stretch=True)
        card.row(tr("Anschlussart"), self.access_type, stretch=True)

        rates = QGridLayout()
        rates.setHorizontalSpacing(10)
        rates.setVerticalSpacing(8)
        for column, text in enumerate((tr("Maximal"), tr("Normalerweise"), tr("Minimal")), start=1):
            rates.addWidget(QLabel(text, objectName="muted"), 0, column)
        self.rates = {}
        for row, (direction, label) in enumerate((("down", "Download"), ("up", "Upload")), start=1):
            rates.addWidget(QLabel(f"{label} (Mbit/s)", objectName="muted"), row, 0)
            for column, level in enumerate(("max", "normal", "min"), start=1):
                box = _spin(d["contract"][direction][level], 0, 100_000, width=120)
                self.rates[direction, level] = box
                rates.addWidget(box, row, column)
        rates.setColumnMinimumWidth(0, 190)
        rates.setColumnStretch(4, 1)
        card.box.addLayout(rates)

        card.box.addWidget(QLabel(tr("Verbindungsmodi"), objectName="section"))
        card.box.addWidget(_muted(tr(
            "So ist der Messrechner angeschlossen; den Modus wählst du oben im Hauptfenster. Nur Modi mit "
            "Haken werden gegen den Vertrag bewertet (direkt per LAN-Kabel am Router).")))
        self.mode_rows = []
        self.mode_layout = QVBoxLayout()
        self.mode_layout.setSpacing(8)
        card.box.addLayout(self.mode_layout)
        for mode in d["modes"]:
            self._add_mode_row(mode)
        self.add_mode_button = QPushButton(tr("Modus hinzufügen"))
        self.add_mode_button.clicked.connect(lambda: self._add_mode_row(
            {"key": new_mode_key({r["key"] for r in self.mode_rows}), "name": "", "rated": False}))
        holder = QHBoxLayout()
        holder.addWidget(self.add_mode_button)
        holder.addStretch()
        card.box.addLayout(holder)
        self._update_mode_buttons()
        return card

    def _add_mode_row(self, mode: dict):
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        default = config.default_mode_name(mode["key"])
        name = _line(mode.get("name"), default if default != mode["key"] else tr("Name des Modus"))
        rated = QCheckBox(tr("gegen Vertrag bewerten"))
        rated.setChecked(bool(mode.get("rated")))
        remove = QPushButton(tr("Entfernen"))
        row = {"key": mode["key"], "name": name, "rated": rated, "remove": remove, "widget": widget}
        remove.clicked.connect(lambda: self._remove_mode_row(row))
        layout.addWidget(name, 1)
        layout.addWidget(rated)
        layout.addWidget(remove)
        self.mode_rows.append(row)
        self.mode_layout.addWidget(widget)
        if hasattr(self, "add_mode_button"):
            self._update_mode_buttons()

    def _remove_mode_row(self, row: dict):
        self.mode_rows.remove(row)
        row["widget"].hide()
        row["widget"].deleteLater()
        self._update_mode_buttons()

    def _update_mode_buttons(self):
        self.add_mode_button.setEnabled(len(self.mode_rows) < MAX_MODES)
        for row in self.mode_rows:
            row["remove"].setEnabled(len(self.mode_rows) > 1)

    # --- App, Datenschutz & Updates ----------------------------------------
    def _app_card(self) -> _Card:
        d = self.data
        card = _Card(tr("App, Datenschutz & Updates"))
        self.language = theme.combo_box()
        self.language.setMinimumWidth(220)
        for key, label in (("auto", tr("Automatisch (Windows)")), ("de", "Deutsch"), ("en", "English")):
            self.language.addItem(label, key)
        self.language.setCurrentIndex(max(0, self.language.findData(d["language"])))
        card.row(tr("Sprache"), self.language)
        self.autostart = QCheckBox(tr("Mit Windows starten (minimiert im Infobereich)"))
        self.autostart.setChecked(autostart.is_enabled())
        self._autostart_before = self.autostart.isChecked()
        card.row("Autostart", self.autostart)
        self.notifications = QCheckBox(tr("Windows-Hinweis bei Totalausfall und wenn die Verbindung wieder da ist"))
        self.notifications.setChecked(bool(d["notifications"]))
        card.row(tr("Benachrichtigungen"), self.notifications)
        self.raw_days = _spin(d["retention_raw_days"], 1, 365, tr(" Tage"))
        card.row(tr("Rohmessungen aufbewahren"), self.raw_days)
        self.event_days = _spin(d["retention_event_days"], 7, 3650, tr(" Tage"))
        card.row(tr("Ereignisse aufbewahren"), self.event_days)
        card.box.addWidget(_muted(tr("Störungen und Speedtests bleiben erhalten, bis du die Daten zurücksetzt.")))

        self.update_check = QCheckBox(tr("Automatisch nach Updates auf GitHub suchen (beim Start und alle 6 Stunden)"))
        self.update_check.setChecked(bool(d["update_check"]))
        self.check_button = QPushButton(tr("Jetzt nach Updates suchen"))
        self.check_button.clicked.connect(lambda: self.updates.check())
        notes = QPushButton(tr("Release-Notes anzeigen"))
        notes.clicked.connect(lambda: self.updates.show_notes(self.window()))
        self.install_button = QPushButton(tr("Jetzt installieren"), objectName="primary")
        self.install_button.clicked.connect(self.updates.install)
        self.update_status = QLabel()
        self.update_status.setWordWrap(True)
        self.reset_skipped_button = QPushButton(tr("Übersprungene Updates zurücksetzen"), objectName="link")
        self.reset_skipped_button.setCursor(Qt.PointingHandCursor)
        self.reset_skipped_button.clicked.connect(self.updates.reset_skipped)
        extra = QGridLayout()
        extra.setHorizontalSpacing(14)
        extra.setVerticalSpacing(10)
        extra.setColumnMinimumWidth(0, 190)
        extra.setColumnStretch(1, 1)
        extra.addWidget(QLabel("Updates", objectName="muted"), 0, 0)
        extra.addWidget(self.update_check, 0, 1, Qt.AlignLeft)
        block = QVBoxLayout()
        block.setSpacing(8)
        block.addWidget(self.update_status)  # direkt unter "Updates": Abgleich mit GitHub
        line = QHBoxLayout()
        line.setSpacing(10)
        line.addWidget(self.check_button)
        line.addWidget(notes)
        line.addWidget(self.install_button)
        line.addStretch()
        block.addLayout(line)
        block.addWidget(self.reset_skipped_button, 0, Qt.AlignLeft)
        block.addWidget(_muted(tr("Die Prüfung liest nur Release-Angaben von api.github.com. "
                                  "Persönliche Daten werden nicht übermittelt.")))
        extra.addLayout(block, 1, 1)
        self.updates.changed.connect(self.show_update_state)
        self.show_update_state()
        folder = QPushButton(tr("Datenordner öffnen"))
        folder.clicked.connect(self.open_data_folder)
        path = _muted(str(config.DATA_DIR))
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        data_line = QHBoxLayout()
        data_line.setSpacing(12)
        data_line.addWidget(folder)
        data_line.addWidget(path, 1)
        extra.addWidget(QLabel(tr("Deine Daten"), objectName="muted"), 2, 0)
        extra.addLayout(data_line, 2, 1)
        card.box.addLayout(extra)
        return card

    def show_update_state(self):
        self.update_status.setText(self.updates.status_text())
        self.check_button.setEnabled(not self.updates.busy)
        self.install_button.setVisible(self.updates.available)
        self.install_button.setEnabled(not self.updates.busy)
        self.reset_skipped_button.setVisible(self.updates.has_skipped)

    def open_data_folder(self):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(config.DATA_DIR)

    # --- Speichern ----------------------------------------------------------
    def _mark(self, edit: QLineEdit, invalid: bool):
        edit.setProperty("invalid", invalid)
        edit.style().unpolish(edit)
        edit.style().polish(edit)

    def validate(self) -> list[str]:
        """Fehlerhafte Felder markieren und Meldungen liefern."""
        problems = []
        for edit, label, optional in (
                (self.router, tr("Router / Gateway (IPv4)"), False),
                (self.wan, tr("Erstes Internetziel (IPv4)"), False),
                (self.wan2, tr("Zweites Internetziel (IPv4)"), False),
                (self.dns_server, tr("DNS-Server für die Prüfung"), True)):
            bad = not (optional and not edit.text().strip()) and not valid_ip(edit.text())
            self._mark(edit, bad)
            if bad:
                problems.append(tr("{field}: keine gültige IPv4-Adresse").format(field=label))
        if not problems:
            targets = [self.router.text().strip(), self.wan.text().strip(), self.wan2.text().strip()]
            if len(set(targets)) < 3:
                problems.append(tr("Router und die beiden Internetziele müssen verschiedene Adressen sein."))
        names = parse_names(self.dns_names.text())
        bad = not names or not all(DOMAIN.fullmatch(name) for name in names)
        self._mark(self.dns_names, bad)
        if bad:
            problems.append(tr("DNS-Prüfnamen: bitte Domainnamen durch Komma getrennt angeben"))
        for direction, label in (("down", "Download"), ("up", "Upload")):
            values = [self.rates[direction, level].value() for level in ("max", "normal", "min")]
            if any(values) and not (values[0] >= values[1] >= values[2] > 0):
                problems.append(tr("{field}: Maximal, Normalerweise und Minimal müssen absteigend und "
                                   "größer als 0 sein (oder alle drei 0)").format(field=label))
        return problems

    def values(self) -> dict:
        modes = [{"key": r["key"], "name": r["name"].text().strip(), "rated": r["rated"].isChecked()}
                 for r in self.mode_rows]
        keys = [m["key"] for m in modes]
        return {
            "router_ip": self.router.text().strip(),
            "wan_ip": self.wan.text().strip(),
            "wan2_ip": self.wan2.text().strip(),
            "dns_server": self.dns_server.text().strip(),
            "dns_names": parse_names(self.dns_names.text()),
            "cycle_seconds": self.cycle.value(),
            "high_ping_ms": self.high.value(),
            "provider": self.provider.text().strip(),
            "tariff": self.tariff.text().strip(),
            "router_model": self.router_model.text().strip(),
            "access_type": self.access_type.text().strip(),
            "contract": {d: {k: self.rates[d, k].value() for k in ("max", "normal", "min")}
                         for d in ("down", "up")},
            "modes": modes,
            "mode": self.data["mode"] if self.data["mode"] in keys else keys[0],
            "language": self.language.currentData(),
            "notifications": self.notifications.isChecked(),
            "retention_raw_days": self.raw_days.value(),
            "retention_event_days": self.event_days.value(),
            "update_check": self.update_check.isChecked(),
        }

    def save(self):
        problems = self.validate()
        self.error.setText(" · ".join(problems))
        if not problems:
            self.saved.emit(self.values(), self.autostart.isChecked())
