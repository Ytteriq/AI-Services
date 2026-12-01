"""tests/test_ingestion_jobs.py – Job status API tests."""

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
def job_setup(db: Session):
    user = User(id=uuid.uuid4(), email="job_user@test.com", password_hash="x")
    tenant = Tenant(id=uuid.uuid4(), name="Job Tenant", status="active", owner_id=user.id)
    db.add_all([user, tenant])
    db.flush()
    db.add(TenantMembership(tenant_id=tenant.id, user_id=user.id))
    db.flush()
    kb = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant.id, name="Job KB", status="active")
    db.add(kb)
    db.flush()
    source = DataSource(
        id=uuid.uuid4(), tenant_id=tenant.id, knowledge_base_id=kb.id,
        source_type=SourceType.DOCUMENT.value, original_filename="test.txt",
        status=SourceStatus.PROCESSING.value,
    )
    db.add(source)
    db.flush()
    job = IngestionJob(
        id=uuid.uuid4(), tenant_id=tenant.id, source_id=source.id,
        status=JobStatus.PROCESSING.value, attempts=1,
    )
    db.add(job)
    db.flush()
    return user, tenant, source, job


def test_get_job_status(client: TestClient, job_setup):
    user, _, _, job = job_setup
    headers = auth_headers(user)
    response = client.get(f"/api/v1/ingestion-jobs/{job.id}", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "processing"
    assert data["attempts"] == 1
    assert str(data["job_id"]) == str(job.id)


def test_get_job_requires_auth(client: TestClient, job_setup):
    _, _, _, job = job_setup
    response = client.get(f"/api/v1/ingestion-jobs/{job.id}")
    assert response.status_code == 401


def test_get_nonexistent_job(client: TestClient, job_setup):
    user, _, _, _ = job_setup
    headers = auth_headers(user)
    response = client.get(f"/api/v1/ingestion-jobs/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404


def test_job_contains_source_id(client: TestClient, job_setup):
    user, _, source, job = job_setup
    headers = auth_headers(user)
    response = client.get(f"/api/v1/ingestion-jobs/{job.id}", headers=headers)
    data = response.json()
    assert str(data["source_id"]) == str(source.id)
