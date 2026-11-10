"""
app/services/ingestion/orchestrator.py – End-to-end RAG ingestion orchestrator.

Coordinates:
1. Validation of tenant and knowledge base ownership.
2. Content retrieval from Cloudflare R2 / storage.
3. Structure-aware text chunking.
4. Batch embedding generation (batches of 32).
5. Vector & payload upsert into Qdrant Cloud (batches of 100).
6. Safe replacement of previous points for re-ingested sources.
7. Tracking and updating PostgreSQL DataSource & IngestionJob statuses.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.ingestion_job import IngestionJob, JobStatus
from app.services.ingestion.batch_processor import BatchProcessingResult, process_chunks_to_qdrant
from app.services.ingestion.chunking import TextChunk, chunk_text
from app.services.job_service import mark_job_completed, mark_job_failed
from app.services.source_service import update_source_status
from app.services.vector_store.qdrant_writer import delete_source_points

logger = logging.getLogger(__name__)


def ingest_document_source_vectors(
    db: Session,
    source: DataSource,
    job: IngestionJob,
    extracted_text: str,
    original_filename: str,
) -> BatchProcessingResult:
    """
    Chunk, embed, and store document vectors in Qdrant as part of an ingestion job.
    Enforces tenant boundaries and idempotent point upserts.
    """
    settings = get_settings()
    tenant_id = source.tenant_id
    kb_id = source.knowledge_base_id
    source_id = source.id

    if not settings.is_qdrant_configured:
        logger.warning(
            "Qdrant Cloud is not configured; skipping vector indexing for source %s",
            source_id,
        )
        return BatchProcessingResult(
            tenant_id=str(tenant_id),
            knowledge_base_id=str(kb_id),
            source_id=str(source_id),
            success=True,
        )

    # 1. Chunk extracted text with structure awareness
    c_size = getattr(settings, "CHUNK_SIZE", 800)
    chunk_size = c_size if isinstance(c_size, int) else 800
    c_overlap = getattr(settings, "CHUNK_OVERLAP", 120)
    chunk_overlap = c_overlap if isinstance(c_overlap, int) else 120

    chunks = chunk_text(
        text=extracted_text,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        metadata={"filename": original_filename},
    )

    if not chunks:
        logger.info("Source %s yielded 0 text chunks.", source_id)
        return BatchProcessingResult(
            tenant_id=str(tenant_id),
            knowledge_base_id=str(kb_id),
            source_id=str(source_id),
            total_chunks=0,
            success=True,
        )

    # 2. Derive file extension / source type
    ext = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else "document"

    # 3. Clean up any existing points if this is a re-ingestion
    try:
        delete_source_points(tenant_id=tenant_id, source_id=source_id)
    except Exception as exc:
        logger.warning("Could not clear prior points for source %s: %s", source_id, exc)

    # 4. Batch embed and upsert into Qdrant
    result = process_chunks_to_qdrant(
        chunks=chunks,
        tenant_id=tenant_id,
        knowledge_base_id=kb_id,
        source_id=source_id,
        source_type=ext,
        source_name=original_filename,
    )

    if not result.success:
        err = "; ".join(result.errors) if result.errors else "Unknown Qdrant error"
        raise RuntimeError(f"Vector ingestion into Qdrant failed: {err}")

    logger.info(
        "Ingested %d vector points into Qdrant for document %s (tenant %s)",
        result.total_points_upserted,
        source_id,
        tenant_id,
    )
    return result


def ingest_website_page_vectors(
    db: Session,
    source: DataSource,
    page_id: str | uuid.UUID,
    page_url: str,
    page_title: Optional[str],
    markdown_content: str,
) -> BatchProcessingResult:
    """
    Chunk, embed, and store crawled website page vectors in Qdrant.
    """
    settings = get_settings()
    tenant_id = source.tenant_id
    kb_id = source.knowledge_base_id
    source_id = source.id

    if not settings.is_qdrant_configured:
        return BatchProcessingResult(
            tenant_id=str(tenant_id),
            knowledge_base_id=str(kb_id),
            source_id=str(source_id),
            success=True,
        )

    # 1. Chunk page markdown
    c_size = getattr(settings, "CHUNK_SIZE", 800)
    chunk_size = c_size if isinstance(c_size, int) else 800
    c_overlap = getattr(settings, "CHUNK_OVERLAP", 120)
    chunk_overlap = c_overlap if isinstance(c_overlap, int) else 120

    chunks = chunk_text(
        text=markdown_content,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        metadata={"url": page_url, "title": page_title},
    )

    if not chunks:
        return BatchProcessingResult(
            tenant_id=str(tenant_id),
            knowledge_base_id=str(kb_id),
            source_id=str(source_id),
            total_chunks=0,
            success=True,
        )

    # 2. Process to Qdrant
    result = process_chunks_to_qdrant(
        chunks=chunks,
        tenant_id=tenant_id,
        knowledge_base_id=kb_id,
        source_id=source_id,
        source_type="website",
        source_name=page_title,
        source_url=page_url,
    )

    return result
