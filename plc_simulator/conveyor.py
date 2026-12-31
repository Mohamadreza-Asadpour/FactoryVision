"""Conveyor belt simulation with product tracking slots."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

from plc_simulator.config import PLCConfig


@dataclass
class BeltProduct:
    product_uid: str
    product_type_code: str = "unknown"
    inspection_result: str | None = None      # PASS/FAIL once inspected
    inspection_uid: str | None = None
    rejected: bool = False


class Conveyor:
    """Simulated belt: slots advance one position per cycle.

    Products enter at slot 0 (inspection station), travel to the reject
    station slot and exit at the end of the belt. Tracking is exact: every
    belt product keeps its inspection result until it exits.
    """

    def __init__(self, cfg: PLCConfig) -> None:
        self.cfg = cfg
        self._lock = threading.Lock()
        self._slots: list[BeltProduct | None] = [None] * cfg.belt_length_slots

    def insert(self, product_type_code: str) -> BeltProduct:
        product = BeltProduct(
            product_uid=uuid.uuid4().hex[:12],
            product_type_code=product_type_code)
        with self._lock:
            self._slots[0] = product
        return product

    def advance(self) -> None:
        with self._lock:
            belt = self._slots
            exiting = belt[-1]
            for i in range(len(belt) - 1, 0, -1):
                belt[i] = belt[i - 1]
            belt[0] = None
            _ = exiting  # products leaving the belt are logged by the PLC

    def product_at(self, slot: int) -> BeltProduct | None:
        with self._lock:
            if 0 <= slot < len(self._slots):
                return self._slots[slot]
            return None

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return [{
                "slot": i,
                "product_uid": p.product_uid if p else None,
                "type": p.product_type_code if p else None,
                "result": p.inspection_result if p else None,
                "rejected": p.rejected if p else False,
            } for i, p in enumerate(self._slots)]

    def reject_current(self) -> BeltProduct | None:
        """Actuate the rejector at the configured reject station."""
        with self._lock:
            product = self._slots[self.cfg.reject_station_slot]
            if product is not None:
                product.rejected = True
            return product
