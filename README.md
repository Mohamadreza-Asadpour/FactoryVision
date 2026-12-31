<div align="center">

# FactoryVision AI

**Intelligent Quality Control for Modern Manufacturing**

A production-oriented industrial AI quality-inspection platform —
C++17 vision core, pluggable YOLO/ONNX inference, FastAPI orchestration,
MQTT/PLC integration and a real-time industrial command center.

`C++17` · `Python 3.10+` · `pybind11` · `OpenCV` · `ONNX Runtime` · `FastAPI` · `PostgreSQL` · `MQTT` · `React 18` · `TypeScript` · `Tailwind`

</div>

---

## What it is

FactoryVision AI inspects products moving along a manufacturing conveyor:
frames from a camera (real, uploaded, or simulated) are validated and
preprocessed by a **C++17 core**, analyzed by a **pluggable AI detection
engine**, measured against **calibrated geometric tolerances**, evaluated by
a **configurable rules engine**, and classified **PASS / FAIL** — with every
event streamed live to the dashboard and to a (simulated) PLC over MQTT.

Defect taxonomy: surface scratches, cracks, deformation, incorrect
dimensions, coating defects, missing components, incorrect assembly,
contamination, manufacturing irregularities — each detection carries class,
confidence, bounding box, severity, timestamps and engine provenance.

**Honesty first:** the shipped active engine is a rule-based *classical-CV
demo detector* (real algorithms through the C++ core), clearly labeled
`Demo CV` everywhere. The platform never presents synthetic or heuristic
results as trained-model inference — register a trained YOLO model
(`.pt`/`.onnx`) in the model registry and the pipeline switches instantly,
no code changes.

## Architecture

```mermaid
flowchart LR
    subgraph C++["FactoryVision Core (C++17 / OpenCV)"]
        A[CameraProcessor<br/>quality gate] --> B[ImageProcessor /<br/>DefectPreprocessor]
        B --> C[GeometryEngine<br/>px to mm calibration]
        A --- D[FrameBuffer<br/>thread-safe ring]
    end
    subgraph Python["AI engine + FastAPI"]
        C -->|pybind11 zero-copy| E[Detector abstraction<br/>classical-CV demo / YOLO .pt / .onnx]
        E --> F[Rules engine<br/>critical / count / tolerance]
        F --> G[(PostgreSQL / SQLite)]
        F --> H[WebSocket + MQTT]
    end
    H --> I[PLC simulator<br/>conveyor + rejector advisory]
    H --> J[Industrial Command Center<br/>React dashboard]
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[docs/AI_PIPELINE.md](docs/AI_PIPELINE.md) · [docs/CPP_ENGINE.md](docs/CPP_ENGINE.md) ·
[docs/PLC_INTEGRATION.md](docs/PLC_INTEGRATION.md) · [docs/API.md](docs/API.md) ·
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)

## Screenshots

| Overview | Live inspection |
|---|---|
| ![Overview dashboard](docs/screenshots/02_overview.png) | ![Live inspection](docs/screenshots/03_live_running.png) |

| History | Defect analytics |
|---|---|
| ![History](docs/screenshots/04_history.png) | ![Analytics](docs/screenshots/05_analytics.png) |

More: [login](docs/screenshots/01_login.png) ·
[products](docs/screenshots/06_products.png) ·
[models](docs/screenshots/07_models.png) ·
[production lines](docs/screenshots/08_lines.png) ·
[settings](docs/screenshots/09_settings.png)

## Feature highlights

- **C++17 FactoryVision Core** — quality gating (brightness/contrast/Laplacian
  blur detection), CLAHE + bilateral enhancement, Canny/morphology,
  contour analysis, calibrated px↔mm measurement, perspective correction,
  thread-safe drop-oldest frame buffering, parallel batch processing —
  exposed to Python via **zero-copy pybind11 bindings** (GIL released).
- **Pluggable AI inference** — classical-CV demo engine (active),
  YOLO via ONNX Runtime (letterbox + decode + NMS implemented from scratch,
  CUDA→CPU fallback), Ultralytics `.pt` (optional torch stack). Model
  registry with hot-swap activation.
- **14-step inspection lifecycle** with unique inspection/frame ids and
  per-stage latency telemetry on every record.
- **Rules engine** — critical-defect lock (a configured critical class always
  fails), max-defect counts, confidence gating, dimension tolerances;
  auditable `reasons` and `failed_rules` on every decision.
- **FastAPI backend** — JWT auth with admin/operator/viewer RBAC, pagination,
  OpenAPI docs, WebSocket live events, CSV/PDF reports, analytics
  aggregations, settings store.
- **Industrial integration** — MQTT (broker or in-process bus), PLC simulator
  with conveyor tracking, event validation and a fail-safe simulated rejector.
  *AI results are advisory; safety belongs to the controller* — see
  [docs/PLC_INTEGRATION.md](docs/PLC_INTEGRATION.md).
- **Industrial command center** — 8-page dark-theme dashboard: overview KPIs
  and charts, live inspection with bounding-box overlays (simulated line /
  image / video / webcam), filterable history with annotated evidence,
  defect analytics, product and quality-rule management, model registry,
  line/PLC/MQTT status, settings.
- **Training infrastructure** — deterministic synthetic defect dataset
  generator (YOLO format), Ultralytics training + ONNX export scripts,
  detection metrics (P/R/F1/AP) implemented from scratch.
- **Testing** — 44 GoogleTest C++ cases + 43 pytest cases (API, RBAC,
  workflow, rules, PLC flow, bindings) + strict-TypeScript frontend build.

## Quick start (zero infrastructure)

Requires Python 3.10+, Node ≥ 18, CMake and OpenCV (core, imgproc).

```bash
git clone <repo> FactoryVision-AI && cd FactoryVision-AI
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt pybind11

# build the C++ core (system OpenCV; see docs/CPP_ENGINE.md for vcpkg/Windows)
cd cpp && cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
        -Dpybind11_DIR=$(python -m pybind11 --cmakedir) && cmake --build build -j && cd ..

python -m uvicorn backend.app.main:app --port 8000       # SQLite + embedded PLC demo
cd frontend && npm install && npm run dev                # http://localhost:3000
```

Demo data through the real pipeline:

```bash
python scripts/generate_demo_assets.py      # synthetic parts + conveyor video
python scripts/seed_demo.py --records 84    # 48h of genuine inspection history
```

Sign in: `admin/admin123` · `operator/operator123` · `viewer/viewer123`
(demo credentials — change them for any real deployment).
Full instructions incl. Windows 10 + vcpkg: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

Full production-ish stack (PostgreSQL, Mosquitto, nginx):

```bash
cp .env.example .env   # set FV_DATABASE_URL + FV_MQTT_MODE=broker
docker compose up -d --build
```

## Measured performance

Reference benchmark (`python scripts/benchmark.py`, classical-CV demo engine,
C++ core enabled) — **measured on this machine: 2 vCPU sandbox, CPU-only** —
re-run on your hardware:

| Stage | mean | p95 |
|---|---|---|
| C++ preprocessing (enhance) | 3.72 ms | 3.93 ms |
| Part localization | 0.86 ms | 0.92 ms |
| Defect detection (9 rule checks) | 20.34 ms | 20.91 ms |
| **Total inspection latency** | **24.92 ms** | **26.64 ms** |
| Throughput | **40.7 fps** | — |

Detected-quality on the synthetic validation set: 9/9 defect scenarios
detected, 0/60 clean parts falsely rejected. These are honest CPU
measurements, not guarantees of industrial real-time performance.

## Repository layout

```
backend/        FastAPI app + tests + Alembic migrations
cpp/            C++17 core (include/fv, src, bindings, tests)
frontend/       React+TS+Vite+Tailwind dashboard
ai/             datasets · models · training · inference · evaluation · benchmarks
plc_simulator/  conveyor · rejector · PLC controller (embedded + standalone)
mqtt/           mosquitto.conf
storage/        images · models · demo (runtime data)
scripts/        demo assets, seeding, benchmark, dev launchers (sh + ps1)
docs/           architecture, AI pipeline, C++ engine, PLC integration, API, dev guide
docker-compose.yml + docker/    postgres · mosquitto · backend · nginx frontend
```

## Known limitations

- The active demo detector is rule-based classical CV tuned for the synthetic
  demo parts — real production defect taxonomies need a trained model
  (training/export scripts and registry workflow are included).
- Browser webcam mode is consumer-grade; industrial GigE/Basler cameras
  integrate through the same `CameraProcessor` intake with an acquisition service.
- Single-node backend; the stateless API design makes horizontal scaling a
  configuration exercise, not a rewrite.
- Demo mode components (simulated camera/PLC) are labeled as such and must
  never be presented as production measurements.

## Roadmap

- [ ] Segmentation head (U-Net/YOLO-seg) for pixel-accurate defect masks
- [ ] Anomaly-detection backend (PatchCore/PaDiM) for unseen defect classes
- [ ] Camera acquisition service (GigE Vision / Basler pypylon)
- [ ] Grafana metrics export + Prometheus endpoint
- [ ] Multi-line worker orchestration with Redis queue
- [ ] Model evaluation reports wired into the registry UI

## License

[MIT](LICENSE) — demo media and datasets are synthetic and generated by the
repository itself, so licensing is trivially clean.

<div align="center">
<i>FactoryVision AI — Intelligent Quality Control for Modern Manufacturing.</i>
</div>
