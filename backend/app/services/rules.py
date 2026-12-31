"""Inspection rules engine.

Pure, deterministic and independently testable: no database, no I/O. The
pipeline feeds it raw detections + measurements and gets a PASS/FAIL
decision with auditable reasons.

Guarantees:
  * a configured CRITICAL defect class always fails the product,
  * defect counts above the configured maximum always fail,
  * out-of-tolerance dimension measurements always fail (when enabled),
  * detections below the minimum confidence are discarded before counting.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

PASS = "PASS"
FAIL = "FAIL"


@dataclass
class RuleContext:
    """Resolved quality requirements for one inspection."""
    max_defects: int = 0
    min_confidence: float = 0.45
    critical_defect_classes: list[str] = field(default_factory=list)
    dimension_check_enabled: bool = True
    product_type_code: str = "unknown"


@dataclass
class Decision:
    result: str                       # PASS | FAIL
    reasons: list[str]
    failed_rules: list[str]
    detections_kept: list[dict]
    detections_dropped: int
    stats: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "result": self.result,
            "reasons": self.reasons,
            "failed_rules": self.failed_rules,
            "detections_kept": self.detections_kept,
            "detections_dropped": self.detections_dropped,
            "stats": self.stats,
        }


def evaluate(detections: list[dict], ctx: RuleContext,
             measurements: dict[str, Any] | None = None) -> Decision:
    measurements = measurements or {}
    reasons: list[str] = []
    failed_rules: list[str] = []

    # 1. Confidence gate - below-threshold detections are discarded first.
    kept = [d for d in detections
            if float(d.get("confidence", 0)) >= ctx.min_confidence]
    dropped = len(detections) - len(kept)

    # 2. Critical defect rule - never overridden by anything else.
    critical_hits = [d for d in kept
                     if d.get("class_name") in ctx.critical_defect_classes]
    if critical_hits:
        classes = sorted({d["class_name"] for d in critical_hits})
        reasons.append(f"critical defect detected: {', '.join(classes)}")
        failed_rules.append("critical_defect_classes")

    # 3. Maximum allowed defect count.
    if len(kept) > ctx.max_defects:
        reasons.append(
            f"defect count {len(kept)} exceeds maximum allowed {ctx.max_defects}")
        failed_rules.append("max_defects")

    # 4. Dimension tolerance rule.
    if ctx.dimension_check_enabled and measurements and \
            measurements.get("within_tolerance") is False:
        reasons.append(
            "dimension measurement out of tolerance "
            f"(width {measurements.get('width_mm')}mm / height "
            f"{measurements.get('height_mm')}mm)")
        failed_rules.append("dimension_tolerance")

    result = FAIL if reasons else PASS
    severity_counts: dict[str, int] = {}
    for d in kept:
        sev = d.get("severity", "minor")
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    stats = {
        "detections_raw": len(detections),
        "detections_kept": len(kept),
        "detections_dropped": dropped,
        "critical_hits": len(critical_hits),
        "severity_counts": severity_counts,
        "max_defects": ctx.max_defects,
        "min_confidence": ctx.min_confidence,
    }
    return Decision(result=result, reasons=reasons, failed_rules=failed_rules,
                    detections_kept=kept, detections_dropped=dropped,
                    stats=stats)
