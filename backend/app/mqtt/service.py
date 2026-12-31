"""MQTT communication for industrial integration.

Two interchangeable transports behind one interface:
  * mode "broker"  - real MQTT broker (Mosquitto) via paho-mqtt;
  * mode "internal" - in-process pub/sub bus for the zero-setup demo where
    the PLC simulator runs embedded in the same process.

Topic scheme (configurable prefix, default `factoryvision`):
  {prefix}/{line}/inspection  - structured inspection events (JSON)
  {prefix}/{line}/status      - line/PLC status heartbeats
  {prefix}/{line}/commands    - reject/actuator commands (PLC subscribes)
  {prefix}/{line}/alerts      - alerts (repeated failures, quality drift)

INDUSTRIAL SAFETY: AI inspection results are ADVISORY data only. This module
never actuates machinery directly; the (simulated) PLC consumes validated
events and every real deployment must use a safety-rated control architecture
with independent interlocks - see docs/PLC_INTEGRATION.md.
"""
from __future__ import annotations

import json
import threading
from typing import Any, Callable

from backend.app.core.config import settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)


def topic(prefix: str, line: str, kind: str) -> str:
    return f"{prefix}/{line}/{kind}"


class EventBus:
    """Minimal in-process pub/sub used when no MQTT broker is available."""

    def __init__(self) -> None:
        self._subs: dict[str, list[Callable[[str, str], None]]] = {}
        self._lock = threading.Lock()

    def subscribe(self, topic_pattern: str,
                  callback: Callable[[str, str], None]) -> None:
        with self._lock:
            self._subs.setdefault(topic_pattern, []).append(callback)

    def publish(self, topic_str: str, payload: str) -> None:
        with self._lock:
            targets = list(self._subs.items())
        for pattern, callbacks in targets:
            if pattern == topic_str or pattern.endswith("#") and \
                    topic_str.startswith(pattern[:-1]):
                for cb in callbacks:
                    try:
                        cb(topic_str, payload)
                    except Exception:  # noqa: BLE001
                        logger.exception("event bus subscriber failed")

    @staticmethod
    def status() -> dict[str, Any]:
        return {"mode": "internal-bus", "connected": True}


class MqttService:
    """Publishes FactoryVision events; optionally subscribes to commands."""

    def __init__(self) -> None:
        self.prefix = settings.mqtt_topic_prefix
        self._client: Any | None = None
        self._bus: EventBus | None = None
        self._connected = False
        self._lock = threading.Lock()
        if settings.mqtt_enabled and settings.mqtt_mode == "broker":
            self._start_broker_client()
        else:
            self._bus = EventBus()
            self._connected = True
            logger.info("MQTT running on internal event bus (demo mode)")

    # -- broker transport -----------------------------------------------------
    def _start_broker_client(self) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            logger.error("paho-mqtt not installed - falling back to internal bus")
            self._bus = EventBus()
            self._connected = True
            return
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                             client_id="factoryvision-backend")
        if settings.mqtt_username:
            client.username_pw_set(settings.mqtt_username,
                                   settings.mqtt_password or None)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        try:
            client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=30)
            client.loop_start()
            self._client = client
        except Exception as exc:  # noqa: BLE001 - broker absence must not crash
            logger.warning("MQTT broker unreachable (%s) - internal bus active", exc)
            self._bus = EventBus()
            self._connected = True

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties=None):
        self._connected = int(reason_code) == 0
        logger.info("MQTT connected to %s:%s", settings.mqtt_host, settings.mqtt_port)

    def _on_disconnect(self, _client, _userdata, *args):
        self._connected = False
        logger.warning("MQTT disconnected")

    # -- publishing -------------------------------------------------------------
    def publish(self, line: str, kind: str, payload: dict[str, Any]) -> bool:
        body = json.dumps(payload, default=str)
        topic_str = topic(self.prefix, line, kind)
        with self._lock:
            if self._client is not None and self._connected:
                try:
                    self._client.publish(topic_str, body, qos=1)
                    return True
                except Exception:  # noqa: BLE001
                    logger.exception("MQTT publish failed")
                    return False
            if self._bus is not None:
                self._bus.publish(topic_str, body)
                return True
        return False

    def publish_inspection(self, payload: dict[str, Any], line: str) -> bool:
        ok = self.publish(line, "inspection", payload)
        if payload.get("result") == "FAIL":
            self.publish(line, "alerts", {
                "type": "quality_reject",
                "inspection_uid": payload.get("inspection_uid"),
                "product_type": payload.get("product_type_code"),
                "reasons": payload.get("reasons", []),
            })
        return ok

    def publish_status(self, line: str, payload: dict[str, Any]) -> bool:
        return self.publish(line, "status", payload)

    # -- subscription (PLC simulator uses this in embedded mode) ----------------
    def subscribe(self, line: str, kind: str,
                  callback: Callable[[str, str], None]) -> None:
        """Subscribe to {prefix}/{line}/{kind} topic (bus or broker)."""
        if self._client is not None:
            topic_str = topic(self.prefix, line, kind)
            self._client.subscribe(topic_str, qos=1)
            self._client.message_callback_add(
                topic_str,
                lambda _c, _u, msg: callback(msg.topic, msg.payload.decode("utf-8")))
        elif self._bus is not None:
            self._bus.subscribe(topic(self.prefix, line, kind), callback)

    def subscribe_commands(self, line: str,
                           callback: Callable[[str, str], None]) -> None:
        self.subscribe(line, "commands", callback)

    def status(self) -> dict[str, Any]:
        with self._lock:
            if self._client is not None:
                return {"mode": "broker", "connected": self._connected,
                        "host": settings.mqtt_host, "port": settings.mqtt_port,
                        "prefix": self.prefix}
            return {"mode": "internal-bus", "connected": True,
                    "host": None, "port": None, "prefix": self.prefix}


_service: MqttService | None = None


def get_mqtt_service() -> MqttService:
    global _service
    if _service is None:
        _service = MqttService()
    return _service
