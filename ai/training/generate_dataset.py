"""CLI entry point for synthetic dataset generation.

    python -m ai.training.generate_dataset --out ai/datasets/demo_v1 --train 120 --val 40
"""
from __future__ import annotations

import argparse
import json

from .dataset_generator import generate_dataset


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a synthetic YOLO-format defect dataset")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--train", type=int, default=120)
    parser.add_argument("--val", type=int, default=40)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    summary = generate_dataset(args.out, args.train, args.val, args.seed)
    print(json.dumps(summary, indent=2))
    print("Train next: python -m ai.training.train_yolo "
          f"--data {args.out}/data.yaml")


if __name__ == "__main__":
    main()
