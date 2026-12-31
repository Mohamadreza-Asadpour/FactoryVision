"""Health + dashboard overview endpoints."""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.database.session import get_db
from backend.app.models.entities import User
from backend.app.schemas.api import DashboardOverview
from backend.app.services import analytics, model_service
from backend.app.workers.inspection_worker import get_inspection_worker
from backend.app.workers.plc_worker import plc_status

router = APIRouter(tags=["system"])

_BOOT_TIME = time.time()


@router.get("/health")
def health() -> dict[str, Any]:
    worker = get_inspection_worker()
    return {
        "status": "ok",
        "service": "FactoryVision AI",
        "version": "1.0.0",
        "uptime_s": round(time.time() - _BOOT_TIME, 1),
        "worker": worker.stats(),
        "plc": plc_status(),
        "mqtt": None,  # filled below lazily (import kept local to avoid cycles)
    }


@router.get("/system/info")
def system_info(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "boot_time": _BOOT_TIME,
        "detector_backends": model_service.availability_map(),
        "worker": get_inspection_worker().stats(),
        "plc": plc_status(),
    }


@router.get("/dashboard/overview", response_model=DashboardOverview)
def dashboard_overview(db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)
                       ) -> DashboardOverview:
    data = analytics.overview(db, uptime_s=time.time() - _BOOT_TIME)
    data["live_fps"] = 1000.0 / data["avg_processing_ms"] \
        if data["avg_processing_ms"] else None
    return DashboardOverview(**data)
