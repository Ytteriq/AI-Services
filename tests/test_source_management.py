"""tests/test_source_management.py – Source list/detail/delete tests."""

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
from app.models.data_source import DataSource, SourceType, SourceStatus
from app.models.ingestion_job import IngestionJob, JobStatus


@pytest.fixture
def source_setup(db: Session):
    user = User(id=uuid.uuid4(), email="src_user@test.com", password_hash="x")
    tenant = Tenant(id=uuid.uuid4(), name="Src Tenant", status="active", owner_id=user.id)
    db.add_all([user, tenant])
    db.flush()
    db.add(TenantMembership(tenant_id=tenant.id, user_id=user.id))
    db.flush()
    kb = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant.id, name="Src KB", status="active")
    db.add(kb)
    db.flush()
    src = DataSource(
        id=uuid.uuid4(), tenant_id=tenant.id, knowledge_base_id=kb.id,
        source_type=SourceType.DOCUMENT.value, original_filename="doc.txt",
        status=SourceStatus.COMPLETED.value,
    )
    db.add(src)
    db.flush()
    return user, tenant, kb, src


def test_list_sources(client: TestClient, source_setup):
    user, _, kb, src = source_setup
    headers = auth_headers(user)
    response = client.get(f"/api/v1/knowledge-bases/{kb.id}/sources", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    source_ids = [s["source_id"] for s in data["items"]]
    assert str(src.id) in source_ids


def test_get_source_detail(client: TestClient, source_setup):
    user, _, _, src = source_setup
    headers = auth_headers(user)
    response = client.get(f"/api/v1/sources/{src.id}", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["original_filename"] == "doc.txt"
    # Must NOT expose filesystem paths
    assert "storage_path" not in data or data.get("storage_path") is None


def test_delete_source(client: TestClient, source_setup):
    user, _, _, src = source_setup
    headers = auth_headers(user)
    with patch("app.routes.sources.delete_source_directory"):
        with patch("app.routes.sources.finalize_source_deletion"):
            response = client.delete(f"/api/v1/sources/{src.id}", headers=headers)
    assert response.status_code == 204


def test_delete_nonexistent_source(client: TestClient, source_setup):
    user, _, _, _ = source_setup
    headers = auth_headers(user)
    with patch("app.routes.sources.delete_source_directory"):
        response = client.delete(f"/api/v1/sources/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404


def test_sources_no_filesystem_paths_exposed(client: TestClient, source_setup):
    """The API must not expose absolute or relative filesystem paths."""
    user, _, _, src = source_setup
    headers = auth_headers(user)
    response = client.get(f"/api/v1/sources/{src.id}", headers=headers)
    raw = response.text
    # Must not contain filesystem path separators pointing to internal paths
    assert "/storage/" not in raw
    assert "\\tenants\\" not in raw


def test_list_sources_pagination(client: TestClient, source_setup, db: Session):
    user, tenant, kb, _ = source_setup
    # Add more sources
    for i in range(5):
        src = DataSource(
            id=uuid.uuid4(), tenant_id=tenant.id, knowledge_base_id=kb.id,
            source_type=SourceType.DOCUMENT.value, original_filename=f"doc_{i}.txt",
            status=SourceStatus.COMPLETED.value,
        )
        db.add(src)
    db.flush()
    headers = auth_headers(user)
    response = client.get(f"/api/v1/knowledge-bases/{kb.id}/sources?limit=3&offset=0", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) <= 3
