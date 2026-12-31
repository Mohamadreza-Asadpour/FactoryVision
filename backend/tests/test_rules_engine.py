"""Rules engine unit tests - pure, deterministic."""
from __future__ import annotations

from backend.app.services.rules import RuleContext, evaluate


def _det(cls: str, conf: float = 0.9) -> dict:
    return {"class_name": cls, "confidence": conf, "bbox": [0, 0, 10, 10],
            "severity": "major"}


def test_clean_part_passes() -> None:
    decision = evaluate([], RuleContext(max_defects=0, min_confidence=0.45))
    assert decision.result == "PASS"
    assert decision.failed_rules == []


def test_single_defect_fails_strict_rule() -> None:
    decision = evaluate([_det("surface_scratch")],
                        RuleContext(max_defects=0, min_confidence=0.45))
    assert decision.result == "FAIL"
    assert "max_defects" in decision.failed_rules


def test_defect_within_allowed_count_passes() -> None:
    decision = evaluate([_det("contamination")],
                        RuleContext(max_defects=1, min_confidence=0.45))
    assert decision.result == "PASS"


def test_low_confidence_detections_dropped() -> None:
    decision = evaluate([_det("contamination", conf=0.3)],
                        RuleContext(max_defects=0, min_confidence=0.45))
    assert decision.result == "PASS"
    assert decision.detections_dropped == 1
    assert decision.detections_kept == []


def test_critical_defect_always_fails() -> None:
    decision = evaluate([_det("crack")],
                        RuleContext(max_defects=5, min_confidence=0.1,
                                    critical_defect_classes=["crack"]))
    assert decision.result == "FAIL"
    assert "critical_defect_classes" in decision.failed_rules
    assert any("critical" in r for r in decision.reasons)


def test_dimension_out_of_tolerance_fails() -> None:
    measurements = {"width_mm": 32.0, "height_mm": 30.0, "within_tolerance": False}
    decision = evaluate([], RuleContext(max_defects=5), measurements)
    assert decision.result == "FAIL"
    assert "dimension_tolerance" in decision.failed_rules


def test_dimension_within_tolerance_passes() -> None:
    measurements = {"width_mm": 30.1, "height_mm": 30.0, "within_tolerance": True}
    decision = evaluate([], RuleContext(max_defects=0), measurements)
    assert decision.result == "PASS"


def test_multiple_violations_reported() -> None:
    decision = evaluate(
        [_det("crack"), _det("missing_component"), _det("contamination")],
        RuleContext(max_defects=0, min_confidence=0.45,
                    critical_defect_classes=["crack", "missing_component"]),
        {"within_tolerance": False})
    assert decision.result == "FAIL"
    assert set(decision.failed_rules) == {
        "critical_defect_classes", "max_defects", "dimension_tolerance"}
    assert decision.stats["detections_kept"] == 3
