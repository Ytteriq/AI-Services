"""tests/test_tenant_isolation.py – Multi-tenant access control tests."""

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import auth_headers
from app.models.user import User
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.knowledge_base import KnowledgeBase
from app.models.data_source import DataSource, SourceType, SourceStatus
from app.models.ingestion_job import IngestionJob, JobStatus


@pytest.fixture
def two_tenants(db: Session):
    """Create two users, two tenants, two KBs, and one source each."""
    # Users
    user_a = User(id=uuid.uuid4(), email="isolation_a@test.com", password_hash="x")
    user_b = User(id=uuid.uuid4(), email="isolation_b@test.com", password_hash="x")
    # Tenants
    tenant_a = Tenant(id=uuid.uuid4(), name="Isolation Tenant A", status="active", owner_id=user_a.id)
    tenant_b = Tenant(id=uuid.uuid4(), name="Isolation Tenant B", status="active", owner_id=user_b.id)
    db.add_all([user_a, user_b, tenant_a, tenant_b])
    db.flush()
    # Memberships
    db.add(TenantMembership(tenant_id=tenant_a.id, user_id=user_a.id))
    db.add(TenantMembership(tenant_id=tenant_b.id, user_id=user_b.id))
    db.flush()
    # KBs
    kb_a = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant_a.id, name="KB A", status="active")
    kb_b = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant_b.id, name="KB B", status="active")
    db.add_all([kb_a, kb_b])
    db.flush()
    # Sources
    src_a = DataSource(
        id=uuid.uuid4(), tenant_id=tenant_a.id, knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value, original_filename="a.txt",
        status=SourceStatus.COMPLETED.value,
    )
    src_b = DataSource(
        id=uuid.uuid4(), tenant_id=tenant_b.id, knowledge_base_id=kb_b.id,
        source_type=SourceType.DOCUMENT.value, original_filename="b.txt",
        status=SourceStatus.COMPLETED.value,
    )
    db.add_all([src_a, src_b])
    db.flush()
    # Jobs
    job_a = IngestionJob(id=uuid.uuid4(), tenant_id=tenant_a.id, source_id=src_a.id, status=JobStatus.COMPLETED.value, attempts=1)
    job_b = IngestionJob(id=uuid.uuid4(), tenant_id=tenant_b.id, source_id=src_b.id, status=JobStatus.COMPLETED.value, attempts=1)
    db.add_all([job_a, job_b])
    db.flush()
    return {
        "user_a": user_a, "user_b": user_b,
        "tenant_a": tenant_a, "tenant_b": tenant_b,
        "kb_a": kb_a, "kb_b": kb_b,
        "src_a": src_a, "src_b": src_b,
        "job_a": job_a, "job_b": job_b,
    }


def test_tenant_a_cannot_list_tenant_b_sources(client: TestClient, two_tenants):
    ctx = two_tenants
    headers_a = auth_headers(ctx["user_a"])
    # Try to list sources in KB B as user A
    response = client.get(f"/api/v1/knowledge-bases/{ctx['kb_b'].id}/sources", headers=headers_a)
    # Must be 403, not 200
    assert response.status_code == 403


def test_tenant_a_cannot_read_tenant_b_source(client: TestClient, two_tenants):
    ctx = two_tenants
    headers_a = auth_headers(ctx["user_a"])
    response = client.get(f"/api/v1/sources/{ctx['src_b'].id}", headers=headers_a)
    assert response.status_code == 404  # appears as not found to prevent info disclosure


def test_tenant_a_cannot_inspect_tenant_b_job(client: TestClient, two_tenants):
    ctx = two_tenants
    headers_a = auth_headers(ctx["user_a"])
    response = client.get(f"/api/v1/ingestion-jobs/{ctx['job_b'].id}", headers=headers_a)
    assert response.status_code == 404


def test_tenant_b_cannot_delete_tenant_a_source(client: TestClient, two_tenants):
    ctx = two_tenants
    headers_b = auth_headers(ctx["user_b"])
    response = client.delete(f"/api/v1/sources/{ctx['src_a'].id}", headers=headers_b)
    assert response.status_code == 404


def test_tenant_a_can_access_own_kb(client: TestClient, two_tenants):
    ctx = two_tenants
    headers_a = auth_headers(ctx["user_a"])
    response = client.get(f"/api/v1/knowledge-bases/{ctx['kb_a'].id}", headers=headers_a)
    assert response.status_code == 200


def test_tenant_a_cannot_access_tenant_b_kb(client: TestClient, two_tenants):
    ctx = two_tenants
    headers_a = auth_headers(ctx["user_a"])
    response = client.get(f"/api/v1/knowledge-bases/{ctx['kb_b'].id}", headers=headers_a)
    assert response.status_code == 403
