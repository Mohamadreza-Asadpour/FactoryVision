"""PLC simulator worker (embedded demo mode).

Runs the conveyor simulation inside the backend process and connects it to
the MQTT layer (internal bus or real broker). For the standalone process
version see plc_simulator/ - both share the same simulation core.
"""
from __future__ import annotations

import threading

from backend.app.core.config import settings
from backend.app.core.logging import get_logger
from backend.app.mqtt.service import get_mqtt_service

logger = get_logger(__name__)

_plc_thread: threading.Thread | None = None
_stop_event = threading.Event()


def start_embedded_plc() -> bool:
    """Start the PLC simulator in a background thread (demo mode)."""
    global _plc_thread
    if _plc_thread is not None and _plc_thread.is_alive():
        return False
    try:
        from plc_simulator.plc import PLCController
    except ImportError:
        logger.warning("plc_simulator package not importable - PLC demo disabled")
        return False

    _stop_event.clear()
    controller = PLCController(
        line_id=settings.plc_line_id,
        mqtt=get_mqtt_service(),
        cycle_seconds=settings.plc_cycle_seconds,
    )

    def _run() -> None:
        logger.info("Embedded PLC simulator started (line=%s)", settings.plc_line_id)
        controller.run(stop_event=_stop_event)
        logger.info("Embedded PLC simulator stopped")

    _plc_thread = threading.Thread(target=_run, name="plc-simulator", daemon=True)
    _plc_thread.start()
    return True


def stop_embedded_plc() -> None:
    _stop_event.set()


def plc_status() -> dict:
    alive = _plc_thread is not None and _plc_thread.is_alive()
    try:
        from plc_simulator.plc import get_last_controller
        controller = get_last_controller()
        return {"embedded": True, "running": alive,
                **(controller.status() if controller else {})}
    except Exception:  # noqa: BLE001
        return {"embedded": True, "running": alive}
