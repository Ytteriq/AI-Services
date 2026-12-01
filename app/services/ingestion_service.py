"""
app/services/ingestion_service.py – Orchestrates document and website ingestion.
Called by the background worker, not the HTTP route.
"""

from __future__ import annotations

import io
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.ingestion_job import IngestionJob
from app.models.source_page import PageStatus, SourcePage
from app.services.document_parser import ExtractionStatus, extract_document
from app.services.job_service import mark_job_completed, mark_job_failed
from app.services.local_storage import (
    StorageError,
    create_source_directory,
    delete_source_directory,
    read_authorized_file,
    save_extracted_text,
    save_json_metadata,
    save_markdown,
    save_page_metadata,
)
from app.services.source_service import update_source_status
from app.services.website_scraper import CrawlResult, crawl_website

logger = logging.getLogger(__name__)

PARSER_VERSION = "1.0.0"


def _is_source_being_deleted(db: Session, source_id: uuid.UUID) -> bool:
    """Check if the source has been marked for deletion mid-ingestion."""
    from app.models.data_source import DataSource as DS
    source = db.query(DS).filter(DS.id == source_id).first()
    return source is None or source.status == SourceStatus.DELETING.value


def process_document_job(db: Session, job: IngestionJob) -> None:
    """
    Process a document ingestion job:
    1. Read the saved original file from local storage.
    2. Extract text.
    3. Save extracted text and metadata.
    4. Update source and job status.
    """
    source: Optional[DataSource] = (
        db.query(DataSource).filter(DataSource.id == job.source_id).first()
    )
    if source is None:
        mark_job_failed(db, job, "Source record not found.", permanent=True)
        db.commit()
        return

    if source.status == SourceStatus.DELETING.value:
        logger.info("Source %s is being deleted – skipping processing", source.id)
        mark_job_failed(db, job, "Source was deleted before processing.", permanent=True)
        db.commit()
        return

    # Verify tenant consistency
    if str(source.tenant_id) != str(job.tenant_id):
        logger.error("Tenant mismatch: job %s source %s", job.id, source.id)
        mark_job_failed(db, job, "Tenant ownership mismatch.", permanent=True)
        db.commit()
        return

    update_source_status(db, source, SourceStatus.PROCESSING)
    db.commit()

    tenant_id = str(source.tenant_id)
    source_id = str(source.id)
    original_filename = source.original_filename or "unknown"
    from app.config import get_settings
    settings = get_settings()

    # Read the original file from storage (R2 or local filesystem)
    try:
        if not source.storage_path:
            raise StorageError("No storage_path recorded for source.")
        
        # Check if stored in R2 (or if key conforms to R2 canonical key structure)
        if settings.R2_ENABLED or source.storage_path.startswith("tenants/"):
            from app.services import r2_storage
            from app.services.storage_keys import assert_key_belongs_to_tenant
            assert_key_belongs_to_tenant(source.storage_path, tenant_id)
            raw = r2_storage.download_bytes(source.storage_path)
        else:
            raw = read_authorized_file(tenant_id, source.storage_path)
    except Exception as exc:
        logger.error("Failed to read original file for source %s: %s", source_id, exc)
        update_source_status(db, source, SourceStatus.FAILED, error_message=str(exc))
        mark_job_failed(db, job, str(exc), permanent=True)
        db.commit()
        return

    # Extract text
    file_obj = io.BytesIO(raw)
    ext = original_filename.rsplit(".", 1)[-1] if "." in original_filename else ""
    result = extract_document(file_obj, original_filename)

    # Handle extraction errors that are not retryable
    permanent_failures = {
        ExtractionStatus.CORRUPTED,
        ExtractionStatus.UNSUPPORTED,
        ExtractionStatus.PASSWORD_PROTECTED,
        ExtractionStatus.SCANNED_PDF,
    }

    if result.status in permanent_failures:
        error_msg = result.error_message or f"Extraction failed: {result.status.value}"
        update_source_status(db, source, SourceStatus.FAILED, error_message=error_msg)
        mark_job_failed(db, job, error_msg, permanent=True)
        db.commit()
        return

    if result.status == ExtractionStatus.EMPTY:
        error_msg = result.error_message or "Document contains no extractable text."
        update_source_status(db, source, SourceStatus.FAILED, error_message=error_msg)
        mark_job_failed(db, job, error_msg, permanent=True)
        db.commit()
        return

    # Check for deletion again before writing
    if _is_source_being_deleted(db, source.id):
        mark_job_failed(db, job, "Source deleted during processing.", permanent=True)
        db.commit()
        return

    # Save extracted text (R2 or local filesystem)
    try:
        if settings.R2_ENABLED or (source.storage_path and source.storage_path.startswith("tenants/")):
            from app.services import r2_storage
            from app.services.storage_keys import get_extracted_markdown_key
            extracted_path = get_extracted_markdown_key(tenant_id, source_id)
            r2_storage.upload_text(
                key=extracted_path,
                text=result.text,
                content_type="text/markdown; charset=utf-8",
                metadata={"source_id": source_id, "tenant_id": tenant_id},
            )
        else:
            extracted_path = save_extracted_text(tenant_id, source_id, result.text)
    except Exception as exc:
        update_source_status(db, source, SourceStatus.FAILED, error_message=str(exc))
        mark_job_failed(db, job, str(exc))
        db.commit()
        return

    # Build and save metadata
    now = datetime.now(timezone.utc)
    metadata = {
        "source_id": source_id,
        "tenant_id": tenant_id,
        "original_filename": original_filename,
        "content_type": result.parser,
        "file_size_bytes": len(raw),
        "original_hash": source.content_hash,
        "extracted_content_hash": result.content_hash,
        "extraction_timestamp": now.isoformat(),
        "extraction_status": result.status.value,
        "char_count": result.char_count,
        "page_count": result.page_count,
        "parser": result.parser,
        "parser_version": result.parser_version,
        "warnings": result.warnings,
    }

    try:
        if not (settings.R2_ENABLED or (source.storage_path and source.storage_path.startswith("tenants/"))):
            save_json_metadata(tenant_id, source_id, metadata)
    except StorageError as exc:
        logger.warning("Failed to save metadata for %s: %s", source_id, exc)
        # Non-fatal – continue

    # Generate embeddings and store vectors in Qdrant Cloud
    if settings.is_qdrant_configured is True:
        try:
            from app.services.ingestion.orchestrator import ingest_document_source_vectors
            ingest_document_source_vectors(
                db=db,
                source=source,
                job=job,
                extracted_text=result.text,
                original_filename=original_filename,
            )
        except Exception as exc:
            logger.error("Vector ingestion failed for document source %s: %s", source_id, exc)
            update_source_status(db, source, SourceStatus.FAILED, error_message=f"Vector storage error: {exc}")
            mark_job_failed(db, job, f"Vector storage error: {exc}")
            db.commit()
            return

    # Update source record
    update_source_status(
        db,
        source,
        SourceStatus.COMPLETED,
        extracted_path=extracted_path,
        content_hash=result.content_hash or source.content_hash,
    )
    mark_job_completed(db, job)
    db.commit()
    logger.info("Document ingestion completed: source=%s job=%s", source_id, job.id)


def process_website_job(db: Session, job: IngestionJob) -> None:
    """
    Process a website ingestion job:
    1. Validate and crawl the URL with Crawl4AI.
    2. Save each page's Markdown and metadata to the filesystem.
    3. Upsert SourcePage records in PostgreSQL.
    4. Update source and job status.
    """
    source: Optional[DataSource] = (
        db.query(DataSource).filter(DataSource.id == job.source_id).first()
    )
    if source is None:
        mark_job_failed(db, job, "Source record not found.", permanent=True)
        db.commit()
        return

    if source.status == SourceStatus.DELETING.value:
        mark_job_failed(db, job, "Source was deleted before processing.", permanent=True)
        db.commit()
        return

    if str(source.tenant_id) != str(job.tenant_id):
        mark_job_failed(db, job, "Tenant ownership mismatch.", permanent=True)
        db.commit()
        return

    update_source_status(db, source, SourceStatus.PROCESSING)
    db.commit()

    tenant_id = str(source.tenant_id)
    source_id = str(source.id)
    start_url = source.source_url or ""

    if not start_url:
        update_source_status(db, source, SourceStatus.FAILED, error_message="No URL set on source.")
        mark_job_failed(db, job, "No URL set on source.", permanent=True)
        db.commit()
        return

    # Ensure source directory exists
    try:
        create_source_directory(tenant_id, source_id)
    except Exception as exc:
        update_source_status(db, source, SourceStatus.FAILED, error_message=str(exc))
        mark_job_failed(db, job, str(exc))
        db.commit()
        return

    # Load optional crawl configuration if stored
    crawl_config = {}
    try:
        from app.services.local_storage import read_authorized_file
        config_bytes = read_authorized_file(tenant_id, f"sources/{source_id}/crawl_config.json")
        crawl_config = json.loads(config_bytes.decode("utf-8"))
    except Exception:
        pass

    # Run the crawl with options
    crawl_result: CrawlResult = crawl_website(
        start_url=start_url,
        source_id=source_id,
        tenant_id=tenant_id,
        max_pages=crawl_config.get("max_pages"),
        max_depth=crawl_config.get("max_depth"),
        include_subpages=crawl_config.get("include_subpages", True),
        respect_robots_txt=crawl_config.get("respect_robots_txt", True),
        crawl_entire_website=crawl_config.get("crawl_entire_website", False),
    )

    # Check deletion again before writing
    if _is_source_being_deleted(db, source.id):
        mark_job_failed(db, job, "Source deleted during processing.", permanent=True)
        db.commit()
        return

    if crawl_result.status == "failed" and not crawl_result.pages:
        error_msg = crawl_result.error_message or "Crawl failed with no pages."
        update_source_status(db, source, SourceStatus.FAILED, error_message=error_msg)
        mark_job_failed(db, job, error_msg)
        db.commit()
        return

    # Persist each page
    pages_saved = 0
    for cp in crawl_result.pages:
        if cp.status not in ("completed",):
            # Record failed/skipped pages in DB without saving files
            _upsert_source_page(
                db, source, cp, md_path=None, meta_path=None
            )
            continue

        # Save Markdown file and metadata (R2 or local filesystem)
        md_path = None
        meta_path = None
        try:
            page_meta = {
                "page_id": cp.page_id,
                "source_id": source_id,
                "tenant_id": tenant_id,
                "requested_url": cp.requested_url,
                "final_url": cp.final_url,
                "title": cp.title,
                "crawled_at": cp.crawled_at.isoformat(),
                "content_hash": cp.content_hash,
                "status": cp.status,
            }

            if settings.R2_ENABLED:
                from app.services import r2_storage
                from app.services.storage_keys import get_page_markdown_key, get_page_metadata_key

                if cp.markdown:
                    md_path = get_page_markdown_key(tenant_id, source_id, cp.page_id)
                    r2_storage.upload_text(
                        key=md_path,
                        text=cp.markdown,
                        content_type="text/markdown; charset=utf-8",
                        metadata={"source_id": source_id, "tenant_id": tenant_id, "page_id": cp.page_id},
                    )

                meta_path = get_page_metadata_key(tenant_id, source_id, cp.page_id)
                r2_storage.upload_text(
                    key=meta_path,
                    text=json.dumps(page_meta, indent=2, default=str),
                    content_type="application/json; charset=utf-8",
                    metadata={"source_id": source_id, "tenant_id": tenant_id, "page_id": cp.page_id},
                )
            else:
                if cp.markdown:
                    md_path = save_markdown(tenant_id, source_id, cp.page_id, cp.markdown)
                meta_path = save_page_metadata(tenant_id, source_id, cp.page_id, page_meta)
        except Exception as exc:
            logger.error("Storage error for page %s: %s", cp.page_id, exc)
            cp.status = "failed"
            cp.error_message = str(exc)

        _upsert_source_page(db, source, cp, md_path=md_path, meta_path=meta_path)
        pages_saved += 1

        # Ingest page vectors into Qdrant Cloud
        if settings.is_qdrant_configured is True and cp.status == "completed" and cp.markdown:
            try:
                from app.services.ingestion.orchestrator import ingest_website_page_vectors
                ingest_website_page_vectors(
                    db=db,
                    source=source,
                    page_id=cp.page_id,
                    page_url=cp.requested_url,
                    page_title=cp.title,
                    markdown_content=cp.markdown,
                )
            except Exception as exc:
                logger.warning("Vector ingestion failed for page %s: %s", cp.page_id, exc)

    db.flush()

    # Aggregate extracted markdown across all completed pages
    completed_markdowns = [
        f"# {cp.title or cp.requested_url}\nSource URL: {cp.requested_url}\n\n{cp.markdown}"
        for cp in crawl_result.pages
        if cp.status == "completed" and cp.markdown
    ]
    extracted_path = None
    if completed_markdowns:
        combined_text = "\n\n---\n\n".join(completed_markdowns)
        try:
            if settings.R2_ENABLED:
                from app.services import r2_storage
                from app.services.storage_keys import get_extracted_markdown_key
                extracted_path = get_extracted_markdown_key(tenant_id, source_id)
                r2_storage.upload_text(
                    key=extracted_path,
                    text=combined_text,
                    content_type="text/markdown; charset=utf-8",
                    metadata={"source_id": source_id, "tenant_id": tenant_id},
                )
            else:
                extracted_path = save_extracted_text(tenant_id, source_id, combined_text)
        except Exception as exc:
            logger.warning("Could not save aggregated extracted markdown for source %s: %s", source_id, exc)

    # Determine final status
    if crawl_result.total_pages_success == 0:
        error_msg = "Crawl completed but no pages were successfully processed."
        update_source_status(db, source, SourceStatus.FAILED, error_message=error_msg)
        mark_job_failed(db, job, error_msg)
    else:
        final_status = (
            SourceStatus.COMPLETED
            if crawl_result.status == "completed"
            else SourceStatus.COMPLETED  # partial crawl still counts as completed
        )
        update_source_status(db, source, final_status, extracted_path=extracted_path)
        mark_job_completed(db, job)

    db.commit()
    logger.info(
        "Website ingestion completed: source=%s job=%s pages_saved=%d",
        source_id,
        job.id,
        pages_saved,
    )


def _upsert_source_page(
    db: Session,
    source: DataSource,
    cp,
    md_path: Optional[str],
    meta_path: Optional[str],
) -> SourcePage:
    """Insert or update a SourcePage record (idempotent on source_id + page_url)."""
    existing = (
        db.query(SourcePage)
        .filter(
            SourcePage.source_id == source.id,
            SourcePage.page_url == cp.requested_url,
        )
        .first()
    )
    now = datetime.now(timezone.utc)

    if existing is not None:
        existing.final_url = cp.final_url or existing.final_url
        existing.title = cp.title or existing.title
        existing.storage_path = md_path or existing.storage_path
        existing.metadata_path = meta_path or existing.metadata_path
        existing.content_hash = cp.content_hash or existing.content_hash
        existing.crawled_at = cp.crawled_at
        existing.status = cp.status
        existing.error_message = cp.error_message
        existing.updated_at = now
        db.flush()
        return existing

    page = SourcePage(
        id=uuid.UUID(cp.page_id),
        tenant_id=source.tenant_id,
        source_id=source.id,
        page_url=cp.requested_url,
        final_url=cp.final_url,
        title=cp.title,
        storage_path=md_path,
        metadata_path=meta_path,
        content_hash=cp.content_hash,
        crawled_at=cp.crawled_at,
        status=cp.status,
        error_message=cp.error_message,
    )
    db.add(page)
    db.flush()
    return page
