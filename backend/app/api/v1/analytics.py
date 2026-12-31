"""Analytics endpoints (dashboard charts + reports feed)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.database.session import get_db
from backend.app.models.entities import User
from backend.app.services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary(days: float = Query(default=7, gt=0, le=180),
                      db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)) -> dict[str, Any]:
    return analytics.summary(db, days=days)


@router.get("/defects")
def analytics_defects(days: float = Query(default=7, gt=0, le=180),
                      db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "distribution": analytics.defect_distribution(db, days),
        "by_line": analytics.defects_by_line(db, days),
        "volume": analytics.production_volume(db, days),
        "hourly": analytics.hourly_stats(db, hours=24),
    }
