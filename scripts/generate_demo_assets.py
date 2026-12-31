"""Generate synthetic demo assets into storage/demo/.

Creates:
  * per-product-type part images (clean + one defect each),
  * a short conveyor-belt video (mp4) for the live-inspection page,
  * README.txt explaining that everything is synthetic.

All content is rendered by ai/training/dataset_generator.py - no external
media is used, so licensing is trivially clean (MIT).
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import cv2  # noqa: E402

from ai.training.dataset_generator import PartProfile, render_part  # noqa: E402
from backend.app.utils.imaging import encode_jpeg  # noqa: E402

PROFILES = {
    "flange-m8": PartProfile(radius=120, bolt_holes=6),
    "housing-cover": PartProfile(shape="rectangular", width=320, height=220,
                                 bolt_holes=4, painted=True),
    "connector-cap": PartProfile(radius=88, bolt_holes=2),
}
DEFECT_PLANS = ["", "surface_scratch", "contamination", "missing_component",
                "crack", "deformation", "dimension_incorrect", "coating_defect"]


def main() -> None:
    out_dir = REPO_ROOT / "storage" / "demo"
    out_dir.mkdir(parents=True, exist_ok=True)

    # still images
    for code, profile in PROFILES.items():
        for i, plan in enumerate(DEFECT_PLANS):
            plan_list = [plan] if plan else []
            img, _ = render_part(profile, plan_list, __import__("random").Random(i * 7 + 3))
            suffix = plan.replace("_", "-") or "ok"
            cv2.imwrite(str(out_dir / f"{code}_{i}_{suffix}.jpg"), img,
                        [cv2.IMWRITE_JPEG_QUALITY, 92])

    # conveyor video (10 s @ 12 fps, parts cycling with defects)
    video_path = out_dir / "conveyor_demo.mp4"
    profile = PROFILES["flange-m8"]
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"),
                             12, (640, 480))
    for frame_idx in range(120):
        plan_idx = frame_idx // 12  # new part every second
        plan = [DEFECT_PLANS[(plan_idx + 1) % len(DEFECT_PLANS)]] \
            if plan_idx % 3 == 0 else []
        img, _ = render_part(profile, plan, __import__("random").Random(900 + plan_idx))
        writer.write(img)
    writer.release()

    (out_dir / "README.txt").write_text(
        "FactoryVision AI demo assets\n"
        "============================\n"
        "All images and the video in this folder are SYNTHETIC renders produced\n"
        "by ai/training/dataset_generator.py. They contain no real production\n"
        "photography and are MIT-licensed like the rest of the repository.\n",
        encoding="utf-8")
    print(f"demo assets written to {out_dir}")


if __name__ == "__main__":
    main()
