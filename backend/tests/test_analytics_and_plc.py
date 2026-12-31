"""Analytics + dashboard + PLC simulator integration tests."""
from __future__ import annotations

from io import BytesIO


def test_dashboard_overview(client, auth_headers, demo_images) -> None:
    res = client.post("/api/inspections/image", headers=auth_headers,
                      files={"file": ("p.jpg", BytesIO(demo_images["clean"]),
                                      "image/jpeg")},
                      data={"product_type_code": "flange-m8"})
    assert res.status_code == 200

    res = client.get("/api/dashboard/overview", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total_inspections"] >= 1
    assert data["passed"] + data["failed"] == data["total_inspections"]
    assert data["system_uptime_s"] > 0
    assert len(data["lines"]) == 2
    assert len(data["recent"]) >= 1


def test_analytics_defects(client, auth_headers) -> None:
    res = client.get("/api/analytics/defects?days=7", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    for key in ("distribution", "by_line", "volume", "hourly"):
        assert key in data


def test_analytics_summary(client, auth_headers) -> None:
    res = client.get("/api/analytics/summary?days=7", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert {"total", "passed", "failed", "pass_rate",
            "defect_distribution"} <= set(data)


def test_report_pdf_export(client, auth_headers) -> None:
    res = client.get("/api/reports/export?format=pdf&days=7", headers=auth_headers)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")


def test_report_csv_export(client, auth_headers) -> None:
    res = client.get("/api/reports/export?format=csv&days=7", headers=auth_headers)
    assert res.status_code == 200
    assert res.headers["content-type"] == "text/csv; charset=utf-8"
    lines = res.text.strip().splitlines()
    assert lines[0].startswith("inspection_uid")
    assert len(lines) >= 2


def test_plc_event_validation() -> None:
    from plc_simulator.plc import PLCController
    assert PLCController.validate_event({"inspection_uid": "x", "result": "PASS",
                                         "product_type_code": "t"}) == []
    problems = PLCController.validate_event({"result": "MAYBE"})
    assert any("missing field" in p for p in problems)
    assert any("PASS or FAIL" in p for p in problems)
    fail_no_reasons = PLCController.validate_event(
        {"inspection_uid": "x", "result": "FAIL", "product_type_code": "t",
         "reasons": []})
    assert any("reasons" in p for p in fail_no_reasons)


def test_plc_reject_flow_on_fail_event(client, auth_headers, demo_images) -> None:
    """A FAIL inspection must reach the PLC simulator and trigger a reject."""
    import time

    from backend.app.mqtt.service import get_mqtt_service
    from plc_simulator.plc import PLCController, get_last_controller

    # embedded PLC is disabled in tests; create a controller on the live bus
    controller = get_last_controller() or PLCController(
        line_id="line01", mqtt=get_mqtt_service(), cycle_seconds=3600)

    res = client.post("/api/inspections/image", headers=auth_headers,
                      files={"file": ("p.jpg",
                                      BytesIO(demo_images["scratched"]),
                                      "image/jpeg")})
    assert res.status_code == 200
    assert res.json()["result"] == "FAIL"

    status = controller.status()
    deadline = time.time() + 5
    while time.time() < deadline:
        status = controller.status()
        if status["counters"]["rejected"] >= 1:
            break
        time.sleep(0.1)
    assert status["counters"]["rejected"] >= 1, "PLC did not reject FAIL product"
    assert status["rejector"]["actuations"] >= 1


def test_conveyor_tracking() -> None:
    from plc_simulator.config import PLCConfig
    from plc_simulator.conveyor import Conveyor

    cfg = PLCConfig(belt_length_slots=4, inspection_station_slot=0,
                    reject_station_slot=2)
    belt = Conveyor(cfg)
    product = belt.insert("flange-m8")
    assert belt.product_at(0) is product
    belt.advance()
    assert belt.product_at(0) is None
    moved = belt.product_at(1)
    assert moved is product
    belt.advance()
    assert belt.product_at(2) is product
    rejected = belt.reject_current()
    assert rejected.rejected is True


def test_rejector_failsafe_when_disarmed() -> None:
    from plc_simulator.rejector import Rejector
    rejector = Rejector()
    rejector.disarm()
    assert rejector.fire("p1", "i1", ["test"]) is False
    assert rejector.actuations == 0
    rejector.arm()
    assert rejector.fire("p2", "i2", ["test"]) is True
    assert rejector.actuations == 1
