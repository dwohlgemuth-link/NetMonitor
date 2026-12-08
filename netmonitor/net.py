"""Ping (ICMP) über die Windows-API und eigene DNS-Abfrage per UDP.

Kein ping.exe: damit gibt es keine Konsolenfenster, keine sprachabhängige
Textausgabe und es sind keine Administratorrechte nötig.
"""

import ctypes
import os
import socket
import struct
from ctypes import wintypes

_iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)


class _IpOptionInformation(ctypes.Structure):
    _fields_ = [
        ("Ttl", ctypes.c_ubyte),
        ("Tos", ctypes.c_ubyte),
        ("Flags", ctypes.c_ubyte),
        ("OptionsSize", ctypes.c_ubyte),
        ("OptionsData", ctypes.c_void_p),
    ]


class _IcmpEchoReply(ctypes.Structure):
    _fields_ = [
        ("Address", wintypes.ULONG),
        ("Status", wintypes.ULONG),
        ("RoundTripTime", wintypes.ULONG),
        ("DataSize", wintypes.USHORT),
        ("Reserved", wintypes.USHORT),
        ("Data", ctypes.c_void_p),
        ("Options", _IpOptionInformation),
    ]


_iphlpapi.IcmpCreateFile.restype = wintypes.HANDLE
_iphlpapi.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
_iphlpapi.IcmpSendEcho.argtypes = [
    wintypes.HANDLE, wintypes.ULONG, ctypes.c_void_p, wintypes.WORD,
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
]
_iphlpapi.IcmpSendEcho.restype = wintypes.DWORD


# Windows prüft den Ablauf eines Echo-Requests nur in einem Raster von 500 ms und bricht dadurch
# bis zu 500 ms früher ab als verlangt (bei verlangten 800 ms oft schon nach wenigen 10 ms).
_TIMER_GRID_MS = 500


def api_timeout(timeout_ms: int) -> int:
    """Wartezeit für die Windows-API, mit der sicher mindestens timeout_ms gewartet wird."""
    return (-(-timeout_ms // _TIMER_GRID_MS) + 1) * _TIMER_GRID_MS


def ping(ip: str, timeout_ms: int) -> float | None:
    """Ein Echo-Request. Latenz in ms oder None, wenn nicht innerhalb von timeout_ms beantwortet."""
    handle = _iphlpapi.IcmpCreateFile()
    if handle in (None, wintypes.HANDLE(-1).value):
        return None
    try:
        address = struct.unpack("<L", socket.inet_aton(ip))[0]
        payload = b"netmonitor-echo-0123456789abcdef"
        size = ctypes.sizeof(_IcmpEchoReply) + len(payload) + 64
        buffer = ctypes.create_string_buffer(size)
        count = _iphlpapi.IcmpSendEcho(
            handle, address, payload, len(payload), None, buffer, size, api_timeout(timeout_ms)
        )
        if not count:
            return None
        reply = _IcmpEchoReply.from_buffer(buffer)
        # Status != 0 z. B. "Ziel nicht erreichbar" vom Router: zählt als Verlust.
        if reply.Status != 0 or reply.RoundTripTime > timeout_ms:
            return None
        return float(reply.RoundTripTime)
    finally:
        _iphlpapi.IcmpCloseHandle(handle)


def default_gateway(destination: str = "1.1.1.1") -> str | None:
    """Gateway der Route ins Internet (GetBestRoute), oder None."""
    row = (wintypes.DWORD * 14)()  # MIB_IPFORWARDROW; Feld 3 ist der nächste Hop
    address = struct.unpack("<L", socket.inet_aton(destination))[0]
    if _iphlpapi.GetBestRoute(wintypes.DWORD(address), wintypes.DWORD(0), ctypes.byref(row)) or not row[3]:
        return None
    return socket.inet_ntoa(struct.pack("<L", row[3]))


def _skip_name(data: bytes, pos: int) -> int:
    while data[pos]:
        if data[pos] & 0xC0 == 0xC0:  # Kompressionszeiger
            return pos + 2
        pos += data[pos] + 1
    return pos + 1


def parse_dns_reply(data: bytes) -> tuple[int, str | None]:
    """(Antwortcode, erste IPv4-Adresse oder None)."""
    _, flags, questions, answers = struct.unpack_from(">HHHH", data)
    pos = 12
    for _ in range(questions):
        pos = _skip_name(data, pos) + 4
    for _ in range(answers):
        pos = _skip_name(data, pos)
        rtype, _, _, length = struct.unpack_from(">HHIH", data, pos)
        pos += 10
        if rtype == 1 and length == 4:
            return flags & 0x0F, socket.inet_ntoa(data[pos:pos + 4])
        pos += length
    return flags & 0x0F, None


def dns_query(server: str, domain: str, timeout_s: float, attempts: int = 2):
    """A-Abfrage direkt an einen DNS-Server, ohne Windows-Cache. None = keine Antwort.

    Zwei Versuche, damit ein einzelnes verlorenes Paket nicht als DNS-Ausfall zählt.
    """
    name = b"".join(bytes([len(p)]) + p.encode("ascii") for p in domain.split(".")) + b"\0"
    for _ in range(attempts):
        query_id = os.urandom(2)
        packet = query_id + struct.pack(">HHHHH", 0x0100, 1, 0, 0, 0) + name + struct.pack(">HH", 1, 1)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout_s / attempts)
            try:
                sock.connect((server, 53))
                sock.send(packet)
                data = sock.recv(1024)
                if data[:2] == query_id:
                    return parse_dns_reply(data)
            except (OSError, IndexError, struct.error):
                continue
    return None


class DnsCheck:
    """Prüft den DNS-Server des Routers, unabhängig von den in Windows eingetragenen Servern.

    Bekannte Namen beantwortet der Router aus seinem Cache. Deshalb wird regelmäßig
    zusätzlich ein zufälliger Name erfragt, für den er beim Provider nachfragen muss
    ("gibt es nicht" ist dabei eine gültige Antwort).
    """

    UPSTREAM_EVERY = 10  # Zyklen (ca. 30 s); nach einem Fehler in jedem Zyklus

    def __init__(self, server: str, names: tuple[str, ...]):
        self.server, self.names = server, names
        self._count = 0
        self._upstream_ok = True

    def check(self, timeout_s: float) -> bool:
        due = self._count % self.UPSTREAM_EVERY == 0 or not self._upstream_ok
        first = self._count % len(self.names)
        self._count += 1
        if due:
            reply = dns_query(self.server, f"nm-{os.urandom(5).hex()}.{self.names[first]}", timeout_s)
            self._upstream_ok = reply is not None and reply[0] in (0, 3)
            if not self._upstream_ok:
                return False
        # Erst wenn keiner der Namen auflösbar ist, gilt DNS als ausgefallen.
        for offset in range(len(self.names)):
            reply = dns_query(self.server, self.names[(first + offset) % len(self.names)], timeout_s)
            if reply is None:
                return False  # Server schweigt: nicht noch einmal warten
            if reply[0] == 0 and reply[1]:
                return True
        return False
