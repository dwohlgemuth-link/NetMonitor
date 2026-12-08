"""Windows-Autostart über HKCU\\...\\Run (nur für den eigenen Benutzer, ohne Adminrechte)."""

import sys
import winreg
from pathlib import Path

from . import config

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "NetMonitor"


def command() -> str:
    if config.FROZEN:
        return f'"{sys.executable}" --minimized'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{config.APP_DIR / "netmonitor.pyw"}" --minimized'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.QueryValueEx(key, NAME)
        return True
    except FileNotFoundError:
        return False


def set_enabled(enabled: bool):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
