#!/usr/bin/env python3
"""Receive UDP frames from the FPGA and plot each completed capture in a browser."""

from __future__ import annotations

import socket
import threading
import time
from typing import List, Tuple

from dash import Dash, dcc, html, ctx
from dash.dependencies import Input, Output
import plotly.graph_objects as go

# Network / plotting configuration (edit as needed).
LOCAL_IP = "0.0.0.0"
LOCAL_PORT = 1234
FPGA_IP = "192.168.1.10"
FPGA_PORT = 7
HTTP_HOST = "0.0.0.0"
HTTP_PORT = 8050
EXPECTED_FRAME_BYTES = 1032
MARKER_WORD = 0xFFFF_FFFF
CAPTURE_TIMEOUT_SEC = 0.5
PAYLOAD_HEX = "FF FF FF 00"
CMD_POWER_DOWN = bytes.fromhex("FF FF FF 00")
CMD_POWER_UP = bytes.fromhex("FF FF FF 01")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def words_from_bytes(data: bytes) -> List[int]:
    if len(data) % 4:
        return []
    return [int.from_bytes(data[i : i + 4], "big") for i in range(0, len(data), 4)]


def _sign12(value: int) -> int:
    return value - 0x1000 if value & 0x800 else value


def decode_word(word: int) -> Tuple[int, int]:
    return (_sign12(word & 0x0FFF), _sign12((word >> 16) & 0x0FFF))


class CaptureStore:
    """Keeps the ongoing capture and the last completed capture for plotting."""

    def __init__(self) -> None:
        self._current: List[int] = []
        self._latest: List[int] = []
        self._timestamp: float | None = None
        self._frames: int = 0
        self._last_frame_ts: float | None = None
        self._lock = threading.Lock()

    def _reset_capture(self) -> None:
        self._current = []
        self._frames = 0
        self._last_frame_ts = None

    def handle_frame(self, words: List[int]) -> None:
        if not words:
            return

        with self._lock:
            now = time.time()

            # If a capture is in progress but hasn't received data for a while,
            # drop the partial capture to re-sync.
            if (
                self._frames > 0
                and self._last_frame_ts is not None
                and (now - self._last_frame_ts) > CAPTURE_TIMEOUT_SEC
            ):
                log(
                    f"Capture timed out after {self._frames} frame(s); "
                    "discarding partial capture."
                )
                self._reset_capture()

            start = words[0] == MARKER_WORD

            if start:
                # New capture marker: publish previous one (if any) and reset.
                if self._current:
                    self._latest = list(self._current)
                    self._timestamp = now
                    log(
                        f"Capture accepted: {len(self._current)} samples "
                        f"across {self._frames} frame(s)."
                    )
                self._current = []
                self._frames = 1
                payload = words[1:]  # skip marker word
            else:
                # If no capture in progress, ignore stray frames until marker.
                if self._frames == 0:
                    return
                self._frames += 1
                payload = words

            for word in payload:
                lo, hi = decode_word(word)
                self._current.append(lo)
                self._current.append(hi)

            self._last_frame_ts = now

    def snapshot(self) -> Tuple[List[int], float | None]:
        with self._lock:
            return list(self._latest), self._timestamp


def udp_thread(client: UDPClient, store: CaptureStore) -> None:
    payload = bytes.fromhex(PAYLOAD_HEX)
    client.send(payload)
    log(
        f"Listening on {LOCAL_IP}:{LOCAL_PORT} "
        f"-> sending {len(payload)} bytes to {FPGA_IP}:{FPGA_PORT}"
    )
    log(
        f"Using start marker 0x{MARKER_WORD:08X}; "
        f"timeout {CAPTURE_TIMEOUT_SEC}s, RCVBUF={client._sock.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)} bytes"
    )

    while True:
        data, addr = client.recv()
        if FPGA_IP and addr[0] != FPGA_IP:
            continue
        # Quick sanity log for malformed frames; keep quiet otherwise.
        words = words_from_bytes(data)
        if not words:
            log(f"Ignoring malformed frame ({len(data)} bytes).")
            continue
        # Auxiliary/telemetry packet (e.g., GPS / wheel ticks) begins with 0xFFFFFF00.
        # Ignore it here to avoid polluting the echo capture plot.
        if words[0] == 0xFFFF_FF00:
            continue
        if len(data) != EXPECTED_FRAME_BYTES:
            log(
                f"Frame len {len(data)}B != expected {EXPECTED_FRAME_BYTES}B "
                "(using it anyway)."
            )
        store.handle_frame(words)


def make_fig(samples: List[int]) -> go.Figure:
    fig = go.Figure()
    if samples:
        fig.add_trace(go.Scatter(y=samples, mode="lines", line=dict(color="#1f77b4")))
    fig.update_layout(
        template="plotly_dark",
        margin=dict(l=30, r=20, t=40, b=30),
        xaxis_title="Sample index",
        yaxis_title="ADC code (12-bit signed)",
        yaxis=dict(range=[-2048, 2048]),
    )
    return fig


class UDPClient:
    """Shared UDP socket so RX thread and control buttons use the same source port."""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # Enlarge receive buffer to reduce UDP drops at high rate.
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        # Size up send buffer as well to avoid blocking when sending commands.
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 * 1024 * 1024)
        self._sock.bind((LOCAL_IP, LOCAL_PORT))
        self._lock = threading.Lock()

    def send(self, payload: bytes) -> None:
        with self._lock:
            self._sock.sendto(payload, (FPGA_IP, FPGA_PORT))

    def recv(self) -> Tuple[bytes, Tuple[str, int]]:
        return self._sock.recvfrom(16 * 1024)

    def close(self) -> None:
        with self._lock:
            self._sock.close()


def run_dashboard(store: CaptureStore, client: UDPClient) -> None:
    app = Dash(__name__, use_async=False)  # force sync dispatch for Flask 3/Werkzeug
    app.layout = html.Div(
        [
            html.H3("Ground Penetrating Radar – Capture Viewer"),
            html.Div(id="status"),
            html.Div(
                [
                    html.Button("ADC OFF (FFFF_FF00)", id="btn-power-down", n_clicks=0),
                    html.Button(
                        "ADC ON (FFFF_FF01)",
                        id="btn-power-up",
                        n_clicks=0,
                        style={"marginLeft": "12px"},
                    ),
                    html.Div(
                        "No control command sent yet.",
                        id="control-status",
                        style={"marginTop": "8px"},
                    ),
                ],
                style={"marginBottom": "16px"},
            ),
            dcc.Graph(id="plot"),
            dcc.Interval(id="poll", interval=100, n_intervals=0),
        ],
        style={"maxWidth": "900px", "margin": "0 auto"},
    )

    @app.callback(
        Output("plot", "figure"),
        Output("status", "children"),
        Input("poll", "n_intervals"),
    )
    def update(_n: int) -> Tuple[go.Figure, str]:
        samples, ts = store.snapshot()
        if not samples:
            return make_fig([]), "Waiting for a completed capture..."
        ts_s = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else "N/A"
        status = f"Last capture: {ts_s} | {len(samples)} samples"
        return make_fig(samples), status

    @app.callback(
        Output("control-status", "children"),
        Input("btn-power-down", "n_clicks"),
        Input("btn-power-up", "n_clicks"),
        prevent_initial_call=True,
    )
    def send_control(_pd_clicks: int, _pu_clicks: int) -> str:
        trigger = ctx.triggered_id
        if trigger == "btn-power-down":
            client.send(CMD_POWER_DOWN)
            msg = "Sent FFFF_FF00 (power down)."
        elif trigger == "btn-power-up":
            client.send(CMD_POWER_UP)
            msg = "Sent FFFF_FF01 (power up)."
        else:
            msg = "No control command sent."
        log(msg)
        return f"{msg} @ {time.strftime('%H:%M:%S')}"

    log(f"Open http://{HTTP_HOST}:{HTTP_PORT} (forward the port if using SSH).")
    app.run(host=HTTP_HOST, port=HTTP_PORT, debug=False)


def main() -> None:
    store = CaptureStore()
    client = UDPClient()
    threading.Thread(target=udp_thread, args=(client, store), daemon=True).start()
    try:
        run_dashboard(store, client)
    except KeyboardInterrupt:
        log("Stopping.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
