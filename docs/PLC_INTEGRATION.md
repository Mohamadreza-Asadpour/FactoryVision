# PLC Integration & Industrial Safety Model

How FactoryVision AI talks to industrial control equipment — and, more
importantly, where its authority ends.

## 1. The safety model (read this first)

> **AI never controls hazardous machinery. Full stop.**

FactoryVision AI inspection results are **advisory data**. The platform:

1. publishes structured inspection events,
2. never actuates anything itself,
3. expects the *controller* to independently validate every advisory event
   before any actuation,
4. treats "no valid event" as "no permission to act" (fail-safe).

The shipped PLC simulator implements this model in code — validation is not a
comment, it is a gate (`PLCController.validate_event`). For real machinery the
same logic must be implemented in a **safety-rated PLC**, with:

* independent validation of the AI event schema and plausibility,
* hard-wired interlocks (light curtains, e-stops, guard locks) that outrank
  any software decision,
* fail-safe behavior on timeout, malformed data or lost communication,
* appropriate safety integrity level (ISO 13849 PL / IEC 62061 SIL) for the
  risk assessment of the specific cell,
* the AI platform on an isolated network segment, never in the safety loop.

**The simulation is for development and demonstration only. It drives no real
I/O and must never be wired to actuators.**

## 2. Communication

MQTT, QoS 1, configurable prefix (default `factoryvision`):

| Topic | Direction | Payload |
|---|---|---|
| `factoryvision/{line}/inspection` | AI → PLC | full inspection event (JSON) |
| `factoryvision/{line}/alerts` | AI → PLC/MES | quality alerts (FAIL with reasons) |
| `factoryvision/{line}/status` | PLC → world | heartbeat: counters, belt snapshot, tags |
| `factoryvision/{line}/commands` | operator/PLC | `arm_rejector`, `disarm_rejector`, `estop`, `reset` |

Transport options (`FV_MQTT_MODE`):

* `broker` — real broker (Eclipse Mosquitto in docker-compose; set
  `FV_MQTT_HOST/PORT`, optional username/password).
* `internal` — in-process pub/sub bus with identical semantics; used by the
  embedded PLC simulator so the full event-driven loop runs with zero
  infrastructure.

## 3. Event schema (what the PLC validates)

```json
{
  "inspection_uid": "uuid",            // required
  "result": "PASS" | "FAIL",           // required, domain-checked
  "product_type_code": "flange-m8",    // required
  "line_code": "line01",
  "defect_count": 2,
  "reasons": ["defect count 2 exceeds maximum allowed 0"],  // FAIL must be non-empty
  "detections": [...], "measurements": {...}
}
```

`PLCController.validate_event` rejects (counter `invalid_events`):
missing required fields, `result` outside `PASS|FAIL`, and **FAIL events
without reasons** (an unexplainable reject is not actuable).

## 4. The PLC simulator

```
plc_simulator/
├── config.py     # PLCConfig: belt length, station slots, required fields, tags
├── conveyor.py   # slot-based belt with exact product tracking
├── rejector.py   # simulated pneumatic pusher (armed/disarmed, fail-safe)
└── plc.py        # PLCController: event intake, validation, reject logic, counters
```

Behavior per cycle (`FV_PLC_CYCLE_SECONDS`, default 2.0):

1. a product enters slot 0 (inspection station),
2. the newest advisory event tags the product with its result,
3. the belt advances one slot; uninspected products are marked
   `UNINSPECTED` (nothing is silently dropped),
4. FAIL products reaching the reject station trigger the pusher —
   **only if armed**; a disarmed rejector logs a fail-safe pass-through,
5. status heartbeat published with counters, belt snapshot and tags.

Counters: `passed`, `failed`, `rejected`, `invalid_events`, `cycles`.
Visible live in the UI (`/lines`) and via `GET /api/lines`.

### Run modes

* **Embedded** (default, `FV_PLC_EMBEDDED=true`): runs inside the backend
  process as a daemon thread — zero-setup demo.
* **Standalone**: `python -m plc_simulator --host localhost --port 1883 --line line01`
  against a real Mosquitto broker.

## 5. Wiring a REAL PLC (guidance, not a demo)

The platform side is already a standard industrial integration pattern:

```
FactoryVision AI ──MQTT──▶ Edge gateway / OPC-UA server ──▶ PLC (advisory input)
                                                            │
                                                    safety-rated logic
                                                    independent validation
                                                    interlocks + fail-safe
                                                            │
                                                       actuators
```

1. Subscribe your integration gateway to `factoryvision/{line}/inspection`.
2. Map the event to PLC input registers (via OPC-UA / Modbus / proprietary
   link) **as advisory signals** — e.g. `AI_RESULT` (0/1),
   `AI_INSPECTION_UID`, `AI_REASON_CODE`.
3. In the PLC: validate the signal set (sequence number freshness, schema
   sanity, heartbeat watch-dog), cross-check against upstream sensors.
4. Only the PLC program may drive the reject solenoid, and only through the
   same safety logic as any other reject source (aligned sensors, e-stop chain).
5. Publish a heartbeat from the PLC back; the platform marks the line
   degraded when heartbeats stop (UI shows it, nothing is actuated by AI).

## 6. Commands from the dashboard

Operators can arm/disarm the (simulated) rejector and trigger e-stop/reset —
published to `.../commands` and executed by the controller with its own tag
logic (`belt_running`, `rejector_armed`, `estop`). The UI never sends machine
commands directly to actuators; there is no such code path.

## 7. Testing the loop

```bash
# 1. backend with embedded PLC (default)
python -m uvicorn backend.app.main:app --port 8000

# 2. submit a defective part
curl -X POST http://localhost:8000/api/inspections/image \
     -H "Authorization: Bearer $T" -F file=@defect_part.jpg

# 3. observe the reject
curl http://localhost:8000/api/lines -H "Authorization: Bearer $T"
# → line01.plc.counters.rejected >= 1, rejector.actuations >= 1
```

The pytest suite covers event validation, belt tracking, fail-safe rejection
and the full AI→MQTT→PLC reject flow (`backend/tests/test_analytics_and_plc.py`).
