"""Simulated camera - generates synthetic conveyor frames (demo mode).

Renders a small library of synthetic parts (mix of OK and defective
variants) once at startup and cycles through them like a conveyor belt.
Every frame is REAL image data produced by the synthetic renderer - it is
clearly labeled as simulated, never as a real production photo.
"""
from __future__ import annotations

import threading
import uuid
from random import Random
from typing import Any

import numpy as np

from ai.training.dataset_generator import PartProfile, render_part
from backend.app.utils.imaging import encode_jpeg

SCENARIOS: list[list[str]] = [
    [],                                # OK part
    [],                                # OK part
    ["surface_scratch"],
    [],
    ["contamination"],
    [],
    ["missing_component"],
    [],
    ["crack"],
    ["deformation"],
    [],
    ["dimension_incorrect"],
]


class SimulatedCamera:
    """Thread-safe frame generator cycling through the scenario library."""

    def __init__(self, profile: PartProfile | None = None,
                 product_type_code: str = "flange-m8") -> None:
        self.profile = profile or PartProfile()
        self.product_type_code = product_type_code
        self._lock = threading.Lock()
        self._index = 0
        self._frame_counter = 0
        self._frames: list[tuple[bytes, list[str]]] | None = None

    def _build_frames(self) -> None:
        frames = []
        for i, plan in enumerate(SCENARIOS):
            img, _ = render_part(self.profile, plan, Random(100 + i))
            frames.append((encode_jpeg(img, 90), plan))
        self._frames = frames

    def next_frame(self) -> dict[str, Any]:
        with self._lock:
            if self._frames is None:
                self._build_frames()
            frames = self._frames or []
            jpeg, plan = frames[self._index % len(frames)]
            self._index += 1
            self._frame_counter += 1
            return {
                "frame_id": uuid.uuid4().hex[:16],
                "frame_number": self._frame_counter,
                "jpeg": jpeg,
                "product_type_code": self.product_type_code,
                "defect_plan": plan,   # ground truth of the synthetic render
            }

    def info(self) -> dict[str, Any]:
        return {
            "type": "simulated",
            "product_type_code": self.product_type_code,
            "scenario_count": len(SCENARIOS),
            "frames_served": self._frame_counter,
        }


_camera: SimulatedCamera | None = None


def get_simulated_camera() -> SimulatedCamera:
    global _camera
    if _camera is None:
        _camera = SimulatedCamera()
    return _camera


def numpy_to_jpeg(image_bgr: np.ndarray, quality: int = 90) -> bytes:
    return encode_jpeg(image_bgr, quality)
