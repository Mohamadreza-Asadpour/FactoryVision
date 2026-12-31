# FactoryVision Core — the C++17 engine

The native heart of FactoryVision AI: image processing, geometry, threading.

## Layout

```
cpp/
├── CMakeLists.txt              # options: FV_BUILD_TESTS, FV_BUILD_BINDINGS, FV_GTEST_LOCAL_DIR
├── include/fv/
│   ├── image_processor.hpp     # ImageProcessor + QualityMetrics
│   ├── geometry_engine.hpp     # ContourAnalyzer + GeometryEngine
│   ├── defect_preprocessor.hpp # DefectPreprocessor (defect-specific operators)
│   ├── frame_buffer.hpp        # FrameBuffer + FrameRecord
│   ├── camera_processor.hpp    # CameraProcessor + QualityGate + FrameIntake
│   └── thread_pool.hpp         # ThreadPool (header-only)
├── src/                        # implementations
├── bindings/pybind_module.cpp  # factoryvision_core Python extension
└── tests/                      # GoogleTest suite (44 tests)
```

## Modules

### ImageProcessor
`assess_quality` (brightness / contrast / Laplacian-variance sharpness),
`to_grayscale`, `gaussian_blur`, `median_blur`, `bilateral`, `resize`,
`resize_max_edge`, `normalize`, `clahe`, `canny`, `morphology`
(erode/dilate/open/close/gradient/tophat/blackhat), `threshold_otsu`,
`threshold`, `sharpen`.

### ContourAnalyzer & GeometryEngine
* `find_contours` / `find_holes` (RETR_EXTERNAL / RETR_CCOMP child level)
* `describe()` → `ContourFeatures`: area, perimeter, bbox, centroid,
  aspect ratio, circularity (4πA/P²), extent, solidity, rotation
  (**normalized to (-45°, 45°]** — rectangular parts are 90°-symmetric),
  min-area-rect short/long side, polygon approximation.
* `GeometryEngine(pixels_per_mm)` / `from_reference(reference_mm, measured_px)`
* `measure_dimensions(contour, w_tol, h_tol, expected_w, expected_h)` →
  `DimensionResult` — orientation-invariant: sorted measured sides vs sorted
  spec sides.
* `perspective_correct(src, quad, w, h)` — 4-point warp for camera
  calibration scenarios.
* `analyze_part(binary)` — largest-part feature extraction.

### DefectPreprocessor
Defect-separation operators: `denoise` (gaussian/median/bilateral),
`top_hat` / `bottom_hat` (bright/dark small structures),
`background_model` (per-pixel median of reference frames),
`difference_mask`, `extract_roi`, `enhance` (CLAHE + bilateral chain),
`channel_stats`.

### FrameBuffer
Thread-safe bounded FIFO with **drop-oldest** eviction and a
pop-newest-and-drain-backlog consumer semantic (inspection always wants the
freshest frame). Monotonic frame ids, pushed/dropped counters, blocking pop
with timeout, `clear()` wakes all waiters. Producers and consumers are fully
decoupled (camera thread ⇌ inspection worker).

### CameraProcessor
Intake pipeline: `QualityGate` (min size, brightness window, contrast,
sharpness) → validate → assign frame id → buffer push → `DefectPreprocessor::enhance`.
`FrameIntake` reports accepted/rejected + reason + elapsed ms.

### ThreadPool
Fixed worker pool with futures; destruction drains tasks. Powers
`parallel_enhance` (parallel batch preprocessing across frames).

## Python bindings

`pybind11_add_module(factoryvision_core)`:

* **Zero-copy ingress** — `py::array_t<uint8_t, c_style|forcecast>` wrapped as
  a `cv::Mat` header (`np_to_mat`), no pixel copy.
* **Single-copy egress** — `mat_to_np` allocates one NumPy array per result.
* **GIL released** for every OpenCV call (`py::gil_scoped_release`).
* Quality/contour/measurement results are returned as plain dicts.
* Boundary convention: BGR, `H×W×3` (or `H×W`) uint8.

Quick check from Python:

```python
import sys; sys.path.insert(0, "cpp/build")
import numpy as np, factoryvision_core as fvc

frame = np.random.uniform(90, 180, (120, 160, 3)).astype(np.uint8)
print(fvc.ImageProcessor.assess_quality(frame))      # brightness/contrast/sharpness
engine = fvc.GeometryEngine.from_reference(12.0, 120.0)   # 10 px/mm
```

## Building

Requirements: CMake ≥ 3.15, C++17 compiler, OpenCV ≥ 4.5 (core + imgproc),
Python 3.10+ with `pip install pybind11`, GoogleTest (auto-fetched, or point
`FV_GTEST_LOCAL_DIR` at a local clone).

```bash
# Linux / macOS
cd cpp
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
      -Dpybind11_DIR=$(python -m pybind11 --cmakedir)
cmake --build build -j
ctest --test-dir build --output-on-failure     # 44 tests
# extension lands at cpp/build/factoryvision_core*.so
```

```powershell
# Windows 10 (PowerShell, OpenCV via vcpkg: vcpkg install opencv4:x64-windows)
cd cpp
cmake -S . -B build -A x64 -DCMAKE_TOOLCHAIN_FILE="$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake" `
      -Dpybind11_DIR=$(python -m pybind11 --cmakedir)
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
# extension lands at cpp\build\Release\factoryvision_core*.pyd
```

The backend discovers the extension through `FV_CORE_LIB_DIR`
(default `cpp/build`, set in `.env` / `backend/app/core/config.py`).

## Tests (GoogleTest, 44 cases)

| Suite | Coverage highlights |
|---|---|
| ImageProcessor | geometry preservation, impulse-noise suppression, edge detection, speckle removal, Otsu separation, black/blurry gating, normalization, sharpening |
| ContourAnalyzer / GeometryEngine | circle/square features, hole detection, calibration, in/out-of-tolerance measurement, rotation estimation, perspective marker mapping |
| FrameBuffer | FIFO semantics, drop-oldest counters, backlog drain, blocking timeout, wake-on-push, clear, producer/consumer stress |
| DefectPreprocessor | top-hat bright strokes, bottom-hat dark strokes, median background model, anomaly masks, ROI clamping, channel stats, denoise modes |
| CameraProcessor | gate acceptance/rejection reasons, configurable gate, submit/consume roundtrip, rejected-frames-never-buffered |
| ThreadPool | futures, concurrency load, default worker count |

## Design rules

1. RAII everywhere; no raw owning pointers (smart pointers or value semantics).
2. Every blocking call documented and bounded (condition-variable waits use timeouts).
3. No exceptions escape the pybind boundary unguarded — Python gets typed errors.
4. No hidden allocations on the hot path: one boundary copy per image, max.
5. Thread-safe by construction: shared state guarded, atomics for counters.
