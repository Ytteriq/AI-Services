"""tests/test_document_upload.py – Document upload API endpoint tests."""

import io
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from unittest.mock import MagicMock, patch

from tests.conftest import auth_headers
from app.models.user import User
from app.models.tenant import Tenant
from app.models.tenant_membership import TenantMembership
from app.models.knowledge_base import KnowledgeBase


@pytest.fixture
def doc_setup(db: Session):
    user = User(id=uuid.uuid4(), email="doc_user@test.com", password_hash="x")
    tenant = Tenant(id=uuid.uuid4(), name="Doc Tenant", status="active", owner_id=user.id)
    db.add_all([user, tenant])
    db.flush()
    db.add(TenantMembership(tenant_id=tenant.id, user_id=user.id))
    db.flush()
    kb = KnowledgeBase(id=uuid.uuid4(), tenant_id=tenant.id, name="Doc KB", status="active")
    db.add(kb)
    db.flush()
    return user, tenant, kb


def _upload_file(client, kb_id, headers, filename, content, content_type="text/plain"):
    return client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        files={"file": (filename, io.BytesIO(content), content_type)},
        headers=headers,
    )


def test_upload_txt_file(client: TestClient, doc_setup, tmp_path):
    user, tenant, kb = doc_setup
    headers = auth_headers(user)
    local_cfg = MagicMock(R2_ENABLED=False, max_upload_size_bytes=20 * 1024 * 1024, MAX_UPLOAD_SIZE_MB=20)
    with patch("app.routes.documents.get_settings", return_value=local_cfg), \
         patch("app.routes.documents.create_source_directory"), \
         patch("app.routes.documents.save_uploaded_file") as mock_save:
        mock_save.return_value = ("tenant/source/original/original.txt", "abc123", 20)
        response = _upload_file(client, kb.id, headers, "test.txt", b"Hello World content")
    assert response.status_code == 202
    data = response.json()
    assert data["filename"] == "test.txt"
    assert data["status"] == "queued"
    assert "source_id" in data
    assert "job_id" in data


def test_upload_markdown_file(client: TestClient, doc_setup):
    user, _, kb = doc_setup
    headers = auth_headers(user)
    local_cfg = MagicMock(R2_ENABLED=False, max_upload_size_bytes=20 * 1024 * 1024, MAX_UPLOAD_SIZE_MB=20)
    with patch("app.routes.documents.get_settings", return_value=local_cfg), \
         patch("app.routes.documents.create_source_directory"), \
         patch("app.routes.documents.save_uploaded_file") as mock_save:
        mock_save.return_value = ("tenant/source/original/original.md", "def456", 30)
        response = _upload_file(client, kb.id, headers, "readme.md", b"# Hello", "text/markdown")
    assert response.status_code == 202


def test_upload_requires_auth(client: TestClient, doc_setup):
    _, _, kb = doc_setup
    response = _upload_file(client, kb.id, {}, "test.txt", b"data")
    assert response.status_code == 403


def test_upload_unsupported_extension(client: TestClient, doc_setup):
    user, _, kb = doc_setup
    headers = auth_headers(user)
    response = _upload_file(client, kb.id, headers, "malware.exe", b"binary data", "application/octet-stream")
    assert response.status_code == 415


def test_upload_empty_file(client: TestClient, doc_setup):
    user, _, kb = doc_setup
    headers = auth_headers(user)
    response = _upload_file(client, kb.id, headers, "empty.txt", b"")
    assert response.status_code == 400


def test_upload_oversized_file(client: TestClient, doc_setup):
    user, _, kb = doc_setup
    headers = auth_headers(user)
    # 21 MB file
    big_content = b"X" * (21 * 1024 * 1024 + 1)
    response = _upload_file(client, kb.id, headers, "big.txt", big_content)
    assert response.status_code == 413


def test_upload_wrong_kb(client: TestClient, doc_setup):
    user, _, _ = doc_setup
    headers = auth_headers(user)
    fake_kb = str(uuid.uuid4())
    with patch("app.routes.documents.create_source_directory"), \
         patch("app.routes.documents.save_uploaded_file"):
        response = _upload_file(client, fake_kb, headers, "test.txt", b"data")
    assert response.status_code in (403, 404)
