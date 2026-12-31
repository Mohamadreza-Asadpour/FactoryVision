"""Image utilities: annotation rendering and JPEG codec helpers.

Annotation rendering intentionally lives in Python (not on the hot C++ path):
it happens once per accepted inspection, off the latency-critical route.
"""
from __future__ import annotations

import cv2
import numpy as np

# BGR palette per defect class (industrial HMI colors).
CLASS_COLORS: dict[str, tuple[int, int, int]] = {
    "surface_scratch": (0, 170, 255),       # amber
    "crack": (0, 0, 230),                   # red
    "deformation": (200, 120, 0),           # blue-ish
    "dimension_incorrect": (255, 120, 0),   # orange
    "coating_defect": (230, 90, 200),       # pink/violet
    "missing_component": (60, 60, 230),     # dark red
    "incorrect_assembly": (80, 80, 235),    # red-ish
    "contamination": (200, 200, 60),        # cyan-ish
    "manufacturing_irregularity": (160, 160, 160),
}

FONT = cv2.FONT_HERSHEY_SIMPLEX


def draw_detections(image_bgr: np.ndarray, detections: list[dict],
                    result: str = "PASS") -> np.ndarray:
    """Render bounding boxes, labels and confidence scores onto a copy."""
    canvas = image_bgr.copy()
    for det in detections:
        x, y, w, h = (int(v) for v in det.get("bbox", (0, 0, 0, 0)))
        color = CLASS_COLORS.get(det.get("class_name", ""), (255, 255, 255))
        cv2.rectangle(canvas, (x, y), (x + w, y + h), color, 2)
        label = f"{det.get('class_name', '?')} {float(det.get('confidence', 0)):.2f}"
        (tw, th), _ = cv2.getTextSize(label, FONT, 0.5, 1)
        y_text = max(th + 4, y - 4)
        cv2.rectangle(canvas, (x, y_text - th - 4), (x + tw + 4, y_text), color, -1)
        cv2.putText(canvas, label, (x + 2, y_text - 2), FONT, 0.5,
                    (20, 20, 20), 1, cv2.LINE_AA)
    # Result banner
    banner_color = (60, 180, 75) if result == "PASS" else (60, 60, 230)
    cv2.rectangle(canvas, (0, 0), (185, 34), banner_color, -1)
    cv2.putText(canvas, result, (10, 24), FONT, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    return canvas


def encode_jpeg(image_bgr: np.ndarray, quality: int = 92) -> bytes:
    ok, buf = cv2.imencode(".jpg", image_bgr,
                           [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return bytes(buf.tobytes())


def decode_image(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("unsupported or corrupt image payload")
    return image


def downscale_max(image_bgr: np.ndarray, max_edge: int) -> np.ndarray:
    h, w = image_bgr.shape[:2]
    long_edge = max(h, w)
    if long_edge <= max_edge:
        return image_bgr
    scale = max_edge / long_edge
    return cv2.resize(image_bgr, (int(w * scale), int(h * scale)),
                      interpolation=cv2.INTER_AREA)
