"""Ultralytics YOLO (.pt) backend.

Requires the optional heavy stack (torch + ultralytics, see
backend/requirements-ai.txt). The import is deliberately lazy: without it
installed the rest of the platform keeps working and the registry reports
this backend as unavailable.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

from .base import BaseDetector, ModelInfo, ModelNotAvailableError
from .detections import Detection

logger = logging.getLogger(__name__)


class UltralyticsYoloDetector(BaseDetector):
    """PyTorch/Ultralytics backend for trained .pt YOLO weights."""

    def __init__(self, config: DetectionConfig, weights_path: str | Path,
                 model_name: str = "yolo-model", model_version: str = "1.0.0") -> None:
        super().__init__(config)
        self.weights_path = Path(weights_path)
        self.model_name = model_name
        self.model_version = model_version
        self._model: Any | None = None
        self._device = "cpu"

    @classmethod
    def availability(cls) -> dict[str, Any]:
        try:
            import ultralytics  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            return {"available": False,
                    "reason": f"optional AI stack not installed ({exc.name}) - "
                              "see backend/requirements-ai.txt"}
        return {"available": True, "reason": "",
                "cuda": bool(torch.cuda.is_available())}

    def load(self) -> None:
        if not self.weights_path.exists():
            raise ModelNotAvailableError(
                f"YOLO weights not found: {self.weights_path}. "
                "Train a model (ai/training/train_yolo.py) or register one first.")
        try:
            from ultralytics import YOLO
        except ImportError as exc:  # pragma: no cover
            raise ModelNotAvailableError(
                "ultralytics is not installed - see backend/requirements-ai.txt") from exc

        self._model = YOLO(str(self.weights_path))
        try:
            import torch
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            self._device = "cpu"
        logger.info("Ultralytics model loaded: %s (%s)", self.weights_path.name, self._device)

    def detect(self, image_bgr: np.ndarray,
               conf_threshold: float | None = None,
               iou_threshold: float | None = None) -> list[Detection]:
        if self._model is None:
            raise ModelNotAvailableError("model not loaded - call load() first")
        conf = self.config.confidence_threshold if conf_threshold is None else conf_threshold
        iou = self.config.iou_threshold if iou_threshold is None else iou_threshold

        result = self._model.predict(
            source=image_bgr, conf=conf, iou=iou, imgsz=self.config.input_size,
            verbose=False)[0]

        detections: list[Detection] = []
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            return detections
        names = result.names if hasattr(result, "names") else {}
        h, w = image_bgr.shape[:2]
        for box in boxes[: self.config.max_detections]:
            x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
            ox1, oy1 = max(0, int(x1)), max(0, int(y1))
            ox2, oy2 = min(w - 1, int(x2)), min(h - 1, int(y2))
            if ox2 - ox1 < 2 or oy2 - oy1 < 2:
                continue
            class_id = int(box.cls[0])
            class_name = str(names.get(class_id, f"class_{class_id}"))
            detections.append(Detection(
                class_name=class_name,
                confidence=float(box.conf[0]),
                bbox=(ox1, oy1, ox2 - ox1, oy2 - oy1),
                severity=self.config.severity_for(class_name),
                engine="ultralytics-yolo",
                is_demo=False,
            ))
        return detections

    @property
    def info(self) -> ModelInfo:
        return ModelInfo(
            name=self.model_name,
            version=self.model_version,
            engine="ultralytics-yolo",
            format="pt",
            is_demo=False,
            class_names=self.config.class_names,
            device=self._device,
        )
