"""tests/test_knowledge_bases.py – Knowledge base API endpoint tests."""

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import auth_headers
from app.models.user import User
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership


@pytest.fixture
def setup_user_tenant(db: Session):
    user = User(id=uuid.uuid4(), email="kb_user@test.com", password_hash="x")
    tenant = Tenant(id=uuid.uuid4(), name="KB Tenant", status="active", owner_id=user.id)
    db.add(user)
    db.add(tenant)
    db.flush()
    m = TenantMembership(tenant_id=tenant.id, user_id=user.id)
    db.add(m)
    db.flush()
    return user, tenant


def test_create_knowledge_base(client: TestClient, setup_user_tenant, db: Session):
    user, tenant = setup_user_tenant
    headers = auth_headers(user)
    response = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "My First KB"},
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "My First KB"
    assert "id" in data
    assert str(data["tenant_id"]) == str(tenant.id)


def test_list_knowledge_bases(client: TestClient, setup_user_tenant, db: Session):
    user, tenant = setup_user_tenant
    headers = auth_headers(user)
    # Create two KBs
    client.post("/api/v1/knowledge-bases", json={"name": "KB One"}, headers=headers)
    client.post("/api/v1/knowledge-bases", json={"name": "KB Two"}, headers=headers)
    response = client.get("/api/v1/knowledge-bases", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2


def test_create_kb_requires_auth(client: TestClient):
    response = client.post("/api/v1/knowledge-bases", json={"name": "No Auth KB"})
    assert response.status_code == 403


def test_create_kb_requires_name(client: TestClient, setup_user_tenant, db: Session):
    user, _ = setup_user_tenant
    headers = auth_headers(user)
    response = client.post("/api/v1/knowledge-bases", json={"name": ""}, headers=headers)
    assert response.status_code == 422  # validation error for empty name


def test_get_kb_by_id(client: TestClient, setup_user_tenant, db: Session):
    user, tenant = setup_user_tenant
    headers = auth_headers(user)
    create_resp = client.post("/api/v1/knowledge-bases", json={"name": "Lookup KB"}, headers=headers)
    kb_id = create_resp.json()["id"]
    get_resp = client.get(f"/api/v1/knowledge-bases/{kb_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "Lookup KB"
