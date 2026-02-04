from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from gpr_api.core.settings import load_settings
from gpr_api.runtime.buffer import FrameBuffer
from gpr_api.runtime.fpga_control import FpgaController
from gpr_api.runtime.udp_receiver import UdpFrameReceiver

from .routes import router as api_router
from .viewer import router as viewer_router


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = load_settings()
    buffer = FrameBuffer(max_items=settings.buffer_max_items)
    receiver = UdpFrameReceiver(settings=settings, buffer=buffer)
    controller = FpgaController(settings=settings)

    receiver.start()
    app.state.settings = settings
    app.state.buffer = buffer
    app.state.receiver = receiver
    app.state.controller = controller
    try:
        yield
    finally:
        receiver.stop()
        controller.close()


def create_app() -> FastAPI:
    app = FastAPI(title="GPR API", version="0.2.0", lifespan=_lifespan)
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(viewer_router)
    return app
