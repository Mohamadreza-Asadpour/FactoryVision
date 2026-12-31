"""Simulated camera endpoints + WebSocket live feed (real-time updates)."""
from __future__ import annotations

import asyncio

import cv2
import numpy as np
from fastapi import APIRouter, Depends, Form, Response, WebSocket, WebSocketDisconnect

from backend.app.api.deps import get_current_user, get_current_user_optional_ws
from backend.app.database.session import SessionLocal
from backend.app.models.entities import User
from backend.app.services import camera_sim
from backend.app.services.pipeline import InspectionPipeline
from backend.app.websocket.manager import get_ws_manager

router = APIRouter(tags=["camera"])


@router.get("/camera/next-frame")
def camera_next_frame(user: User = Depends(get_current_user)) -> Response:
    """One simulated conveyor frame as JPEG (for the live preview canvas)."""
    frame = camera_sim.get_simulated_camera().next_frame()
    return Response(content=frame["jpeg"], media_type="image/jpeg",
                    headers={"X-Frame-Id": frame["frame_id"],
                             "X-Defect-Plan": ",".join(frame["defect_plan"]),
                             "Cache-Control": "no-store"})


@router.get("/camera/status")
def camera_status(user: User = Depends(get_current_user)) -> dict:
    return camera_sim.get_simulated_camera().info()


@router.post("/camera/inspect-frame")
async def camera_inspect_frame(
    product_type_code: str | None = Form(default=None),
    line_code: str = Form(default="line01"),
    user=Depends(get_current_user),
) -> dict:
    """Fetch a simulated frame and inspect it asynchronously.

    Used by the live inspection page's continuous mode: the HTTP call
    returns quickly and the WebSocket pushes the completed inspection.
    """
    from backend.app.workers.inspection_worker import get_inspection_worker

    frame = camera_sim.get_simulated_camera().next_frame()
    buf = np.frombuffer(frame["jpeg"], dtype=np.uint8)
    image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    frame_id = frame["frame_id"]
    code = product_type_code or frame["product_type_code"]

    def _task() -> None:
        db = SessionLocal()
        try:
            pipeline = InspectionPipeline(db)
            result = pipeline.run(
                image, source="simulated-camera", product_type_code=code,
                line_code=line_code)
            result["simulated"] = {"frame_id": frame_id,
                                   "frame_number": frame["frame_number"],
                                   "defect_plan": frame["defect_plan"]}
            get_ws_manager().broadcast({"type": "live.inspected", "data": result})
        except Exception as exc:  # noqa: BLE001
            get_ws_manager().broadcast({"type": "live.error",
                                        "data": {"error": str(exc),
                                                 "frame_id": frame_id}})
        finally:
            db.close()

    accepted = get_inspection_worker().submit(_task)
    return {"frame_id": frame_id, "queued": accepted,
            "frame_number": frame["frame_number"],
            "defect_plan": frame["defect_plan"]}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Live inspection events. Optional ?token= for identity."""
    identity = get_current_user_optional_ws(websocket)
    manager = get_ws_manager()
    manager.set_loop(asyncio.get_running_loop())
    await manager.connect(websocket)
    try:
        await websocket.send_json({"type": "hello", "data": {"user": identity}})
        while True:
            # Clients may send pings; events arrive via broadcast().
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:  # noqa: BLE001
        manager.disconnect(websocket)
