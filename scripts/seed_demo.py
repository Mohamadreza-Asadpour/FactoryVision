"""Seed demo data by running the REAL inspection pipeline on synthetic parts.

This script does NOT fabricate database rows: every inspection record is
produced by the production pipeline (C++ preprocessing -> classical-CV demo
detector -> rules engine -> persistence -> MQTT/WS events). Only the
`inspected_at` wall-clock timestamps are shifted into the past afterwards to
give the dashboard a realistic 48-hour history - every other value is a real
pipeline measurement on real (synthetic) images.

    python scripts/seed_demo.py [--records 80]
"""
from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import backend.app  # noqa: E402,F401 - bootstrap paths first

from backend.app.database.init_db import init_db  # noqa: E402
from backend.app.database.session import SessionLocal  # noqa: E402
from backend.app.models.entities import Inspection  # noqa: E402
from backend.app.services.pipeline import InspectionPipeline  # noqa: E402
from ai.training.dataset_generator import PartProfile, render_part  # noqa: E402

PROFILES = {
    "flange-m8": PartProfile(radius=120, bolt_holes=6),
    "housing-cover": PartProfile(shape="rectangular", width=320, height=220,
                                 bolt_holes=4, painted=True),
    "connector-cap": PartProfile(radius=88, bolt_holes=2),
}
PLAN_MIX = ([[]] * 5 + [["surface_scratch"]] * 2 + [["contamination"]]
            + [["missing_component"]] + [["crack"]] + [["deformation"]])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=int, default=80)
    args = parser.parse_args()

    init_db()
    rng = random.Random(2026)
    pipeline = InspectionPipeline(SessionLocal())

    # Prime the detector once so per-record timing is representative.
    warm, _ = render_part(PROFILES["flange-m8"], [], random.Random(0))
    pipeline.run(warm, source="seed", product_type_code="flange-m8")

    count = 0
    with SessionLocal() as db:
        total_before = db.query(Inspection).count()
    target = args.records

    codes = list(PROFILES)
    for i in range(target):
        code = codes[i % len(codes)]
        plan = rng.choice(PLAN_MIX)
        img, _ = render_part(PROFILES[code], plan, random.Random(10000 + i))
        try:
            pipeline.run(img, source="seed", product_type_code=code,
                         line_code="line01")
            count += 1
        except Exception as exc:  # noqa: BLE001 - keep seeding on single failure
            print(f"  ! inspection {i} failed: {exc}")
        if (i + 1) % 10 == 0:
            print(f"  seeded {i + 1}/{target}")

    # Shift timestamps across the last 48 hours (demo realism only).
    with SessionLocal() as db:
        records = (db.query(Inspection)
                   .order_by(Inspection.inspected_at.asc()).all())
        now = datetime.now(timezone.utc)
        n = len(records)
        for idx, record in enumerate(records):
            offset_minutes = (n - idx) * (48 * 60 / max(n, 1))
            record.inspected_at = now - timedelta(minutes=offset_minutes)
        db.commit()

    print(f"seeded {count} inspections through the real pipeline")


if __name__ == "__main__":
    main()
