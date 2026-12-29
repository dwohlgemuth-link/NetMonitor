"""Ookla Speedtest CLI: einrichten, ausführen, planen."""

import hashlib
import io
import json
import logging
import random
import shutil
import subprocess
import threading
import time
import urllib.request
import zipfile

from . import config, contract, environment, net
from .i18n import N_, tr

log = logging.getLogger(__name__)

INVALID_VALUES = contract.INVALID_VALUES
CLI_PATH = config.TOOLS_DIR / "speedtest.exe"
CLI_URL = "https://install.speedtest.net/app/cli/ookla-speedtest-1.2.0-win64.zip"
CLI_SHA256 = "13e3d888b845d301a556419e31f14ab9bff57e3f06089ef2fd3bdc9ba6841efa"


def ensure_cli() -> str:
    """Pfad zur speedtest.exe; lädt sie bei Bedarf von Ookla und prüft die Prüfsumme."""
    if CLI_PATH.exists():
        return str(CLI_PATH)
    found = shutil.which("speedtest")
    # Das Python-Paket "speedtest-cli" legt ebenfalls eine speedtest.exe an.
    if found and "python" not in found.lower():
        return found
    with urllib.request.urlopen(CLI_URL, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != CLI_SHA256:
        raise RuntimeError(tr("Prüfsumme des Speedtest-CLI-Downloads stimmt nicht"))
    config.TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        CLI_PATH.write_bytes(archive.read("speedtest.exe"))
    return str(CLI_PATH)


def parse_result(stdout: str, stderr: str) -> dict:
    """Liefert die Messwerte oder wirft RuntimeError mit der Meldung der CLI."""
    errors = []
    for line in (stdout + "\n" + stderr).splitlines():
        try:
            data = json.loads(line)
        except ValueError:
            if line.strip():
                errors.append(line.strip())
            continue
        if data.get("type") == "result":
            ping = data.get("ping", {})
            down, up = data.get("download", {}), data.get("upload", {})
            interface = data.get("interface", {})
            # Die CLI meldet gelegentlich einen Überlauf (-2^63) statt einer Datenrate.
            if down["bandwidth"] < 0 or up["bandwidth"] < 0:
                raise RuntimeError(tr(INVALID_VALUES))
            return {
                "ip_version": "IPv6" if ":" in str(interface.get("internalIp", "")) else "IPv4",
                "vpn": int(bool(interface.get("isVpn"))),
                "down_mbps": down["bandwidth"] * 8 / 1e6,
                "up_mbps": up["bandwidth"] * 8 / 1e6,
                "ping_ms": ping.get("latency"),
                "jitter_ms": ping.get("jitter"),
                "down_loaded_ms": down.get("latency", {}).get("iqm"),
                "up_loaded_ms": up.get("latency", {}).get("iqm"),
                "packet_loss": data.get("packetLoss"),
                "server": "{} ({})".format(
                    data.get("server", {}).get("name", "?"),
                    data.get("server", {}).get("location", "?"),
                ),
                "url": data.get("result", {}).get("url"),
            }
        message = data.get("message") or data.get("error")
        if message:
            errors.append(str(message))
    raise RuntimeError("; ".join(errors[-3:]) or tr("Keine Antwort der Speedtest CLI"))


def interval_seconds(schedule: dict, rng=random) -> float | None:
    """Abstand bis zum nächsten automatischen Test (None = nur manuell)."""
    def clamp(minutes):
        return min(60, max(1, int(minutes)))

    if schedule.get("mode") == "fixed":
        return clamp(schedule["minutes"]) * 60.0
    if schedule.get("mode") == "random":
        low, high = sorted((clamp(schedule["min"]), clamp(schedule["max"])))
        return rng.uniform(low * 60.0, high * 60.0)
    return None


class SpeedtestRunner(threading.Thread):
    def __init__(self, db, settings, monitor):
        super().__init__(name="speedtest", daemon=True)
        self.db = db
        self.settings = settings
        self.monitor = monitor
        self.running = False
        self.version = 0  # zählt hoch, sobald ein neues Ergebnis in der DB steht
        self._request = threading.Event()
        self._stop_event = threading.Event()
        self._process = None
        self._disturbed_at = 0.0
        self.next_due = None
        last = db.speedtests(limit=1)
        interval = interval_seconds(settings.get("speedtest_schedule"))
        if interval is not None:
            due = last[0]["ts"] + interval if last else 0
            self.next_due = max(due, time.time() + 20)

    def reschedule(self):
        """Neu planen, ab jetzt (nach einem Test oder geänderten Einstellungen)."""
        interval = interval_seconds(self.settings.get("speedtest_schedule"))
        self.next_due = None if interval is None else time.time() + interval

    def paused(self) -> bool:
        """Automatik pausiert bei Störungen und kurz danach."""
        if self.monitor.disturbed():
            self._disturbed_at = time.monotonic()
            return True
        return time.monotonic() - self._disturbed_at < config.SPEEDTEST_STABLE_S

    def request_now(self):
        self._request.set()

    def stop(self):
        self._stop_event.set()
        self._request.set()
        process = self._process
        if process and process.poll() is None:
            process.kill()

    def run(self):
        while not self._stop_event.is_set():
            manual = self._request.wait(1.0)
            self._request.clear()
            if self._stop_event.is_set():
                break
            if not self.settings.get("ookla_consent"):
                continue
            paused = self.paused()  # jede Sekunde prüfen, damit die Wartezeit stimmt
            due = self.next_due
            auto = due is not None and time.time() >= due and not paused
            if manual or auto:
                try:
                    self._measure(N_("manuell") if manual else N_("automatisch"))
                except Exception:
                    log.exception("Speedtest-Fehler")

    def _offline(self) -> bool:
        return all(net.ping(ip, 1500) is None for ip in (config.WAN_IP, config.WAN2_IP))

    def _measure(self, trigger: str):
        started = time.time()
        generation = self.monitor.reset_generation
        record = {"ts": started, "mode": self.settings.get("mode"), "trigger": trigger}
        self.running = True
        self.monitor.speedtest_running.set()
        try:
            exe = ensure_cli()
            self._process = subprocess.Popen(
                [exe, "--format=json", "--progress=no", "--accept-license", "--accept-gdpr"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            try:
                stdout, stderr = self._process.communicate(timeout=150)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.communicate()
                raise RuntimeError(tr("Zeitüberschreitung nach 150 s"))
            result = parse_result(stdout, stderr)
            adapter = environment.adapter_info()
            record.update(result, ok=1, medium=adapter["medium"], link_speed=adapter["link_speed"])
            record["status"] = contract.evaluate(
                record["down_mbps"], record["up_mbps"], config.CONTRACT,
                record["mode"], record["medium"], record["vpn"])
            log.info("Speedtest: %.1f / %.1f Mbit/s, %s (%s, %s, %s)", record["down_mbps"],
                     record["up_mbps"], record["status"], record["medium"], record["link_speed"],
                     record["ip_version"])
        except Exception as error:
            if self._stop_event.is_set():
                return
            log.warning("Speedtest fehlgeschlagen: %s", error)
            reason = (tr(" (keine Internetverbindung)") if self._offline() else f": {str(error)[:200]}")
            record.update(ok=0, status=contract.FAILED + reason)
        finally:
            self._process = None
            self.running = False
            self.monitor.speedtest_finished()
            self.reschedule()
        if generation == self.monitor.reset_generation:  # sonst inzwischen zurückgesetzt
            self.db.add_speedtest(record)
            self.version += 1
