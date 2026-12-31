"""Structured detection types shared by every FactoryVision AI backend.

These types are the contract between the AI engine (ai/) and the FastAPI
inspection service (backend/). They carry honest provenance metadata:
every detection records which engine produced it and whether that engine
is a demonstration heuristic or a trained neural model.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

BBox = tuple[int, int, int, int]  # x, y, w, h in pixels

SEVERITY_CRITICAL = "critical"
SEVERITY_MAJOR = "major"
SEVERITY_MINOR = "minor"

# Default severity mapping for defect classes. Inspection rules may override
# these per product type.
DEFAULT_SEVERITY: dict[str, str] = {
    "crack": SEVERITY_CRITICAL,
    "missing_component": SEVERITY_CRITICAL,
    "incorrect_assembly": SEVERITY_CRITICAL,
    "dimension_incorrect": SEVERITY_MAJOR,
    "deformation": SEVERITY_MAJOR,
    "surface_scratch": SEVERITY_MAJOR,
    "coating_defect": SEVERITY_MAJOR,
    "contamination": SEVERITY_MINOR,
    "manufacturing_irregularity": SEVERITY_MINOR,
}

DEMO_ENGINE_TAG = "classical-cv-demo"


@dataclass
class Detection:
    """One localized defect on one product."""

    class_name: str
    confidence: float
    bbox: BBox
    severity: str = SEVERITY_MINOR
    engine: str = "unknown"
    is_demo: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "class_name": self.class_name,
            "confidence": round(float(self.confidence), 4),
            "bbox": [int(v) for v in self.bbox],
            "severity": self.severity,
            "engine": self.engine,
            "is_demo": bool(self.is_demo),
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Detection":
        return cls(
            class_name=data["class_name"],
            confidence=float(data["confidence"]),
            bbox=tuple(data["bbox"]),  # type: ignore[arg-type]
            severity=data.get("severity", SEVERITY_MINOR),
            engine=data.get("engine", "unknown"),
            is_demo=bool(data.get("is_demo", False)),
            metadata=data.get("metadata", {}),
        )


@dataclass
class DetectionConfig:
    """Runtime inference configuration (mapped from the model registry)."""

    confidence_threshold: float = 0.45
    iou_threshold: float = 0.45
    input_size: int = 640
    max_detections: int = 50
    class_names: tuple[str, ...] = (
        "surface_scratch", "crack", "deformation", "dimension_incorrect",
        "coating_defect", "missing_component", "incorrect_assembly",
        "contamination", "manufacturing_irregularity",
    )
    severity_overrides: dict[str, str] = field(default_factory=dict)
    # Product profile consumed by the classical-CV demo detector:
    # px_per_mm, expected_diameter_mm, tolerances, expected_holes, painted...
    product_profile: dict[str, Any] = field(default_factory=dict)

    def severity_for(self, class_name: str) -> str:
        return self.severity_overrides.get(class_name, DEFAULT_SEVERITY.get(
            class_name, SEVERITY_MINOR))


@dataclass
class DetectionResult:
    """Full engine output for one image, including honest provenance."""

    detections: list[Detection]
    inference_ms: float
    preprocessing_ms: float
    engine: str
    model_name: str
    model_version: str
    is_demo: bool
    input_shape: tuple[int, int, int]
    device: str = "cpu"

    def to_dict(self) -> dict[str, Any]:
        return {
            "detections": [d.to_dict() for d in self.detections],
            "inference_ms": round(self.inference_ms, 3),
            "preprocessing_ms": round(self.preprocessing_ms, 3),
            "engine": self.engine,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "is_demo": bool(self.is_demo),
            "input_shape": list(self.input_shape),
            "device": self.device,
        }
