"""
tests/test_worker_recovery.py – Unit and integration tests for worker lifecycle,
job claiming, lease expiry, crash recovery, retries, and failure modes.
"""

from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.orm import Session

from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.ingestion_job import IngestionJob, JobStatus
from app.services.job_service import (
    cancel_jobs_for_source,
    claim_next_job,
    create_job,
    get_job,
    mark_job_completed,
    mark_job_failed,
)
from app.services.local_storage import (
    create_source_directory,
    save_uploaded_file,
)
from app.workers.ingestion_worker import process_one_job


def test_claim_next_job_basic(db: Session, tenant_a, kb_a):
    """claim_next_job claims a queued job and moves it to processing state."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = create_job(db, tenant_a.id, source.id)
    assert job.status == JobStatus.QUEUED.value
    assert job.attempts == 0

    claimed = claim_next_job(db)
    assert claimed is not None
    assert claimed.id == job.id
    assert claimed.status == JobStatus.PROCESSING.value
    assert claimed.attempts == 1
    assert claimed.started_at is not None
    assert claimed.lease_expires_at is not None


def test_claim_job_empty_queue(db: Session):
    """claim_next_job returns None when queue is empty."""
    claimed = claim_next_job(db)
    assert claimed is None


def test_claim_job_skip_locked_concurrent(db: Session, tenant_a, kb_a):
    """When a job is claimed and processing with valid lease, another claim returns None."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = create_job(db, tenant_a.id, source.id)
    claimed1 = claim_next_job(db)
    assert claimed1 is not None

    # Second worker tries to claim
    claimed2 = claim_next_job(db)
    assert claimed2 is None


def test_worker_retry_transient_error(db: Session, tenant_a, kb_a):
    """Transient failures retry with exponential backoff if attempts < max_attempts."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = create_job(db, tenant_a.id, source.id)
    claimed = claim_next_job(db)
    assert claimed.attempts == 1

    # Transient fail
    mark_job_failed(db, claimed, "Temporary network timeout", permanent=False)
    assert claimed.status == JobStatus.QUEUED.value
    assert claimed.next_retry_at is not None
    assert "network timeout" in claimed.error_message


def test_worker_permanent_failure_after_max_attempts(db: Session, tenant_a, kb_a):
    """When max attempts are reached, the job is permanently marked failed."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = create_job(db, tenant_a.id, source.id)
    job.attempts = 3  # already hit max attempts

    mark_job_failed(db, job, "Final failure", permanent=False)
    assert job.status == JobStatus.FAILED.value
    assert job.completed_at is not None


def test_worker_crash_recovery_expired_lease(db: Session, tenant_a, kb_a):
    """A job in PROCESSING state whose lease has expired is recovered by another worker."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    # Simulate a crashed worker: job left in PROCESSING with expired lease
    past_time = datetime.now(timezone.utc) - timedelta(minutes=10)
    crashed_job = IngestionJob(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        source_id=source.id,
        status=JobStatus.PROCESSING.value,
        attempts=1,
        started_at=past_time,
        lease_expires_at=past_time,
    )
    db.add(crashed_job)
    db.flush()

    # Worker polls: should reclaim crashed_job
    recovered = claim_next_job(db)
    assert recovered is not None
    assert recovered.id == crashed_job.id
    assert recovered.status == JobStatus.PROCESSING.value
    assert recovered.attempts == 2


def test_worker_active_lease_not_reclaimed(db: Session, tenant_a, kb_a):
    """A job currently being processed whose lease is in the future is not reclaimed."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    future_time = datetime.now(timezone.utc) + timedelta(minutes=10)
    active_job = IngestionJob(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        source_id=source.id,
        status=JobStatus.PROCESSING.value,
        attempts=1,
        started_at=datetime.now(timezone.utc),
        lease_expires_at=future_time,
    )
    db.add(active_job)
    db.flush()

    claimed = claim_next_job(db)
    assert claimed is None


def test_cancel_jobs_for_source(db: Session, tenant_a, kb_a):
    """Deleting/cancelling a source transitions active jobs to CANCELLED state."""
    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job1 = create_job(db, tenant_a.id, source.id)
    job2 = create_job(db, tenant_a.id, source.id)
    job2.status = JobStatus.PROCESSING.value

    cancelled_count = cancel_jobs_for_source(db, source.id)
    assert cancelled_count == 2
    assert job1.status == JobStatus.CANCELLED.value
    assert job2.status == JobStatus.CANCELLED.value


def test_process_one_job_missing_source(db: Session, tenant_a):
    """If the source record is not found when worker loads it, job fails permanently."""
    fake_job = IngestionJob(
        id=uuid.uuid4(),
        tenant_id=tenant_a.id,
        source_id=uuid.uuid4(),
        status=JobStatus.PROCESSING.value,
        attempts=1,
    )
    with patch("app.workers.ingestion_worker.claim_next_job", return_value=fake_job), \
         patch("app.workers.ingestion_worker.mark_job_failed") as mock_fail:
        processed = process_one_job(db)
        assert processed is not None
        mock_fail.assert_called_once_with(db, fake_job, "Source not found.", permanent=True)


def test_process_one_job_document_success(db: Session, tenant_a, kb_a, temp_storage):
    """Full worker cycle: process valid document job to completion."""
    source_id = uuid.uuid4()
    content = b"Worker integration test content."
    file_obj = io.BytesIO(content)
    rel_path, _, _ = save_uploaded_file(tenant_a.id, source_id, file_obj, "txt")

    source = DataSource(
        id=source_id,
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename="sample.txt",
        storage_path=rel_path,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = create_job(db, tenant_a.id, source.id)

    processed = process_one_job(db)
    assert processed is not None
    assert processed.status == JobStatus.COMPLETED.value
    assert source.status == SourceStatus.COMPLETED.value
    assert source.content_hash is not None
    assert source.extracted_path is not None


def test_process_one_job_missing_local_file(db: Session, tenant_a, kb_a):
    """Worker handles missing local file gracefully and marks job failed."""
    source_id = uuid.uuid4()
    source = DataSource(
        id=source_id,
        tenant_id=tenant_a.id,
        knowledge_base_id=kb_a.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename="missing.txt",
        storage_path=f"{tenant_a.id}/sources/{source_id}/original/missing.txt",
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    job = create_job(db, tenant_a.id, source.id)

    processed = process_one_job(db)
    assert processed is not None
    assert processed.status in (JobStatus.QUEUED.value, JobStatus.FAILED.value)
    assert processed.error_message is not None
