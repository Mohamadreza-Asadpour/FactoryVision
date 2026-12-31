"""PLC controller - conveyor simulation, event validation, reject logic.

The controller consumes AI inspection events as ADVISORY data, validates
them against its own schema, and only then actuates the (simulated) rejector.
This models the correct industrial pattern: the PLC stays in control, the AI
platform recommends.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from plc_simulator.config import PLCConfig
from plc_simulator.conveyor import Conveyor
from plc_simulator.rejector import Rejector

_last_controller: PLCController | None = None


def get_last_controller() -> PLCController | None:
    return _last_controller


class PLCController:
    """Simulated PLC for one inspection cell."""

    def __init__(self, line_id: str = "line01",
                 mqtt: Any | None = None,
                 cycle_seconds: float = 2.0,
                 cfg: PLCConfig | None = None) -> None:
        self.cfg = cfg or PLCConfig(line_id=line_id)
        self.cycle_seconds = cycle_seconds
        self.mqtt = mqtt
        self.conveyor = Conveyor(self.cfg)
        self.rejector = Rejector()
        self._lock = threading.Lock()
        self._counters = {"passed": 0, "failed": 0, "rejected": 0,
                          "invalid_events": 0, "cycles": 0}
        self._event_log: list[dict[str, Any]] = []
        self._running = False
        if mqtt is not None:
            # Advisory inspection events + status heartbeats.
            mqtt.subscribe(self.cfg.line_id, "inspection", self._on_inspection)
            mqtt.subscribe(self.cfg.line_id, "commands", self._on_command)
        global _last_controller
        _last_controller = self

    # ------------------------------------------------------------- MQTT side
    def _on_inspection(self, topic_str: str, payload: str) -> None:
        """Advisory event intake: validate, then actuate if FAIL."""
        try:
            event = json.loads(payload)
        except json.JSONDecodeError:
            with self._lock:
                self._counters["invalid_events"] += 1
            return
        problems = self.validate_event(event)
        if problems:
            with self._lock:
                self._counters["invalid_events"] += 1
                self._event_log.append({"error": "invalid event",
                                        "problems": problems})
            return

        result = event["result"]
        product = self.conveyor.product_at(self.cfg.inspection_station_slot)
        if product is None:
            # Belt slot empty: create a tracked product for the event.
            product = self.conveyor.insert(event.get("product_type_code", "unknown"))
        product.inspection_result = result
        product.inspection_uid = event.get("inspection_uid")

        with self._lock:
            self._counters["passed" if result == "PASS" else "failed"] += 1
            self._event_log.append({
                "type": "inspection", "result": result,
                "inspection_uid": event.get("inspection_uid"),
                "product_type": event.get("product_type_code"),
                "reasons": event.get("reasons", []),
            }, )

        if result == "FAIL":
            # The PLC decides: advisory FAIL -> actuate simulated rejector.
            rejected = self.rejector.fire(
                product.product_uid, event.get("inspection_uid"),
                event.get("reasons", []))
            if rejected:
                with self._lock:
                    self._counters["rejected"] += 1

    def _on_command(self, topic_str: str, payload: str) -> None:
        """Operator/SCADA commands: arm/disarm rejector, estop."""
        try:
            command = json.loads(payload)
        except json.JSONDecodeError:
            return
        action = command.get("action")
        if action == "arm_rejector":
            self.rejector.arm()
        elif action == "disarm_rejector":
            self.rejector.disarm()
        elif action == "estop":
            self.cfg.tags["estop"] = True
            self.cfg.tags["belt_running"] = False
        elif action == "reset":
            self.cfg.tags["estop"] = False
            self.cfg.tags["belt_running"] = True

    # --------------------------------------------------------- event schema
    @staticmethod
    def validate_event(event: dict[str, Any]) -> list[str]:
        """Independent validation of advisory AI events (PLC-side gate)."""
        problems = []
        for field_name in PLCConfig().required_event_fields:
            if field_name not in event:
                problems.append(f"missing field: {field_name}")
        if event.get("result") not in ("PASS", "FAIL"):
            problems.append("result must be PASS or FAIL")
        reasons = event.get("reasons")
        if event.get("result") == "FAIL" and isinstance(reasons, list) \
                and len(reasons) == 0:
            problems.append("FAIL event without reasons is not acceptable")
        return problems

    # ------------------------------------------------------------- main loop
    def run(self, stop_event: threading.Event | None = None) -> None:
        """Conveyor simulation loop (blocking; call from a thread)."""
        self._running = True
        stop = stop_event or threading.Event()
        while not stop.is_set():
            time.sleep(self.cycle_seconds)
            if not self.cfg.tags.get("belt_running"):
                continue
            # feed a new blank product onto the belt each cycle
            self.conveyor.insert("pending")
            inspected = self.conveyor.product_at(self.cfg.inspection_station_slot)
            if inspected is not None and inspected.inspection_result is None:
                # product passed the station without an advisory event
                inspected.inspection_result = "UNINSPECTED"
            self.conveyor.advance()
            with self._lock:
                self._counters["cycles"] += 1
            if self.mqtt is not None:
                self.mqtt.publish_status(self.cfg.line_id, {
                    "type": "plc.status",
                    "counters": self.status()["counters"],
                    "belt": self.conveyor.snapshot(),
                    "tags": self.cfg.tags,
                })
        self._running = False

    # ------------------------------------------------------------------ status
    def status(self) -> dict[str, Any]:
        with self._lock:
            counters = dict(self._counters)
        return {
            "line_id": self.cfg.line_id,
            "mode": "simulated",
            "running": self._running,
            "counters": counters,
            "rejector": self.rejector.status(),
            "belt": self.conveyor.snapshot(),
            "tags": dict(self.cfg.tags),
            "last_events": list(self._event_log[-8:]),
        }
