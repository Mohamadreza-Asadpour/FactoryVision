"""Authentication + RBAC tests."""
from __future__ import annotations


def test_login_success(client) -> None:
    res = client.post("/api/auth/login",
                      json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["role"] == "admin"


def test_login_invalid_password(client) -> None:
    res = client.post("/api/auth/login",
                      json={"username": "admin", "password": "wrong"})
    assert res.status_code == 401


def test_login_unknown_user(client) -> None:
    res = client.post("/api/auth/login",
                      json={"username": "ghost", "password": "x"})
    assert res.status_code == 401


def test_me_requires_token(client) -> None:
    assert client.get("/api/auth/me").status_code == 401


def test_me_returns_profile(client, auth_headers) -> None:
    res = client.get("/api/auth/me", headers=auth_headers)
    assert res.status_code == 200
    assert res.json()["username"] == "admin"


def test_viewer_cannot_manage_settings(client, viewer_headers) -> None:
    res = client.put("/api/settings", headers=viewer_headers,
                     json={"values": {"inspection.default_confidence": 0.5}})
    assert res.status_code == 403


def test_viewer_can_read(client, viewer_headers) -> None:
    assert client.get("/api/products/types", headers=viewer_headers).status_code == 200


def test_invalid_token_rejected(client) -> None:
    res = client.get("/api/auth/me",
                     headers={"Authorization": "Bearer not-a-jwt"})
    assert res.status_code == 401
