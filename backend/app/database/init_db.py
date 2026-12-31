"""Database initialization and baseline seeding (idempotent).

Creates the schema, seed users (admin/operator/viewer), production lines,
cameras, product types with quality rules, default settings and registers
the classical-CV demo detector as the active model.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.logging import get_logger
from backend.app.core.security import hash_password
from backend.app.database.base import Base
from backend.app.database.session import engine
from backend.app.models.entities import (AIModel, Camera, InspectionRule,
                                         Product, ProductType, ProductionLine,
                                         Setting, User)

logger = get_logger(__name__)

PRODUCT_TYPES = [
    {
        "code": "flange-m8", "name": "M8 Bolt Flange",
        "description": "Circular steel flange, 6 bolt holes, brushed finish",
        "shape": "circular", "px_per_mm": 8.0,
        "expected_diameter_mm": 30.0, "diameter_tolerance_mm": 0.6,
        "expected_holes": 6, "painted": False,
        "max_defects": 0, "min_confidence": 0.45,
        "critical_defect_classes": ["crack", "missing_component"],
    },
    {
        "code": "housing-cover", "name": "Motor Housing Cover",
        "description": "Painted rectangular housing cover, corner holes",
        "shape": "rectangular", "px_per_mm": 8.0,
        "expected_width_mm": 40.0, "expected_height_mm": 28.0,
        "width_tolerance_mm": 0.8, "height_tolerance_mm": 0.8,
        "expected_holes": 4, "painted": True,
        "max_defects": 1, "min_confidence": 0.45,
        "critical_defect_classes": ["crack", "missing_component",
                                    "incorrect_assembly"],
    },
    {
        "code": "connector-cap", "name": "Connector Cap",
        "description": "Small circular plastic cap, 2 alignment holes",
        "shape": "circular", "px_per_mm": 8.0,
        "expected_diameter_mm": 22.0, "diameter_tolerance_mm": 0.5,
        "expected_holes": 2, "painted": False,
        "max_defects": 0, "min_confidence": 0.5,
        "critical_defect_classes": ["crack", "missing_component",
                                    "contamination"],
    },
]

DEFAULT_SETTINGS = [
    ("inspection.default_confidence", 0.45, "inspection",
     "Default detection confidence threshold"),
    ("inspection.default_iou", 0.45, "inspection",
     "Default NMS IoU threshold"),
    ("inspection.save_annotated_images", True, "inspection",
     "Store annotated inspection images"),
    ("camera.max_frame_width", 1280, "camera",
     "Frames are downscaled to this width before inspection"),
    ("storage.image_quality", 92, "storage",
     "JPEG quality for stored inspection images"),
    ("mqtt.topic_prefix", settings.mqtt_topic_prefix, "mqtt",
     "MQTT topic prefix"),
    ("system.demo_mode", True, "system",
     "Demo mode: simulated camera, simulated PLC, demo detector active"),
]


def init_db() -> None:
    settings.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        _seed_users(db)
        _seed_lines_and_cameras(db)
        _seed_product_types(db)
        _seed_settings(db)
        db.commit()
    logger.info("Database initialized at %s",
                settings.database_url.split("///")[-1])


def _seed_users(db: Session) -> None:
    if db.query(User).count():
        return
    users = [
        (settings.seed_admin_user, settings.seed_admin_password, "admin",
         "admin@factoryvision.local"),
        ("operator", "operator123", "operator", "operator@factoryvision.local"),
        ("viewer", "viewer123", "viewer", "viewer@factoryvision.local"),
    ]
    for username, password, role, email in users:
        db.add(User(username=username, hashed_password=hash_password(password),
                    role=role, email=email))
    logger.info("Seed users created (admin/operator/viewer) - "
                "CHANGE THE PASSWORDS FOR ANY REAL DEPLOYMENT")


def _seed_lines_and_cameras(db: Session) -> None:
    if db.query(ProductionLine).count():
        return
    line1 = ProductionLine(code="line01", name="Assembly Line 01",
                           location="Hall A", status="running")
    line2 = ProductionLine(code="line02", name="Assembly Line 02",
                           location="Hall B", status="idle")
    db.add_all([line1, line2])
    db.flush()
    db.add(Camera(code="cam-01-idx", name="Line01 inspection camera",
                  line_id=line1.id, source_type="simulated",
                  resolution_width=640, resolution_height=480, is_online=True))
    db.add(Camera(code="cam-02-idx", name="Line02 inspection camera",
                  line_id=line2.id, source_type="simulated",
                  resolution_width=640, resolution_height=480, is_online=False))


def _seed_product_types(db: Session) -> None:
    if db.query(ProductType).count():
        return
    rows = []
    for spec in PRODUCT_TYPES:
        rows.append(ProductType(
            **{k: v for k, v in spec.items() if k in
               {"code", "name", "description", "shape", "px_per_mm",
                "expected_diameter_mm", "expected_width_mm",
                "expected_height_mm", "diameter_tolerance_mm",
                "width_tolerance_mm", "height_tolerance_mm",
                "expected_holes", "painted", "max_defects",
                "min_confidence", "critical_defect_classes"}}))
        db.add(rows[-1])
    db.flush()
    batches = ["B-2026-1201", "B-2026-1202", "B-2026-1203"]
    for i, (pt, batch) in enumerate(zip(rows, batches)):
        for j in range(3):
            db.add(Product(
                serial_number=f"{pt.code}-{batch[2:]}-{j + 1:03d}",
                batch_number=batch, product_type_id=pt.id))
    db.add(InspectionRule(name="Default strict rule", product_type_id=None,
                          max_defects=0, min_confidence=0.45,
                          critical_defect_classes=["crack", "missing_component"],
                          dimension_check_enabled=True, active=True))


def _seed_settings(db: Session) -> None:
    for key, value, category, description in DEFAULT_SETTINGS:
        if db.get(Setting, key) is None:
            db.add(Setting(key=key, value=value, category=category,
                           description=description))
