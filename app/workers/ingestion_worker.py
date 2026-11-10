"""
app/workers/ingestion_worker.py – Single-iteration job processor.

The worker claims one job atomically, processes it, and returns.
The runner loop calls this repeatedly with a poll interval.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from sqlalchemy.orm import Session

from app.models.data_source import SourceType
from app.models.ingestion_job import IngestionJob, JobStatus
from app.services.ingestion_service import process_document_job, process_website_job
from app.services.job_service import claim_next_job, mark_job_failed

logger = logging.getLogger(__name__)


def process_one_job(db: Session) -> Optional[IngestionJob]:
    """
    Claim and process one job.
    Returns the processed job (for logging/testing), or None if no job was available.
    """
    job = claim_next_job(db)
    if job is None:
        return None

    logger.info(
        "Processing job %s (source=%s attempt=%d)",
        job.id,
        job.source_id,
        job.attempts,
    )
    start = time.monotonic()

    try:
        # Reload source to get type
        from app.models.data_source import DataSource
        source = db.query(DataSource).filter(DataSource.id == job.source_id).first()
        if source is None:
            mark_job_failed(db, job, "Source not found.", permanent=True)
            db.commit()
            return job

        if source.source_type == SourceType.DOCUMENT.value:
            process_document_job(db, job)
        elif source.source_type == SourceType.WEBSITE.value:
            process_website_job(db, job)
        else:
            mark_job_failed(
                db, job, f"Unknown source type: {source.source_type}", permanent=True
            )
            db.commit()

    except Exception as exc:
        logger.exception("Unhandled error in job %s: %s", job.id, exc)
        try:
            mark_job_failed(db, job, f"Internal error: {type(exc).__name__}")
            db.commit()
        except Exception:
            db.rollback()

    elapsed = time.monotonic() - start
    logger.info("Job %s finished in %.2fs", job.id, elapsed)
    return job
