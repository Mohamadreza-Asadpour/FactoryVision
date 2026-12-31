"""System settings endpoints (key-value store, grouped)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, require_capability
from backend.app.database.session import get_db
from backend.app.models.entities import Setting, User
from backend.app.schemas.api import SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def get_settings(db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)) -> dict[str, Any]:
    rows = db.query(Setting).order_by(Setting.category, Setting.key).all()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault(r.category, []).append({
            "key": r.key, "value": r.value, "description": r.description,
            "updated_at": r.updated_at.isoformat(),
        })
    return {"groups": grouped}


@router.put("")
def update_settings(body: SettingsUpdate, db: Session = Depends(get_db),
                    user: User = Depends(require_capability("manage_settings"))
                    ) -> dict[str, Any]:
    updated, missing = [], []
    for key, value in body.values.items():
        row = db.get(Setting, key)
        if row is None:
            missing.append(key)
            continue
        if isinstance(row.value, bool):
            value = bool(value)
        elif isinstance(row.value, int):
            value = int(value)
        elif isinstance(row.value, float):
            value = float(value)
        row.value = value
        updated.append(key)
    db.commit()
    if missing:
        raise HTTPException(status_code=404, detail={
            "message": "unknown setting keys", "unknown_keys": missing,
            "updated": updated})
    return {"updated": updated}
