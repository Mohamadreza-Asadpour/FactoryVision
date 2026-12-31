"""AI model registry endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, require_capability
from backend.app.database.session import get_db
from backend.app.models.entities import User
from backend.app.schemas.api import AIModelIn
from backend.app.services import model_service

router = APIRouter(prefix="/models", tags=["models"])


@router.get("")
def list_models(db: Session = Depends(get_db),
                user: User = Depends(get_current_user)) -> dict[str, Any]:
    rows = db.query(model_service.AIModel).order_by(
        model_service.AIModel.status.desc(),
        model_service.AIModel.created_at.desc()).all()
    return {
        "models": [{
            "id": r.id, "name": r.name, "version": r.version,
            "format": r.format, "path": r.path, "input_size": r.input_size,
            "class_names": r.class_names,
            "confidence_threshold": r.confidence_threshold,
            "iou_threshold": r.iou_threshold, "status": r.status,
            "is_demo": r.is_demo, "notes": r.notes, "metrics": r.metrics or {},
            "created_at": r.created_at.isoformat(),
            "availability": model_service.row_availability(r),
        } for r in rows],
        "backends": model_service.availability_map(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def register_model(body: AIModelIn, db: Session = Depends(get_db),
                   user: User = Depends(require_capability("manage_models"))
                   ) -> dict[str, Any]:
    try:
        row = model_service.register_model(db, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return {"id": row.id, "name": row.name, "version": row.version,
            "status": row.status}


@router.post("/{model_id}/activate")
def activate_model(model_id: int, db: Session = Depends(get_db),
                   user: User = Depends(require_capability("manage_models"))
                   ) -> dict[str, Any]:
    try:
        row = model_service.activate_model(db, model_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return {"id": row.id, "name": row.name, "version": row.version,
            "status": row.status}
