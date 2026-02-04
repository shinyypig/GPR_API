from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional


@dataclass(frozen=True, slots=True)
class Frame:
    capture_id: int
    ts: float
    echo_samples: List[int]
    aux_lat_e7: int
    aux_lon_e7: int
    aux_alt_mm: int
    aux_fix_type: int
    aux_sat_cnt: int
    aux_ticks_total: int
    aux_ticks_delta: int


class FrameBuffer:
    def __init__(self, *, max_items: int) -> None:
        self._max_items = max_items
        self._items: Deque[Frame] = deque()
        self._latest: Frame | None = None
        self._dropped_total: int = 0
        self._cond = threading.Condition()

    def push(self, frame: Frame) -> None:
        with self._cond:
            while len(self._items) >= self._max_items:
                self._items.popleft()
                self._dropped_total += 1
            self._items.append(frame)
            self._latest = frame
            self._cond.notify_all()

    def status(self) -> dict:
        with self._cond:
            queued = len(self._items)
            oldest = self._items[0].capture_id if queued else None
            newest = self._items[-1].capture_id if queued else None
            return {
                "buffer": {
                    "queued": queued,
                    "oldest_capture_id": oldest,
                    "newest_capture_id": newest,
                    "dropped_total": self._dropped_total,
                }
            }

    def drain(self, *, max_items: int, timeout_sec: float) -> List[Frame]:
        with self._cond:
            if not self._items and timeout_sec > 0:
                self._cond.wait(timeout=timeout_sec)
            n = min(max_items, len(self._items))
            out: List[Frame] = []
            for _ in range(n):
                out.append(self._items.popleft())
            return out

    def latest(self) -> Frame | None:
        with self._cond:
            return self._latest
