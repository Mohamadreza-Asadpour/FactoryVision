"""Production line management + PLC/MQTT status endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.database.session import get_db
from backend.app.models.entities import Camera, Inspection, ProductionLine, User
from backend.app.mqtt.service import get_mqtt_service
from backend.app.services import camera_sim
from backend.app.workers.inspection_worker import get_inspection_worker
from backend.app.workers.plc_worker import plc_status

router = APIRouter(prefix="/lines", tags=["lines"])


@router.get("")
def list_lines(db: Session = Depends(get_db),
               user: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    mqtt_status = get_mqtt_service().status()
    out: list[dict[str, Any]] = []
    for line in db.query(ProductionLine).all():
        camera = db.query(Camera).filter_by(line_id=line.id).first()
        total = (db.query(func.count(Inspection.id))
                 .filter(Inspection.line_id == line.id,
                         Inspection.inspected_at >= since).scalar() or 0)
        passed = (db.query(func.count(Inspection.id))
                  .filter(Inspection.line_id == line.id,
                          Inspection.inspected_at >= since,
                          Inspection.result == "PASS").scalar() or 0)
        out.append({
            "code": line.code, "name": line.name, "location": line.location,
            "status": line.status,
            "camera_code": camera.code if camera else "",
            "camera_online": bool(camera.is_online) if camera else False,
            "throughput_last_hour": total,
            "pass_rate_last_hour": round(passed / total, 4) if total else None,
            "plc": plc_status() if line.code == "line01" else {},
            "mqtt": mqtt_status,
        })
    return out


@router.get("/simulator/status")
def simulator_status(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "camera": camera_sim.get_simulated_camera().info(),
        "worker": get_inspection_worker().stats(),
        "mqtt": get_mqtt_service().status(),
        "plc": plc_status(),
    }
