"""Report service - CSV and PDF exports with persisted report records."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from backend.app.core.logging import get_logger
from backend.app.models.entities import DetectedDefect, Inspection, ReportRecord
from backend.app.services import analytics

logger = get_logger(__name__)


def _inspections_in(db: Session, dt_from: datetime, dt_to: datetime):
    return (db.query(Inspection)
            .filter(Inspection.inspected_at >= dt_from,
                    Inspection.inspected_at <= dt_to)
            .order_by(Inspection.inspected_at.desc()))


def generate_csv(db: Session, dt_from: datetime, dt_to: datetime) -> str:
    """Full inspection list as CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["inspection_uid", "inspected_at", "result",
                     "product_type_code", "defect_count", "inference_ms",
                     "processing_duration_ms", "model_name", "model_version",
                     "engine", "is_demo"])
    for row in _inspections_in(db, dt_from, dt_to):
        writer.writerow([
            row.inspection_uid,
            row.inspected_at.isoformat(),
            row.result,
            row.product_type_code,
            row.defect_count,
            row.inference_ms,
            row.processing_duration_ms,
            row.model_name,
            row.model_version,
            row.engine,
            row.is_demo,
        ])
    return buf.getvalue()


def generate_pdf(db: Session, dt_from: datetime, dt_to: datetime,
                 title: str = "FactoryVision AI - Quality Report") -> bytes:
    """KPI + defect distribution + line performance PDF (ReportLab)."""
    days = max(1.0, (dt_to - dt_from).total_seconds() / 86400)
    summary = analytics.summary(db, days=days)
    defects = summary["defect_distribution"]

    styles = getSampleStyleSheet()
    flow: list[Any] = [Paragraph(title, styles["Title"]),
                       Paragraph(
                           f"Period: {dt_from:%Y-%m-%d %H:%M} to "
                           f"{dt_to:%Y-%m-%d %H:%M} UTC", styles["Normal"]),
                       Spacer(1, 8 * mm)]

    kpi_rows = [["Metric", "Value"],
                ["Total inspections", summary["total"]],
                ["Passed (PASS)", summary["passed"]],
                ["Failed (FAIL)", summary["failed"]],
                ["Pass rate", f"{summary['pass_rate'] * 100:.1f}%"],
                ["Avg processing time", f"{summary['avg_processing_ms']} ms"],
                ["Avg inference time", f"{summary['avg_inference_ms']} ms"]]
    kpi_table = Table(kpi_rows, colWidths=[70 * mm, 60 * mm])
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2b46")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9fb3c8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#eef3f8")]),
    ]))
    flow += [Paragraph("Inspection summary", styles["Heading2"]), kpi_table,
             Spacer(1, 6 * mm)]

    defect_rows = [["Defect class", "Count", "Critical", "Major", "Minor"]]
    for item in defects[:12]:
        sc = item["severity_counts"]
        defect_rows.append([item["defect_class"], item["count"],
                            sc.get("critical", 0), sc.get("major", 0),
                            sc.get("minor", 0)])
    if len(defect_rows) == 1:
        defect_rows.append(["(no defects recorded in period)", 0, 0, 0, 0])
    def_table = Table(defect_rows, colWidths=[60 * mm, 20 * mm, 22 * mm,
                                               22 * mm, 22 * mm])
    def_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2b46")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9fb3c8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#eef3f8")]),
    ]))
    flow += [Paragraph("Defect distribution", styles["Heading2"]), def_table,
             Spacer(1, 6 * mm)]

    line_rows = [["Production line", "Defect classes", "Counts"]]
    for entry in summary["by_line"]:
        line_rows.append([entry["line"],
                          ", ".join(entry["defects"].keys()) or "-",
                          ", ".join(str(v) for v in entry["defects"].values()) or "-"])
    if len(line_rows) == 1:
        line_rows.append(["-", "-", "-"])
    line_table = Table(line_rows, colWidths=[40 * mm, 70 * mm, 40 * mm])
    line_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2b46")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9fb3c8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#eef3f8")]),
    ]))
    flow += [Paragraph("Production line performance", styles["Heading2"]),
             line_table, Spacer(1, 5 * mm),
             Paragraph("Generated by FactoryVision AI - all figures are "
                       "measured values from the inspection database.",
                       styles["Italic"])]

    import io as _io
    pdf_buf = _io.BytesIO()
    doc = SimpleDocTemplate(pdf_buf, pagesize=A4, leftMargin=18 * mm,
                            rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=title)
    doc.build(flow)
    return pdf_buf.getvalue()


def record_report(db: Session, title: str, report_type: str, file_path: str,
                  params: dict, created_by: str) -> ReportRecord:
    row = ReportRecord(title=title, report_type=report_type,
                       file_path=file_path, params=params,
                       created_by=created_by)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_reports(db: Session) -> list[ReportRecord]:
    return (db.query(ReportRecord)
            .order_by(ReportRecord.created_at.desc()).limit(50).all())


def default_period(days: float = 7) -> tuple[datetime, datetime]:
    dt_to = datetime.now(timezone.utc)
    dt_from = dt_to - timedelta(days=days)
    return dt_from, dt_to
