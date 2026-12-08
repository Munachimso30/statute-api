"""End-to-end API tests — auth, calculation flow, audit trail.

Runs against a throwaway SQLite database (a temp file per session).
"""

from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

# Point the app at a temp SQLite file BEFORE importing the app module.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only"

from app.main import app  # noqa: E402

client = TestClient(app)


def _auth_headers() -> dict:
    client.post(
        "/auth/register",
        json={"email": "solicitor@barnetts.example", "password": "correct-horse-1",
              "full_name": "Test Solicitor", "firm_name": "Barnetts"},
    )
    login = client.post(
        "/auth/login",
        data={"username": "solicitor@barnetts.example", "password": "correct-horse-1"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_calculate_requires_auth():
    resp = client.post("/api/calculate", json={
        "property_type": "residential", "buyer_type": "individual",
        "price": 600_000, "units": 6, "owns_other": "no",
    })
    assert resp.status_code == 401


def test_register_login_and_section59_calculation():
    headers = _auth_headers()
    resp = client.post("/api/calculate", headers=headers, json={
        "property_type": "residential", "buyer_type": "individual",
        "price": 1_200_000, "units": 6, "owns_other": "no",
    })
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["lbtt"] == 48_500
    assert body["ads"] == 0
    assert body["total"] == 48_500
    assert body["rate_band"] == "Non-Residential (s.59)"
    assert body["reference"].startswith("STA-")
    assert body["citations"]

    # Listing + detail round-trip, and the calculation belongs to this user.
    listed = client.get("/api/calculations", headers=headers).json()
    assert len(listed) == 1
    assert listed[0]["id"] == body["id"]
    fetched = client.get(f"/api/calculations/{body['id']}", headers=headers).json()
    assert fetched["reference"] == body["reference"]


def test_wrong_password_rejected():
    client.post(
        "/auth/register",
        json={"email": "other@example.com", "password": "correct-horse-1"},
    )
    resp = client.post(
        "/auth/login",
        data={"username": "other@example.com", "password": "wrong-password"},
    )
    assert resp.status_code == 401


def test_invalid_calculation_rejected():
    headers = _auth_headers()
    resp = client.post("/api/calculate", headers=headers, json={
        "property_type": "residential", "buyer_type": "individual",
        "price": 300_000, "units": 1,  # owns_other missing -> 400
    })
    assert resp.status_code == 400
