"""FactoryVision AI - FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.api.router import api_router
from backend.app.core.config import settings
from backend.app.core.logging import get_logger, setup_logging
from backend.app.database.init_db import init_db
from backend.app.mqtt.service import get_mqtt_service
from backend.app.services import model_service
from backend.app.websocket.manager import get_ws_manager
from backend.app.workers.inspection_worker import get_inspection_worker
from backend.app.workers.plc_worker import plc_status, start_embedded_plc

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging("DEBUG" if settings.env == "development" else "INFO")
    settings.ensure_dirs()
    init_db()
    model_service.sync_registry_to_db(_db_session_factory())
    get_inspection_worker()
    if settings.plc_embedded:
        started = start_embedded_plc()
        logger.info("Embedded PLC simulator: %s", "started" if started else "off")
    logger.info("MQTT: %s", get_mqtt_service().status())
    yield
    # graceful shutdown of background loops is handled by daemon threads
    logger.info("FactoryVision AI shutting down")


def _db_session_factory():
    from backend.app.database.session import SessionLocal
    return SessionLocal()


app = FastAPI(
    title=settings.api_title,
    description="Intelligent Quality Control for Modern Manufacturing - "
                "industrial AI inspection platform API",
    version=settings.api_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev convenience; restrict for production deployments
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

# Inspection images are served read-only for the dashboard (demo setup).
# A production deployment should serve them through an authenticated
# gateway or pre-signed URLs instead.
settings.ensure_dirs()
app.mount("/media", StaticFiles(directory=str(settings.storage_dir)),
          name="media")
