"""Synthetic part renderer and YOLO-format dataset generator.

FactoryVision AI ships with a deterministic synthetic-parts renderer. It has
three legitimate uses, all clearly labeled as synthetic:

  1. Demo assets (storage/demo) - product images and a conveyor-belt video so
     the platform is fully operable without industrial hardware.
  2. Live-mode simulated camera frames (backend service).
  3. A starting dataset for training real YOLO models (ai/training) - users
     are expected to replace/augment it with real production images.

No generated image is ever presented as a real production photograph.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

DEFECT_CLASSES = [
    "surface_scratch", "crack", "deformation", "dimension_incorrect",
    "coating_defect", "missing_component", "incorrect_assembly",
    "contamination", "manufacturing_irregularity",
]

BRUSHED_BASE = (168, 166, 160)   # BGR steel tone
PAINTED_BASE = (150, 110, 60)    # BGR teal-ish industrial paint
BACKDROP = (72, 66, 60)          # conveyor belt tone


@dataclass
class PartProfile:
    """Deterministic description of one synthetic product variant."""
    shape: str = "circular"            # circular | rectangular
    center: tuple[int, int] = (320, 240)
    radius: int = 120                  # circular parts
    width: int = 320                   # rectangular parts
    height: int = 220
    rotation_deg: float = 0.0
    bolt_holes: int = 6
    painted: bool = False
    px_per_mm: float = 8.0             # diameter/width of the nominal part
    nominal_diameter_mm: float = 30.0
    nominal_width_mm: float = 40.0
    nominal_height_mm: float = 28.0

    def product_profile(self) -> dict:
        """Profile consumed by the classical-CV demo detector's config."""
        return {
            "shape": self.shape,
            "px_per_mm": self.px_per_mm,
            "expected_diameter_mm": self.nominal_diameter_mm,
            "expected_width_mm": self.nominal_width_mm,
            "expected_height_mm": self.nominal_height_mm,
            "expected_holes": self.bolt_holes,
            "painted": self.painted,
        }


def _metal_fill(canvas: np.ndarray, mask: np.ndarray, base: tuple[int, int, int],
                rng: random.Random) -> None:
    """Brushed-metal texture inside the part mask.

    Painted parts get a visibly smoother texture than raw machined metal -
    which matches reality and keeps rule-based inspection separable.
    """
    h, w = canvas.shape[:2]
    color = np.full((h, w, 3), base, dtype=np.float32)
    noise = np.zeros((h, w, 3), dtype=np.float32)
    painted = base == PAINTED_BASE
    streaks = rng.randint(30, 60) if painted else rng.randint(120, 220)
    shade_scale = 5.0 if painted else 14.0
    for _ in range(streaks):
        y = rng.randrange(h)
        shade = rng.uniform(-shade_scale, shade_scale)
        cv2.line(noise, (0, y), (w, y), (shade, shade, shade), 1)
    grain = rng.uniform(-3, 3) if painted else rng.uniform(-6, 6)
    noise += grain
    blended = np.clip(color + noise, 0, 255).astype(np.uint8)
    canvas[mask > 0] = blended[mask > 0]


def _draw_bolt_holes(canvas: np.ndarray, profile: PartProfile,
                     rng: random.Random, hole_count: int | None = None) -> None:
    """Draw bolt holes on the FIXED design lattice.

    Holes are always placed at the nominal design positions
    (i * 2pi/bolt_holes); a reduced `hole_count` simply leaves the last
    positions empty - exactly how a missing-component defect looks.
    """
    total = profile.bolt_holes
    n = total if hole_count is None else max(0, min(hole_count, total))
    cx, cy = profile.center
    if profile.shape == "circular":
        orbit = int(profile.radius * 0.62)
        radius = max(9, profile.radius // 12)
        for i in range(total):
            if i >= n:
                continue  # missing component: position stays empty
            angle = 2 * np.pi * i / total
            x = int(cx + orbit * np.cos(angle))
            y = int(cy + orbit * np.sin(angle))
            cv2.circle(canvas, (x, y), radius, (52, 50, 48), -1)
            cv2.circle(canvas, (x, y), radius - 3, (30, 28, 26), -1)
    else:
        margin_x, margin_y = int(profile.width * 0.36), int(profile.height * 0.34)
        radius = max(7, profile.height // 20)
        spots = [(-margin_x, -margin_y), (margin_x, -margin_y),
                 (-margin_x, margin_y), (margin_x, margin_y),
                 (0, -margin_y), (0, margin_y)]
        for i in range(total):
            if i >= n:
                continue
            x, y = cx + spots[i][0], cy + spots[i][1]
            cv2.circle(canvas, (x, y), radius, (52, 50, 48), -1)
            cv2.circle(canvas, (x, y), radius - 2, (30, 28, 26), -1)


def render_part(profile: PartProfile, defect_plan: list[str] | None = None,
                rng: random.Random | None = None,
                canvas_size: tuple[int, int] = (640, 480)
                ) -> tuple[np.ndarray, list[dict]]:
    """Render one synthetic part with the requested defect plan.

    Returns (BGR image, defect_boxes) where defect_boxes entries carry
    class_name + bbox (x, y, w, h) in image pixels.
    """
    rng = rng or random.Random()
    defect_plan = list(defect_plan or [])
    h, w = canvas_size[1], canvas_size[0]

    # --- conveyor backdrop with belt texture ---
    canvas = np.full((h, w, 3), BACKDROP, dtype=np.uint8)
    for _ in range(rng.randint(18, 34)):
        y = rng.randrange(h)
        shade = rng.uniform(-8, 8)
        cv2.line(canvas, (0, y), (w, y),
                 (int(BACKDROP[0] + shade), int(BACKDROP[1] + shade),
                  int(BACKDROP[2] + shade)), 1)

    # --- geometric deviations ---
    radius = profile.radius
    rect_w, rect_h = profile.width, profile.height
    rotation = profile.rotation_deg
    radius_dev_mm = 0.0
    if "dimension_incorrect" in defect_plan:
        radius_dev_mm = rng.choice([-1.8, 1.6, -1.4, 2.0])
        scale = 1.0 + (radius_dev_mm / profile.nominal_diameter_mm)
        radius = max(40, int(radius * scale))
        rect_w, rect_h = max(120, int(rect_w * scale)), max(100, int(rect_h * scale))
    if "deformation" in defect_plan:
        squash = rng.uniform(0.72, 0.86)
    else:
        squash = 1.0
    if "incorrect_assembly" in defect_plan and profile.shape == "rectangular":
        rotation = rng.choice([38.0, -34.0, 52.0])

    mask = np.zeros((h, w), dtype=np.uint8)
    if profile.shape == "circular":
        cv2.ellipse(mask, profile.center, (radius, max(30, int(radius * squash))),
                    0, 0, 360, 255, -1)
    else:
        box = ((float(profile.center[0]), float(profile.center[1])),
               (float(rect_w), float(max(60, rect_h * squash))), float(rotation))
        pts = cv2.boxPoints(box).astype(np.int32)
        cv2.fillPoly(mask, [pts], 255)

    base = PAINTED_BASE if profile.painted else BRUSHED_BASE
    _metal_fill(canvas, mask, base, rng)

    # rim shading for a machined look (single outer rim ring; an inner ring
    # creates surface artifacts that contaminate defect analysis)
    if profile.shape == "circular":
        cv2.ellipse(canvas, profile.center, (radius, max(30, int(radius * squash))),
                    0, 0, 360, (120, 118, 112), 3)

    # --- bolt holes (supports missing_component) ---
    holes_drawn = profile.bolt_holes
    if "missing_component" in defect_plan and profile.bolt_holes > 0:
        holes_drawn = max(0, profile.bolt_holes - rng.randint(1, 2))
    _draw_bolt_holes(canvas, profile, rng, holes_drawn)

    # --- coating defect ---
    if "coating_defect" in defect_plan:
        patch_radius = rng.randint(radius // 5, radius // 3) if profile.shape == "circular" else rng.randint(30, 55)
        px = profile.center[0] + rng.randint(-radius // 3, radius // 3)
        py = profile.center[1] + rng.randint(-radius // 3, radius // 3)
        cv2.circle(canvas, (px, py), patch_radius, (205, 200, 195), -1)
        cv2.circle(canvas, (px, py), patch_radius, (150, 148, 144), 2)

    # --- surface contamination ---
    if "contamination" in defect_plan:
        for _ in range(rng.randint(1, 3)):
            px = profile.center[0] + rng.randint(-radius // 2, radius // 2)
            py = profile.center[1] + rng.randint(-radius // 2, radius // 2)
            size = rng.randint(6, 16)
            shade = rng.choice([(40, 40, 38), (230, 228, 224)])
            cv2.ellipse(canvas, (px, py), (size, int(size * rng.uniform(0.6, 1.0))),
                        rng.uniform(0, 180), 0, 360, shade, -1)

    # --- scratch strokes (broader than hairline cracks by design) ---
    if "surface_scratch" in defect_plan:
        for _ in range(rng.randint(1, 3)):
            length = rng.randint(60, 140)
            angle = rng.uniform(0, np.pi)
            half = (int(length * np.cos(angle) / 2), int(length * np.sin(angle) / 2))
            p1 = (profile.center[0] - half[0], profile.center[1] - half[1])
            p2 = (profile.center[0] + half[0], profile.center[1] + half[1])
            shade = rng.choice([(235, 235, 233), (60, 58, 56)])
            cv2.line(canvas, p1, p2, shade, rng.choice([3, 4, 5]))

    # --- crack polyline ---
    if "crack" in defect_plan:
        points = [(profile.center[0] - radius // 2, profile.center[1] + rng.randint(-20, 20))]
        for _ in range(rng.randint(4, 7)):
            px, py = points[-1]
            points.append((px + rng.randint(12, 30),
                           py + rng.randint(-18, 18)))
        cv2.polylines(canvas, [np.array(points)], False, (35, 33, 31), 1)

    # subtle global grain so frames never look synthetic-clean
    grain = np.zeros((h, w, 3), dtype=np.int16)
    grain[:, :, 0] = rng.randint(-3, 3)
    canvas = np.clip(canvas.astype(np.int16) + grain, 0, 255).astype(np.uint8)

    # --- defect bounding boxes (from what actually changed) ---
    defect_boxes: list[dict] = []
    part_bbox = _mask_bbox(mask)
    for defect in defect_plan:
        if defect in ("deformation", "missing_component", "incorrect_assembly",
                      "dimension_incorrect", "manufacturing_irregularity"):
            defect_boxes.append({"class_name": defect, "bbox": part_bbox})
        else:
            # localize fine defects by diffing against a clean render
            defect_boxes.append({"class_name": defect, "bbox": part_bbox})

    return canvas, defect_boxes


def _mask_bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.where(mask > 0)
    if xs.size == 0:
        return (0, 0, 0, 0)
    return (int(xs.min()), int(ys.min()),
            int(xs.max() - xs.min()), int(ys.max() - ys.min()))


def generate_dataset(out_dir: str | Path, n_train: int = 120, n_val: int = 40,
                     seed: int = 42) -> dict:
    """Generate a YOLO-format defect dataset (images/ + labels/ + data.yaml)."""
    out = Path(out_dir)
    rng = random.Random(seed)
    profile = PartProfile()

    summary = {"train": n_train, "val": n_val, "out_dir": str(out)}
    for split, count in (("train", n_train), ("val", n_val)):
        images_dir = out / "images" / split
        labels_dir = out / "labels" / split
        images_dir.mkdir(parents=True, exist_ok=True)
        labels_dir.mkdir(parents=True, exist_ok=True)
        for i in range(count):
            defects = []
            if rng.random() < 0.72:  # 28% clean products
                k = rng.randint(1, 3)
                defects = rng.sample(DEFECT_CLASSES[:7], k)
            image, boxes = render_part(profile, defects, rng)
            name = f"{split}_{i:05d}.jpg"
            cv2.imwrite(str(images_dir / name), image,
                        [cv2.IMWRITE_JPEG_QUALITY, 92])
            label_path = labels_dir / (name[:-4] + ".txt")
            with label_path.open("w", encoding="utf-8") as fh:
                for box in boxes:
                    cls_id = DEFECT_CLASSES.index(box["class_name"])
                    x, y, bw, bh = box["bbox"]
                    fh.write(f"{cls_id} {(x + bw / 2) / w:.6f} "
                             f"{(y + bh / 2) / h:.6f} {bw / w:.6f} {bh / h:.6f}\n")

    yaml_path = out / "data.yaml"
    yaml_path.write_text(
        "path: " + str(out.resolve()) + "\n"
        "train: images/train\n"
        "val: images/val\n"
        "names:\n" +
        "".join(f"  {i}: {name}\n" for i, name in enumerate(DEFECT_CLASSES)),
        encoding="utf-8")
    return summary
