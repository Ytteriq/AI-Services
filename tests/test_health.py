"""tests/test_health.py – Health endpoint tests."""

from fastapi.testclient import TestClient


def test_health_check_returns_ok(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_health_check_no_auth_required(client: TestClient):
    """Health endpoint must be accessible without authentication."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
