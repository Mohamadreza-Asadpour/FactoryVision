"""Inspection pipeline - the 14-step inspection lifecycle.

1  receive frame              (decoded by caller)
2  validate frame             (C++ camera processor / quality gate)
3  assign unique frame id     (uuid4)
4  C++ preprocessing          (denoise + CLAHE enhancement)
5  detect product             (part segmentation)
6  identify product region    (bbox + shape features)
7  AI defect detection        (active detector backend)
8  geometric measurements     (calibrated mm dimensions)
9  evaluate inspection rules  (rules engine)
10 determine PASS / FAIL
11 save inspection metadata   (PostgreSQL)
12 save annotated image       (filesystem, referenced from DB)
13 publish inspection events  (WebSocket + MQTT)
14 update dashboard           (WebSocket clients re-render)

Framework-free by design: takes a SQLAlchemy session, returns plain dicts,
so scripts (seeding, benchmarking, PLC simulator) reuse the exact production
pipeline.
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from ai.inference.detections import Detection
from backend.app.core.config import settings
from backend.app.core.logging import get_logger
from backend.app.models.entities import (DetectedDefect, Inspection,
                                         ProductType, ProductionLine)
from backend.app.services import model_service
from backend.app.services.rules import Decision, RuleContext, evaluate
from backend.app.utils.imaging import draw_detections, encode_jpeg
from backend.app.mqtt.service import get_mqtt_service
from backend.app.websocket.manager import get_ws_manager

logger = get_logger(__name__)


class FrameValidationError(ValueError):
    """Frame rejected by the camera quality gate."""


def _cpp_available() -> bool:
    try:
        import factoryvision_core  # noqa: F401
        return True
    except ImportError:
        return False


class InspectionPipeline:
    """Orchestrates one product inspection end to end."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.cpp = _cpp_available()

    # ------------------------------------------------------------------ main
    def run(self, image_bgr: np.ndarray, *,
            source: str = "api",
            line_code: str = "line01",
            product_type_code: str | None = None,
            save_images: bool | None = None) -> dict[str, Any]:
        t_start = time.perf_counter()
        timings: dict[str, float] = {}

        # 2. validate frame ---------------------------------------------------
        t0 = time.perf_counter()
        quality = self._validate_frame(image_bgr)
        if not quality["valid"]:
            raise FrameValidationError(quality.get("reason", "frame rejected"))
        timings["validate_ms"] = (time.perf_counter() - t0) * 1000

        # 3. unique ids -------------------------------------------------------
        frame_id = uuid.uuid4().hex[:16]
        inspection_uid = str(uuid.uuid4())

        # 4. C++ preprocessing ------------------------------------------------
        t0 = time.perf_counter()
        processed = self._preprocess(image_bgr)
        timings["preprocess_ms"] = (time.perf_counter() - t0) * 1000

        # 5/6. product localization ------------------------------------------
        t0 = time.perf_counter()
        detector = model_service.get_detector_manager().get()
        profile_row = self._resolve_product_type(product_type_code)
        profile = self._profile_of(profile_row)
        model_service.apply_product_profile(profile)
        localization = {}
        if hasattr(detector, "localize_part"):
            # Detection runs on the ORIGINAL BGR frame: classical checks may
            # need color (HSV coating analysis); localization grayscales
            # internally.
            bbox, features = detector.localize_part(image_bgr)
            localization = {"bbox": bbox, **{k: (round(float(v), 3)
                         if isinstance(v, (int, float)) else v)
                         for k, v in features.items()}}
        timings["localize_ms"] = (time.perf_counter() - t0) * 1000

        # 7. AI defect detection ----------------------------------------------
        conf = float(profile_row.min_confidence) if profile_row \
            else settings.default_confidence
        t0 = time.perf_counter()
        raw_detections = detector.detect(image_bgr, conf_threshold=conf)
        inference_ms = (time.perf_counter() - t0) * 1000
        timings["inference_ms"] = inference_ms
        detections = [d.to_dict() for d in raw_detections]

        # 8. geometric measurements -------------------------------------------
        measurements = self._measure(localization, profile, detections)

        # 9/10. rules + decision ----------------------------------------------
        ctx = RuleContext(
            max_defects=int(profile_row.max_defects) if profile_row else 0,
            min_confidence=conf,
            critical_defect_classes=list(profile_row.critical_defect_classes)
            if profile_row else [],
            dimension_check_enabled=True,
            product_type_code=profile_row.code if profile_row else "unknown",
        )
        decision = evaluate(detections, ctx, measurements)

        # 11/12. persistence + annotated image --------------------------------
        total_ms = (time.perf_counter() - t_start) * 1000
        record = self._persist(image_bgr, detections, decision, profile_row,
                               line_code, frame_id, inspection_uid,
                               total_ms, inference_ms, timings,
                               localization, measurements,
                               save_images=save_images)

        # 13. publish events ----------------------------------------------------
        payload = self._event_payload(record, decision, detections)
        get_ws_manager().broadcast({"type": "inspection.completed",
                                    "data": payload})
        get_mqtt_service().publish_inspection(payload, line_code)

        return payload

    # ------------------------------------------------------------- stages
    def _validate_frame(self, image_bgr: np.ndarray) -> dict[str, Any]:
        if self.cpp:
            import factoryvision_core as fvc
            metrics = dict(fvc.ImageProcessor.assess_quality(image_bgr))
            if not metrics.get("valid"):
                return metrics
            h, w = image_bgr.shape[:2]
            if w < 32 or h < 32:
                return {"valid": False, "reason": "frame below minimum resolution",
                        **metrics}
            if metrics["brightness"] < 25:
                return {"valid": False,
                        "reason": "underexposed frame", **metrics}
            return metrics
        # cv2 fallback quality gate
        gray = cv2_gray(image_bgr)
        brightness = float(gray.mean())
        if brightness < 5:
            return {"valid": False, "reason": "frame is black (sensor/lens fault)"}
        return {"valid": brightness > 15, "brightness": brightness,
                "reason": "" if brightness > 15 else "underexposed frame"}

    def _preprocess(self, image_bgr: np.ndarray) -> np.ndarray:
        if self.cpp:
            import factoryvision_core as fvc
            return fvc.DefectPreprocessor.enhance(image_bgr, 2.5)  # type: ignore[return-value]
        import cv2  # cv2 fallback when the C++ core is not built
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(2.5, (8, 8)).apply(gray)
        return cv2.bilateralFilter(clahe, 9, 60, 60)

    def _resolve_product_type(self, code: str | None) -> ProductType | None:
        if code:
            row = self.db.query(ProductType).filter_by(code=code).one_or_none()
            if row is None:
                raise LookupError(f"unknown product type: {code}")
            return row
        return self.db.query(ProductType).first()

    @staticmethod
    def _profile_of(row: ProductType | None) -> dict[str, Any]:
        if row is None:
            return {}
        return {
            "shape": row.shape,
            "px_per_mm": row.px_per_mm,
            "expected_diameter_mm": row.expected_diameter_mm,
            "expected_width_mm": row.expected_width_mm,
            "expected_height_mm": row.expected_height_mm,
            "diameter_tolerance_mm": row.diameter_tolerance_mm,
            "width_tolerance_mm": row.width_tolerance_mm,
            "height_tolerance_mm": row.height_tolerance_mm,
            "expected_holes": row.expected_holes,
            "painted": row.painted,
        }

    @staticmethod
    def _measure(localization: dict[str, Any], profile: dict[str, Any],
                 detections: list[dict]) -> dict[str, Any]:
        """Extract calibrated measurements (mm) from localization features."""
        if not localization or not localization.get("bbox"):
            return {}
        px_per_mm = float(profile.get("px_per_mm") or 0)
        if px_per_mm <= 0:
            return {}
        rw = float(localization.get("rect_width") or 0)
        rh = float(localization.get("rect_height") or 0)
        width_mm, height_mm = rw / px_per_mm, rh / px_per_mm
        within = True
        if profile.get("shape") == "circular":
            exp = profile.get("expected_diameter_mm")
            tol = float(profile.get("diameter_tolerance_mm") or 0.6)
            if exp:
                within = (abs(width_mm - exp) <= tol
                          and abs(height_mm - exp) <= tol)
        else:
            # Orientation-invariant: compare sorted sides against sorted specs.
            ew, eh = profile.get("expected_width_mm"), profile.get("expected_height_mm")
            tw = float(profile.get("width_tolerance_mm") or 0.8)
            th = float(profile.get("height_tolerance_mm") or 0.8)
            if ew and eh:
                short_mm, long_mm = sorted((width_mm, height_mm))
                e_short, e_long = sorted((float(ew), float(eh)))
                within = (abs(short_mm - e_short) <= tw
                          and abs(long_mm - e_long) <= th)
            elif ew:
                within = abs(width_mm - ew) <= tw
            elif eh:
                within = abs(height_mm - eh) <= th
        return {"width_mm": round(width_mm, 2), "height_mm": round(height_mm, 2),
                "rotation_deg": round(float(localization.get("rotation_deg") or 0), 1),
                "px_per_mm": px_per_mm,
                "expected": {k: profile.get(k) for k in (
                    "expected_diameter_mm", "expected_width_mm",
                    "expected_height_mm")},
                "within_tolerance": within}

    # ---------------------------------------------------------- persistence
    def _persist(self, image_bgr, detections, decision: Decision,
                 profile_row, line_code, frame_id, inspection_uid,
                 total_ms, inference_ms, timings, localization,
                 measurements, save_images) -> Inspection:
        save = settings.save_annotated_images if save_images is None else save_images
        image_path = annotated_path = ""
        if save:
            image_path, annotated_path = self._save_images(
                inspection_uid, image_bgr, decision.detections_kept,
                decision.result)

        line = self.db.query(ProductionLine).filter_by(code=line_code).one_or_none()
        record = Inspection(
            inspection_uid=inspection_uid,
            product_type_code=profile_row.code if profile_row else "unknown",
            line_id=line.id if line else None,
            frame_id=frame_id,
            inspected_at=datetime.now(timezone.utc),
            result=decision.result,
            processing_duration_ms=round(total_ms, 2),
            inference_ms=round(inference_ms, 2),
            defect_count=len(decision.detections_kept),
            model_name=detector_name(),
            model_version=detector_version(),
            engine=detector_engine(),
            is_demo=detector_is_demo(),
            image_path=image_path,
            annotated_path=annotated_path,
            metadata_json={
                "timings_ms": {k: round(v, 2) for k, v in timings.items()},
                "localization": localization,
                "measurements": measurements,
                "decision": decision.to_dict(),
                "source": "pipeline",
            },
        )
        self.db.add(record)
        self.db.flush()

        for det in decision.detections_kept:
            x, y, w, h = det.get("bbox", (0, 0, 0, 0))
            self.db.add(DetectedDefect(
                inspection_id=record.id,
                defect_class=det["class_name"],
                confidence=float(det["confidence"]),
                severity=det.get("severity", "minor"),
                bbox_x=int(x), bbox_y=int(y), bbox_w=int(w), bbox_h=int(h),
                engine=det.get("engine", ""),
                is_demo=bool(det.get("is_demo", False)),
                detail=det.get("metadata", {}),
            ))
        self.db.commit()
        self.db.refresh(record)
        return record

    def _save_images(self, uid, image_bgr, detections, result) -> tuple[str, str]:
        settings.ensure_dirs()
        original = encode_jpeg(image_bgr, settings.image_quality)
        annotated = encode_jpeg(
            draw_detections(image_bgr, detections, result), settings.image_quality)
        image_path = f"images/{uid}.jpg"
        annotated_path = f"images/{uid}_annotated.jpg"
        (settings.storage_dir / image_path).write_bytes(original)
        (settings.storage_dir / annotated_path).write_bytes(annotated)
        return image_path, annotated_path

    # ------------------------------------------------------------- events
    @staticmethod
    def _event_payload(record: Inspection, decision: Decision,
                       detections: list[dict]) -> dict[str, Any]:
        return {
            "inspection_uid": record.inspection_uid,
            "result": record.result,
            "product_type_code": record.product_type_code,
            "line_code": "line01",
            "inspected_at": record.inspected_at.isoformat(),
            "processing_duration_ms": record.processing_duration_ms,
            "inference_ms": record.inference_ms,
            "defect_count": record.defect_count,
            "engine": record.engine,
            "is_demo": record.is_demo,
            "model_name": record.model_name,
            "annotated_path": record.annotated_path,
            "image_path": record.image_path,
            "reasons": decision.reasons,
            "failed_rules": decision.failed_rules,
            "detections": decision.detections_kept,
            "measurements": record.metadata_json.get("measurements", {}),
            "timings_ms": record.metadata_json.get("timings_ms", {}),
        }


# ---- detector metadata helpers (thread-safe reads of the active manager) ----
def _active_info() -> dict[str, Any]:
    try:
        info = model_service.get_detector_manager().get().info
        return {"name": info.name, "version": info.version,
                "engine": info.engine, "is_demo": info.is_demo}
    except Exception as exc:  # noqa: BLE001 - never crash an inspection here
        logger.warning("active detector info unavailable: %s", exc)
        return {"name": "unavailable", "version": "-", "engine": "none",
                "is_demo": True}


def detector_name() -> str:
    return _active_info()["name"]


def detector_version() -> str:
    return _active_info()["version"]


def detector_engine() -> str:
    return _active_info()["engine"]


def detector_is_demo() -> bool:
    return _active_info()["is_demo"]


def cv2_gray(image_bgr: np.ndarray):
    import cv2
    if image_bgr.ndim == 2:
        return image_bgr
    return cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
