"""Inference benchmark - real measured numbers only.

Measures preprocessing (C++ enhancement), localization, detection and the
full inspection latency on the synthetic demo assets, and reports FPS.
Results are printed and returned so scripts/benchmark.py can embed them
into documentation with the exact hardware they were measured on.
"""
from __future__ import annotations

import statistics
import time
from random import Random
from typing import Any

from ai.inference.classical_cv import ClassicalCVDemoDetector
from ai.inference.detections import DetectionConfig
from ai.training.dataset_generator import PartProfile, render_part


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(p / 100 * (len(ordered) - 1))))
    return ordered[idx]


def run_benchmark(n_frames: int = 60, seed: int = 7) -> dict[str, Any]:
    try:
        import factoryvision_core as fvcore  # noqa: F401
        cpp_available = True
    except ImportError:
        fvcore = None
        cpp_available = False

    profile = PartProfile()
    frames = []
    for i in range(n_frames):
        defects = ["surface_scratch", "contamination"] if i % 3 == 0 else \
                  ([] if i % 3 == 1 else ["missing_component"])
        img, _ = render_part(profile, defects, Random(seed + i))
        frames.append(img)

    detector = ClassicalCVDemoDetector(DetectionConfig(
        product_profile=profile.product_profile()))
    detector.load()

    # C++ preprocessing benchmark
    preprocess_times: list[float] = []
    if cpp_available:
        for img in frames:
            t0 = time.perf_counter()
            fvcore.DefectPreprocessor.enhance(img, 2.5)
            preprocess_times.append((time.perf_counter() - t0) * 1000)

    # Localization benchmark
    localize_times: list[float] = []
    for img in frames:
        t0 = time.perf_counter()
        detector.localize_part(img)
        localize_times.append((time.perf_counter() - t0) * 1000)

    # Full detection benchmark (after a warmup pass)
    detector.warmup()
    detect_times: list[float] = []
    det_counts: list[int] = []
    for img in frames:
        t0 = time.perf_counter()
        dets = detector.detect(img)
        detect_times.append((time.perf_counter() - t0) * 1000)
        det_counts.append(len(dets))

    total_ms = [(a + b) for a, b in zip(localize_times, detect_times)]
    total_with_pre = ([(p + a + b) for p, a, b in
                       zip(preprocess_times, localize_times, detect_times)]
                      if cpp_available else total_ms)
    fps = [1000.0 / t for t in total_with_pre if t > 0]

    report = {
        "frames": n_frames,
        "cpp_core_used": cpp_available,
        "engine": "classical-cv-demo",
        "preprocess_ms": {
            "mean": round(statistics.mean(preprocess_times), 2) if preprocess_times else None,
            "p95": round(_percentile(preprocess_times, 95), 2) if preprocess_times else None,
        },
        "localize_ms": {
            "mean": round(statistics.mean(localize_times), 2),
            "p95": round(_percentile(localize_times, 95), 2),
        },
        "detect_ms": {
            "mean": round(statistics.mean(detect_times), 2),
            "p95": round(_percentile(detect_times, 95), 2),
        },
        "total_inspection_ms": {
            "mean": round(statistics.mean(total_with_pre), 2),
            "p95": round(_percentile(total_with_pre, 95), 2),
        },
        "throughput_fps": {
            "mean": round(statistics.mean(fps), 1),
        },
        "avg_detections_per_frame": round(statistics.mean(det_counts), 2),
    }
    return report


def format_report(report: dict[str, Any]) -> str:
    lines = [
        "=" * 64,
        " FactoryVision AI - inference benchmark (measured on this machine)",
        "=" * 64,
        f" frames                  : {report['frames']}",
        f" engine                  : {report['engine']}",
        f" C++ core used           : {report['cpp_core_used']}",
        "",
        f" preprocessing (C++ enhance)  : "
        f"{report['preprocess_ms']['mean']} ms mean / {report['preprocess_ms']['p95']} ms p95",
        f" part localization            : "
        f"{report['localize_ms']['mean']} ms mean / {report['localize_ms']['p95']} ms p95",
        f" defect detection             : "
        f"{report['detect_ms']['mean']} ms mean / {report['detect_ms']['p95']} ms p95",
        f" total inspection latency     : "
        f"{report['total_inspection_ms']['mean']} ms mean / "
        f"{report['total_inspection_ms']['p95']} ms p95",
        f" throughput                   : "
        f"{report['throughput_fps']['mean']} fps mean",
        f" avg detections/frame         : {report['avg_detections_per_frame']}",
        "=" * 64,
        "Note: numbers are honest CPU measurements on the machine running this",
        "benchmark - they are NOT a guarantee of industrial real-time performance.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(run_benchmark()))
