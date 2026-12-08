"""Dialoge im einheitlichen Raster: Symbol, Überschrift, Text, Schaltflächen rechts."""

import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLayout, QPushButton, QTextBrowser, QVBoxLayout,
)

from . import icons, theme
from .i18n import tr

TEXT_WIDTH = 376
ICON_SIZE = 28


class Dialog(QDialog):
    def __init__(self, parent, title: str, kind: str, color: str, heading: str, body: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        theme.dark_title_bar(self)
        self._clicked = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(22)
        root.setSizeConstraint(QLayout.SetFixedSize)

        top = QHBoxLayout()
        top.setSpacing(16)
        head = QLabel(heading, objectName="heading")
        head.ensurePolished()
        symbol = QLabel()
        shift = max(0, round(icons.cap_offset(head.fontMetrics())))
        symbol.setFixedSize(ICON_SIZE, ICON_SIZE + shift)
        symbol.setAlignment(Qt.AlignBottom)
        symbol.setPixmap(icons.pixmap(kind, color, ICON_SIZE))
        top.addWidget(symbol, 0, Qt.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(10)
        head.setWordWrap(True)
        head.setFixedWidth(TEXT_WIDTH)
        head.setMinimumHeight(ICON_SIZE)  # erste Zeile steht mittig neben dem Symbol
        column.addWidget(head)
        if body:
            text = QLabel(body, objectName="body")
            text.setWordWrap(True)
            text.setFixedWidth(TEXT_WIDTH)
            text.setOpenExternalLinks(True)
            column.addWidget(text)
        top.addLayout(column)
        root.addLayout(top)
        self.column = column

        self._buttons = QHBoxLayout()
        self._buttons.setSpacing(10)
        self._buttons.addStretch()
        root.addLayout(self._buttons)

    def add_button(self, text: str, name: str = "", default: bool = False) -> QPushButton:
        button = QPushButton(text, objectName=name)
        button.setMinimumWidth(120)
        button.setAutoDefault(default)
        button.setDefault(default)
        button.clicked.connect(lambda: self._choose(button))
        self._buttons.addWidget(button)
        if default:
            button.setFocus()
        return button

    def _choose(self, button):
        self._clicked = button
        self.accept()

    def clickedButton(self):
        return self._clicked


class ReleaseNotesDialog(QDialog):
    """Die vollständigen Release-Notes, beim Öffnen frisch von GitHub geladen."""

    def __init__(self, parent, load, can_install: bool):
        super().__init__(parent)
        self.setWindowTitle(tr("Release-Notes"))
        theme.dark_title_bar(self)
        self.install_wanted = False
        # Größe passend zum Fenster, damit der Dialog beim Laden nicht springt.
        width, height = (parent.width(), parent.height()) if parent else (900, 720)
        self.resize(max(420, min(820, width - 96)), max(300, min(640, height - 120)))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes.setPlainText(tr("Release-Notes werden geladen …"))
        root.addWidget(self.notes, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch()
        close = QPushButton(tr("Schließen"))
        close.setMinimumWidth(120)
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.install_button = None
        if can_install:
            self.install_button = QPushButton(tr("Jetzt installieren"), objectName="primary")
            self.install_button.setMinimumWidth(140)
            self.install_button.clicked.connect(self._install)
            buttons.addWidget(self.install_button)
        (self.install_button or close).setDefault(True)
        root.addLayout(buttons)

        self._result = []
        threading.Thread(target=lambda: self._result.append(load()), daemon=True, name="release-notes").start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._show_result)
        self._timer.start(100)

    def _show_result(self):
        if self._result:
            self._timer.stop()
            self.notes.setMarkdown(self._result[0])

    def _install(self):
        self.install_wanted = True
        self.accept()
