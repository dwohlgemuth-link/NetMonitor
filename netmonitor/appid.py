"""Windows-Anwendungskennung (AppUserModelID): Name und Logo im Kopf der Benachrichtigungen.

Die Kennung wird nur in der Registry beschrieben, nicht an die Startmenü-Verknüpfung gehängt:
Sonst zeigte die Taskleiste das feste Symbol der Verknüpfung statt des Statussymbols.
"""

import ctypes
import logging
import winreg
from pathlib import Path

from . import config

APP_ID = "DWohlgemuthLink.NetMonitor"  # wie in installer/NetMonitor.iss
DISPLAY_NAME = "NetMonitor"
KEY = r"Software\Classes\AppUserModelId"
LOGO = Path(__file__).resolve().parent / "assets" / "app.png"


def register(app_id: str = APP_ID, logo: Path = LOGO, overwrite: bool = config.FROZEN):
    """Anzeigename und Logo für die Kennung hinterlegen (nur für den eigenen Benutzer).

    Beim Start aus dem Quelltext bleibt ein vorhandener Eintrag der installierten App erhalten.
    """
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, f"{KEY}\\{app_id}", 0,
                                winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            for name, value in (("DisplayName", DISPLAY_NAME), ("IconUri", str(logo))):
                try:
                    present = winreg.QueryValueEx(key, name)[0]
                except FileNotFoundError:
                    present = None
                if present is None or (overwrite and present != value):
                    winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    except OSError as error:  # ohne Eintrag laufen die Meldungen trotzdem, nur schlichter
        logging.warning("Anwendungskennung: %s", error)


def use(app_id: str = APP_ID):
    """Diesen Prozess der Kennung zuordnen; muss vor dem ersten Fenster geschehen."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
