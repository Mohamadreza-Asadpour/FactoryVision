"""YOLO inference on ONNX Runtime.

Full pre/post-processing implemented from scratch:
letterbox resize -> session run -> decode YOLOv8-style outputs -> NMS.
GPU is used automatically when the CUDA execution provider is available,
otherwise the backend falls back to CPU.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .base import BaseDetector, ModelInfo, ModelNotAvailableError
from .detections import Detection, DetectionConfig, DetectionResult

logger = logging.getLogger(__name__)


class OnnxYoloDetector(BaseDetector):
    """ONNX Runtime backend for YOLO-style detection models (e.g. YOLOv8 export)."""

    def __init__(self, config: DetectionConfig, weights_path: str | Path,
                 model_name: str = "onnx-model", model_version: str = "1.0.0") -> None:
        super().__init__(config)
        self.weights_path = Path(weights_path)
        self.model_name = model_name
        self.model_version = model_version
        self._session: Any | None = None
        self._input_name: str | None = None
        self._device = "cpu"

    # -- availability ---------------------------------------------------------
    @classmethod
    def availability(cls) -> dict[str, Any]:
        try:
            import onnxruntime as ort  # noqa: F401
        except ImportError:
            return {"available": False, "reason": "onnxruntime is not installed"}
        providers = ort.get_available_providers()
        return {
            "available": True,
            "reason": "",
            "providers": providers,
            "cuda": "CUDAExecutionProvider" in providers,
        }

    # -- lifecycle ------------------------------------------------------------
    def load(self) -> None:
        if not self.weights_path.exists():
            raise ModelNotAvailableError(
                f"ONNX weights not found: {self.weights_path}. "
                "Register a trained model in ai/models/ first.")
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover
            raise ModelNotAvailableError(
                "onnxruntime is not installed - pip install onnxruntime") from exc

        providers = ["CPUExecutionProvider"]
        cuda_providers = ort.get_available_providers()
        if "CUDAExecutionProvider" in cuda_providers:
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
            self._device = "cuda"
        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        try:
            self._session = ort.InferenceSession(
                str(self.weights_path), options, providers=providers)
        except Exception as exc:
            raise ModelNotAvailableError(
                f"Failed to load ONNX model {self.weights_path}: {exc}") from exc
        self._input_name = self._session.get_inputs()[0].name
        logger.info("ONNX model loaded: %s (providers=%s)",
                    self.weights_path.name, self._session.get_providers())

    # -- preprocessing ----------------------------------------------------------
    @staticmethod
    def letterbox(image_bgr: np.ndarray, target_size: int) -> tuple[np.ndarray, float, tuple[int, int]]:
        """Resize with unchanged aspect ratio and gray padding (standard YOLO preproc)."""
        h, w = image_bgr.shape[:2]
        scale = min(target_size / w, target_size / h)
        new_w, new_h = int(round(w * scale)), int(round(h * scale))
        resized = cv2.resize(image_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((target_size, target_size, 3), 114, dtype=np.uint8)
        top, left = (target_size - new_h) // 2, (target_size - new_w) // 2
        canvas[top:top + new_h, left:left + new_w] = resized
        return canvas, scale, (left, top)

    # -- postprocessing ---------------------------------------------------------
    @staticmethod
    def decode_outputs(output: np.ndarray, conf_threshold: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Decode a YOLOv8 export output (1, 4+nc, N) -> boxes/scores/class ids."""
        pred = output[0].T  # (N, 4+nc)
        boxes_xywh = pred[:, :4]
        class_scores = pred[:, 4:]
        if class_scores.shape[1] == 0:
            return np.zeros((0, 4)), np.zeros((0,)), np.zeros((0,), dtype=int)
        scores = class_scores.max(axis=1)
        class_ids = class_scores.argmax(axis=1)
        keep = scores >= conf_threshold
        boxes_xywh = boxes_xywh[keep]
        scores = scores[keep]
        class_ids = class_ids[keep]
        # xywh (center format) -> xyxy
        boxes_xyxy = np.empty_like(boxes_xywh)
        boxes_xyxy[:, 0] = boxes_xywh[:, 0] - boxes_xywh[:, 2] / 2
        boxes_xyxy[:, 1] = boxes_xywh[:, 1] - boxes_xywh[:, 3] / 2
        boxes_xyxy[:, 2] = boxes_xywh[:, 0] + boxes_xywh[:, 2] / 2
        boxes_xyxy[:, 3] = boxes_xywh[:, 1] + boxes_xywh[:, 3] / 2
        return boxes_xyxy, scores, class_ids

    @staticmethod
    def nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> list[int]:
        """Pure-numpy Non-Maximum Suppression. Returns kept indices."""
        if boxes.size == 0:
            return []
        x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
        areas = (x2 - x1) * (y2 - y1)
        order = scores.argsort()[::-1]
        keep: list[int] = []
        while order.size > 0:
            i = int(order[0])
            keep.append(i)
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
            union = areas[i] + areas[order[1:]] - inter
            iou = np.where(union > 0, inter / union, 0.0)
            order = order[1:][iou <= iou_threshold]
        return keep

    # -- inference ---------------------------------------------------------------
    def detect(self, image_bgr: np.ndarray,
               conf_threshold: float | None = None,
               iou_threshold: float | None = None) -> list[Detection]:
        if self._session is None or self._input_name is None:
            raise ModelNotAvailableError("ONNX session not loaded - call load() first")
        conf = self.config.confidence_threshold if conf_threshold is None else conf_threshold
        iou = self.config.iou_threshold if iou_threshold is None else iou_threshold
        size = self.config.input_size

        letterboxed, scale, (pad_x, pad_y) = self.letterbox(image_bgr, size)
        blob = cv2.dnn.blobFromImage(
            letterboxed, 1.0 / 255.0, (size, size), (0, 0, 0), swapRB=True, crop=False)
        output = self._session.run(None, {self._input_name: blob})[0]
        boxes_xyxy, scores, class_ids = self.decode_outputs(output, conf)

        keep = self.nms(boxes_xyxy, scores, iou)
        detections: list[Detection] = []
        h, w = image_bgr.shape[:2]
        for idx in keep[: self.config.max_detections]:
            x1, y1, x2, y2 = boxes_xyxy[idx]
            # Map back to original image coordinates.
            ox1 = int(round((x1 - pad_x) / scale))
            oy1 = int(round((y1 - pad_y) / scale))
            ox2 = int(round((x2 - pad_x) / scale))
            oy2 = int(round((y2 - pad_y) / scale))
            ox1, oy1 = max(0, ox1), max(0, oy1)
            ox2, oy2 = min(w - 1, ox2), min(h - 1, oy2)
            if ox2 - ox1 < 2 or oy2 - oy1 < 2:
                continue
            class_id = int(class_ids[idx])
            class_name = (
                self.config.class_names[class_id]
                if 0 <= class_id < len(self.config.class_names)
                else f"class_{class_id}"
            )
            detections.append(Detection(
                class_name=class_name,
                confidence=float(scores[idx]),
                bbox=(ox1, oy1, ox2 - ox1, oy2 - oy1),
                severity=self.config.severity_for(class_name),
                engine="onnx-yolo",
                is_demo=False,
            ))
        return detections

    @property
    def info(self) -> ModelInfo:
        return ModelInfo(
            name=self.model_name,
            version=self.model_version,
            engine="onnx-yolo",
            format="onnx",
            is_demo=False,
            class_names=self.config.class_names,
            device=self._device,
        )
