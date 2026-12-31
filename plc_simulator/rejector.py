"""Simulated reject mechanism (pneumatic pusher) - logging only, no real I/O."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("factoryvision.plc")


@dataclass
class Rejector:
    """Simulated pneumatic pusher at the reject station."""

    armed: bool = True
    actuations: int = 0
    log: list[dict[str, Any]] = field(default_factory=list)

    def arm(self) -> None:
        self.armed = True

    def disarm(self) -> None:
        self.armed = False

    def fire(self, product_uid: str, inspection_uid: str | None,
             reasons: list[str]) -> bool:
        """Simulate pusher actuation. Returns False when disarmed (fail-safe)."""
        if not self.armed:
            logger.warning("REJECTOR DISARMED - product %s NOT rejected "
                           "(fail-safe: product continues to release station)",
                           product_uid)
            return False
        self.actuations += 1
        entry = {
            "n": self.actuations,
            "product_uid": product_uid,
            "inspection_uid": inspection_uid,
            "reasons": reasons,
            "action": "PUSH (simulated)",
        }
        self.log.append(entry)
        logger.info("REJECT #%d: product=%s inspection=%s reasons=%s",
                    self.actuations, product_uid, inspection_uid, reasons)
        return True

    def status(self) -> dict[str, Any]:
        return {"armed": self.armed, "actuations": self.actuations,
                "last": self.log[-1] if self.log else None}
