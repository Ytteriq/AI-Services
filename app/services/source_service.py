"""
app/services/source_service.py – CRUD operations for DataSource records.
All operations are scoped to a verified tenant and knowledge base.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.ingestion_job import IngestionJob, JobStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.source_page import SourcePage

logger = logging.getLogger(__name__)


class SourceNotFoundError(Exception):
    """Raised when a source cannot be found or the caller is not authorized."""


def create_website_source(
    db: Session,
    tenant_id: uuid.UUID,
    knowledge_base: KnowledgeBase,
    source_url: str,
) -> DataSource:
    """Create a DataSource record for a website ingestion."""
    _verify_kb_tenant(knowledge_base, tenant_id)

    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        knowledge_base_id=knowledge_base.id,
        source_type=SourceType.WEBSITE.value,
        source_url=source_url,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()
    logger.info("Created website source %s for tenant %s", source.id, tenant_id)
    return source


def create_document_source(
    db: Session,
    tenant_id: uuid.UUID,
    knowledge_base: KnowledgeBase,
    original_filename: str,
    storage_path: Optional[str] = None,
    content_hash: Optional[str] = None,
) -> DataSource:
    """Create a DataSource record for a document upload."""
    _verify_kb_tenant(knowledge_base, tenant_id)

    source = DataSource(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        knowledge_base_id=knowledge_base.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename=original_filename,
        storage_path=storage_path,
        content_hash=content_hash,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()
    logger.info("Created document source %s for tenant %s", source.id, tenant_id)
    return source


def get_source(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> DataSource:
    """
    Load a source by ID, verifying it belongs to the tenant.
    Raises SourceNotFoundError if not found or unauthorized.
    """
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if source is None or source.tenant_id != tenant_id:
        raise SourceNotFoundError(f"Source {source_id} not found.")
    return source


def get_source_by_id_for_tenant(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> Optional[DataSource]:
    """Like get_source but returns None instead of raising."""
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if source is None or source.tenant_id != tenant_id:
        return None
    return source


def list_sources(
    db: Session,
    tenant_id: uuid.UUID,
    knowledge_base_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DataSource]:
    """List sources for a tenant (and optionally a specific knowledge base) with pagination."""
    query = db.query(DataSource).filter(
        DataSource.tenant_id == tenant_id,
        DataSource.status != SourceStatus.DELETING.value,
    )
    if knowledge_base_id is not None:
        query = query.filter(DataSource.knowledge_base_id == knowledge_base_id)

    return (
        query.order_by(DataSource.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


def update_source_status(
    db: Session,
    source: DataSource,
    status: SourceStatus,
    error_message: Optional[str] = None,
    storage_path: Optional[str] = None,
    extracted_path: Optional[str] = None,
    content_hash: Optional[str] = None,
) -> DataSource:
    """Update source status and optional fields."""
    source.status = status.value
    if error_message is not None:
        source.error_message = error_message
    if storage_path is not None:
        source.storage_path = storage_path
    if extracted_path is not None:
        source.extracted_path = extracted_path
    if content_hash is not None:
        source.content_hash = content_hash
    source.updated_at = datetime.now(timezone.utc)
    db.flush()
    return source


def delete_source(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> DataSource:
    """
    Mark a source as DELETING and cancel any active jobs.
    The caller is responsible for deleting filesystem files and the record afterwards.
    Raises SourceNotFoundError if not found.
    """
    source = get_source(db, source_id, tenant_id)

    # Cancel queued/processing jobs
    active_jobs = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.source_id == source_id,
            IngestionJob.status.in_([JobStatus.QUEUED.value, JobStatus.PROCESSING.value]),
        )
        .all()
    )
    for job in active_jobs:
        job.status = JobStatus.CANCELLED.value
        job.updated_at = datetime.now(timezone.utc)

    # Mark source as deleting to prevent worker re-claiming
    source.status = SourceStatus.DELETING.value
    source.updated_at = datetime.now(timezone.utc)
    db.flush()

    logger.info("Marked source %s as DELETING, cancelled %d jobs", source_id, len(active_jobs))
    return source


def finalize_source_deletion(db: Session, source_id: uuid.UUID) -> None:
    """Hard-delete the source record and its associated pages after filesystem cleanup."""
    # Pages are cascade-deleted via FK, but explicit delete is cleaner
    db.query(SourcePage).filter(SourcePage.source_id == source_id).delete()
    db.query(IngestionJob).filter(IngestionJob.source_id == source_id).delete()
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if source:
        db.delete(source)
    db.flush()
    logger.info("Finalized deletion of source %s", source_id)


# ------------------------------------------------------------------ #
# Private helpers
# ------------------------------------------------------------------ #

def _verify_kb_tenant(kb: KnowledgeBase, tenant_id: uuid.UUID) -> None:
    """Assert that the knowledge base belongs to the expected tenant."""
    if kb.tenant_id != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Knowledge base does not belong to your tenant.",
        )
