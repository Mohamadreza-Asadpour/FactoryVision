"""Report endpoints: PDF/CSV export + report history."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.database.session import get_db
from backend.app.models.entities import User
from backend.app.services import reports as report_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("")
def list_reports(db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    return [{
        "id": r.id, "title": r.title, "report_type": r.report_type,
        "file_path": r.file_path, "params": r.params,
        "created_by": r.created_by, "created_at": r.created_at.isoformat(),
    } for r in report_service.list_reports(db)]


@router.get("/export")
def export_report(
    format: str = Query(default="pdf", pattern="^(pdf|csv)$"),
    days: float = Query(default=7, gt=0, le=180),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    dt_from, dt_to = report_service.default_period(days)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    if format == "csv":
        csv_text = report_service.generate_csv(db, dt_from, dt_to)
        report_service.record_report(
            db, f"Inspection export {stamp}", "csv", "",
            {"days": days, "format": "csv"}, user.username)
        return Response(
            content=csv_text, media_type="text/csv",
            headers={"Content-Disposition":
                     f'attachment; filename="factoryvision_inspections_{stamp}.csv"'})
    pdf_bytes = report_service.generate_pdf(db, dt_from, dt_to)
    report_service.record_report(
        db, f"Quality report {stamp}", "pdf", "",
        {"days": days, "format": "pdf"}, user.username)
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition":
                 f'attachment; filename="factoryvision_report_{stamp}.pdf"'})
