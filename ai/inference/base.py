"""Detector abstraction.

Changing the AI model must not require modifying the application: every
backend implements :class:`BaseDetector` and is selected through the model
registry / factory. Backends that need optional heavy dependencies report
their own availability instead of crashing at import time.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np

from .detections import Detection, DetectionConfig


class ModelNotAvailableError(RuntimeError):
    """Raised when a detector backend cannot run (missing weights / deps)."""


@dataclass
class ModelInfo:
    name: str
    version: str
    engine: str            # "ultralytics-yolo" | "onnx-yolo" | "classical-cv-demo"
    format: str            # "pt" | "onnx" | "builtin"
    is_demo: bool
    class_names: tuple[str, ...]
    device: str = "cpu"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "engine": self.engine,
            "format": self.format,
            "is_demo": self.is_demo,
            "class_names": list(self.class_names),
            "device": self.device,
        }


class BaseDetector(ABC):
    """Common interface for all inference backends."""

    def __init__(self, config: DetectionConfig) -> None:
        self.config = config
        self._loaded = False

    # -- lifecycle ----------------------------------------------------------
    @abstractmethod
    def load(self) -> None:
        """Prepare the backend (import weights, create sessions)."""

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()
            self._loaded = True

    # -- inference ----------------------------------------------------------
    @abstractmethod
    def detect(self, image_bgr: np.ndarray,
               conf_threshold: float | None = None,
               iou_threshold: float | None = None) -> list[Detection]:
        """Run detection on one BGR image and return raw detections."""

    def timed_detect(self, image_bgr: np.ndarray,
                     conf_threshold: float | None = None,
                     iou_threshold: float | None = None) -> tuple[list[Detection], float]:
        """detect() with wall-clock inference measurement (milliseconds)."""
        self.ensure_loaded()
        t0 = time.perf_counter()
        detections = self.detect(image_bgr, conf_threshold, iou_threshold)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return detections, elapsed_ms

    # -- metadata -----------------------------------------------------------
    @property
    @abstractmethod
    def info(self) -> ModelInfo: ...

    @classmethod
    @abstractmethod
    def availability(cls) -> dict[str, Any]:
        """Report backend availability without instantiating it.

        Returns {"available": bool, "reason": str, ...backend-specific keys}.
        """

    def warmup(self) -> float:
        """Run a dummy inference to load kernels; returns warmup time in ms."""
        import numpy as _np
        dummy = _np.full((self.config.input_size, self.config.input_size, 3),
                         128, dtype=np.uint8)
        _, ms = self.timed_detect(dummy)
        return ms
