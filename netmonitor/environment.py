"""Messumgebung: verwendeter Netzwerkadapter (LAN oder WLAN) und IPv4/IPv6-Erreichbarkeit."""

import json
import platform
import socket
import subprocess
import sys

from .i18n import N_, tr

_ADAPTER_COMMAND = (
    "$r = Get-NetRoute -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue | "
    "Sort-Object { $_.RouteMetric + (Get-NetIPInterface -InterfaceIndex $_.ifIndex "
    "-AddressFamily IPv4).InterfaceMetric } | Select-Object -First 1; "
    "$a = Get-NetAdapter -InterfaceIndex $r.ifIndex; "
    "$ip = Get-NetIPAddress -InterfaceIndex $r.ifIndex -AddressFamily IPv4 | Select-Object -First 1; "
    "[pscustomobject]@{ InterfaceDescription = $a.InterfaceDescription; "
    "PhysicalMediaType = $a.PhysicalMediaType; LinkSpeed = $a.LinkSpeed; "
    "DriverVersion = $a.DriverVersionString; LocalIPv4 = $ip.IPAddress; Gateway = $r.NextHop } | "
    "ConvertTo-Json -Compress"
)

_HOSTS = {
    socket.AF_INET: ("1.1.1.1", "8.8.8.8"),
    socket.AF_INET6: ("2606:4700:4700::1111", "2001:4860:4860::8888"),
}


def parse_adapter(output: str) -> dict:
    try:
        data = json.loads(output)

        def value(key):
            return str(data.get(key) or N_("unbekannt"))

        media = str(data.get("PhysicalMediaType") or "")
        medium = "LAN" if media == "802.3" else "WLAN" if "802.11" in media else media or N_("unbekannt")
        return {"adapter": value("InterfaceDescription"), "medium": medium,
                "link_speed": value("LinkSpeed").replace("bps", "bit/s"),
                "driver": value("DriverVersion"), "local_ipv4": value("LocalIPv4"),
                "gateway": value("Gateway")}
    except (ValueError, AttributeError):
        return dict.fromkeys(
            ("adapter", "medium", "link_speed", "driver", "local_ipv4", "gateway"), N_("unbekannt"))


def windows_version() -> str:
    return (f"Windows {platform.release()} {platform.win32_edition()}"
            f" (Build {sys.getwindowsversion().build})")


def adapter_info() -> dict:
    """Adapter der Standardroute, so wie Windows ihn meldet."""
    try:
        output = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _ADAPTER_COMMAND],
            capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        output = ""
    return parse_adapter(output)


def reachable(family: int) -> bool:
    """TCP-Verbindung auf Port 443 zu mindestens einem der beiden Ziele."""
    for host in _HOSTS[family]:
        try:
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                sock.settimeout(1.5)
                sock.connect((host, 443))
                return True
        except OSError:
            continue
    return False


def check() -> dict:
    return dict(adapter_info(), ipv4=int(reachable(socket.AF_INET)), ipv6=int(reachable(socket.AF_INET6)))


def describe(info: dict) -> str:
    def state(ok):
        return tr("erreichbar") if ok else tr("nicht erreichbar")

    return (f"{tr(info['medium'])} ({tr(info['adapter'])}, {tr(info['link_speed'])}), "
            f"IPv4 {state(info['ipv4'])}, IPv6 {state(info['ipv6'])}")
