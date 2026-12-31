"""FactoryVision AI - intelligent quality control for modern manufacturing.

AI inspection engine package: detector abstraction, model registry,
inference backends (YOLO .pt / YOLO .onnx / classical-CV demo), synthetic
dataset generation and evaluation.
"""
from .inference.detections import (
    DEFAULT_SEVERITY,
    Detection,
    DetectionConfig,
    DetectionResult,
    DEMO_ENGINE_TAG,
)
from .inference.base import BaseDetector, ModelInfo, ModelNotAvailableError
from .inference.factory import (
    ActiveDetectorManager,
    DetectorFactory,
    ModelConfig,
    ModelRegistry,
)
from .inference.classical_cv import ClassicalCVDemoDetector
from .inference.onnx_detector import OnnxYoloDetector
from .inference.yolo_detector import UltralyticsYoloDetector

__version__ = "1.0.0"

__all__ = [
    "DEFAULT_SEVERITY", "DEMO_ENGINE_TAG",
    "Detection", "DetectionConfig", "DetectionResult",
    "BaseDetector", "ModelInfo", "ModelNotAvailableError",
    "DetectorFactory", "ModelConfig", "ModelRegistry", "ActiveDetectorManager",
    "ClassicalCVDemoDetector", "OnnxYoloDetector", "UltralyticsYoloDetector",
    "__version__",
]
