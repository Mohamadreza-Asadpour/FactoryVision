# FactoryVision AI — Architecture

Intelligent Quality Control for Modern Manufacturing.

FactoryVision AI is a hybrid **Python + C++17** industrial inspection platform.
The design rule is simple: *native code owns the millisecond path, Python owns
the plant, and neither talks to the other through anything slower than memory.*

## 1. System overview

```mermaid
flowchart TB
    subgraph Sources["Frame sources"]
        CAM["Industrial camera (OpenCV)"]
        VID["Uploaded video / image"]
        SIM["Simulated conveyor camera"]
    end

    subgraph CPP["FactoryVision Core — C++17 / OpenCV (pybind11: factoryvision_core)"]
        CP["CameraProcessor\nvalidation + quality gate"]
        IP["ImageProcessor\ndenoise · CLAHE · edges · morphology"]
        DP["DefectPreprocessor\ntop/bottom-hat · background model · ROI"]
        GE["GeometryEngine\ncontours · px↔mm · perspective"]
        FB["FrameBuffer\nthread-safe ring, drop-oldest"]
        TP["ThreadPool\nparallel batch processing"]
    end

    subgraph AI["AI Inspection Engine — Python (ai/)"]
        REG["Model registry\nbuiltin | onnx | pt"]
        DET["Detector abstraction\nClassicalCVDemo · OnnxYOLO · UltralyticsYOLO"]
    end

    subgraph BE["FastAPI backend"]
        PIPE["Inspection pipeline (14 steps)"]
        RULES["Rules engine\ncritical · count · tolerance"]
        API["REST + JWT/RBAC"]
        WS["WebSocket hub"]
        MQ["MQTT service\nbroker or in-process bus"]
        DB[("PostgreSQL / SQLite")]
        FS[("storage/images")]
    end

    PLC["PLC simulator\nconveyor · tracking · rejector"]
    FE["React + TS dashboard (8 pages)"]

    Sources --> CP --> IP --> DP
    CP --> FB
    TP --> IP
    DP --> GE
    CPP -->|"numpy frames, GIL released"| DET
    DET --> PIPE --> RULES
    PIPE --> DB
    PIPE --> FS
    PIPE --> WS --> FE
    PIPE --> MQ --> PLC
    RULES --> PIPE
    REG --> DET
    FE --> API --> PIPE
```

## 2. Layer responsibilities

| Layer | Owns | Never does |
|---|---|---|
| **C++ Core** (`cpp/`) | frame validation, denoise, CLAHE, Canny, morphology, contour analysis, calibrated measurement, perspective correction, ring buffering, parallel batches | networking, business rules, persistence |
| **AI engine** (`ai/`) | detector abstraction, YOLO (.pt/.onnx) inference, classical-CV demo checks, model registry, training/export/evaluation, benchmarks | HTTP, database |
| **Backend** (`backend/`) | inspection orchestration, rules, REST/WS/MQTT, auth+RBAC, analytics, reports, PLC bridge | pixel-level algorithms (delegates to C++) |
| **PLC simulator** (`plc_simulator/`) | conveyor tracking, advisory-event validation, reject actuation (simulated), counters | AI inference — it consumes results, never produces them |
| **Frontend** (`frontend/`) | command-center UX, live canvas overlays, charts, settings UI | any business rule duplication (server is the authority) |

## 3. Python ⇄ C++ boundary

* **pybind11 module** `factoryvision_core`, built by CMake, linked against OpenCV
  (static minimal build supported; any system OpenCV ≥ 4.5 works).
* **Zero-copy in**: functions accept `py::array_t<uint8_t, c_style|forcecast>`;
  a `cv::Mat` header wraps the NumPy buffer — no pixel copy entering C++.
* **Single copy out**: results are materialized into a fresh NumPy array once.
* **GIL released** (`py::gil_scoped_release`) around every OpenCV call, so
  FastAPI's thread pool keeps serving while C++ crunches.
* **Structured results** (quality metrics, contour features, measurements)
  cross as plain Python dicts — no JSON strings, no pickles.
* Boundary convention: BGR `H×W×3 uint8` NumPy; RGB conversion happens once in Python.
* Heavy fan-out work (batch enhancement) runs on a C++ `ThreadPool`
  (`parallel_enhance`), one copy of the GIL released for the whole batch.

## 4. Inspection lifecycle (14 steps)

`InspectionPipeline.run()` (backend/app/services/pipeline.py):

1. receive frame (decoded upstream) → 2. **validate** (C++ quality gate:
   brightness/contrast/Laplacian variance) → 3. assign `frame_id` + unique
   `inspection_uid` (UUID4) → 4. **C++ preprocessing** (CLAHE + bilateral) →
   5. **part localization** (backdrop-referenced segmentation, largest filled
   contour) → 6. region features (area, circularity, solidity, rotation,
   min-area rect) → 7. **AI detection** (active detector from the registry,
   confidence threshold from the product type) → 8. **geometric measurements**
   (px→mm via calibration, orientation-invariant tolerance check) →
   9. **rules evaluation** (critical classes, max defects, dimension tolerance;
   sub-threshold detections discarded first) → 10. **PASS/FAIL decision** →
   11. persist inspection + defects (images referenced, not embedded) →
   12. save annotated JPEG → 13. **publish** (WebSocket + MQTT
   `factoryvision/{line}/inspection`, alerts on FAIL) → 14. dashboards update
   live. Every stage's duration lands in `metadata_json.timings_ms`.

## 5. Inference abstraction

```mermaid
classDiagram
    class BaseDetector {
        +load()*
        +detect(image, conf, iou)* list~Detection~
        +timed_detect() tuple
        +warmup() float
        +info() ModelInfo
        +availability()$ dict
    }
    class ClassicalCVDemoDetector {
        engine: classical-cv-demo
        is_demo: true
    }
    class OnnxYoloDetector {
        engine: onnx-yolo
        letterbox + decode + NMS
        CUDA EP auto-fallback to CPU
    }
    class UltralyticsYoloDetector {
        engine: ultralytics-yolo
        optional torch stack
    }
    BaseDetector <|-- ClassicalCVDemoDetector
    BaseDetector <|-- OnnxYoloDetector
    BaseDetector <|-- UltralyticsYoloDetector
    class ModelRegistry {
        registry.json + ai_models table
    }
    class ActiveDetectorManager {
        thread-safe hot-swap
    }
    ModelRegistry --> BaseDetector : creates via DetectorFactory
    ActiveDetectorManager --> BaseDetector : serves pipeline
```

Switching models is a registry status change (`POST /api/models/{id}/activate`)
— the next frame is inspected by the new backend, no restart. Honesty policy:
every `Detection` carries `engine` and `is_demo`; the demo engine is labeled
at the API, database, MQTT and UI level.

## 6. Industrial integration & safety model

* MQTT topics: `{prefix}/{line}/inspection | status | commands | alerts`.
* Transport is pluggable: real broker (Mosquitto via paho-mqtt) or an
  in-process bus for the zero-setup demo — same interface.
* **The AI result is advisory data.** The PLC simulator independently
  validates every event (`validate_event`: required fields, PASS/FAIL domain,
  FAIL-must-have-reasons) before actuating its simulated rejector; a disarmed
  rejector fails safe. Real deployments must use safety-rated PLCs,
  independent interlocks and fail-safe behavior — see
  [PLC_INTEGRATION.md](PLC_INTEGRATION.md).

## 7. Data model

13 tables (see `backend/alembic/versions/*_initial_schema.py`): users,
product_types, products, production_lines, cameras, inspection_rules,
inspections, detected_defects, ai_models, system_events, reports, settings +
alembic_version. Images live on the filesystem (`storage/images`) and are only
referenced from the database. Indexed hot paths: `(result, inspected_at)`,
`(line_id, inspected_at)`, `(defect_class, created_at)`.

## 8. Deployment topologies

* **Zero-setup demo**: SQLite + in-process MQTT bus + embedded PLC simulator +
  simulated camera (default `.env.example`).
* **Production-ish**: `docker compose up` → PostgreSQL 16, Mosquitto,
  backend (multi-stage build compiles the C++ core), nginx-served frontend
  with `/api` + `/ws` proxying.

## 9. Key decisions & trade-offs

| Decision | Rationale |
|---|---|
| C++ for preprocessing/geometry | deterministic latency, no GIL contention on the hot path |
| Rules engine as pure function | unit-testable, no I/O, auditable decisions |
| Classical-CV demo detector | the platform must be honestly functional without a trained neural model; clearly labeled, replaceable via registry |
| SQLite fallback | zero-friction local demo; identical SQLAlchemy models + Alembic migration for PostgreSQL |
| Images on filesystem | industrial image volumes do not belong in the RDBMS |
| In-process MQTT bus | full event-driven architecture demonstrable without broker infrastructure |
