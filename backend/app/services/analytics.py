"""Analytics service - SQL aggregations for dashboard and reports."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.models.entities import DetectedDefect, Inspection, ProductionLine


def _since(hours: float | None = None, days: float | None = None) -> datetime:
    if hours is not None:
        return datetime.now(timezone.utc) - timedelta(hours=hours)
    if days is not None:
        return datetime.now(timezone.utc) - timedelta(days=days)
    return datetime.now(timezone.utc) - timedelta(days=7)


def overview(db: Session, uptime_s: float) -> dict[str, Any]:
    total = db.query(func.count(Inspection.id)).scalar() or 0
    passed = db.query(func.count(Inspection.id)).filter(
        Inspection.result == "PASS").scalar() or 0
    failed = total - passed
    defect_rate = (db.query(func.coalesce(func.avg(Inspection.defect_count), 0.0))
                   .scalar() or 0.0)
    avg_inference = (db.query(func.coalesce(func.avg(Inspection.inference_ms), 0.0))
                     .scalar() or 0.0)
    avg_processing = (db.query(func.coalesce(func.avg(Inspection.processing_duration_ms), 0.0))
                      .scalar() or 0.0)

    lines = db.query(ProductionLine).all()
    line_stats = []
    for line in lines:
        line_total = db.query(func.count(Inspection.id)).filter(
            Inspection.line_id == line.id).scalar() or 0
        line_pass = db.query(func.count(Inspection.id)).filter(
            Inspection.line_id == line.id,
            Inspection.result == "PASS").scalar() or 0
        line_stats.append({
            "code": line.code, "name": line.name, "status": line.status,
            "total": line_total,
            "pass_rate": round(line_pass / line_total, 4) if line_total else None,
        })

    recent_rows = (db.query(Inspection).order_by(Inspection.inspected_at.desc())
                   .limit(10).all())
    recent = [{
        "inspection_uid": r.inspection_uid,
        "result": r.result,
        "product_type_code": r.product_type_code,
        "defect_count": r.defect_count,
        "inspected_at": r.inspected_at.isoformat(),
        "annotated_path": r.annotated_path,
        "engine": r.engine,
    } for r in recent_rows]

    return {
        "total_inspections": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "defect_rate": round(defect_rate, 3),
        "avg_inference_ms": round(avg_inference, 2),
        "avg_processing_ms": round(avg_processing, 2),
        "live_fps": None,  # filled by the endpoint from worker stats
        "system_uptime_s": round(uptime_s, 1),
        "lines": line_stats,
        "recent": recent,
    }


def defect_distribution(db: Session, days: float = 7) -> list[dict[str, Any]]:
    since = _since(days=days)
    rows = (db.query(DetectedDefect.defect_class,
                     func.count(DetectedDefect.id),
                     func.sum(DetectedDefect.severity == "critical"),
                     func.sum(DetectedDefect.severity == "major"),
                     func.sum(DetectedDefect.severity == "minor"))
            .filter(DetectedDefect.created_at >= since)
            .group_by(DetectedDefect.defect_class)
            .order_by(func.count(DetectedDefect.id).desc()).all())
    return [{
        "defect_class": cls,
        "count": int(count or 0),
        "severity_counts": {"critical": int(crit or 0), "major": int(maj or 0),
                            "minor": int(mino or 0)},
    } for cls, count, crit, maj, mino in rows]


def production_volume(db: Session, days: float = 7) -> list[dict[str, Any]]:
    since = _since(days=days)
    rows = (db.query(func.date(Inspection.inspected_at),
                     func.count(Inspection.id),
                     func.sum(Inspection.result == "PASS"))
            .filter(Inspection.inspected_at >= since)
            .group_by(func.date(Inspection.inspected_at))
            .order_by(func.date(Inspection.inspected_at)).all())
    return [{"date": str(day), "total": int(t or 0), "passed": int(p or 0)}
            for day, t, p in rows]


def hourly_stats(db: Session, hours: int = 24) -> list[dict[str, Any]]:
    since = _since(hours=hours)
    rows = (db.query(func.strftime("%Y-%m-%d %H:00", Inspection.inspected_at)
                     .label("hour"),
                     func.count(Inspection.id),
                     func.sum(Inspection.result == "FAIL"),
                     func.avg(Inspection.inference_ms))
            .filter(Inspection.inspected_at >= since)
            .group_by("hour").order_by("hour").all())
    return [{"hour": hour, "total": int(t or 0), "failed": int(f or 0),
             "avg_inference_ms": round(float(a or 0), 2)}
            for hour, t, f, a in rows]


def defects_by_line(db: Session, days: float = 7) -> list[dict[str, Any]]:
    since = _since(days=days)
    rows = (db.query(ProductionLine.code,
                     DetectedDefect.defect_class,
                     func.count(DetectedDefect.id))
            .join(Inspection, DetectedDefect.inspection_id == Inspection.id)
            .join(ProductionLine, Inspection.line_id == ProductionLine.id)
            .filter(DetectedDefect.created_at >= since)
            .group_by(ProductionLine.code, DetectedDefect.defect_class)
            .all())
    out: dict[str, dict[str, int]] = {}
    for code, cls, count in rows:
        out.setdefault(code, {})[cls] = int(count)
    return [{"line": code, "defects": counts} for code, counts in out.items()]


def summary(db: Session, days: float = 7) -> dict[str, Any]:
    since = _since(days=days)
    total = db.query(func.count(Inspection.id)).filter(
        Inspection.inspected_at >= since).scalar() or 0
    passed = db.query(func.count(Inspection.id)).filter(
        Inspection.inspected_at >= since,
        Inspection.result == "PASS").scalar() or 0
    avg_proc = (db.query(func.coalesce(func.avg(Inspection.processing_duration_ms), 0.0))
                .filter(Inspection.inspected_at >= since).scalar() or 0.0)
    avg_inf = (db.query(func.coalesce(func.avg(Inspection.inference_ms), 0.0))
               .filter(Inspection.inspected_at >= since).scalar() or 0.0)
    return {
        "days": days,
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "avg_processing_ms": round(avg_proc, 2),
        "avg_inference_ms": round(avg_inf, 2),
        "defect_distribution": defect_distribution(db, days),
        "by_line": defects_by_line(db, days),
    }
