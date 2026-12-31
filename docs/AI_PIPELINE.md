# FactoryVision AI — AI Pipeline

How a frame becomes a PASS/FAIL decision, and how to train your own model.

## 1. Pipeline stages

```
frame (BGR H×W×3 uint8)
  │
  ├─ 1. VALIDATE            C++ CameraProcessor / ImageProcessor.assess_quality
  │     brightness, contrast, Laplacian variance (blur), size gate.
  │     Rejected frames never get an inspection id.
  │
  ├─ 2. PREPROCESS          C++ DefectPreprocessor.enhance
  │     grayscale → CLAHE(2.5, 8×8) → bilateral(9, 60, 60)
  │
  ├─ 3. LOCALIZE            backdrop-referenced segmentation
  │     border-median estimate → fixed threshold (+Otsu fallback)
  │     → morphological close → largest filled contour
  │     → ContourFeatures (area, circularity, solidity, bbox,
  │       aspect ratio, min-area rect, normalized rotation)
  │
  ├─ 4. DETECT              active detector (registry-selected)
  │     ClassicalCVDemoDetector | OnnxYoloDetector | UltralyticsYoloDetector
  │
  ├─ 5. MEASURE             calibrated geometry
  │     px→mm via product-type calibration; orientation-invariant
  │     tolerance evaluation (sorted short/long sides vs sorted specs)
  │
  ├─ 6. RULES               pure rules engine
  │     confidence gate → critical-class rule → max-defect rule →
  │     dimension-tolerance rule → PASS/FAIL + reasons
  │
  └─ 7. PUBLISH             DB + annotated image + WebSocket + MQTT
```

## 2. Defect classes and severities

| Class | Default severity | Demo-engine detection method |
|---|---|---|
| crack | **critical** | bottom-hat(11) hairline strokes: length ≥ 22 px, thickness ≤ 1.2 px |
| missing_component | **critical** | expected bolt-hole lattice: adaptive dark-disk presence test |
| incorrect_assembly | **critical** | rotation beyond tolerance (mod-90 normalized for rectangles) |
| dimension_incorrect | major | calibrated mm vs product spec (±tolerance) |
| deformation | major | circular parts: bbox aspect ratio; rectangular: circularity deviation |
| surface_scratch | major | top/bottom-hat(25) fat elongated strokes: elongation ≥ 3, thickness ≥ 1.5 |
| coating_defect | major | HSV saturation/value fault fraction inside part (painted types) |
| contamination | minor | compact blobs (solidity ≥ 0.75, elongation < 3) |
| manufacturing_irregularity | minor | reserved / custom rules |

Surface analysis is a **complementary partition**: fat strokes → scratches,
hairline strokes → cracks, compact blobs → contamination. Claimed regions are
excluded from later checks to prevent duplicate reporting. Machined features
(bolt holes) and the part boundary ring are masked out — they are design, not
defect.

## 3. The three detector backends

### ClassicalCVDemoDetector (`builtin`, active by default)
Rule-based classical computer vision running through the C++ core (cv2
fallback keeps `ai/` usable standalone). **This is a demonstration engine —
it is not a trained neural network and every detection it produces is flagged
`is_demo=true` / `engine="classical-cv-demo"` across the API, database, MQTT
and UI.** It exists so the platform is genuinely operable before a trained
model exists — the honest alternative to fake predictions.

Measured behavior on the synthetic validation set (2026-12-22, sandbox CPU):
9/9 defect scenarios detected, 0/60 clean-part false rejects.

### OnnxYoloDetector (`onnx`)
Full YOLO-style inference on ONNX Runtime: letterbox preprocessing, graph
execution, YOLOv8-output decoding, pure-NumPy NMS. Selects the CUDA execution
provider when available and falls back to CPU automatically. Works with any
`ultralytics export format=onnx` model. Class names come from the registry
entry, so COCO or custom-defect exports both work.

### UltralyticsYoloDetector (`pt`)
Loads `.pt` weights through the optional heavy stack (torch + ultralytics,
see `backend/requirements-ai.txt`). Reported unavailable (with install hints)
when the stack is missing — the platform keeps running.

## 4. Model registry

Authoritative source: `ai/models/registry.json`, mirrored into the
`ai_models` PostgreSQL table. Fields: name, version, format (`builtin|onnx|pt`),
path, input size, class names, confidence/IoU thresholds, status
(`registered|active|disabled`), `is_demo`, notes, metrics.

Workflow to bring your own model:

```bash
# 1. generate a starting dataset (synthetic, deterministic)
python -m ai.training.generate_dataset --out ai/datasets/demo_v1 --train 120 --val 40

# 2. train (requires backend/requirements-ai.txt)
python -m ai.training.train_yolo --data ai/datasets/demo_v1/data.yaml --epochs 80

# 3. export to ONNX (recommended runtime)
python -m ai.training.export_onnx --weights ai/exports/factoryvision_defect/weights/best.pt

# 4. register + activate through the API (no restart needed)
curl -X POST http://localhost:8000/api/models -H "Authorization: Bearer $T" \
     -H "Content-Type: application/json" \
     -d '{"name":"defect-v1","version":"1.0.0","format":"onnx","path":"defect-v1.onnx"}'
curl -X POST http://localhost:8000/api/models/2/activate -H "Authorization: Bearer $T"
```

## 5. Evaluation

`ai/evaluation/metrics.py` implements IoU matching, greedy detection matching,
per-class precision/recall/F1 and AP — no external metric dependencies:

```python
from ai.evaluation.metrics import evaluate_detector
report = evaluate_detector(detector, "ai/datasets/demo_v1", iou_threshold=0.5)
# {"per_class": {...}, "macro_f1": ..., "n_images": ..., "iou_threshold": 0.5}
```

Only **measured** values are ever reported. The platform never fabricates
accuracy numbers; a freshly registered model ships with empty `metrics`
until you evaluate it.

## 6. Benchmarking

```bash
python -m ai.benchmarks.benchmark_inference
```

Measures preprocessing, localization, detection and end-to-end latency with
p95 statistics on synthetic frames, plus throughput. Measured reference
(sandbox, 2 vCPU, CPU-only): ~26 ms total inspection latency, ~38 fps —
your numbers will differ; run it on your target hardware and record them.

## 7. Synthetic dataset generator

`ai/training/dataset_generator.py` renders deterministic conveyor scenes:
brushed-metal / painted parts with bolt-hole lattices and the full defect
plan vocabulary. Uses:

* demo assets (`scripts/generate_demo_assets.py`),
* the simulated camera (`backend/app/services/camera_sim.py`),
* a YOLO-format starting dataset for training.

All synthetic content is clearly labeled as synthetic — it is a starting
point to be replaced/augmented with real production imagery.
