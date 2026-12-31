"""Standalone PLC simulator entry point (real MQTT broker mode).

    python -m plc_simulator --host localhost --port 1883 --line line01
"""
from __future__ import annotations

import argparse
import json
import threading
import time


def main() -> None:
    parser = argparse.ArgumentParser(description="FactoryVision PLC simulator")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--line", default="line01")
    parser.add_argument("--cycle", type=float, default=2.0)
    args = parser.parse_args()

    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        raise SystemExit("paho-mqtt required: pip install paho-mqtt")

    from plc_simulator.plc import PLCController

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id="factoryvision-plc-sim")
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()

    class _BrokerAdapter:
        """Adapter exposing subscribe/publish to the controller."""

        def __init__(self) -> None:
            self.prefix = "factoryvision"

        def subscribe(self, line: str, kind: str, callback) -> None:
            topic_str = f"{self.prefix}/{line}/{kind}"
            client.subscribe(topic_str, qos=1)
            client.message_callback_add(
                topic_str,
                lambda _c, _u, msg: callback(msg.topic,
                                             msg.payload.decode("utf-8")))

        def publish(self, line: str, kind: str, payload: dict) -> bool:
            client.publish(f"{self.prefix}/{line}/{kind}",
                           json.dumps(payload, default=str), qos=1)
            return True

    controller = PLCController(line_id=args.line, mqtt=_BrokerAdapter(),
                               cycle_seconds=args.cycle)
    print(f"PLC simulator running on {args.host}:{args.port} "
          f"(line={args.line}, cycle={args.cycle}s). Ctrl+C to stop.")
    try:
        stop = threading.Event()
        controller.run(stop_event=stop)
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
