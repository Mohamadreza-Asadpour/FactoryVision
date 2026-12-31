"""SQLAlchemy ORM models - full FactoryVision AI data model.

Images are stored on the filesystem (storage/images) and only referenced
from the database, as required for industrial image volumes.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Index,
                        Integer, String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), default="")
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="viewer")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProductType(Base):
    """Product family with its quality requirements and tolerances."""
    __tablename__ = "product_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    # Geometry / inspection profile consumed by the AI engine and rules:
    shape: Mapped[str] = mapped_column(String(16), default="circular")
    px_per_mm: Mapped[float] = mapped_column(Float, default=8.0)
    expected_diameter_mm: Mapped[float] = mapped_column(Float, nullable=True)
    expected_width_mm: Mapped[float] = mapped_column(Float, nullable=True)
    expected_height_mm: Mapped[float] = mapped_column(Float, nullable=True)
    diameter_tolerance_mm: Mapped[float] = mapped_column(Float, default=0.6)
    width_tolerance_mm: Mapped[float] = mapped_column(Float, default=0.8)
    height_tolerance_mm: Mapped[float] = mapped_column(Float, default=0.8)
    expected_holes: Mapped[int] = mapped_column(Integer, default=0)
    painted: Mapped[bool] = mapped_column(Boolean, default=False)
    # Quality rules
    max_defects: Mapped[int] = mapped_column(Integer, default=0)
    min_confidence: Mapped[float] = mapped_column(Float, default=0.45)
    critical_defect_classes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    products: Mapped[list["Product"]] = relationship(back_populates="product_type")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    serial_number: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    batch_number: Mapped[str] = mapped_column(String(64), default="", index=True)
    product_type_id: Mapped[int] = mapped_column(
        ForeignKey("product_types.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    product_type: Mapped[ProductType] = relationship(back_populates="products")


class ProductionLine(Base):
    __tablename__ = "production_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # line01
    name: Mapped[str] = mapped_column(String(128))
    location: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(16), default="running")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    line_id: Mapped[int] = mapped_column(ForeignKey("production_lines.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(16), default="simulated")
    source_uri: Mapped[str] = mapped_column(String(255), default="")
    resolution_width: Mapped[int] = mapped_column(Integer, default=640)
    resolution_height: Mapped[int] = mapped_column(Integer, default=480)
    is_online: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InspectionRule(Base):
    """Configurable inspection rule set (per product type or global)."""
    __tablename__ = "inspection_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    product_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_types.id"), nullable=True, index=True)
    max_defects: Mapped[int] = mapped_column(Integer, default=0)
    min_confidence: Mapped[float] = mapped_column(Float, default=0.45)
    critical_defect_classes: Mapped[list] = mapped_column(JSON, default=list)
    dimension_check_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AIModel(Base):
    """Registered AI model (registry entry mirrored from ai/models/registry.json)."""
    __tablename__ = "ai_models"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_ai_models_name_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[str] = mapped_column(String(32))
    format: Mapped[str] = mapped_column(String(16))           # builtin|onnx|pt
    path: Mapped[str] = mapped_column(String(255), default="")
    input_size: Mapped[int] = mapped_column(Integer, default=640)
    class_names: Mapped[list] = mapped_column(JSON, default=list)
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.45)
    iou_threshold: Mapped[float] = mapped_column(Float, default=0.45)
    status: Mapped[str] = mapped_column(String(16), default="registered")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Inspection(Base):
    __tablename__ = "inspections"
    __table_args__ = (
        Index("ix_inspections_result_ts", "result", "inspected_at"),
        Index("ix_inspections_line_ts", "line_id", "inspected_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_uid: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id"), nullable=True, index=True)
    product_type_code: Mapped[str] = mapped_column(String(64), default="", index=True)
    line_id: Mapped[int | None] = mapped_column(
        ForeignKey("production_lines.id"), nullable=True, index=True)
    frame_id: Mapped[str] = mapped_column(String(64), default="")
    inspected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True)
    result: Mapped[str] = mapped_column(String(8))            # PASS | FAIL
    processing_duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    inference_ms: Mapped[float] = mapped_column(Float, default=0.0)
    defect_count: Mapped[int] = mapped_column(Integer, default=0)
    model_name: Mapped[str] = mapped_column(String(128), default="")
    model_version: Mapped[str] = mapped_column(String(32), default="")
    engine: Mapped[str] = mapped_column(String(32), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    image_path: Mapped[str] = mapped_column(String(255), default="")   # original frame
    annotated_path: Mapped[str] = mapped_column(String(255), default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    defects: Mapped[list["DetectedDefect"]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan")


class DetectedDefect(Base):
    __tablename__ = "detected_defects"
    __table_args__ = (Index("ix_defects_class_ts", "defect_class", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspection_id: Mapped[int] = mapped_column(
        ForeignKey("inspections.id"), index=True)
    defect_class: Mapped[str] = mapped_column(String(64), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(16), default="minor")
    bbox_x: Mapped[int] = mapped_column(Integer, default=0)
    bbox_y: Mapped[int] = mapped_column(Integer, default=0)
    bbox_w: Mapped[int] = mapped_column(Integer, default=0)
    bbox_h: Mapped[int] = mapped_column(Integer, default=0)
    engine: Mapped[str] = mapped_column(String(32), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    inspection: Mapped[Inspection] = relationship(back_populates="defects")


class SystemEvent(Base):
    __tablename__ = "system_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(16), default="info")
    source: Mapped[str] = mapped_column(String(64), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ReportRecord(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    report_type: Mapped[str] = mapped_column(String(32), default="summary")
    file_path: Mapped[str] = mapped_column(String(255), default="")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool] = mapped_column(JSON)
    category: Mapped[str] = mapped_column(String(32), default="general", index=True)
    description: Mapped[str] = mapped_column(String(255), default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow)
