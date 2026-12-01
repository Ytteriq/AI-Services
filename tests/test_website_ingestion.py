"""tests/test_website_ingestion.py – Website submission API tests."""

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from unittest.mock import patch

from tests.conftest import auth_headers
from app.models.user import User
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.knowledge_base import KnowledgeBase


@pytest.fixture
def website_setup(db: Session):
    user = User(id=uuid.uuid4(), email="web_user@test.com", password_hash="x")
    tenant = Tenant(id=uuid.uuid4(), name="Web Tenant", status="active", owner_id=user.id)
    db.add_all([user, tenant])
    db.flush()
    db.add(TenantMembership(tenant_id=tenant.id, user_id=user.id))
    db.flush()
    kb = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant.id, name="Web KB", status="active")
    db.add(kb)
    db.flush()
    return user, tenant, kb


def test_submit_valid_website(client: TestClient, website_setup):
    user, tenant, kb = website_setup
    headers = auth_headers(user)
    with patch("app.routes.websites.validate_url", return_value="https://example.com"):
        with patch("app.routes.websites.create_source_directory"):
            response = client.post(
                f"/api/v1/knowledge-bases/{kb.id}/websites",
                json={"url": "https://example.com"},
                headers=headers,
            )
    assert response.status_code == 202
    data = response.json()
    assert "source_id" in data
    assert "job_id" in data
    assert data["status"] == "queued"


def test_reject_localhost_url(client: TestClient, website_setup):
    user, _, kb = website_setup
    headers = auth_headers(user)
    response = client.post(
        f"/api/v1/knowledge-bases/{kb.id}/websites",
        json={"url": "http://localhost/admin"},
        headers=headers,
    )
    assert response.status_code == 422


def test_reject_private_ip_url(client: TestClient, website_setup):
    user, _, kb = website_setup
    headers = auth_headers(user)
    response = client.post(
        f"/api/v1/knowledge-bases/{kb.id}/websites",
        json={"url": "http://192.168.1.1/internal"},
        headers=headers,
    )
    assert response.status_code == 422


def test_reject_cloud_metadata_url(client: TestClient, website_setup):
    user, _, kb = website_setup
    headers = auth_headers(user)
    response = client.post(
        f"/api/v1/knowledge-bases/{kb.id}/websites",
        json={"url": "http://169.254.169.254/latest/meta-data/"},
        headers=headers,
    )
    assert response.status_code == 422


def test_reject_file_scheme(client: TestClient, website_setup):
    user, _, kb = website_setup
    headers = auth_headers(user)
    response = client.post(
        f"/api/v1/knowledge-bases/{kb.id}/websites",
        json={"url": "file:///etc/passwd"},
        headers=headers,
    )
    assert response.status_code == 422


def test_website_submission_requires_auth(client: TestClient, website_setup):
    _, _, kb = website_setup
    response = client.post(
        f"/api/v1/knowledge-bases/{kb.id}/websites",
        json={"url": "https://example.com"},
    )
    assert response.status_code == 403


def test_website_submission_wrong_kb(client: TestClient, website_setup, db: Session):
    user, _, _ = website_setup
    headers = auth_headers(user)
    # Try to submit to a KB that doesn't exist or belongs to another tenant
    fake_kb_id = str(uuid.uuid4())
    response = client.post(
        f"/api/v1/knowledge-bases/{fake_kb_id}/websites",
        json={"url": "https://example.com"},
        headers=headers,
    )
    assert response.status_code in (403, 404)
