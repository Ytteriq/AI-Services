"""app/routes/websites.py – Website URL submission, crawling status, and page management."""

from __future__ import annotations

import json
import logging
import uuid
from typing import List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db, get_session_factory
from app.dependencies import get_current_tenant, get_current_user
from app.models.data_source import DataSource, SourceStatus, SourceType
from app.models.ingestion_job import IngestionJob, JobStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.source_page import PageStatus, SourcePage
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.website import (
    SourcePageListResponse,
    SourcePageSummary,
    WebsiteCrawlStatusResponse,
    WebsiteSubmitRequest,
    WebsiteSubmitResponse,
)
from app.security.authorization import get_authorized_knowledge_base
from app.security.sql_safety import build_safe_multi_column_search, validate_and_build_order_by
from app.security.url_validation import URLValidationError, validate_url
from app.services.job_service import create_job
from app.services.local_storage import create_source_directory, save_json_metadata
from app.services.source_service import SourceNotFoundError, create_website_source, get_source

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websites"])

ALLOWED_PAGE_SORT_COLUMNS = {
    "created_at": SourcePage.created_at,
    "page_url": SourcePage.page_url,
    "url": SourcePage.page_url,
    "title": SourcePage.title,
    "status": SourcePage.status,
    "crawled_at": SourcePage.crawled_at,
}


def _run_worker_job():
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        from app.workers.ingestion_worker import process_one_job
        process_one_job(db)
    except Exception as exc:
        logger.exception("Background execution of website job failed: %s", exc)
    finally:
        try:
            db.close()
        except Exception:
            pass


@router.post(
    "/knowledge-bases/{kb_id}/websites",
    response_model=WebsiteSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a website URL for crawling and ingestion",
)
def submit_website(
    kb_id: uuid.UUID,
    payload: WebsiteSubmitRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Validate a website URL with SSRF protection, create a DataSource and IngestionJob,
    and trigger the crawler and vector indexing pipeline in the background.
    """
    kb: KnowledgeBase = get_authorized_knowledge_base(db, current_user, kb_id)

    # 1. SSRF URL validation
    try:
        validated_url = validate_url(payload.url)
    except URLValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid or unsafe URL: {exc}",
        )

    # Derive clean domain label for display
    domain = urlparse(validated_url).netloc or "Website"

    # 2. Check if this website source already exists in this KB
    existing_source = (
        db.query(DataSource)
        .filter(
            DataSource.tenant_id == current_tenant.id,
            DataSource.knowledge_base_id == kb.id,
            DataSource.source_url == validated_url,
            DataSource.status != SourceStatus.DELETING.value,
        )
        .first()
    )

    if existing_source:
        source = existing_source
        source.status = SourceStatus.PENDING.value
        source.error_message = None
        source.original_filename = domain
    else:
        source = create_website_source(
            db,
            tenant_id=current_tenant.id,
            knowledge_base=kb,
            source_url=validated_url,
        )
        source.original_filename = domain

    # 3. Initialize storage directory
    try:
        create_source_directory(str(current_tenant.id), str(source.id))
    except Exception as exc:
        logger.warning("Could not create storage directory for source %s: %s", source.id, exc)

    # 4. Save crawl options with strictly enforced backend limits (max 7 pages, max depth 2)
    enforced_max_pages = min(max(int(payload.max_pages if payload.max_pages is not None else 7), 1), 7)
    enforced_max_depth = min(max(int(payload.max_depth if payload.max_depth is not None else 2), 0), 2)
    crawl_config = {
        "url": validated_url,
        "crawl_entire_website": payload.crawl_entire_website,
        "max_pages": enforced_max_pages,
        "max_depth": enforced_max_depth,
        "include_subpages": payload.include_subpages,
        "respect_robots_txt": payload.respect_robots_txt,
    }
    try:
        save_json_metadata(
            tenant_id=str(current_tenant.id),
            source_id=str(source.id),
            metadata=crawl_config,
            filename="crawl_config.json",
        )
    except Exception as exc:
        logger.warning("Could not write crawl config file: %s", exc)

    # 5. Create IngestionJob in queued state
    job = create_job(db, tenant_id=current_tenant.id, source_id=source.id)
    db.commit()

    # 6. Trigger background execution
    background_tasks.add_task(_run_worker_job)

    logger.info(
        "Website queued: source=%s job=%s tenant=%s url=%s (max_pages=%d)",
        source.id,
        job.id,
        current_tenant.id,
        validated_url,
        payload.max_pages,
    )

    return WebsiteSubmitResponse(
        source_id=source.id,
        job_id=job.id,
        status="queued",
        message="Website ingestion queued successfully.",
    )


@router.get(
    "/sources/{source_id}/crawl-status",
    response_model=WebsiteCrawlStatusResponse,
    summary="Get live website crawl and ingestion status",
)
@router.get(
    "/knowledge-bases/{kb_id}/websites/{source_id}/status",
    response_model=WebsiteCrawlStatusResponse,
    include_in_schema=False,
)
def get_website_crawl_status(
    source_id: uuid.UUID,
    kb_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Inspect the progress of a website crawl job, discovered pages, success/fail counts,
    and individual page details.
    """
    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website source not found.")

    if source.source_type != SourceType.WEBSITE.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source is not a website.")

    # Fetch latest job
    latest_job = (
        db.query(IngestionJob)
        .filter(IngestionJob.source_id == source.id)
        .order_by(IngestionJob.created_at.desc())
        .first()
    )

    # Fetch pages scoped to source and tenant
    pages = (
        db.query(SourcePage)
        .filter(
            SourcePage.source_id == source.id,
            SourcePage.tenant_id == current_tenant.id,
        )
        .order_by(SourcePage.created_at.asc())
        .all()
    )

    pages_discovered = len(pages)
    pages_completed = sum(1 for p in pages if p.status == "completed")
    pages_failed = sum(1 for p in pages if p.status == "failed")
    pages_skipped = sum(1 for p in pages if p.status == "skipped")

    return WebsiteCrawlStatusResponse(
        source_id=source.id,
        knowledge_base_id=source.knowledge_base_id,
        source_url=source.source_url or "",
        status=source.status,
        job_id=latest_job.id if latest_job else None,
        job_status=latest_job.status if latest_job else None,
        pages_discovered=pages_discovered,
        pages_completed=pages_completed,
        pages_failed=pages_failed,
        pages_skipped=pages_skipped,
        error_message=source.error_message or (latest_job.error_message if latest_job else None),
        created_at=source.created_at,
        updated_at=source.updated_at,
        pages=[SourcePageSummary.model_validate(p) for p in pages],
    )


@router.get(
    "/sources/{source_id}/pages",
    response_model=SourcePageListResponse,
    summary="List all discovered pages for a website source",
)
def list_website_pages(
    source_id: uuid.UUID,
    search: Optional[str] = Query(default=None, description="Search pages by URL or title"),
    status_filter: Optional[str] = Query(default=None, alias="status", description="Filter by page status"),
    sort_by: str = Query(default="created_at", description="Sort column (allowlisted)"),
    order: str = Query(default="asc", description="Sort direction (asc/desc)"),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    List all individual crawled pages belonging to the specified website source.
    Enforces strict tenant scoping, parameterized search escaping, and allowlist sorting.
    """
    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website source not found.")

    query = (
        db.query(SourcePage)
        .filter(
            SourcePage.source_id == source.id,
            SourcePage.tenant_id == current_tenant.id,
        )
    )

    if search:
        search_filter = build_safe_multi_column_search(
            [SourcePage.page_url, SourcePage.title],
            search,
        )
        if search_filter is not None:
            query = query.filter(search_filter)

    if status_filter:
        query = query.filter(SourcePage.status == status_filter.strip().lower())

    order_clause = validate_and_build_order_by(
        sort_by=sort_by,
        order=order,
        allowed_columns=ALLOWED_PAGE_SORT_COLUMNS,
        default_column_key="created_at",
        default_order="asc",
    )
    pages = query.order_by(order_clause).all()

    return SourcePageListResponse(
        items=[SourcePageSummary.model_validate(p) for p in pages],
        total=len(pages),
    )


@router.delete(
    "/sources/{source_id}/pages/{page_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a single page from a website source",
)
def delete_website_page(
    source_id: uuid.UUID,
    page_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Delete an individual page from a website source and remove its vectors from Qdrant.
    """
    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website source not found.")

    page = (
        db.query(SourcePage)
        .filter(
            SourcePage.id == page_id,
            SourcePage.source_id == source.id,
            SourcePage.tenant_id == current_tenant.id,
        )
        .first()
    )

    if not page:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found.")

    # Remove points from Qdrant matching this page's URL
    from app.config import get_settings
    settings = get_settings()
    if settings.is_qdrant_configured:
        try:
            from app.services.vector_store.qdrant_writer import get_qdrant_client
            from qdrant_client import models as qmodels
            client = get_qdrant_client()
            client.delete(
                collection_name=settings.QDRANT_COLLECTION,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="tenant_id",
                                match=qmodels.MatchValue(value=str(current_tenant.id)),
                            ),
                            qmodels.FieldCondition(
                                key="source_id",
                                match=qmodels.MatchValue(value=str(source.id)),
                            ),
                            qmodels.FieldCondition(
                                key="source_url",
                                match=qmodels.MatchValue(value=page.page_url),
                            ),
                        ]
                    )
                ),
            )
        except Exception as exc:
            logger.warning("Failed to delete Qdrant points for page %s: %s", page_id, exc)

    db.delete(page)
    db.commit()
    logger.info("Deleted website page %s from source %s", page_id, source_id)


@router.post(
    "/sources/{source_id}/refresh",
    response_model=WebsiteSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Rescrape and refresh an existing website source",
)
def refresh_website(
    source_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Trigger a fresh re-crawl of an existing website source, updating changed pages
    and vector embeddings without creating duplicate sources.
    """
    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website source not found.")

    if source.source_type != SourceType.WEBSITE.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source is not a website.")

    if not source.source_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Website has no target URL.")

    # Avoid duplicate concurrent jobs
    active_job = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.source_id == source.id,
            IngestionJob.status.in_([JobStatus.QUEUED.value, JobStatus.PROCESSING.value]),
        )
        .first()
    )
    if active_job:
        return WebsiteSubmitResponse(
            source_id=source.id,
            job_id=active_job.id,
            status="processing",
            message="A crawl job is already currently running or queued for this website.",
        )

    # Clean prior Qdrant points so re-crawl is pristine
    from app.config import get_settings
    settings = get_settings()
    if settings.is_qdrant_configured:
        try:
            from app.services.vector_store.qdrant_writer import delete_source_points
            delete_source_points(tenant_id=current_tenant.id, source_id=source.id)
        except Exception as exc:
            logger.warning("Could not clear prior Qdrant points for source %s: %s", source.id, exc)

    source.status = SourceStatus.PENDING.value
    source.error_message = None
    job = create_job(db, tenant_id=current_tenant.id, source_id=source.id)
    db.commit()

    background_tasks.add_task(_run_worker_job)

    return WebsiteSubmitResponse(
        source_id=source.id,
        job_id=job.id,
        status="queued",
        message="Website refresh crawl queued successfully.",
    )
