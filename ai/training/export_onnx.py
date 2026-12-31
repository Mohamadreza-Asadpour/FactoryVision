"""Export trained YOLO weights (.pt) to ONNX for the lightweight runtime.

ONNX Runtime is the default production inference path: no torch dependency,
fast CPU inference, optional CUDA EP. The exported model must be registered
through POST /api/models (or ai/models/registry.json) before use.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path


def export(weights: Path, imgsz: int, models_dir: Path) -> Path:
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        sys.exit(
            f"Missing optional AI dependency: {exc.name}\n"
            "Install the training stack first:  pip install -r backend/requirements-ai.txt")

    model = YOLO(str(weights))
    exported = model.export(format="onnx", imgsz=imgsz, opset=17, simplify=True)
    onnx_path = Path(exported)
    if not onnx_path.exists():
        sys.exit(f"Export produced no file at {onnx_path}")
    models_dir.mkdir(parents=True, exist_ok=True)
    target = models_dir / onnx_path.name
    shutil.copy2(onnx_path, target)
    print(f"ONNX model written to: {target}")
    print("Next step: register it -  POST /api/models  "
          '{"name": ..., "format": "onnx", "path": '
          f'"{target.name}", "input_size": {imgsz}}}')
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Export YOLO .pt to ONNX")
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--models-dir", type=Path,
                        default=Path("ai/models"))
    args = parser.parse_args()
    export(args.weights, args.imgsz, args.models_dir)


if __name__ == "__main__":
    main()
