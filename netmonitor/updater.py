"""Update-Prüfung über die GitHub-Releases.

Gelesen wird nur die öffentliche Release-API; übertragen werden dabei IP-Adresse und
Programmversion, sonst nichts. Installiert wird ausschließlich ein Setup, dessen Größe
und SHA-256-Prüfsumme mit den Angaben von GitHub übereinstimmen.

Verhalten wie in Sonos Windows Bridge: Neben der Versionsnummer wird erkannt, wenn dieselbe
Version neu veröffentlicht wurde. Installierte Kopien vergleichen die Prüfsumme ihres Setups,
portable den Commit ihres Builds mit dem Commit des Release-Tags.
"""

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from . import __version__, config
from .i18n import tr

API_URL = f"https://api.github.com/repos/{config.REPOSITORY}/"
WEB_PREFIX = f"https://github.com/{config.REPOSITORY}/"
RELEASES_URL = WEB_PREFIX + "releases"
SETUP_SUFFIX = "-win-x64-Setup.exe"
PORTABLE_SUFFIX = "-win-x64-portable.zip"
BUILD_COMMIT_FILE = Path(__file__).with_name("build-commit.txt")  # schreibt build-release.ps1
INSTALL_ARGUMENTS = ("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1")
HEADERS = {"User-Agent": f"NetMonitor/{__version__}", "Accept": "application/vnd.github+json"}


@dataclass(frozen=True)
class Asset:
    url: str
    size: int
    sha256: str | None
    updated_at: str


@dataclass(frozen=True)
class Release:
    """Ein Release auf GitHub; die Adressen sind bereits geprüft."""

    tag: str
    version: str
    notes: str
    page_url: str
    setup: Asset | None
    portable: Asset | None

    @property
    def build(self) -> str:
        """Kennung der veröffentlichten Dateien; ändert sich, wenn sie neu hochgeladen werden."""
        assets = [asset for asset in (self.setup, self.portable) if asset]
        return next((a.sha256 for a in assets if a.sha256), None) or next(
            (a.updated_at for a in assets if a.updated_at), "")

    @property
    def installable(self) -> bool:
        return bool(self.setup and self.setup.sha256 and self.setup.size)


def version_tuple(text: str) -> tuple | None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return tuple(int(part) for part in match.groups()) if match else None


def is_installed(app_dir: Path = config.APP_DIR) -> bool:
    """Der Installer legt seinen Uninstaller neben die App; die portable Version hat keinen."""
    return config.FROZEN and (app_dir / "unins000.exe").exists()


def _trusted(url) -> str | None:
    return url if isinstance(url, str) and url.startswith(WEB_PREFIX) else None


def parse_release(data: dict) -> Release | None:
    """Antwort der Release-API auswerten. None = ohne gültige Versionsnummer oder Entwurf."""
    tag = str(data.get("tag_name", ""))
    version = version_tuple(tag)
    if version is None or data.get("draft") or data.get("prerelease"):
        return None
    found = {}
    for item in data.get("assets") or []:
        url = _trusted(item.get("browser_download_url"))
        for suffix in (SETUP_SUFFIX, PORTABLE_SUFFIX):
            if url and str(item.get("name", "")).endswith(suffix):
                match = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", str(item.get("digest") or ""))
                found[suffix] = Asset(url, int(item.get("size") or 0), match.group(1).lower() if match else None,
                                      str(item.get("updated_at") or ""))
    return Release(tag, ".".join(map(str, version)), str(data.get("body") or "").strip(),
                   _trusted(data.get("html_url")) or RELEASES_URL,
                   found.get(SETUP_SUFFIX), found.get(PORTABLE_SUFFIX))


def _open(path: str, accept: str = HEADERS["Accept"], timeout: float = 15):
    request = urllib.request.Request(API_URL + path, headers={**HEADERS, "Accept": accept})
    return urllib.request.urlopen(request, timeout=timeout)


def fetch(tag: str | None = None) -> Release | None:
    """Das Release zum Tag, ohne Tag das neueste; None, wenn es keines gibt.

    Wirft OSError/ValueError, wenn GitHub nicht erreichbar ist oder Unbrauchbares liefert.
    """
    path = "releases/latest" if tag is None else f"releases/tags/{urllib.parse.quote(tag, safe='')}"
    try:
        with _open(path) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    release = parse_release(data)
    if release is None:
        raise ValueError(tr("Release ohne gültige Versionsnummer."))
    return release


def commit_of(tag: str) -> str | None:
    """Commit, auf den das Release-Tag zeigt; None, wenn GitHub ihn nicht nennt."""
    try:
        with _open(f"commits/{urllib.parse.quote(tag, safe='')}", "application/vnd.github.sha") as response:
            sha = response.read(100).decode("ascii", "replace").strip()
    except urllib.error.HTTPError:
        return None
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None


def build_commit(path: Path = BUILD_COMMIT_FILE) -> str | None:
    """Commit, aus dem diese App gebaut wurde; None beim Start aus dem Quelltext."""
    try:
        sha = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None


def installed_setup_hash() -> str | None:
    """Prüfsumme des Setups, mit dem diese Installation angelegt wurde (schreibt der Installer)."""
    if not is_installed():
        return None
    try:
        text = (config.APP_DIR / "setup.sha256").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    return text if len(text) == 64 else None


def is_rebuilt(release: Release, current: str, setup_hash: str | None, commit: str | None,
               remote_commit=commit_of) -> bool:
    """Wurde dieselbe Version neu veröffentlicht?"""
    if version_tuple(release.version) != version_tuple(current):
        return False
    if release.setup and release.setup.sha256 and setup_hash:
        return setup_hash.lower() != release.setup.sha256
    if not commit:
        return False
    remote = remote_commit(release.tag)
    return bool(remote) and remote.lower() != commit.lower()


def check() -> tuple[Release | None, bool]:
    """(neuestes Release, wurde die eigene Version neu gebaut)."""
    release = fetch()
    if release is None:
        return None, False
    return release, is_rebuilt(release, __version__, installed_setup_hash(), build_commit())


def state(release: Release | None, rebuilt: bool, skipped_version: str, skipped_build: str,
          current: str = __version__) -> str:
    """none | current | skipped | available | rebuilt"""
    if release is None:
        return "none"
    newer = version_tuple(release.version) > version_tuple(current)
    if not newer and not rebuilt:
        return "current"
    if (release.version, release.build) == (skipped_version, skipped_build):
        return "skipped"
    return "available" if newer else "rebuilt"


def _lock_file(path: Path):
    """Datei so öffnen, dass sie bis zum Programmende niemand verändern oder ersetzen kann."""
    create = ctypes.windll.kernel32.CreateFileW
    create.restype = wintypes.HANDLE
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    handle = create(str(path), 0x80000000, 0x1, None, 3, 0, None)  # GENERIC_READ, nur Lesen teilen
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError()
    return handle


def download(release: Release, progress=lambda percent: None, timeout: float = 60) -> Path:
    """Setup in einen neuen Temp-Ordner laden und die Größe prüfen."""
    if not release.installable:
        raise ValueError(tr("Für dieses Release gibt es kein prüfbares Setup."))
    root = Path(tempfile.gettempdir()) / "NetMonitor-Update"
    shutil.rmtree(root, ignore_errors=True)  # alte Downloads; noch benutzte bleiben bis zum nächsten Mal
    folder = root / uuid.uuid4().hex
    folder.mkdir(parents=True)
    path = folder / f"NetMonitor-v{release.version}{SETUP_SUFFIX}"
    request = urllib.request.Request(release.setup.url, headers={"User-Agent": HEADERS["User-Agent"]})
    received, expected = 0, release.setup.size
    with urllib.request.urlopen(request, timeout=timeout) as response, open(path, "wb") as target:
        if not response.url.startswith("https://"):
            raise ValueError(tr("Download wurde auf eine unsichere Adresse umgeleitet."))
        while chunk := response.read(1 << 16):
            received += len(chunk)
            if received > expected:
                break
            target.write(chunk)
            progress(100 * received / expected)
    if received != expected:
        path.unlink(missing_ok=True)
        raise ValueError(tr("Der Download ist unvollständig oder beschädigt."))
    return path


def verify(path: Path, sha256: str) -> bool:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 16):
            digest.update(chunk)
    return digest.hexdigest() == sha256.lower()


def install(release: Release, progress=lambda percent: None):
    """Laden, prüfen, Setup starten. Der Installer beendet die App über --quit und startet sie neu."""
    path = download(release, progress)
    lock = _lock_file(path)
    if not verify(path, release.setup.sha256):
        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(lock))
        path.unlink(missing_ok=True)
        raise ValueError(tr("Der Download ist unvollständig oder beschädigt."))
    if config.FROZEN:  # das Setup und die neu gestartete App dürfen nichts vom laufenden Prozess erben
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    subprocess.Popen([str(path), *INSTALL_ARGUMENTS], close_fds=True, env=environment)
