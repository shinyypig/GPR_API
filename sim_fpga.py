#!/usr/bin/env python3

from __future__ import annotations

import argparse
import math
import socket
import threading
import time
from dataclasses import dataclass
from typing import List, Tuple

from gpr_api.protocol.udp_words import (
    AuxInfo,
    build_aux_words,
    encode_samples_to_word,
    words_to_bytes_be,
)


@dataclass(frozen=True, slots=True)
class Endpoint:
    ip: str
    port: int


def _parse_endpoint(s: str) -> Endpoint:
    if ":" not in s:
        raise argparse.ArgumentTypeError("endpoint must be ip:port")
    ip, port_s = s.rsplit(":", 1)
    return Endpoint(ip=ip, port=int(port_s))


def _clamp_int12(x: float) -> int:
    v = int(round(x))
    if v < -2048:
        return -2048
    if v > 2047:
        return 2047
    return v


class FpgaSim:
    def __init__(
        self,
        *,
        pc_endpoints: List[Endpoint],
        cmd_listen: Endpoint,
        echo_marker: int,
        aux_marker: int,
        packets_per_capture: int,
        words_per_packet: int,
        captures_per_sec: float,
        respect_control: bool,
        start_on: bool,
    ) -> None:
        self._pcs = pc_endpoints
        self._cmd_listen = cmd_listen
        self._echo_marker = echo_marker
        self._aux_marker = aux_marker
        self._packets_per_capture = packets_per_capture
        self._words_per_packet = words_per_packet
        self._captures_per_sec = captures_per_sec
        self._respect_control = respect_control
        self._streaming = start_on

        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._cmd_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._cmd_sock.bind((cmd_listen.ip, cmd_listen.port))
        self._stop = threading.Event()

        self._capture_seq = 0
        self._wheel_ticks_total = 0

    def run(self) -> None:
        threading.Thread(target=self._control_loop, name="fpga-sim-ctl", daemon=True).start()
        self._data_loop()

    def stop(self) -> None:
        self._stop.set()
        try:
            self._cmd_sock.close()
        except OSError:
            pass

    def _control_loop(self) -> None:
        while not self._stop.is_set():
            try:
                data, _addr = self._cmd_sock.recvfrom(2048)
            except OSError:
                return
            if not self._respect_control:
                continue
            if data == bytes.fromhex("FF FF FF 00"):
                self._streaming = False
            elif data == bytes.fromhex("FF FF FF 01"):
                self._streaming = True

    def _data_loop(self) -> None:
        period = 1.0 / self._captures_per_sec if self._captures_per_sec > 0 else 0.0
        next_ts = time.perf_counter()
        while not self._stop.is_set():
            if self._streaming:
                self._send_one_capture()
            next_ts += period
            if period > 0:
                sleep = next_ts - time.perf_counter()
                if sleep > 0:
                    time.sleep(sleep)

    def _send_one_capture(self) -> None:
        self._capture_seq += 1
        echo_samples = self._make_echo_samples(self._capture_seq)

        # Build echo packets: 1 marker packet + (packets_per_capture-1) data packets
        sample_idx = 0
        # Packet 1: marker + (words_per_packet-1) data words
        words = [self._echo_marker]
        for _ in range(self._words_per_packet - 1):
            w = encode_samples_to_word(echo_samples[sample_idx], echo_samples[sample_idx + 1])
            sample_idx += 2
            words.append(w)
        self._send(words_to_bytes_be(words))

        # Remaining echo packets: full words_per_packet data words
        for _pkt in range(self._packets_per_capture - 1):
            words = []
            for _ in range(self._words_per_packet):
                w = encode_samples_to_word(echo_samples[sample_idx], echo_samples[sample_idx + 1])
                sample_idx += 2
                words.append(w)
            self._send(words_to_bytes_be(words))

        aux = self._make_aux()
        aux_words = build_aux_words(
            aux_marker=self._aux_marker,
            capture_seq=0,
            aux=aux,
            total_words=self._words_per_packet,
        )
        self._send(words_to_bytes_be(aux_words))

    def _send(self, payload: bytes) -> None:
        for ep in self._pcs:
            self._sock.sendto(payload, (ep.ip, ep.port))

    def _make_echo_samples(self, seq: int) -> List[int]:
        # Must match protocol: 10318 samples per capture (for 20 packets * 1032B each).
        total_words = (self._words_per_packet - 1) + (self._packets_per_capture - 1) * self._words_per_packet
        total_samples = total_words * 2
        amp = 1200.0
        f = 8.0  # cycles across one capture
        phase = (seq % 360) * math.pi / 180.0
        out: List[int] = []
        for i in range(total_samples):
            x = i / max(1, total_samples - 1)
            y = amp * math.sin(2 * math.pi * f * x + phase)
            out.append(_clamp_int12(y))
        return out

    def _make_aux(self) -> AuxInfo:
        # Fake GPS around a fixed point; wheel ticks increase each capture.
        lat_e7 = int(31.2304 * 1e7)
        lon_e7 = int(121.4737 * 1e7)
        alt_mm = 12000
        fix_type = 2
        sat_cnt = 12
        ticks_delta = 3
        self._wheel_ticks_total = (self._wheel_ticks_total + ticks_delta) & 0xFFFF_FFFF
        return AuxInfo(
            lat_e7=lat_e7,
            lon_e7=lon_e7,
            alt_mm=alt_mm,
            fix_type=fix_type,
            sat_cnt=sat_cnt,
            ticks_total=self._wheel_ticks_total,
            ticks_delta=ticks_delta,
        )


def main() -> None:
    p = argparse.ArgumentParser(description="FPGA UDP simulator (echo + aux).")
    p.add_argument(
        "--pc",
        action="append",
        type=_parse_endpoint,
        default=[Endpoint("127.0.0.1", 1234)],
        help="PC receive endpoint ip:port (repeatable). Default: 127.0.0.1:1234",
    )
    p.add_argument(
        "--cmd-listen",
        type=_parse_endpoint,
        default=Endpoint("0.0.0.0", 7),
        help="Listen ip:port for control commands. Default: 0.0.0.0:7",
    )
    p.add_argument("--captures-per-sec", type=float, default=100.0)
    p.add_argument("--respect-control", action="store_true", help="Honor FF FF FF 00/01 power off/on.")
    p.add_argument("--start-off", action="store_true", help="Start with streaming disabled.")
    args = p.parse_args()

    sim = FpgaSim(
        pc_endpoints=args.pc,
        cmd_listen=args.cmd_listen,
        echo_marker=0xFFFF_FFFF,
        aux_marker=0xFFFF_FF00,
        packets_per_capture=20,
        words_per_packet=258,
        captures_per_sec=args.captures_per_sec,
        respect_control=bool(args.respect_control),
        start_on=not bool(args.start_off),
    )
    try:
        sim.run()
    except KeyboardInterrupt:
        pass
    finally:
        sim.stop()


if __name__ == "__main__":
    main()
