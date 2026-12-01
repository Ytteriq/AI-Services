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
from app.security.sql_safety import build_safe_multi_column_search, validate_and_build_order_by

logger = logging.getLogger(__name__)

ALLOWED_SOURCE_SORT_COLUMNS = {
    "created_at": DataSource.created_at,
    "updated_at": DataSource.updated_at,
    "original_filename": DataSource.original_filename,
    "filename": DataSource.original_filename,
    "source_url": DataSource.source_url,
    "source_type": DataSource.source_type,
    "status": DataSource.status,
}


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
    Load a source by ID, verifying tenant ownership directly in the SQL WHERE clause.
    Raises SourceNotFoundError if not found or unauthorized.
    """
    source = (
        db.query(DataSource)
        .filter(DataSource.id == source_id, DataSource.tenant_id == tenant_id)
        .first()
    )
    if source is None:
        raise SourceNotFoundError(f"Source {source_id} not found.")
    return source


def get_source_by_id_for_tenant(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: uuid.UUID,
) -> Optional[DataSource]:
    """Like get_source but returns None instead of raising."""
    return (
        db.query(DataSource)
        .filter(DataSource.id == source_id, DataSource.tenant_id == tenant_id)
        .first()
    )


def list_sources(
    db: Session,
    tenant_id: uuid.UUID,
    knowledge_base_id: Optional[uuid.UUID] = None,
    search: Optional[str] = None,
    source_type: Optional[str] = None,
    sort_by: str = "created_at",
    order: str = "desc",
    limit: int = 50,
    offset: int = 0,
) -> list[DataSource]:
    """
    List sources for a tenant (and optionally a specific knowledge base) with safe
    parameterized filtering and allowlist-validated sorting.
    """
    query = db.query(DataSource).filter(
        DataSource.tenant_id == tenant_id,
        DataSource.status != SourceStatus.DELETING.value,
    )
    if knowledge_base_id is not None:
        query = query.filter(DataSource.knowledge_base_id == knowledge_base_id)

    # Safe parameterized search with escaped LIKE wildcards
    if search:
        search_filter = build_safe_multi_column_search(
            [DataSource.original_filename, DataSource.source_url],
            search,
        )
        if search_filter is not None:
            query = query.filter(search_filter)

    # Safe exact source_type filter
    if source_type:
        query = query.filter(DataSource.source_type == source_type.strip().lower())

    # Safe dynamic ordering via strict allowlist
    order_clause = validate_and_build_order_by(
        sort_by=sort_by,
        order=order,
        allowed_columns=ALLOWED_SOURCE_SORT_COLUMNS,
        default_column_key="created_at",
        default_order="desc",
    )

    return (
        query.order_by(order_clause)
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
    active_jobs_query = db.query(IngestionJob).filter(
        IngestionJob.source_id == source_id,
        IngestionJob.tenant_id == tenant_id,
        IngestionJob.status.in_([JobStatus.QUEUED.value, JobStatus.PROCESSING.value]),
    )
    active_jobs = active_jobs_query.all()
    for job in active_jobs:
        job.status = JobStatus.CANCELLED.value
        job.updated_at = datetime.now(timezone.utc)

    # Mark source as deleting to prevent worker re-claiming
    source.status = SourceStatus.DELETING.value
    source.updated_at = datetime.now(timezone.utc)
    db.flush()

    logger.info("Marked source %s as DELETING, cancelled %d jobs", source_id, len(active_jobs))
    return source


def finalize_source_deletion(
    db: Session,
    source_id: uuid.UUID,
    tenant_id: Optional[uuid.UUID] = None,
) -> None:
    """
    Hard-delete the source record and its associated pages after filesystem cleanup.
    Strictly scoped to tenant_id when provided.
    """
    # 1. Scoped delete for SourcePage
    pages_q = db.query(SourcePage).filter(SourcePage.source_id == source_id)
    if tenant_id is not None:
        pages_q = pages_q.filter(SourcePage.tenant_id == tenant_id)
    pages_q.delete(synchronize_session=False)

    # 2. Scoped delete for IngestionJob
    jobs_q = db.query(IngestionJob).filter(IngestionJob.source_id == source_id)
    if tenant_id is not None:
        jobs_q = jobs_q.filter(IngestionJob.tenant_id == tenant_id)
    jobs_q.delete(synchronize_session=False)

    # 3. Scoped delete for DataSource
    source_q = db.query(DataSource).filter(DataSource.id == source_id)
    if tenant_id is not None:
        source_q = source_q.filter(DataSource.tenant_id == tenant_id)
    source = source_q.first()
    if source:
        db.delete(source)
    db.flush()
    logger.info("Finalized deletion of source %s (tenant=%s)", source_id, tenant_id)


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
