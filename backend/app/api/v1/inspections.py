"""Inspection endpoints: submit images/video, list/filter, detail, media."""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import cv2
import numpy as np
from fastapi import (APIRouter, Depends, File, Form, HTTPException,
                     UploadFile, status)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, require_capability
from backend.app.core.config import settings
from backend.app.database.session import get_db
from backend.app.models.entities import DetectedDefect, Inspection, User
from backend.app.schemas.api import Page
from backend.app.services import camera_sim
from backend.app.services.pipeline import (FrameValidationError,
                                           InspectionPipeline)
from backend.app.utils.imaging import decode_image, downscale_max

router = APIRouter(prefix="/inspections", tags=["inspections"])


def _serialize(record: Inspection, with_defects: bool = True) -> dict[str, Any]:
    data = {
        "inspection_uid": record.inspection_uid,
        "product_type_code": record.product_type_code,
        "frame_id": record.frame_id,
        "inspected_at": record.inspected_at.isoformat(),
        "result": record.result,
        "processing_duration_ms": record.processing_duration_ms,
        "inference_ms": record.inference_ms,
        "defect_count": record.defect_count,
        "model_name": record.model_name,
        "model_version": record.model_version,
        "engine": record.engine,
        "is_demo": record.is_demo,
        "image_path": record.image_path,
        "annotated_path": record.annotated_path,
        "metadata_json": record.metadata_json or {},
        "defects": [],
    }
    if with_defects:
        data["defects"] = [{
            "defect_class": d.defect_class,
            "confidence": d.confidence,
            "severity": d.severity,
            "bbox": [d.bbox_x, d.bbox_y, d.bbox_w, d.bbox_h],
            "engine": d.engine,
            "is_demo": d.is_demo,
            "detail": d.detail or {},
        } for d in record.defects]
    return data


def _run_pipeline(db: Session, user: User, image_bgr: np.ndarray,
                  source: str, product_type_code: str | None,
                  line_code: str, save_images: bool | None) -> dict[str, Any]:
    pipeline = InspectionPipeline(db)
    try:
        return pipeline.run(image_bgr, source=source,
                            product_type_code=product_type_code,
                            line_code=line_code, save_images=save_images)
    except FrameValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"frame rejected by quality gate: {exc}") from exc
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("/image")
def inspect_image(
    file: UploadFile | None = File(default=None),
    product_type_code: str | None = Form(default=None),
    line_code: str = Form(default="line01"),
    save_images: bool | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_capability("inspect")),
) -> dict[str, Any]:
    """Inspect one uploaded image (multipart) - synchronous response."""
    if file is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "image file required")
    try:
        image_bgr = decode_image(file.file.read())
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    image_bgr = downscale_max(image_bgr, settings.max_frame_width)
    return _run_pipeline(db, user, image_bgr, "image-upload",
                         product_type_code, line_code, save_images)


@router.post("/video")
def inspect_video(
    file: UploadFile = File(...),
    product_type_code: str | None = Form(default=None),
    line_code: str = Form(default="line01"),
    max_frames: int = Form(default=12),
    db: Session = Depends(get_db),
    user: User = Depends(require_capability("inspect")),
) -> dict[str, Any]:
    """Inspect a sample of frames from an uploaded video file."""
    data = file.file.read()
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "video file required")
    import tempfile
    from pathlib import Path
    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "cannot open video file")
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        step = max(1, total // max(max_frames, 1)) if total else 1
        results: list[dict[str, Any]] = []
        idx = 0
        while len(results) < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                frame = downscale_max(frame, settings.max_frame_width)
                try:
                    results.append(_run_pipeline(db, user, frame, "video-upload",
                                                 product_type_code, line_code,
                                                 None))
                except HTTPException as exc:
                    results.append({"error": exc.detail})
            idx += 1
        cap.release()
    finally:
        import os
        os.unlink(tmp_path)
    passed = sum(1 for r in results if r.get("result") == "PASS")
    return {"total_frames_in_video": total, "inspected": len(results),
            "passed": passed, "failed": len(results) - passed,
            "inspections": results}


@router.get("", response_model=Page)
def list_inspections(
    page: int = 1,
    page_size: int = 20,
    result: str | None = None,
    product_type: str | None = None,
    defect_class: str | None = None,
    line_code: str | None = None,
    hours: float | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Page:
    from backend.app.models.entities import ProductionLine
    query = db.query(Inspection)
    if result in ("PASS", "FAIL"):
        query = query.filter(Inspection.result == result)
    if product_type:
        query = query.filter(Inspection.product_type_code == product_type)
    if line_code:
        line = db.query(ProductionLine).filter_by(code=line_code).one_or_none()
        query = query.filter(Inspection.line_id == (line.id if line else -1))
    if hours is not None:
        query = query.filter(Inspection.inspected_at >= datetime.now(timezone.utc)
                             - timedelta(hours=hours))
    if defect_class:
        query = query.join(DetectedDefect).filter(
            DetectedDefect.defect_class == defect_class).distinct()

    total = query.count()
    items = (query.order_by(Inspection.inspected_at.desc())
             .offset((page - 1) * page_size).limit(page_size).all())
    return Page(items=[_serialize(r, with_defects=False) for r in items],
                total=total, page=page, page_size=page_size,
                pages=max(1, math.ceil(total / page_size)))


@router.get("/{inspection_uid}")
def get_inspection(inspection_uid: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)) -> dict[str, Any]:
    record = db.query(Inspection).filter_by(
        inspection_uid=inspection_uid).one_or_none()
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "inspection not found")
    return _serialize(record)


@router.get("/{inspection_uid}/image/{variant}")
def get_inspection_image(inspection_uid: str, variant: str,
                         db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)) -> FileResponse:
    """Serve the stored original/annotated image from the filesystem."""
    if variant not in ("original", "annotated"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "variant must be original|annotated")
    record = db.query(Inspection).filter_by(
        inspection_uid=inspection_uid).one_or_none()
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "inspection not found")
    path = record.annotated_path if variant == "annotated" else record.image_path
    if not path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "image not stored")
    full = settings.storage_dir / path
    if not full.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "image file missing")
    return FileResponse(full, media_type="image/jpeg")


@router.post("/simulated/frame")
def inspect_simulated_frame(
    product_type_code: str | None = Form(default=None),
    line_code: str = Form(default="line01"),
    db: Session = Depends(get_db),
    user: User = Depends(require_capability("inspect")),
) -> dict[str, Any]:
    """Grab one frame from the simulated camera and inspect it (live mode)."""
    frame = camera_sim.get_simulated_camera().next_frame()
    import numpy as np
    buf = np.frombuffer(frame["jpeg"], dtype=np.uint8)
    image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    payload = _run_pipeline(db, user, image, "simulated-camera",
                            product_type_code or frame["product_type_code"],
                            line_code, None)
    payload["simulated"] = {"frame_number": frame["frame_number"],
                            "defect_plan": frame["defect_plan"]}
    return payload
