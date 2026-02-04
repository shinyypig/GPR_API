from __future__ import annotations

import socket
import threading
from dataclasses import dataclass

from gpr_api.core.settings import Settings


@dataclass(frozen=True, slots=True)
class UdpEndpoint:
    ip: str
    port: int


class FpgaController:
    def __init__(self, *, settings: Settings) -> None:
        self._settings = settings
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, int(settings.udp_sndbuf_bytes))
        self._lock = threading.Lock()

    def power_on(self) -> None:
        self.send_hex(self._settings.cmd_power_on_hex)

    def power_off(self) -> None:
        self.send_hex(self._settings.cmd_power_off_hex)

    def send_hex(self, hex_str: str) -> None:
        cleaned = hex_str.replace("_", " ").replace("0x", "").replace("0X", "")
        cleaned = "".join(cleaned.split())
        payload = bytes.fromhex(cleaned)
        with self._lock:
            self._sock.sendto(payload, (self._settings.fpga_ip, self._settings.fpga_port))

    def close(self) -> None:
        with self._lock:
            self._sock.close()

