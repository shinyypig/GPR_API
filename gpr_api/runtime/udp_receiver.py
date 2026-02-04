from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from gpr_api.core.settings import Settings
from gpr_api.protocol.udp_words import (
    AuxInfo,
    decode_word_to_samples,
    parse_aux_words,
    words_from_bytes_be,
)
from gpr_api.runtime.buffer import Frame, FrameBuffer


@dataclass(slots=True)
class ReceiverStats:
    packets_total: int = 0
    packets_malformed: int = 0
    packets_unknown: int = 0
    frames_completed: int = 0
    frames_dropped_partial: int = 0
    last_packet_ts: float | None = None


class UdpFrameReceiver:
    def __init__(self, *, settings: Settings, buffer: FrameBuffer) -> None:
        self._settings = settings
        self._buffer = buffer
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, int(settings.udp_rcvbuf_bytes))
        self._sock.bind((settings.pc_ip, settings.pc_port))
        self._sock.settimeout(0.2)

        self._stats = ReceiverStats()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        self._capture_id = 0
        self._in_capture = False
        self._echo_packets = 0
        self._samples: List[int] = []
        self._last_echo_ts: float | None = None

    @property
    def stats(self) -> ReceiverStats:
        return self._stats

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="udp-recv", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        try:
            self._sock.close()
        except OSError:
            pass

    def _reset_partial(self) -> None:
        if self._in_capture:
            self._stats.frames_dropped_partial += 1
        self._in_capture = False
        self._echo_packets = 0
        self._samples = []
        self._last_echo_ts = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                data, _addr = self._sock.recvfrom(64 * 1024)
            except socket.timeout:
                self._check_timeout()
                continue
            except OSError:
                return

            now = time.time()
            self._stats.packets_total += 1
            self._stats.last_packet_ts = now

            words = words_from_bytes_be(data)
            if not words:
                self._stats.packets_malformed += 1
                continue

            head = words[0] & 0xFFFF_FFFF
            if head == self._settings.echo_marker_word:
                self._start_capture(words, now)
                continue

            if head == self._settings.aux_marker_word:
                self._handle_aux(words, now)
                continue

            if self._in_capture:
                self._append_echo(words, now)
                continue

            self._stats.packets_unknown += 1

    def _check_timeout(self) -> None:
        if not self._in_capture or self._last_echo_ts is None:
            return
        if (time.time() - self._last_echo_ts) > self._settings.capture_timeout_sec:
            self._reset_partial()

    def _start_capture(self, words: List[int], now: float) -> None:
        # New marker always starts a new capture; drop any partial capture.
        if self._in_capture:
            self._reset_partial()
        self._in_capture = True
        self._echo_packets = 1
        self._samples = []
        self._last_echo_ts = now

        payload_words = words[1:]
        for w in payload_words:
            s0, s1 = decode_word_to_samples(w)
            self._samples.append(s0)
            self._samples.append(s1)

    def _append_echo(self, words: List[int], now: float) -> None:
        if not self._in_capture:
            return
        self._echo_packets += 1
        self._last_echo_ts = now

        if self._echo_packets > self._settings.echo_packets_per_capture:
            # Protocol expects a fixed count; drop to re-sync on next marker.
            self._reset_partial()
            return

        for w in words:
            s0, s1 = decode_word_to_samples(w)
            self._samples.append(s0)
            self._samples.append(s1)

        # Wait for the AUX packet to complete the frame.

    def _handle_aux(self, words: List[int], now: float) -> None:
        if not (self._in_capture and self._echo_packets == self._settings.echo_packets_per_capture):
            # AUX packet without a complete echo capture is ignored.
            self._reset_partial()
            return

        aux = parse_aux_words(words)
        self._capture_id += 1
        frame = Frame(
            capture_id=self._capture_id,
            ts=now,
            echo_samples=self._samples,
            aux_lat_e7=aux.lat_e7,
            aux_lon_e7=aux.lon_e7,
            aux_alt_mm=aux.alt_mm,
            aux_fix_type=aux.fix_type,
            aux_sat_cnt=aux.sat_cnt,
            aux_ticks_total=aux.ticks_total,
            aux_ticks_delta=aux.ticks_delta,
        )
        self._buffer.push(frame)
        self._stats.frames_completed += 1
        self._reset_partial()
