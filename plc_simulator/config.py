"""PLC simulator configuration."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PLCConfig:
    line_id: str = "line01"
    conveyor_speed_slots_per_cycle: float = 1.0
    inspection_station_slot: int = 0
    reject_station_slot: int = 2
    rejector_arm_seconds: float = 0.2
    belt_length_slots: int = 4
    required_event_fields: tuple[str, ...] = (
        "inspection_uid", "result", "product_type_code")
    advisory_timeout_cycles: int = 3
    tags: dict = field(default_factory=lambda: {
        "belt_running": True,
        "rejector_armed": True,
        "estop": False,
    })
