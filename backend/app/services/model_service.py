"""AI model service: DB registry <-> file registry <-> active detector.

Single source of truth for activation is the file registry
(ai/models/registry.json) mirrored into PostgreSQL for API access. The
ActiveDetectorManager swaps the loaded detector instantly when a different
model is activated - no service restart required.
"""
from __future__ import annotations

import threading
from typing import Any

from sqlalchemy.orm import Session

from ai.inference import (ActiveDetectorManager, DetectorFactory,
                          ModelConfig, ModelRegistry)
from backend.app.core.config import settings
from backend.app.core.logging import get_logger
from backend.app.models.entities import AIModel

logger = get_logger(__name__)

_registry: ModelRegistry | None = None
_manager: ActiveDetectorManager | None = None
_lock = threading.RLock()  # reentrant: get_detector_manager calls get_registry


def get_registry() -> ModelRegistry:
    global _registry
    with _lock:
        if _registry is None:
            _registry = ModelRegistry(settings.models_dir)
        return _registry


def get_detector_manager() -> ActiveDetectorManager:
    global _manager
    with _lock:
        if _manager is None:
            _manager = ActiveDetectorManager(get_registry())
        return _manager


def apply_product_profile(profile: dict[str, Any]) -> None:
    """Give the active (classical-CV) detector the product's quality profile."""
    manager = get_detector_manager()
    detector = manager.get()
    # The classical-CV demo detector consumes product profiles; neural
    # detectors do not need them for raw detection.
    if hasattr(detector.config, "product_profile"):
        detector.config.product_profile = profile


def sync_registry_to_db(db: Session) -> None:
    """Mirror registry.json entries into the ai_models table."""
    from datetime import datetime

    def _parse_dt(value: str) -> datetime:
        try:
            return datetime.fromisoformat((value or "").replace("Z", "+00:00"))
        except ValueError:
            return datetime.utcnow()

    registry = get_registry()
    for entry in registry.load_all():
        row = db.query(AIModel).filter_by(name=entry.name,
                                          version=entry.version).one_or_none()
        if row is None:
            row = AIModel(
                name=entry.name, version=entry.version, format=entry.format,
                path=entry.path, input_size=entry.input_size,
                class_names=entry.class_names,
                confidence_threshold=entry.confidence_threshold,
                iou_threshold=entry.iou_threshold, status=entry.status,
                is_demo=entry.is_demo, notes=entry.notes, metrics=entry.metrics,
                created_at=_parse_dt(entry.created_at),
            )
            db.add(row)
        else:
            row.status = entry.status
            row.confidence_threshold = entry.confidence_threshold
            row.iou_threshold = entry.iou_threshold
            row.notes = entry.notes
            row.metrics = entry.metrics
    db.commit()


def register_model(db: Session, payload: dict[str, Any]) -> AIModel:
    registry = get_registry()
    existing = [m for m in registry.load_all()
                if m.name == payload["name"] and m.version == payload["version"]]
    if existing:
        raise ValueError(f"model {payload['name']}@{payload['version']} already registered")

    config = ModelConfig(
        name=payload["name"], version=payload["version"],
        format=payload["format"], path=payload.get("path", ""),
        input_size=int(payload.get("input_size", 640)),
        class_names=payload.get("class_names") or list(ModelConfig().class_names),
        confidence_threshold=float(payload.get("confidence_threshold", 0.45)),
        iou_threshold=float(payload.get("iou_threshold", 0.45)),
        status="registered",
        is_demo=payload["format"] == "builtin",
        notes=payload.get("notes", ""),
    )
    if config.format in ("onnx", "pt"):
        weights = (settings.models_dir / config.path) if config.path else None
        if weights is None or not weights.exists():
            raise ValueError(
                f"weights file not found: {weights} - upload it to ai/models/ first")
    registry.upsert(config)
    row = AIModel(**{k: getattr(config, k) for k in (
        "name", "version", "format", "path", "input_size", "class_names",
        "confidence_threshold", "iou_threshold", "status", "is_demo", "notes")})
    row.metrics = {}
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("Model registered: %s@%s (%s)", row.name, row.version, row.format)
    return row


def activate_model(db: Session, model_id: int) -> AIModel:
    row = db.query(AIModel).get(model_id)
    if row is None:
        raise LookupError("model not found")
    registry = get_registry()
    if not registry.set_active(row.name, row.version):
        raise ValueError(f"model {row.name}@{row.version} cannot be activated "
                         "(disabled or unknown)")
    for other in db.query(AIModel).filter(AIModel.status == "active"):
        if other.id != row.id:
            other.status = "registered"
    row.status = "active"
    db.commit()
    # Force a detector reload on the next inspection.
    manager = get_detector_manager()
    manager._active_key = None  # reset cached key -> rebuilt lazily
    db.refresh(row)
    logger.info("Model activated: %s@%s", row.name, row.version)
    return row


def availability_map() -> dict[str, Any]:
    """Backend availability for the registry UI (never crashes the API)."""
    backends = {}
    for entry in DetectorFactory.available_backends():
        backends[entry["format"]] = entry
    return backends


def row_availability(row: AIModel) -> dict[str, Any]:
    info = availability_map().get(row.format, {})
    result = {"available": bool(info.get("available")), "reason": info.get("reason", "")}
    if row.format in ("onnx", "pt") and row.path:
        result["weights_present"] = bool((settings.models_dir / row.path).exists())
    return result
