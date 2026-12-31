"""Inspection worker - async frame processing with backpressure.

Video/camera streams push frames faster than the pipeline can inspect them;
this worker decouples intake from processing with a bounded queue and a
drop-oldest policy (the newest frame is always the most relevant one).
"""
from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from typing import Any

from backend.app.core.logging import get_logger

logger = get_logger(__name__)


class InspectionWorker:
    """Bounded-queue task executor with drop-oldest backpressure."""

    def __init__(self, max_queue: int = 4, workers: int = 2) -> None:
        self._queue: queue.Queue = queue.Queue(maxsize=max_queue)
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.dropped = 0
        self.processed = 0
        self._workers = workers

    def start(self) -> None:
        if self._threads:
            return
        for i in range(self._workers):
            t = threading.Thread(target=self._run, name=f"insp-worker-{i}",
                                 daemon=True)
            t.start()
            self._threads.append(t)
        logger.info("Inspection worker started (%d threads)", self._workers)

    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=2)
        self._threads.clear()

    def submit(self, fn: Callable[[], Any]) -> bool:
        """Queue a callable; drops the OLDEST pending task when full."""
        with self._lock:
            try:
                self._queue.put_nowait(fn)
                return True
            except queue.Full:
                try:
                    self._queue.get_nowait()  # drop oldest
                    self.dropped += 1
                except queue.Empty:
                    pass
                try:
                    self._queue.put_nowait(fn)
                    return True
                except queue.Full:
                    self.dropped += 1
                    return False

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                fn = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                fn()
            except Exception:  # noqa: BLE001 - worker must never die
                logger.exception("inspection task failed")
            finally:
                with self._lock:
                    self.processed += 1

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"processed": self.processed, "dropped": self.dropped,
                    "queued": self._queue.qsize()}


_worker: InspectionWorker | None = None


def get_inspection_worker() -> InspectionWorker:
    global _worker
    if _worker is None:
        _worker = InspectionWorker()
        _worker.start()
    return _worker
