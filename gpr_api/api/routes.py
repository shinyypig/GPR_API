from __future__ import annotations

import struct
import time
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"ok": True, "ts": int(time.time())}


@router.get("/buffer/status")
def buffer_status(request: Request) -> dict:
    return request.app.state.buffer.status()


class DrainReq(BaseModel):
    format: Literal["json", "bin"] = Field(default="bin")
    max_items: int = Field(default=5000, ge=1, le=200_000)
    timeout_ms: int = Field(default=0, ge=0, le=60_000)


@router.post("/frames/drain")
def frames_drain(request: Request, body: DrainReq):
    buf = request.app.state.buffer
    items = buf.drain(max_items=body.max_items, timeout_sec=body.timeout_ms / 1000.0)

    if body.format == "json":
        return {
            "items": [
                {
                    "capture_id": f.capture_id,
                    "ts": f.ts,
                    "echo": {
                        "sample_format": "int16",
                        "count": len(f.echo_samples),
                        "samples": f.echo_samples,
                    },
                    "aux": {
                        "gps": {
                            "lat_e7": f.aux_lat_e7,
                            "lon_e7": f.aux_lon_e7,
                            "alt_mm": f.aux_alt_mm,
                            "fix_type": f.aux_fix_type,
                            "sat_cnt": f.aux_sat_cnt,
                        },
                        "wheel": {
                            "ticks_total": f.aux_ticks_total,
                            "ticks_delta": f.aux_ticks_delta,
                        },
                    },
                }
                for f in items
            ]
        }

    if not items:
        return Response(content=b"", media_type="application/octet-stream")

    def gen():
        for f in items:
            echo_count = len(f.echo_samples)
            header = struct.pack(
                "<IIdIiiiIIIi4I",
                64 + 2 * echo_count,  # record_bytes
                f.capture_id & 0xFFFF_FFFF,
                float(f.ts),
                echo_count & 0xFFFF_FFFF,
                int(f.aux_lat_e7),
                int(f.aux_lon_e7),
                int(f.aux_alt_mm),
                int(f.aux_fix_type) & 0xFFFF_FFFF,
                int(f.aux_sat_cnt) & 0xFFFF_FFFF,
                int(f.aux_ticks_total) & 0xFFFF_FFFF,
                int(f.aux_ticks_delta),
                0,
                0,
                0,
                0,
            )
            yield header
            # i16 little-endian echo samples
            yield struct.pack("<" + "h" * echo_count, *f.echo_samples)

    return StreamingResponse(gen(), media_type="application/octet-stream")


@router.get("/debug/frame/latest/meta")
def debug_latest_frame_meta(request: Request) -> dict:
    frame = request.app.state.buffer.latest()
    if frame is None:
        return {"available": False}
    return {
        "available": True,
        "capture_id": frame.capture_id,
        "ts": frame.ts,
        "echo": {"sample_format": "int16", "count": len(frame.echo_samples)},
        "aux": {
            "gps": {
                "lat_e7": frame.aux_lat_e7,
                "lon_e7": frame.aux_lon_e7,
                "alt_mm": frame.aux_alt_mm,
                "fix_type": frame.aux_fix_type,
                "sat_cnt": frame.aux_sat_cnt,
            },
            "wheel": {"ticks_total": frame.aux_ticks_total, "ticks_delta": frame.aux_ticks_delta},
        },
    }


@router.get("/debug/frame/latest")
def debug_latest_frame(
    request: Request,
    max_samples: int | None = Query(default=5000, ge=1, le=200_000),
) -> dict:
    frame = request.app.state.buffer.latest()
    if frame is None:
        return {"available": False}
    samples = frame.echo_samples
    if max_samples is not None and len(samples) > max_samples:
        samples = samples[:max_samples]
    return {
        "available": True,
        "capture_id": frame.capture_id,
        "ts": frame.ts,
        "echo": {"sample_format": "int16", "count": len(frame.echo_samples), "samples": samples},
        "aux": {
            "gps": {
                "lat_e7": frame.aux_lat_e7,
                "lon_e7": frame.aux_lon_e7,
                "alt_mm": frame.aux_alt_mm,
                "fix_type": frame.aux_fix_type,
                "sat_cnt": frame.aux_sat_cnt,
            },
            "wheel": {"ticks_total": frame.aux_ticks_total, "ticks_delta": frame.aux_ticks_delta},
        },
    }


class PowerReq(BaseModel):
    state: Literal["on", "off"]


@router.post("/fpga/power")
def fpga_power(request: Request, body: PowerReq) -> dict:
    ctl = request.app.state.controller
    if body.state == "on":
        ctl.power_on()
    else:
        ctl.power_off()
    return {"ok": True}
