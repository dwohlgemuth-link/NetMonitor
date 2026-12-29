"""Dark-Mode-Design: Palette, Stylesheet, Zeilen-Hover und dunkle Titelleiste."""

import ctypes
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, Qt, QTranslator
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHeaderView, QListView, QMenu, QStyledItemDelegate,
    QTableWidget,
)

ASSETS = (Path(__file__).resolve().parent / "assets").as_posix()

PAGE = "#0f0f10"
CARD = "#19191b"
RAISED = "#232326"
HOVER = "#2e2e33"
BORDER = "#2d2d31"
BORDER_STRONG = "#3d3d43"
INK = "#f4f4f2"
MUTED = "#a6a6a0"
ACCENT = "#5b86b8"      # ruhiger Akzent: Rahmen, Häkchen, Symbole
SELECTED = "#2a3647"
ROW_ALT = "#1e1e21"
ROW_HOVER = "#2a3444"

CONTROL_HEIGHT = 34  # gemeinsame Höhe aller Schaltflächen, Felder und Statusmarken
RADIUS = 8           # gemeinsamer Eckenradius der Bedienelemente

STYLE = f"""
QWidget {{ color: {INK}; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {PAGE}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 18pt; font-weight: 600; }}
QLabel#section {{ font-size: 11pt; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; font-size: 9pt; }}
QLabel#value {{ font-size: 21pt; font-weight: 600; }}
QFrame#countdown {{ background: {PAGE}; border: 1px solid {BORDER}; border-radius: {RADIUS}px; }}
QFrame#divider {{ background: {BORDER}; border: none; max-height: 1px; min-height: 1px; }}
QLabel#heading {{ font-size: 11pt; font-weight: 600; }}
QLabel#body {{ color: {MUTED}; }}
QFrame#inline {{ background: transparent; border: none; }}
QLabel#value[compact="true"] {{ font-size: 16pt; }}
QScrollArea#page {{ border: none; }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; }}

/* Standard-Button */
QPushButton {{ background: {RAISED}; border: 1px solid {BORDER_STRONG}; border-radius: {RADIUS}px;
    padding: 0 16px; min-height: {CONTROL_HEIGHT - 2}px; max-height: {CONTROL_HEIGHT - 2}px; }}
QPushButton:hover {{ background: {HOVER}; border-color: #55555d; }}
QPushButton:pressed {{ background: {CARD}; }}
QPushButton:disabled {{ color: #6d6d68; }}
QPushButton#primary {{ border-color: {ACCENT}; }}
QPushButton#primary:disabled {{ border-color: {BORDER_STRONG}; }}

/* Destructive-Button */
QPushButton#danger {{ color: #e88b8b; border-color: #5f3335; }}
QPushButton#danger:hover {{ background: #33201f; border-color: #a64a4a; }}
QPushButton#danger:disabled {{ color: #6d6d68; border-color: {BORDER_STRONG}; }}

/* Text-Link */
QPushButton#link {{ background: transparent; border: none; padding: 0; color: #8fb8e8; text-align: left;
    min-height: 22px; max-height: 22px; }}
QPushButton#link:hover {{ background: transparent; text-decoration: underline; }}
QPushButton#link:disabled {{ color: #6d6d68; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}

/* Segmented-Toggle */
QPushButton#segment {{ background: {CARD}; color: {MUTED}; border-radius: 0; }}
QPushButton#segment[side="left"] {{ border-top-left-radius: {RADIUS}px; border-bottom-left-radius: {RADIUS}px;
    border-right: none; }}
QPushButton#segment[side="mid"] {{ border-right: none; }}
QPushButton#segment[side="right"] {{ border-top-right-radius: {RADIUS}px;
    border-bottom-right-radius: {RADIUS}px; }}
QPushButton#segment:hover {{ background: {HOVER}; color: {INK}; }}
QPushButton#segment:checked {{ background: {SELECTED}; color: {INK}; }}

QDateTimeEdit {{ background: {RAISED}; border: 1px solid {BORDER_STRONG}; border-radius: {RADIUS}px;
    padding: 0 12px; min-height: {CONTROL_HEIGHT - 2}px; max-height: {CONTROL_HEIGHT - 2}px;
    selection-background-color: #3f6590; }}
QDateTimeEdit:hover {{ border-color: #66666f; }}
QDateTimeEdit:focus {{ border-color: {ACCENT}; }}
QDateTimeEdit::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none;
    width: 30px; }}
QDateTimeEdit::down-arrow {{ image: url({ASSETS}/down.svg); width: 12px; height: 12px; }}
QCalendarWidget QWidget {{ background: {RAISED}; alternate-background-color: {RAISED}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {CARD}; }}
QCalendarWidget QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 5px 10px; }}
QCalendarWidget QToolButton:hover {{ background: {HOVER}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
QCalendarWidget QAbstractItemView {{ background: {RAISED}; selection-background-color: #3f6590;
    selection-color: {INK}; outline: none; }}
QCalendarWidget QAbstractItemView:disabled {{ color: #6d6d68; }}
QCalendarWidget QSpinBox {{ min-height: 24px; max-height: 24px; }}

QComboBox, QSpinBox {{ background: {RAISED}; border: 1px solid {BORDER_STRONG}; border-radius: {RADIUS}px;
    padding: 0 12px; min-height: {CONTROL_HEIGHT - 2}px; max-height: {CONTROL_HEIGHT - 2}px; }}
QComboBox:hover, QSpinBox:hover {{ border-color: #66666f; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url({ASSETS}/down.svg); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {BORDER_STRONG};
    border-radius: 10px; padding: 5px; outline: none; }}
QComboBox QAbstractItemView::item {{ padding: 7px 10px; border-radius: 7px; min-height: 20px; }}
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{ background: {SELECTED}; }}
QLineEdit {{ background: {RAISED}; border: 1px solid {BORDER_STRONG}; border-radius: {RADIUS}px;
    padding: 0 12px; min-height: {CONTROL_HEIGHT - 2}px; max-height: {CONTROL_HEIGHT - 2}px;
    selection-background-color: #3f6590; }}
QLineEdit:hover {{ border-color: #66666f; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit[invalid="true"] {{ border-color: #a64a4a; }}
QScrollArea#page > QWidget > QWidget {{ background: {PAGE}; }}
QSpinBox {{ padding-right: 28px; min-width: 56px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 24px; border: none;
    background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; margin: 2px 4px 0 0; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 4px 2px 0; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {HOVER}; border-radius: 5px; }}
QSpinBox::up-arrow {{ image: url({ASSETS}/up.svg); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url({ASSETS}/down.svg); width: 10px; height: 10px; }}

QCheckBox {{ spacing: 9px; padding: 4px 2px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid #75756f; border-radius: 6px;
    background: {RAISED}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: #3f6590; border-color: {ACCENT};
    image: url({ASSETS}/check.svg); }}

QTabWidget::pane {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px;
    border-top-left-radius: 0; top: -1px; }}
QTabWidget::tab-bar {{ left: 0; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; border: 1px solid transparent;
    border-bottom-color: {BORDER}; border-top-left-radius: {RADIUS}px; border-top-right-radius: {RADIUS}px;
    padding: 0 18px; height: {CONTROL_HEIGHT - 2}px; margin-right: 2px; }}
QTabBar::tab:hover {{ background: #161618; color: {INK}; }}
QTabBar::tab:selected {{ background: {CARD}; color: {INK}; border-color: {BORDER};
    border-bottom-color: {CARD}; }}

QTableWidget {{ background: transparent; alternate-background-color: {ROW_ALT}; border: none;
    outline: none; selection-background-color: {SELECTED}; selection-color: {INK}; }}
QTableWidget::item {{ padding: 0 8px; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {RAISED}; color: {MUTED}; border: none; padding: 8px 10px;
   
    font-size: 9pt; font-weight: 600; }}
QHeaderView::section:first {{ border-top-left-radius: 8px; border-bottom-left-radius: 8px; }}
QHeaderView::section:last {{ border-top-right-radius: 8px; border-bottom-right-radius: 8px; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: #4a4a51; border-radius: 4px; min-height: 34px; min-width: 34px; }}
QScrollBar::handle:hover {{ background: #6a6a73; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{ background: {RAISED}; border: 1px solid {BORDER_STRONG}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 8px 22px; border-radius: 7px; }}
QMenu::item:selected {{ background: {SELECTED}; }}
QMenu::separator {{ height: 1px; background: {BORDER_STRONG}; margin: 5px 8px; }}
QTextBrowser {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {RADIUS}px; padding: 8px; }}
QToolTip {{ background: {RAISED}; color: {INK}; border: 1px solid {BORDER_STRONG}; padding: 6px 8px; }}
"""


def apply_theme(app):
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.Window, PAGE), (QPalette.WindowText, INK), (QPalette.Base, CARD),
        (QPalette.AlternateBase, ROW_ALT), (QPalette.Text, INK), (QPalette.Button, RAISED),
        (QPalette.ButtonText, INK), (QPalette.Highlight, SELECTED),
        (QPalette.HighlightedText, INK), (QPalette.Link, "#6da7ec"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


_translator = None


def apply_qt_language(app, language: str):
    """Qt-eigene Texte (Kontextmenüs der Eingabefelder, Standardschaltflächen) in der App-Sprache."""
    global _translator
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None
    if language != "en":  # Englisch ist in Qt eingebaut
        translator = QTranslator(app)
        if translator.load(f"qtbase_{language}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
            app.installTranslator(translator)
            _translator = translator


def dark_title_bar(widget):
    value = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(widget.winId())), 20, ctypes.byref(value), ctypes.sizeof(value))


def round_popup(popup):
    """Ohne dies schimmern hinter abgerundeten Menüs eckige Fensterränder durch."""
    popup.setWindowFlags(popup.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    popup.setAttribute(Qt.WA_TranslucentBackground)


def combo_box() -> QComboBox:
    box = QComboBox()
    box.setView(QListView())
    round_popup(box.view().window())
    return box


def menu() -> QMenu:
    result = QMenu()
    round_popup(result)
    return result


class _RowHover(QStyledItemDelegate):
    def paint(self, painter, option, index):
        if index.row() == self.parent().hover_row:
            painter.fillRect(option.rect, QColor(ROW_HOVER))
        super().paint(painter, option, index)


class Table(QTableWidget):
    """Tabelle ohne Gitter mit Zebrazeilen und Hervorhebung der ganzen Zeile unter der Maus."""

    def __init__(self, headers, stretch: int, numeric=(), optional=()):
        super().__init__(0, len(headers))
        self.hover_row = -1
        self.numeric = frozenset(numeric)  # rechtsbündige Zahlenspalten
        self.stretch = stretch
        self._widths = {}
        self.optional = tuple(optional)  # bei Platzmangel in dieser Reihenfolge ausgeblendet
        self.setHorizontalHeaderLabels(headers)
        self.setItemDelegate(_RowHover(self))
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(34)
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setHighlightSections(False)
        # Nie ResizeToContents: dabei misst Qt nach jeder einzelnen Zelle alle Spalten neu, bei
        # einigen hundert Zeilen blockiert das die Oberfläche minutenlang. fit() misst einmal.
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setSectionResizeMode(stretch, QHeaderView.Stretch)
        for column in range(len(headers)):
            side = Qt.AlignRight if column in self.numeric else Qt.AlignLeft
            self.horizontalHeaderItem(column).setTextAlignment(side | Qt.AlignVCenter)

    def fit(self):
        """Eine Spalte füllt die Breite. Reicht der Platz nicht, werden erst Nebenspalten
        ausgeblendet (sie stehen weiter im CSV-Export), danach wird gescrollt."""
        header = self.horizontalHeader()
        widths = [max(self.sizeHintForColumn(c), header.sectionSizeHint(c))
                  if not self.isColumnHidden(c) else self._widths.get(c, 0)
                  for c in range(self.columnCount())]
        self._widths = dict(enumerate(widths))
        needed, hidden = sum(widths), set()
        for column in self.optional:
            if needed <= self.viewport().width():
                break
            hidden.add(column)
            needed -= widths[column]
        for column in self.optional:
            self.setColumnHidden(column, column in hidden)
        mode = QHeaderView.Stretch if needed <= self.viewport().width() else QHeaderView.Interactive
        if header.sectionResizeMode(self.stretch) != mode:
            header.setSectionResizeMode(self.stretch, mode)
        for column, width in enumerate(widths):
            if column not in hidden and (column != self.stretch or mode == QHeaderView.Interactive):
                self.setColumnWidth(column, width)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def _set_hover(self, row: int):
        if row != self.hover_row:
            self.hover_row = row
            self.viewport().update()

    def mouseMoveEvent(self, event):
        self._set_hover(self.rowAt(int(event.position().y())))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._set_hover(-1)
        super().leaveEvent(event)
