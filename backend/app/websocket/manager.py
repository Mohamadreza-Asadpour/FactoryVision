"""WebSocket connection manager - live inspection event fan-out."""
from __future__ import annotations

import asyncio
import json
import threading
from collections import deque
from typing import Any

from fastapi import WebSocket

from backend.app.core.logging import get_logger

logger = get_logger(__name__)


class ConnectionManager:
    """Tracks dashboard WebSocket clients and broadcasts inspection events.

    Broadcasts are executed on the event loop from any thread (the pipeline
    runs inside worker threads), so publishes are marshalled with
    asyncio.run_coroutine_threadsafe against the captured loop.
    """

    def __init__(self) -> None:
        self._connections: list[WebSocket] = []
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self.history: deque[dict[str, Any]] = deque(maxlen=50)

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self._connections.append(websocket)
        logger.info("WebSocket client connected (total=%d)", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            if websocket in self._connections:
                self._connections.remove(websocket)
        logger.info("WebSocket client disconnected (total=%d)", len(self._connections))

    @property
    def connection_count(self) -> int:
        with self._lock:
            return len(self._connections)

    def broadcast(self, message: dict[str, Any]) -> None:
        """Thread-safe broadcast entry point (called from pipeline workers)."""
        self.history.append(message)
        with self._lock:
            targets = list(self._connections)
        if not targets or self._loop is None or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(
            self._send_all(targets, message), self._loop)

    async def _send_all(self, targets: list[WebSocket],
                        message: dict[str, Any]) -> None:
        data = json.dumps(message, default=str)
        for ws in targets:
            try:
                await ws.send_text(data)
            except Exception:  # noqa: BLE001 - a dead client must not break others
                self.disconnect(ws)


_manager: ConnectionManager | None = None


def get_ws_manager() -> ConnectionManager:
    global _manager
    if _manager is None:
        _manager = ConnectionManager()
    return _manager
