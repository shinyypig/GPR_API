from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class Settings:
    # UDP endpoints
    pc_ip: str
    pc_port: int
    fpga_ip: str
    fpga_port: int

    # Protocol constants
    expected_packet_bytes: int
    echo_marker_word: int
    aux_marker_word: int
    echo_packets_per_capture: int

    # Receiver behavior
    capture_timeout_sec: float
    udp_rcvbuf_bytes: int
    udp_sndbuf_bytes: int

    # Control commands (Host -> FPGA)
    cmd_power_off_hex: str
    cmd_power_on_hex: str

    # Buffering
    buffer_max_items: int

    # Simulator (embedded sim_fpga)
    sim_enabled: bool
    sim_captures_per_sec: float


def load_settings() -> Settings:
    cfg_path = os.getenv("GPR_CONFIG_PATH", "config.json")
    cfg = _load_json_file(cfg_path)

    return Settings(
        pc_ip=_get_str(cfg, "pc.ip", default="0.0.0.0"),
        pc_port=_get_int(cfg, "pc.port", default=1234),
        fpga_ip=_get_str(cfg, "fpga.ip", default="192.168.1.10"),
        fpga_port=_get_int(cfg, "fpga.port", default=7),
        expected_packet_bytes=_get_int(cfg, "protocol.expected_packet_bytes", default=1032),
        echo_marker_word=_get_int(cfg, "protocol.echo_marker_word", default=0xFFFF_FFFF),
        aux_marker_word=_get_int(cfg, "protocol.aux_marker_word", default=0xFFFF_FF00),
        echo_packets_per_capture=_get_int(cfg, "protocol.echo_packets_per_capture", default=20),
        capture_timeout_sec=_get_float(cfg, "protocol.capture_timeout_sec", default=0.5),
        udp_rcvbuf_bytes=_get_int(cfg, "udp_socket.rcvbuf_bytes", default=4 * 1024 * 1024),
        udp_sndbuf_bytes=_get_int(cfg, "udp_socket.sndbuf_bytes", default=1 * 1024 * 1024),
        cmd_power_off_hex=_get_str(cfg, "control.cmd_power_off_hex", default="FF FF FF 00"),
        cmd_power_on_hex=_get_str(cfg, "control.cmd_power_on_hex", default="FF FF FF 01"),
        buffer_max_items=_get_int(cfg, "buffer.max_items", default=200_000),
        sim_enabled=_get_bool(cfg, "sim.enabled", default=False),
        sim_captures_per_sec=_get_float(cfg, "sim.captures_per_sec", default=1000.0),
    )


def _load_json_file(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _get_by_path(cfg: dict[str, Any], path: str) -> Any:
    cur: Any = cfg
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _get_str(cfg: dict[str, Any], path: str, *, default: str) -> str:
    v = _get_by_path(cfg, path)
    return default if v is None else str(v)


def _get_int(cfg: dict[str, Any], path: str, *, default: int) -> int:
    v = _get_by_path(cfg, path)
    if v is None:
        return default
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    return int(str(v), 0)


def _get_float(cfg: dict[str, Any], path: str, *, default: float) -> float:
    v = _get_by_path(cfg, path)
    if v is None:
        return default
    return float(v)


def _get_bool(cfg: dict[str, Any], path: str, *, default: bool) -> bool:
    v = _get_by_path(cfg, path)
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    return s in ("1", "true", "yes", "on")
