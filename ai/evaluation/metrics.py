"""Detection evaluation metrics - implemented directly, no external deps.

Provides IoU matching, per-class precision/recall/F1, confusion counts and a
straightforward AP@IoU computation. Only measured values are ever reported;
the platform never fabricates model accuracy.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np


def iou_xywh(a: Iterable[float], b: Iterable[float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def match_detections(preds: list[dict], gts: list[dict], iou_threshold: float = 0.5
                     ) -> list[tuple[int, int]]:
    """Greedy IoU matching (highest confidence first, best IoU wins).

    preds/gts entries need class_name + bbox. Returns list of (pred_idx, gt_idx).
    """
    used_gt: set[int] = set()
    matches: list[tuple[int, int]] = []
    order = sorted(range(len(preds)), key=lambda i: -float(preds[i]["confidence"]))
    for pi in order:
        best_iou, best_gt = 0.0, -1
        for gi, gt in enumerate(gts):
            if gi in used_gt or gt["class_name"] != preds[pi]["class_name"]:
                continue
            value = iou_xywh(preds[pi]["bbox"], gt["bbox"])
            if value > best_iou:
                best_iou, best_gt = value, gi
        if best_gt >= 0 and best_iou >= iou_threshold:
            used_gt.add(best_gt)
            matches.append((pi, best_gt))
    return matches


def prf_per_class(results: list[dict], iou_threshold: float = 0.5) -> dict[str, dict[str, float]]:
    """results: list of {"pred": [detection dicts], "gt": [ground-truth dicts]}."""
    stats: dict[str, dict[str, int]] = {}
    for entry in results:
        matches = match_detections(entry["pred"], entry["gt"], iou_threshold)
        matched_pred = {p for p, _ in matches}
        matched_gt = {g for _, g in matches}
        for gt in entry["gt"]:
            stats.setdefault(gt["class_name"], {"tp": 0, "fp": 0, "fn": 0})
        for idx, pred in enumerate(entry["pred"]):
            stats.setdefault(pred["class_name"], {"tp": 0, "fp": 0, "fn": 0})
            if idx in matched_pred:
                stats[pred["class_name"]]["tp"] += 1
            else:
                stats[pred["class_name"]]["fp"] += 1
        for gi, gt in enumerate(entry["gt"]):
            if gi not in matched_gt:
                stats[gt["class_name"]]["fn"] += 1
    report: dict[str, dict[str, float]] = {}
    for class_name, s in sorted(stats.items()):
        precision = s["tp"] / (s["tp"] + s["fp"]) if (s["tp"] + s["fp"]) else 0.0
        recall = s["tp"] / (s["tp"] + s["fn"]) if (s["tp"] + s["fn"]) else 0.0
        f1 = (2 * precision * recall / (precision + recall)
              if (precision + recall) else 0.0)
        report[class_name] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "tp": s["tp"], "fp": s["fp"], "fn": s["fn"],
        }
    return report


def average_precision(scores: list[float], hits: list[bool]) -> float:
    """AP via the 11-point-free (area under PR) formulation."""
    if not scores:
        return 0.0
    order = np.argsort(scores)[::-1]
    tp_cum, fp_cum = 0, 0
    precisions, recalls = [], []
    total_pos = max(1, sum(hits))
    for idx in order:
        if hits[idx]:
            tp_cum += 1
        else:
            fp_cum += 1
        precisions.append(tp_cum / (tp_cum + fp_cum))
        recalls.append(tp_cum / total_pos)
    ap = 0.0
    prev_recall = 0.0
    for p, r in zip(precisions, recalls):
        ap += p * (r - prev_recall)
        prev_recall = r
    return float(ap)


def evaluate_detector(detector, dataset_dir, iou_threshold: float = 0.5
                      ) -> dict[str, Any]:
    """Evaluate any BaseDetector against a YOLO-format dataset.

    Dataset layout: <root>/images/<split>/*.jpg + <root>/labels/<split>/*.txt
    Returns {"per_class": {...}, "macro_f1": float, "n_images": int}.
    """
    import cv2
    from pathlib import Path

    root = Path(dataset_dir)
    images = sorted((root / "images" / "val").glob("*.jpg"))
    if not images:
        images = sorted((root / "images" / "train").glob("*.jpg"))
    if not images:
        raise FileNotFoundError(f"no dataset images under {root}")

    classes = [c.strip() for c in (root / "data.yaml").read_text().splitlines()
               if c.strip().startswith(tuple(f"{i}: " for i in range(50)))]
    # data.yaml names block format: "  0: class_name"
    class_map: dict[int, str] = {}
    for line in (root / "data.yaml").read_text().splitlines():
        line = line.strip()
        if ":" in line and line.split(":")[0].strip().isdigit():
            class_map[int(line.split(":")[0].strip())] = line.split(":", 1)[1].strip()

    results: list[dict] = []
    for img_path in images:
        image = cv2.imread(str(img_path))
        if image is None:
            continue
        detections, _ = detector.timed_detect(image)
        pred = [{"class_name": d.class_name,
                 "bbox": list(d.bbox),
                 "confidence": d.confidence} for d in detections]
        gt: list[dict] = []
        label_path = (root / "labels" / "val" / (img_path.stem + ".txt"))
        if not label_path.exists():
            label_path = root / "labels" / "train" / (img_path.stem + ".txt")
        if label_path.exists():
            h, w = image.shape[:2]
            for line in label_path.read_text().splitlines():
                parts = line.split()
                if len(parts) != 5:
                    continue
                cls_id = int(parts[0])
                cx, cy, bw, bh = (float(v) for v in parts[1:])
                gt.append({"class_name": class_map.get(cls_id, f"class_{cls_id}"),
                           "bbox": [int((cx - bw / 2) * w), int((cy - bh / 2) * h),
                                    int(bw * w), int(bh * h)]})
        results.append({"pred": pred, "gt": gt})

    per_class = prf_per_class(results, iou_threshold)
    macro_f1 = (sum(c["f1"] for c in per_class.values()) / len(per_class)
                if per_class else 0.0)
    return {"per_class": per_class, "macro_f1": round(macro_f1, 4),
            "n_images": len(results), "iou_threshold": iou_threshold}
