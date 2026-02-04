from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from gpr_api.core.settings import load_settings
from gpr_api.runtime.buffer import FrameBuffer
from gpr_api.runtime.fpga_control import FpgaController
from gpr_api.runtime.udp_receiver import UdpFrameReceiver
from gpr_api.sim.fpga_sim import Endpoint, FpgaSimulator

from .routes import router as api_router
from .viewer import router as viewer_router


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = load_settings()
    buffer = FrameBuffer(max_items=settings.buffer_max_items)
    receiver = UdpFrameReceiver(settings=settings, buffer=buffer)
    controller = FpgaController(settings=settings)
    simulator: FpgaSimulator | None = None

    if settings.sim_enabled:
        sim_target_ip = settings.pc_ip if settings.pc_ip != "0.0.0.0" else "127.0.0.1"
        simulator = FpgaSimulator(
            pc_endpoints=[Endpoint(sim_target_ip, settings.pc_port)],
            echo_marker=settings.echo_marker_word,
            aux_marker=settings.aux_marker_word,
            packets_per_capture=settings.echo_packets_per_capture,
            words_per_packet=settings.expected_packet_bytes // 4,
            captures_per_sec=settings.sim_captures_per_sec,
            start_streaming=True,
        )
        simulator.start()

    receiver.start()
    app.state.settings = settings
    app.state.buffer = buffer
    app.state.receiver = receiver
    app.state.controller = controller
    app.state.simulator = simulator
    try:
        yield
    finally:
        receiver.stop()
        controller.close()
        if simulator is not None:
            simulator.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="GPR API", version="0.2.0", lifespan=_lifespan)
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(viewer_router)
    return app
