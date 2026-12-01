"""
app/services/job_service.py – Atomic job lifecycle management backed by PostgreSQL.

Job claiming uses SELECT ... FOR UPDATE SKIP LOCKED to prevent concurrent workers
from processing the same job. Lease expiry enables crash recovery.
"""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, or_, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.data_source import DataSource
from app.models.ingestion_job import IngestionJob, JobStatus

logger = logging.getLogger(__name__)


def create_job(
    db: Session,
    tenant_id: uuid.UUID,
    source_id: uuid.UUID,
) -> IngestionJob:
    """Create a new ingestion job in QUEUED state."""
    job = IngestionJob(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        source_id=source_id,
        status=JobStatus.QUEUED.value,
        attempts=0,
    )
    db.add(job)
    db.flush()
    logger.info("Created job %s for source %s (tenant %s)", job.id, source_id, tenant_id)
    return job


def claim_next_job(db: Session) -> Optional[IngestionJob]:
    """
    Atomically claim one job from the queue using SELECT FOR UPDATE SKIP LOCKED.
    Also reclaims abandoned PROCESSING jobs whose lease has expired.

    Returns the claimed job (now in PROCESSING state) or None if none available.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    lease_expiry = now + timedelta(seconds=settings.JOB_LEASE_SECONDS)

    # Find a claimable job:
    #  - QUEUED with no retry delay, OR
    #  - QUEUED past its retry time, OR
    #  - PROCESSING with expired lease (worker crashed)
    claimable_statuses_condition = or_(
        and_(
            IngestionJob.status == JobStatus.QUEUED.value,
            or_(IngestionJob.next_retry_at.is_(None), IngestionJob.next_retry_at <= now),
        ),
        and_(
            IngestionJob.status == JobStatus.PROCESSING.value,
            IngestionJob.lease_expires_at.isnot(None),
            IngestionJob.lease_expires_at <= now,
        ),
    )

    try:
        job = (
            db.query(IngestionJob)
            .filter(claimable_statuses_condition)
            .order_by(IngestionJob.created_at.asc())
            .with_for_update(skip_locked=True)
            .first()
        )
    except Exception as exc:
        logger.error("Error querying for claimable jobs: %s", exc)
        return None

    if job is None:
        return None

    # Atomic update
    job.status = JobStatus.PROCESSING.value
    job.attempts = (job.attempts or 0) + 1
    job.started_at = now
    job.lease_expires_at = lease_expiry
    job.error_message = None
    db.flush()

    logger.info(
        "Claimed job %s (attempt %d) for source %s",
        job.id,
        job.attempts,
        job.source_id,
    )
    return job


def mark_job_completed(db: Session, job: IngestionJob) -> IngestionJob:
    """Mark a job as successfully completed."""
    now = datetime.now(timezone.utc)
    job.status = JobStatus.COMPLETED.value
    job.completed_at = now
    job.lease_expires_at = None
    job.updated_at = now
    db.flush()
    logger.info("Job %s completed successfully", job.id)
    return job


def mark_job_failed(
    db: Session,
    job: IngestionJob,
    error_message: str,
    permanent: bool = False,
) -> IngestionJob:
    """
    Mark a job as failed.
    If not permanent and within retry limit, schedule a retry with exponential backoff.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    job.error_message = error_message[:2000]
    job.lease_expires_at = None

    if not permanent and job.attempts < settings.JOB_MAX_ATTEMPTS:
        # Exponential backoff: base * 2^(attempts-1)
        backoff_seconds = settings.JOB_RETRY_BASE_SECONDS * (2 ** (job.attempts - 1))
        backoff_seconds = min(backoff_seconds, 3600)  # cap at 1 hour
        job.status = JobStatus.QUEUED.value
        job.next_retry_at = now + timedelta(seconds=backoff_seconds)
        job.updated_at = now
        logger.warning(
            "Job %s failed (attempt %d/%d), scheduling retry in %ds: %s",
            job.id,
            job.attempts,
            settings.JOB_MAX_ATTEMPTS,
            backoff_seconds,
            error_message[:200],
        )
    else:
        job.status = JobStatus.FAILED.value
        job.completed_at = now
        job.updated_at = now
        logger.error(
            "Job %s permanently failed after %d attempt(s): %s",
            job.id,
            job.attempts,
            error_message[:200],
        )

    db.flush()
    return job


def get_job(
    db: Session,
    job_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> Optional[IngestionJob]:
    """Load a job, verifying tenant ownership directly in SQL. Returns None if not found or unauthorized."""
    return (
        db.query(IngestionJob)
        .filter(IngestionJob.id == job_id, IngestionJob.tenant_id == tenant_id)
        .first()
    )


def get_jobs_for_source(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> list[IngestionJob]:
    """List all jobs for a source, verifying tenant ownership directly in SQL."""
    return (
        db.query(IngestionJob)
        .filter(
            IngestionJob.source_id == source_id,
            IngestionJob.tenant_id == tenant_id,
        )
        .order_by(IngestionJob.created_at.desc())
        .all()
    )


def cancel_jobs_for_source(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: Optional[uuid.UUID] = None,
) -> int:
    """Cancel all active jobs for a source, optionally scoped to tenant. Returns the count cancelled."""
    now = datetime.now(timezone.utc)
    query = db.query(IngestionJob).filter(
        IngestionJob.source_id == source_id,
        IngestionJob.status.in_([JobStatus.QUEUED.value, JobStatus.PROCESSING.value]),
    )
    if tenant_id is not None:
        query = query.filter(IngestionJob.tenant_id == tenant_id)

    result = query.all()
    count = len(result)
    for job in result:
        job.status = JobStatus.CANCELLED.value
        job.updated_at = now
    db.flush()
    return count
