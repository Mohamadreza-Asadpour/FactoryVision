"""Run the inference benchmark and print measured numbers.

    python scripts/benchmark.py [--frames 60]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "cpp" / "build"))

import backend.app  # noqa: F401,E402 - ensure monorepo paths

from ai.benchmarks.benchmark_inference import (  # noqa: E402
    format_report, run_benchmark)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, default=60)
    parser.add_argument("--json", action="store_true",
                        help="print raw JSON instead of the formatted table")
    args = parser.parse_args()
    report = run_benchmark(n_frames=args.frames)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_report(report))


if __name__ == "__main__":
    main()
