"""pytest fixtures: isolated database, API client, auth helpers."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

# Configure a temporary isolated database BEFORE the app is imported.
_TMP_DIR = tempfile.mkdtemp(prefix="fv_test_")
os.environ["FV_DATABASE_URL"] = f"sqlite:///{_TMP_DIR}/test.db"
os.environ["FV_STORAGE_DIR"] = _TMP_DIR
os.environ["FV_PLC_EMBEDDED"] = "false"
os.environ["FV_MQTT_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_token(client: TestClient) -> str:
    res = client.post("/api/auth/login",
                      json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.fixture(scope="session")
def viewer_token(client: TestClient) -> str:
    res = client.post("/api/auth/login",
                      json={"username": "viewer", "password": "viewer123"})
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.fixture(scope="session")
def auth_headers(admin_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def viewer_headers(viewer_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {viewer_token}"}


@pytest.fixture(scope="session")
def demo_images() -> dict[str, bytes]:
    """Synthetic demo parts (clean + scratched) as JPEG bytes."""
    import cv2
    from ai.training.dataset_generator import PartProfile, render_part

    profile = PartProfile()
    out = {}
    for name, plan in (("clean", []), ("scratched", ["surface_scratch"]),
                       ("missing", ["missing_component"])):
        img, _ = render_part(profile, plan, __import__("random").Random(11))
        ok, buf = cv2.imencode(".jpg", img)
        assert ok
        out[name] = bytes(buf.tobytes())
    return out
