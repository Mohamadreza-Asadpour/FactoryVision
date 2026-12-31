"""FactoryVision AI backend package.

Bootstraps monorepo paths so the backend can import the `ai` package and the
compiled `factoryvision_core` extension regardless of where uvicorn is
launched from.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def bootstrap_paths() -> None:
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    core_dir = REPO_ROOT / "cpp" / "build"
    if core_dir.exists() and str(core_dir) not in sys.path:
        sys.path.insert(0, str(core_dir))


bootstrap_paths()
