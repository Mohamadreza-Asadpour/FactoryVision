"""Pydantic schemas - API contract (request/response DTOs)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---- auth ----
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


# ---- pagination ----
class Page(BaseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    pages: int


# ---- product types / products ----
class ProductTypeIn(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    shape: Literal["circular", "rectangular"] = "circular"
    px_per_mm: float = Field(default=8.0, gt=0)
    expected_diameter_mm: float | None = None
    expected_width_mm: float | None = None
    expected_height_mm: float | None = None
    diameter_tolerance_mm: float = Field(default=0.6, ge=0)
    width_tolerance_mm: float = Field(default=0.8, ge=0)
    height_tolerance_mm: float = Field(default=0.8, ge=0)
    expected_holes: int = Field(default=0, ge=0, le=24)
    painted: bool = False
    max_defects: int = Field(default=0, ge=0)
    min_confidence: float = Field(default=0.45, ge=0, le=1)
    critical_defect_classes: list[str] = []


class ProductTypeOut(ProductTypeIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class ProductIn(BaseModel):
    serial_number: str = Field(min_length=1, max_length=64)
    batch_number: str = ""
    product_type_code: str


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    serial_number: str
    batch_number: str
    product_type_id: int
    created_at: datetime
    product_type_code: str = ""


# ---- inspections ----
class DefectOut(BaseModel):
    defect_class: str
    confidence: float
    severity: str
    bbox: list[int]
    engine: str
    is_demo: bool
    detail: dict[str, Any] = {}


class InspectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    inspection_uid: str
    product_type_code: str
    frame_id: str
    inspected_at: datetime
    result: str
    processing_duration_ms: float
    inference_ms: float
    defect_count: int
    model_name: str
    model_version: str
    engine: str
    is_demo: bool
    image_path: str
    annotated_path: str
    metadata_json: dict[str, Any] = {}
    defects: list[DefectOut] = []


class InspectionCreateResult(BaseModel):
    """Response of POST /inspections/image."""
    inspection: InspectionOut
    decision: dict[str, Any]


# ---- AI models ----
class AIModelIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=32)
    format: Literal["builtin", "onnx", "pt"]
    path: str = ""
    input_size: int = Field(default=640, ge=32, le=2048)
    class_names: list[str] = []
    confidence_threshold: float = Field(default=0.45, ge=0, le=1)
    iou_threshold: float = Field(default=0.45, ge=0, le=1)
    notes: str = ""


class AIModelOut(AIModelIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    is_demo: bool
    metrics: dict[str, Any] = {}
    created_at: datetime
    availability: dict[str, Any] = {}


# ---- analytics ----
class DashboardOverview(BaseModel):
    total_inspections: int
    passed: int
    failed: int
    defect_rate: float
    pass_rate: float
    live_fps: float | None
    avg_inference_ms: float | None
    avg_processing_ms: float | None
    system_uptime_s: float
    lines: list[dict[str, Any]]
    recent: list[dict[str, Any]]


class DefectDistributionItem(BaseModel):
    defect_class: str
    count: int
    severity_counts: dict[str, int] = {}


# ---- settings ----
class SettingOut(BaseModel):
    key: str
    value: Any
    category: str
    description: str


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


# ---- lines ----
class LineStatus(BaseModel):
    code: str
    name: str
    status: str
    camera_online: bool
    camera_code: str = ""
    throughput_last_hour: int
    pass_rate_last_hour: float | None
    plc: dict[str, Any] = {}
    mqtt: dict[str, Any] = {}
