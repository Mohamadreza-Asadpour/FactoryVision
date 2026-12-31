"""C++ extension bindings smoke tests (skipped when not built)."""
from __future__ import annotations

import numpy as np
import pytest

factoryvision_core = pytest.importorskip(
    "factoryvision_core", reason="C++ core not built (cmake -S cpp -B cpp/build)")


def test_build_info() -> None:
    info = factoryvision_core.build_info()
    assert "opencv" in info
    assert info["cxx_standard"] == 17


def test_quality_metrics_on_synthetic_frame() -> None:
    rng = np.random.default_rng(1)
    frame = rng.uniform(90, 180, (120, 160, 3)).astype(np.uint8)
    q = dict(factoryvision_core.ImageProcessor.assess_quality(frame))
    assert q["valid"] is True
    assert 90 <= q["brightness"] <= 180
    assert q["sharpness"] > 10


def test_blur_and_threshold_pipeline() -> None:
    img = np.zeros((50, 60, 3), np.uint8)
    img[10:40, 15:45] = 200
    blurred = factoryvision_core.ImageProcessor.gaussian_blur(img, 5, 1.5)
    assert blurred.shape == img.shape
    binary = factoryvision_core.ImageProcessor.threshold_otsu(
        factoryvision_core.ImageProcessor.to_grayscale(img))
    assert int(binary.max()) == 255
    assert 900 <= int((binary > 0).sum()) <= 1200


def test_geometry_engine_calibration_and_measurement() -> None:
    mask = np.zeros((200, 200), np.uint8)
    mask[40:160, 40:160] = 255  # 120 px square
    features = dict(factoryvision_core.GeometryEngine.analyze_part(mask))
    # contourArea uses pixel-center polygons: a 120px filled square -> 119^2
    assert 14100 <= features["area"] <= 14400
    engine = factoryvision_core.GeometryEngine.from_reference(12.0, 120.0)
    contour = factoryvision_core.ContourAnalyzer.find_contours(mask)[0]
    result = dict(engine.measure_dimensions(contour, 0.2, 0.2, 12.0, 12.0))
    assert abs(result["width_mm"] - 12.0) < 0.3
    assert result["within_tolerance"] is True


def test_frame_buffer_roundtrip() -> None:
    buffer = factoryvision_core.FrameBuffer(4)
    frame = np.full((16, 16, 3), 42, np.uint8)
    assert buffer.push(frame, "test") == 1
    record = buffer.pop_latest(100)
    assert record is not None
    assert record["frame_id"] == 1
    assert record["source"] == "test"
    assert int(record["image"].mean()) == 42


def test_camera_processor_gates_black_frames() -> None:
    cam = factoryvision_core.CameraProcessor()
    black = np.zeros((120, 160, 3), np.uint8)
    intake = cam.process_frame(black, "camera-01")
    assert intake["accepted"] is False
    assert intake["frame_id"] == 0


def test_parallel_enhance_batch() -> None:
    rng = np.random.default_rng(3)
    frames = [rng.uniform(60, 200, (60, 80, 3)).astype(np.uint8) for _ in range(6)]
    out = factoryvision_core.parallel_enhance(frames, 2.5, workers=2)
    assert len(out) == 6
    assert all(o.shape == (60, 80) for o in out)  # grayscale enhanced
