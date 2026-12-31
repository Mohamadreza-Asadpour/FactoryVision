# FactoryVision AI — Development Guide

Local setup for every component, testing, and the engineering conventions
used in this repository.

## 1. Prerequisites

| Component | Version | Notes |
|---|---|---|
| Python | **3.10** (3.11/3.12 work) | the sandbox CI runs 3.12 |
| Node.js | ≥ 18 | frontend |
| CMake | ≥ 3.15 | C++ core |
| C++ compiler | MSVC 2019+/GCC 11+/Clang 13+ | C++17 |
| OpenCV | ≥ 4.5 (core, imgproc) | system package, vcpkg or brew |
| PostgreSQL | 16 (optional) | SQLite works out of the box |
| Mosquitto | 2.x (optional) | internal bus works out of the box |

## 2. Quick start (zero infrastructure, 5 commands)

```bash
git clone <repo> FactoryVision-AI && cd FactoryVision-AI
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt pybind11
make build-cpp           # cmake + build (OpenCV required)
python -m uvicorn backend.app.main:app --port 8000
```

The backend auto-initializes the SQLite database, seeds users/lines/product
types, registers the demo detector, starts the embedded PLC simulator and the
inspection worker. Then the frontend:

```bash
cd frontend && npm install && npm run dev   # http://localhost:3000
```

Sign in with `admin / admin123` (admin), `operator / operator123`,
`viewer / viewer123` — demo credentials, change for any real deployment.

Demo data (uses the real pipeline, takes ~1 min):

```bash
python scripts/generate_demo_assets.py   # synthetic parts + conveyor video
python scripts/seed_demo.py --records 84 # 48h of real-pipeline inspection history
```

## 3. Windows 10 setup

```powershell
# 1. Python 3.10 from python.org (check "Add to PATH")
py -3.10 -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt pybind11

# 2. OpenCV C++ via vcpkg
git clone https://github.com/microsoft/vcpkg C:\vcpkg
C:\vcpkg\bootstrap-vcpkg.bat
vcpkg install opencv4:x64-windows
setx VCPKG_ROOT C:\vcpkg

# 3. CMake (winget install Kitware.CMake or visualstudio Build Tools C++ workload)
cd cpp
cmake -S . -B build -A x64 `
  -DCMAKE_TOOLCHAIN_FILE="$env:VCPKG_ROOT\scripts\buildsystems\vcpkg.cmake" `
  -Dpybind11_DIR=$(python -m pybind11 --cmakedir)
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure

# 4. backend + frontend
cd ..
copy .env.example .env        # defaults are fine for the demo
python -m uvicorn backend.app.main:app --port 8000 --reload
cd frontend; npm install; npm run dev
```

The pybind extension on Windows is `factoryvision_core*.pyd` inside
`cpp\build\Release` — set `FV_CORE_LIB_DIR=cpp/build/Release` in `.env`.

## 4. PostgreSQL + Mosquitto (production-style)

```bash
docker compose up -d postgres mosquitto
export FV_DATABASE_URL="postgresql+psycopg://factoryvision:factoryvision@localhost:5432/factoryvision"
export FV_MQTT_MODE=broker
alembic upgrade head          # from backend/ ; autogenerate with: alembic revision --autogenerate -m "..."
```

Full stack including the built frontend: `docker compose up -d --build`.

## 5. Repository layout

```
backend/   FastAPI app (api/ core/ models/ schemas/ services/ repositories/
           database/ workers/ mqtt/ websocket/ utils/), tests/, alembic/
cpp/       C++17 core, pybind11 bindings, GoogleTest suite
frontend/  React+TS+Vite+Tailwind dashboard (src/{api,components,pages,store,utils})
ai/        datasets/ models/ training/ inference/ evaluation/ benchmarks/
plc_simulator/  conveyor, rejector, PLC controller (+ standalone mode)
mqtt/      mosquitto.conf
storage/   images/ models/ demo/ (runtime data, git-ignored except .gitkeep)
scripts/   demo assets, seeding, benchmark, dev launchers
docs/      architecture + per-domain docs + screenshots
```

## 6. Testing

```bash
# Python (43 tests): API, auth/RBAC, inspection workflow, rules engine,
#                     analytics, PLC flow, C++ binding smoke tests
python -m pytest backend/tests -q

# C++ (44 tests)
cd cpp && ctest --test-dir build --output-on-failure

# Frontend (23 tests: formatters, Badge component, API client contract incl.
#             auth-header injection and 401 session handling)
cd frontend && npm test

# Full stack
cd frontend && npm run build        # strict TypeScript, zero errors
```

Test conventions:
* API tests run against a **temporary SQLite database** (see `conftest.py`)
  with the PLC embedded worker disabled; PLC flow tests attach a controller
  to the in-process bus explicitly.
* The inspection workflow tests use the real classical-CV demo engine on
  synthetic images — no mocks in the pipeline path.
* Rules-engine tests are pure functions (no DB, no I/O).

## 7. Coding conventions

* **Python**: PEP 8, type hints on public functions, docstrings on modules
  and services, structured logging via `backend.app.core.logging.get_logger`.
  Never swallow exceptions silently — log with context or re-raise.
* **C++**: C++17, RAII, `std::unique_ptr` for ownership, `std::mutex` +
  `std::condition_variable` for shared state, atomics for counters, bounded
  waits everywhere, `CV_Assert` for preconditions. No exceptions across the
  pybind boundary without conversion.
* **TypeScript**: strict mode, no unused locals/parameters, typed API client,
  no business logic in components (services/hooks only).
* Boundaries: `ai/` must stay importable without FastAPI; `cpp/` must build
  without Python installed (tests only); the PLC simulator must never import
  backend models.

## 8. Configuration reference

All settings are environment variables with the `FV_` prefix (see
`.env.example`): application/secret, database URL, storage, inspection
thresholds, MQTT mode/host/port, PLC embedded mode, C++ core lib dir.
Runtime-adjustable settings (confidence threshold, image quality, MQTT
prefix, ...) live in the `settings` table and are editable in the UI
(admin role).

## 9. Common tasks

| Task | Command |
|---|---|
| Regenerate demo assets | `python scripts/generate_demo_assets.py` |
| Seed 48h history | `python scripts/seed_demo.py --records 84` |
| Benchmark inference | `python -m ai.benchmarks.benchmark_inference` |
| Generate training dataset | `python -m ai.training.generate_dataset --out ai/datasets/v1` |
| Export DB migration | `cd backend && alembic revision --autogenerate -m "..."` |
| Run everything via Make | `make help` |

## 10. Known limitations

* The active demo detector is rule-based classical CV — honest, labeled, and
  meant to be replaced by a trained YOLO model for real defect taxonomies.
* Live-camera mode uses browser `getUserMedia`; industrial GigE/Basler
  cameras integrate through the same `CameraProcessor` intake but need an
  acquisition service (out of scope of the demo).
* The simulated camera and PLC are clearly labeled demo components; do not
  present their output as production measurements.
* No distributed deployment story yet (single backend node); the stateless
  API design makes horizontal scaling straightforward once the worker/queue
  layer is externalized.
