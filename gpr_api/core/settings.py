from __future__ import annotations

import os
from dataclasses import dataclass


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or value == "" else value


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return int(value, 0)


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return float(value)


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


def load_settings() -> Settings:
    return Settings(
        pc_ip=_env_str("GPR_PC_IP", "0.0.0.0"),
        pc_port=_env_int("GPR_PC_PORT", 1234),
        fpga_ip=_env_str("GPR_FPGA_IP", "127.0.0.1"),
        fpga_port=_env_int("GPR_FPGA_PORT", 7),
        expected_packet_bytes=_env_int("GPR_EXPECTED_PACKET_BYTES", 1032),
        echo_marker_word=_env_int("GPR_ECHO_MARKER_WORD", 0xFFFF_FFFF),
        aux_marker_word=_env_int("GPR_AUX_MARKER_WORD", 0xFFFF_FF00),
        echo_packets_per_capture=_env_int("GPR_ECHO_PACKETS_PER_CAPTURE", 20),
        capture_timeout_sec=_env_float("GPR_CAPTURE_TIMEOUT_SEC", 0.5),
        udp_rcvbuf_bytes=_env_int("GPR_UDP_RCVBUF_BYTES", 4 * 1024 * 1024),
        udp_sndbuf_bytes=_env_int("GPR_UDP_SNDBUF_BYTES", 1 * 1024 * 1024),
        cmd_power_off_hex=_env_str("GPR_CMD_POWER_OFF_HEX", "FF FF FF 00"),
        cmd_power_on_hex=_env_str("GPR_CMD_POWER_ON_HEX", "FF FF FF 01"),
        buffer_max_items=_env_int("GPR_BUFFER_MAX_ITEMS", 200_000),
    )

