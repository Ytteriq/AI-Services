"""
tests/test_r2_integration.py – Integration tests for document upload, ingestion, download,
deletion, and strict tenant isolation with Cloudflare R2 enabled (using mocks).
"""

import io
import uuid
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.ingestion_job import IngestionJob, JobStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.user import User
from app.services.ingestion_service import process_document_job


def test_upload_document_r2_enabled(
    client: TestClient,
    db: Session,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    kb_a: KnowledgeBase,
):
    """
    When R2_ENABLED=True:
    1. Uploading a document calls R2 upload_bytes.
    2. Stored object key conforms to tenants/{tenant_id}/{source_id}/original.pdf.
    3. Source record in DB records the R2 object key in storage_path.
    """
    from tests.conftest import auth_headers

    mock_r2_uploads = {}

    def fake_upload_bytes(key, data, content_type=None, metadata=None):
        mock_r2_uploads[key] = data
        return {"key": key, "etag": "etag-mock-123", "size": len(data)}

    with patch("app.config.get_settings") as mock_settings, \
         patch("app.routes.documents.get_settings") as mock_doc_settings, \
         patch("app.services.r2_storage.upload_bytes", side_effect=fake_upload_bytes):

        cfg = MagicMock()
        cfg.R2_ENABLED = True
        cfg.max_upload_size_bytes = 20 * 1024 * 1024
        cfg.MAX_UPLOAD_SIZE_MB = 20
        mock_settings.return_value = cfg
        mock_doc_settings.return_value = cfg

        file_content = b"%PDF-1.4 test document content for R2"
        files = {"file": ("manual.pdf", io.BytesIO(file_content), "application/pdf")}

        resp = client.post(
            f"/api/v1/knowledge-bases/{kb_a.id}/documents",
            files=files,
            headers=auth_headers(user_a),
        )

        assert resp.status_code == 202
        data = resp.json()
        source_id = data["source_id"]

        # Check DB record
        source = db.query(DataSource).filter(DataSource.id == uuid.UUID(source_id)).first()
        assert source is not None
        assert source.tenant_id == tenant_a.id
        expected_key = f"tenants/{tenant_a.id}/{source_id}/original.pdf"
        assert source.storage_path == expected_key
        assert expected_key in mock_r2_uploads
        assert mock_r2_uploads[expected_key] == file_content


def test_process_document_job_r2(db: Session, tenant_a: Tenant, kb_a: KnowledgeBase):
    """
    Worker processes document stored in R2:
    1. Downloads original from R2.
    2. Extracts text.
    3. Uploads extracted.md to R2.
    4. Updates DB source extracted_path to tenants/{tenant_id}/{source_id}/extracted.md.
    """
    sid = uuid.uuid4()
    original_key = f"tenants/{tenant_a.id}/{sid}/original.txt"

    source = DataSource(
        id=sid,
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename="notes.txt",
        storage_path=original_key,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = IngestionJob(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        source_id=source.id,
        status=JobStatus.QUEUED.value,
    )
    db.add(job)
    db.commit()

    r2_storage_mock = {
        original_key: b"This is clean text from notes.txt to be ingested."
    }

    def fake_download_bytes(key):
        return r2_storage_mock[key]

    def fake_upload_text(key, text, content_type=None, metadata=None):
        r2_storage_mock[key] = text.encode("utf-8")
        return {"key": key}

    with patch("app.config.get_settings") as mock_settings, \
         patch("app.services.r2_storage.download_bytes", side_effect=fake_download_bytes), \
         patch("app.services.r2_storage.upload_text", side_effect=fake_upload_text):

        cfg = MagicMock()
        cfg.R2_ENABLED = True
        mock_settings.return_value = cfg

        process_document_job(db, job)

        db.refresh(source)
        db.refresh(job)

        assert job.status == JobStatus.COMPLETED.value
        assert source.status == SourceStatus.COMPLETED.value
        expected_extracted_key = f"tenants/{tenant_a.id}/{sid}/extracted.md"
        assert source.extracted_path == expected_extracted_key
        assert expected_extracted_key in r2_storage_mock
        assert b"This is clean text from notes.txt to be ingested." in r2_storage_mock[expected_extracted_key]


def test_download_source_file_and_tenant_isolation(
    client: TestClient,
    db: Session,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    user_b: User,
    tenant_b: Tenant,
    membership_b,
    kb_a: KnowledgeBase,
):
    """
    Tests downloading from R2 and verifies strict cross-tenant isolation:
    1. Tenant A owner can download Tenant A's original file from R2.
    2. Tenant B user cannot access Tenant A's file (returns 404).
    """
    from tests.conftest import auth_headers

    sid = uuid.uuid4()
    key = f"tenants/{tenant_a.id}/{sid}/original.pdf"
    source = DataSource(
        id=sid,
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename="secret_strategy.pdf",
        storage_path=key,
        status=SourceStatus.COMPLETED.value,
    )
    db.add(source)
    db.commit()

    file_bytes = b"%PDF-1.4 Company Strategy"

    def fake_download_stream(k):
        assert k == key
        yield file_bytes

    with patch("app.config.get_settings") as mock_settings, \
         patch("app.services.r2_storage.download_stream", side_effect=fake_download_stream):

        cfg = MagicMock()
        cfg.R2_ENABLED = True
        mock_settings.return_value = cfg

        # 1. Tenant A user succeeds
        resp_a = client.get(
            f"/api/v1/sources/{sid}/download",
            headers=auth_headers(user_a),
        )
        assert resp_a.status_code == 200
        assert resp_a.content == file_bytes

        # 2. Tenant B user is strictly isolated (returns 404 Not Found)
        resp_b = client.get(
            f"/api/v1/sources/{sid}/download",
            headers=auth_headers(user_b),
        )
        assert resp_b.status_code == 404


def test_download_extracted_content_and_tenant_isolation(
    client: TestClient,
    db: Session,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    user_b: User,
    tenant_b: Tenant,
    membership_b,
    kb_a: KnowledgeBase,
):
    """
    Tests downloading extracted markdown:
    1. Tenant A user succeeds.
    2. Tenant B user is rejected.
    """
    from tests.conftest import auth_headers

    sid = uuid.uuid4()
    key = f"tenants/{tenant_a.id}/{sid}/extracted.md"
    source = DataSource(
        id=sid,
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename="notes.txt",
        storage_path=f"tenants/{tenant_a.id}/{sid}/original.txt",
        extracted_path=key,
        status=SourceStatus.COMPLETED.value,
    )
    db.add(source)
    db.commit()

    extracted_markdown = "# Extracted Notes\n- Item 1\n- Item 2"

    with patch("app.config.get_settings") as mock_settings, \
         patch("app.services.r2_storage.download_text", return_value=extracted_markdown):

        cfg = MagicMock()
        cfg.R2_ENABLED = True
        mock_settings.return_value = cfg

        # 1. Tenant A succeeds
        resp_a = client.get(
            f"/api/v1/sources/{sid}/extracted",
            headers=auth_headers(user_a),
        )
        assert resp_a.status_code == 200
        assert resp_a.text == extracted_markdown

        # 2. Tenant B rejected
        resp_b = client.get(
            f"/api/v1/sources/{sid}/extracted",
            headers=auth_headers(user_b),
        )
        assert resp_b.status_code == 404


def test_delete_source_r2(
    client: TestClient,
    db: Session,
    user_a: User,
    tenant_a: Tenant,
    membership_a,
    user_b: User,
    tenant_b: Tenant,
    membership_b,
    kb_a: KnowledgeBase,
):
    """
    Tests source deletion:
    1. Tenant B cannot delete Tenant A's source.
    2. Tenant A deletes source: calls r2_storage.delete_prefix with tenants/{tenant_id}/{source_id}/.
    """
    from tests.conftest import auth_headers

    sid = uuid.uuid4()
    source = DataSource(
        id=sid,
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename="to_delete.pdf",
        storage_path=f"tenants/{tenant_a.id}/{sid}/original.pdf",
        status=SourceStatus.COMPLETED.value,
    )
    db.add(source)
    db.commit()

    deleted_prefixes = []

    def fake_delete_prefix(prefix):
        deleted_prefixes.append(prefix)
        return 1

    with patch("app.config.get_settings") as mock_settings, \
         patch("app.services.r2_storage.delete_prefix", side_effect=fake_delete_prefix):

        cfg = MagicMock()
        cfg.R2_ENABLED = True
        mock_settings.return_value = cfg

        # 1. Tenant B attempt to delete Tenant A's source is rejected
        resp_b = client.delete(
            f"/api/v1/sources/{sid}",
            headers=auth_headers(user_b),
        )
        assert resp_b.status_code == 404
        assert len(deleted_prefixes) == 0

        # 2. Tenant A deletes their own source
        resp_a = client.delete(
            f"/api/v1/sources/{sid}",
            headers=auth_headers(user_a),
        )
        assert resp_a.status_code == 204
        expected_prefix = f"tenants/{tenant_a.id}/{sid}/"
        assert expected_prefix in deleted_prefixes
        assert db.query(DataSource).filter(DataSource.id == sid).first() is None
