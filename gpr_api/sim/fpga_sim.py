from __future__ import annotations

import math
import socket
import threading
import time
from dataclasses import dataclass
from typing import List

from gpr_api.protocol.udp_words import AuxInfo, encode_samples_to_word, words_to_bytes_be


@dataclass(frozen=True, slots=True)
class Endpoint:
    ip: str
    port: int


def _clamp_int12(x: float) -> int:
    v = int(round(x))
    if v < -2048:
        return -2048
    if v > 2047:
        return 2047
    return v


class FpgaSimulator:
    def __init__(
        self,
        *,
        pc_endpoints: List[Endpoint],
        echo_marker: int = 0xFFFF_FFFF,
        aux_marker: int = 0xFFFF_FF00,
        packets_per_capture: int = 20,
        words_per_packet: int = 258,
        captures_per_sec: float = 1000.0,
        start_streaming: bool = True,
    ) -> None:
        self._pcs = list(pc_endpoints)
        self._echo_marker = echo_marker & 0xFFFF_FFFF
        self._aux_marker = aux_marker & 0xFFFF_FFFF
        self._packets_per_capture = int(packets_per_capture)
        self._words_per_packet = int(words_per_packet)
        self._captures_per_sec = float(captures_per_sec)

        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        self._streaming = start_streaming
        self._lock = threading.Lock()

        self._capture_seq = 0
        self._wheel_ticks_total = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._data_loop, name="fpga-sim", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        try:
            self._sock.close()
        except OSError:
            pass

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def set_streaming(self, enabled: bool) -> None:
        with self._lock:
            self._streaming = bool(enabled)

    def streaming(self) -> bool:
        with self._lock:
            return self._streaming

    def set_rate(self, captures_per_sec: float) -> None:
        with self._lock:
            self._captures_per_sec = float(captures_per_sec)

    def rate(self) -> float:
        with self._lock:
            return self._captures_per_sec

    def status(self) -> dict:
        return {
            "running": self.is_running(),
            "streaming": self.streaming(),
            "captures_per_sec": self.rate(),
            "pc_endpoints": [{"ip": ep.ip, "port": ep.port} for ep in self._pcs],
        }

    def _data_loop(self) -> None:
        next_ts = time.perf_counter()
        while not self._stop.is_set():
            with self._lock:
                cps = self._captures_per_sec
                streaming = self._streaming
            period = 1.0 / cps if cps and cps > 0 else 0.0

            if streaming:
                self._send_one_capture()

            next_ts += period
            if period > 0:
                sleep = next_ts - time.perf_counter()
                if sleep > 0:
                    time.sleep(sleep)

    def _send_one_capture(self) -> None:
        self._capture_seq += 1
        echo_samples = self._make_echo_samples(self._capture_seq)

        sample_idx = 0

        # Echo packet 1: marker + (words_per_packet-1) data words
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

        # Aux packet: 1 packet with fixed fields
        aux = self._make_aux()
        aux_words = [0] * self._words_per_packet
        aux_words[0] = self._aux_marker
        aux_words[1] = 0  # CAPTURE_SEQ (currently fixed to 0 in protocol)
        aux_words[2] = aux.lat_e7 & 0xFFFF_FFFF
        aux_words[3] = aux.lon_e7 & 0xFFFF_FFFF
        aux_words[4] = aux.alt_mm & 0xFFFF_FFFF
        aux_words[5] = aux.fix_type & 0xFFFF_FFFF
        aux_words[6] = aux.sat_cnt & 0xFFFF_FFFF
        aux_words[7] = aux.ticks_total & 0xFFFF_FFFF
        aux_words[8] = aux.ticks_delta & 0xFFFF_FFFF
        self._send(words_to_bytes_be(aux_words))

    def _send(self, payload: bytes) -> None:
        for ep in self._pcs:
            self._sock.sendto(payload, (ep.ip, ep.port))

    def _make_echo_samples(self, seq: int) -> List[int]:
        total_words = (self._words_per_packet - 1) + (self._packets_per_capture - 1) * self._words_per_packet
        total_samples = total_words * 2
        amp = 1200.0
        f = 8.0
        phase = (seq % 360) * math.pi / 180.0
        out: List[int] = []
        for i in range(total_samples):
            x = i / max(1, total_samples - 1)
            y = amp * math.sin(2 * math.pi * f * x + phase)
            out.append(_clamp_int12(y))
        return out

    def _make_aux(self) -> AuxInfo:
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

