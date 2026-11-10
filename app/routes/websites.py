"""app/routes/websites.py – Website URL submission for ingestion."""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db, get_session_factory
from app.dependencies import get_current_tenant, get_current_user
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.website import WebsiteSubmitRequest, WebsiteSubmitResponse
from app.security.authorization import get_authorized_knowledge_base
from app.security.url_validation import URLValidationError, validate_url
from app.services.job_service import create_job
from app.services.local_storage import create_source_directory
from app.services.source_service import create_website_source

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websites"])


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
    summary="Submit a website URL for ingestion",
)
def submit_website(
    kb_id,
    payload: WebsiteSubmitRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Validate a website URL, create a source and ingestion job, and queue it.
    The crawling and vector indexing runs immediately in the background.
    """
    import uuid as _uuid
    kb_id = _uuid.UUID(str(kb_id))

    # Verify KB ownership
    kb: KnowledgeBase = get_authorized_knowledge_base(db, current_user, kb_id)

    # SSRF validation
    try:
        validated_url = validate_url(payload.url)
    except URLValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid URL: {exc}",
        )

    # Create source record
    source = create_website_source(
        db,
        tenant_id=current_tenant.id,
        knowledge_base=kb,
        source_url=validated_url,
    )

    # Initialise storage directory
    try:
        create_source_directory(str(current_tenant.id), str(source.id))
    except Exception as exc:
        logger.warning("Could not create storage directory for source %s: %s", source.id, exc)

    # Create job
    job = create_job(db, tenant_id=current_tenant.id, source_id=source.id)
    db.commit()

    # Trigger background worker task
    background_tasks.add_task(_run_worker_job)

    logger.info(
        "Website queued: source=%s job=%s tenant=%s url=%s",
        source.id,
        job.id,
        current_tenant.id,
        validated_url,
    )

    return WebsiteSubmitResponse(
        source_id=source.id,
        job_id=job.id,
        status="queued",
        message="Website ingestion queued successfully.",
    )
