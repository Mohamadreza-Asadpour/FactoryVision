"""API v1 router aggregation."""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.v1 import (analytics, auth, camera, dashboard, inspections,
                                lines, models, products, reports, settings)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(inspections.router)
api_router.include_router(products.router)
api_router.include_router(models.router)
api_router.include_router(analytics.router)
api_router.include_router(reports.router)
api_router.include_router(settings.router)
api_router.include_router(lines.router)
api_router.include_router(camera.router)
