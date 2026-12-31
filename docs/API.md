# FactoryVision AI — REST & WebSocket API

Base URL: `/api` · Auth: `Authorization: Bearer <JWT>` · OpenAPI: `GET /docs`

## Authentication
| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/api/auth/login` | public | `{"username","password"}` → `{access_token, username, role}` |
| GET | `/api/auth/me` | any | current user profile |

Roles: `admin` (everything), `operator` (+inspect, manage products), `viewer` (read-only).
Demo credentials (change in production): `admin/admin123`, `operator/operator123`, `viewer/viewer123`.

## System
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/health` | public | service health, worker stats, PLC status |
| GET | `/api/system/info` | any | detector backend availability |
| GET | `/api/dashboard/overview` | any | KPIs: totals, pass rate, defect rate, avg inference ms, uptime, lines, recent inspections |

## Inspections
| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/api/inspections/image` | operator+ | multipart `file` + optional `product_type_code`, `line_code`, `save_images` → full inspection event (result, detections[], timings_ms, measurements, reasons) |
| POST | `/api/inspections/video` | operator+ | multipart `file` (video) + `max_frames` → sampled inspections summary `{total_frames_in_video, inspected, passed, failed, inspections[]}` |
| POST | `/api/inspections/simulated/frame` | operator+ | inspect one simulated-camera frame synchronously |
| GET | `/api/inspections` | any | paged list: `page`, `page_size`, `result`, `product_type`, `defect_class`, `line_code`, `hours` |
| GET | `/api/inspections/{uid}` | any | detail incl. `defects[]` and `metadata_json` |
| GET | `/api/inspections/{uid}/image/{original\|annotated}` | any | stored JPEG |

Inspection event shape (also pushed over WebSocket/MQTT):
```json
{
  "inspection_uid": "uuid", "result": "PASS|FAIL",
  "product_type_code": "flange-m8", "inspected_at": "iso",
  "processing_duration_ms": 26.1, "inference_ms": 21.4, "defect_count": 2,
  "model_name": "classical-cv-demo", "model_version": "1.0.0",
  "engine": "classical-cv-demo", "is_demo": true,
  "image_path": "images/x.jpg", "annotated_path": "images/x_annotated.jpg",
  "reasons": ["defect count 2 exceeds maximum allowed 0"],
  "failed_rules": ["max_defects"],
  "detections": [{"class_name": "surface_scratch", "confidence": 0.97,
                   "bbox": [x, y, w, h], "severity": "major",
                   "engine": "classical-cv-demo", "is_demo": true, "metadata": {}}],
  "measurements": {"width_mm": 30.1, "height_mm": 30.0, "within_tolerance": true},
  "timings_ms": {"validate_ms": 1.6, "preprocess_ms": 3.1,
                  "localize_ms": 1.2, "inference_ms": 21.4}
}
```

## Simulated camera (demo mode)
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/camera/next-frame` | any | one conveyor JPEG frame (headers: `X-Frame-Id`, `X-Defect-Plan`) |
| GET | `/api/camera/status` | any | simulator info |
| POST | `/api/camera/inspect-frame` | operator+ | form `product_type_code`, `line_code` → queues async inspection `{frame_id, queued, defect_plan}`; result arrives via WebSocket `live.inspected` |

## WebSocket — `GET /api/ws?token=<jwt>`
Server pushes JSON messages:
- `{"type": "hello", "data": {"user": "..."}}`
- `{"type": "inspection.completed", "data": <inspection event>}`
- `{"type": "live.inspected", "data": <inspection event + simulated>}`
- `{"type": "live.error", "data": {"error": "..."}}`
Client may send `"ping"` → `"pong"`. Reconnect on drop.

## Products
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/products/types` | any | product types incl. tolerances, critical defect classes |
| POST | `/api/products/types` | operator+ | create (validation per schema) |
| PUT | `/api/products/types/{code}` | operator+ | update |
| DELETE | `/api/products/types/{code}` | operator+ | delete |
| GET | `/api/products` | any | paged products |
| POST | `/api/products` | operator+ | create `{serial_number, batch_number, product_type_code}` |

## AI models
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/models` | any | registry + backend availability |
| POST | `/api/models` | admin | register `{name, version, format: builtin\|onnx\|pt, path, input_size, class_names, confidence_threshold, iou_threshold, notes}` |
| POST | `/api/models/{id}/activate` | admin | activate (pipeline switches instantly) |

## Analytics
| Method | Path | Description |
|---|---|---|
| GET | `/api/analytics/summary?days=7` | totals, pass rate, defect distribution, by-line |
| GET | `/api/analytics/defects?days=7` | `{distribution[], by_line[], volume[], hourly[]}` |

## Reports
| Method | Path | Description |
|---|---|---|
| GET | `/api/reports` | report history |
| GET | `/api/reports/export?format=pdf\|csv&days=7` | download |

## Settings
| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/settings` | any | `{groups: {category: [{key, value, description}]}}` |
| PUT | `/api/settings` | admin | `{"values": {key: value}}` |

## Lines & industrial integration
| Method | Path | Description |
|---|---|---|
| GET | `/api/lines` | per-line status, camera, throughput, PLC counters, MQTT status |
| GET | `/api/lines/simulator/status` | camera/worker/MQTT/PLC combined |
