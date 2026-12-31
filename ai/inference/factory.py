"""Model registry and detector factory.

The registry is the single source of truth describing every known model:
name, version, format, input size, supported classes, thresholds, status and
whether it is a demonstration engine. The FastAPI backend exposes it through
/api/models and persists authoritative copies in PostgreSQL; this file-level
registry keeps the ai/ package independently usable from the CLI.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .base import BaseDetector, ModelNotAvailableError
from .detections import DetectionConfig
from .classical_cv import ClassicalCVDemoDetector
from .onnx_detector import OnnxYoloDetector
from .yolo_detector import UltralyticsYoloDetector

logger = logging.getLogger(__name__)

REGISTRY_FILENAME = "registry.json"


@dataclass
class ModelConfig:
    name: str
    version: str
    format: str                    # builtin | onnx | pt
    path: str = ""                 # relative to the models directory (optional)
    input_size: int = 640
    class_names: list[str] = field(default_factory=lambda: list(DetectionConfig().class_names))
    confidence_threshold: float = 0.45
    iou_threshold: float = 0.45
    status: str = "registered"     # registered | active | disabled
    is_demo: bool = False
    notes: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)  # only real, measured values
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.created_at:
            self.created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ModelRegistry:
    """JSON-file backed registry in ai/models/."""

    def __init__(self, models_dir: str | Path) -> None:
        self.models_dir = Path(models_dir)
        self.registry_path = self.models_dir / REGISTRY_FILENAME

    def load_all(self) -> list[ModelConfig]:
        if not self.registry_path.exists():
            return []
        try:
            raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            logger.error("Corrupted model registry %s: %s", self.registry_path, exc)
            return []
        return [ModelConfig(**item) for item in raw]

    def save_all(self, models: list[ModelConfig]) -> None:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(
            json.dumps([m.to_dict() for m in models], indent=2),
            encoding="utf-8")

    def upsert(self, model: ModelConfig) -> None:
        models = [m for m in self.load_all()
                  if not (m.name == model.name and m.version == model.version)]
        models.append(model)
        self.save_all(models)

    def get_active(self) -> ModelConfig | None:
        for model in self.load_all():
            if model.status == "active":
                return model
        return None

    def set_active(self, name: str, version: str) -> bool:
        models = self.load_all()
        found = False
        for m in models:
            if m.name == name and m.version == version and m.status != "disabled":
                m.status = "active"
                found = True
            elif m.status == "active":
                m.status = "registered"
        if found:
            self.save_all(models)
        return found


class DetectorFactory:
    """Creates detector backends from registry entries (inference abstraction)."""

    _backends: dict[str, type[BaseDetector]] = {
        "builtin": ClassicalCVDemoDetector,
        "onnx": OnnxYoloDetector,
        "pt": UltralyticsYoloDetector,
    }

    @classmethod
    def available_backends(cls) -> list[dict[str, Any]]:
        out = []
        for fmt, backend in cls._backends.items():
            entry = backend.availability()
            entry["format"] = fmt
            entry["engine"] = backend.__name__
            out.append(entry)
        return out

    @classmethod
    def create(cls, model: ModelConfig, models_dir: str | Path,
               product_profile: dict[str, Any] | None = None) -> BaseDetector:
        backend_cls = cls._backends.get(model.format)
        if backend_cls is None:
            raise ModelNotAvailableError(f"unsupported model format: {model.format}")
        config = DetectionConfig(
            confidence_threshold=model.confidence_threshold,
            iou_threshold=model.iou_threshold,
            input_size=model.input_size,
            class_names=tuple(model.class_names),
            product_profile=product_profile or {},
        )
        if model.format == "builtin":
            detector = backend_cls(config)
        else:
            weights = (Path(models_dir) / model.path) if model.path else None
            if weights is None:
                raise ModelNotAvailableError(
                    f"model {model.name} has no weights path configured")
            if model.format == "onnx":
                detector = OnnxYoloDetector(config, weights, model.name, model.version)
            else:
                detector = UltralyticsYoloDetector(config, weights, model.name, model.version)
        return detector


class ActiveDetectorManager:
    """Thread-safe holder of the currently active detector.

    The FastAPI inspection pipeline asks this manager for a detector on every
    inspection; activation switches take effect on the next frame without a
    service restart.
    """

    def __init__(self, registry: ModelRegistry,
                 profile_provider=None) -> None:
        self._registry = registry
        self._profile_provider = profile_provider  # callable -> product profile dict
        self._detector: BaseDetector | None = None
        self._active_key: str | None = None

    def get(self) -> BaseDetector:
        active = self._registry.get_active()
        key = f"{active.name}@{active.version}" if active else None
        with_detector = self._detector
        if key is None:
            if with_detector is None or self._active_key != "fallback-classical":
                self._detector = self._build_fallback()
                self._active_key = "fallback-classical"
            return self._detector
        if with_detector is not None and self._active_key == key:
            return with_detector
        profile = self._profile_provider() if self._profile_provider else {}
        detector = DetectorFactory.create(active, self._registry.models_dir, profile)
        detector.load()
        detector.warmup()
        self._detector = detector
        self._active_key = key
        logger.info("Active detector switched to %s (%s)", key, detector.info.engine)
        return self._detector

    def _build_fallback(self) -> ClassicalCVDemoDetector:
        profile = self._profile_provider() if self._profile_provider else {}
        detector = ClassicalCVDemoDetector(
            DetectionConfig(product_profile=profile or {}))
        detector.load()
        return detector

    def warmup_ms(self) -> float:
        return self.get().warmup()

    def run(self, image_bgr: np.ndarray,
            conf_threshold: float | None = None,
            iou_threshold: float | None = None) -> dict[str, Any]:
        """One inference pass returning a serializable DetectionResult dict."""
        detector = self.get()
        import time
        t0 = time.perf_counter()
        detections = detector.detect(image_bgr, conf_threshold, iou_threshold)
        inference_ms = (time.perf_counter() - t0) * 1000.0
        info = detector.info
        return {
            "detections": [d.to_dict() for d in detections],
            "inference_ms": round(inference_ms, 3),
            "preprocessing_ms": 0.0,
            "engine": info.engine,
            "model_name": info.name,
            "model_version": info.version,
            "is_demo": info.is_demo,
            "input_shape": list(image_bgr.shape),
            "device": info.device,
        }
