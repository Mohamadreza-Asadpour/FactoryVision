"""YOLO training script for custom defect datasets.

Requires the optional heavy stack (torch + ultralytics):
    pip install -r backend/requirements-ai.txt

Workflow:
    1. python -m ai.training.generate_dataset --out ai/datasets/demo_v1
       (or supply real labeled production images in YOLO format)
    2. python -m ai.training.train_yolo --data ai/datasets/demo_v1/data.yaml
    3. python -m ai.training.export_onnx --weights <best.pt>
    4. Register the resulting .onnx/.pt in the model registry
       (POST /api/models) and activate it - the pipeline switches instantly.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _require_ultralytics():
    try:
        from ultralytics import YOLO  # noqa: F401
        import torch  # noqa: F401
    except ImportError as exc:
        sys.exit(
            f"Missing optional AI dependency: {exc.name}\n"
            "Install the training stack first:  pip install -r backend/requirements-ai.txt")


def train(data_yaml: Path, base_model: str, epochs: int, imgsz: int,
          batch: int, device: str, project_dir: Path) -> Path:
    _require_ultralytics()
    from ultralytics import YOLO

    model = YOLO(base_model)
    results = model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        project=str(project_dir),
        name="factoryvision_defect",
        patience=20,
        seed=42,
    )
    save_dir = Path(results.save_dir if hasattr(results, "save_dir") else
                    project_dir / "factoryvision_defect")
    best = save_dir / "weights" / "best.pt"
    if best.exists():
        metrics = {}
        try:
            metrics = {k: round(float(v), 4)
                       for k, v in (results.results_dict or {}).items()}
        except Exception:
            metrics = {}
        (save_dir / "measured_metrics.json").write_text(
            json.dumps(metrics, indent=2), encoding="utf-8")
        print(f"Training complete. Best weights: {best}")
        print(f"Measured metrics (real, from validation): {metrics}")
        return best
    sys.exit("Training finished but best.pt was not produced.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a YOLO defect detector")
    parser.add_argument("--data", type=Path, required=True,
                        help="path to dataset data.yaml")
    parser.add_argument("--base-model", default="yolov8n.pt",
                        help="ultralytics base weights (yolov8n.pt/yolov8s.pt/...)")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="0",
                        help="'0' for CUDA:0, 'cpu' for CPU training")
    parser.add_argument("--project", type=Path, default=Path("ai/exports"))
    args = parser.parse_args()
    best = train(args.data, args.base_model, args.epochs, args.imgsz,
                 args.batch, args.device, args.project)
    print("Next step: python -m ai.training.export_onnx --weights", best)


if __name__ == "__main__":
    main()
