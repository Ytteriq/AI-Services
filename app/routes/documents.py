"""app/routes/documents.py – Document file upload endpoint."""

from __future__ import annotations

import io
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, get_session_factory
from app.dependencies import get_current_tenant, get_current_user
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.document import DocumentUploadResponse
from app.security.authorization import get_authorized_knowledge_base
from app.services.document_parser import SUPPORTED_EXTENSIONS, detect_content_type
from app.services.job_service import create_job
from app.services.local_storage import (
    StorageError,
    calculate_sha256,
    create_source_directory,
    save_uploaded_file,
)
from app.services.source_service import create_document_source

logger = logging.getLogger(__name__)
router = APIRouter(tags=["documents"])

_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}


def _run_worker_job():
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        from app.workers.ingestion_worker import process_one_job
        process_one_job(db)
    except Exception as exc:
        logger.exception("Background execution of document job failed: %s", exc)
    finally:
        try:
            db.close()
        except Exception:
            pass


@router.post(
    "/knowledge-bases/{kb_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a document for ingestion",
)
async def upload_document(
    kb_id: uuid.UUID,
    file: UploadFile = File(..., description="Document to upload (PDF, DOCX, TXT, or MD)"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Upload a supported document file. The file is saved, then extraction runs
    in the background worker. Returns 202 with source_id and job_id.
    """
    settings = get_settings()

    # Verify KB ownership
    kb: KnowledgeBase = get_authorized_knowledge_base(db, current_user, kb_id)

    # Validate filename and extension
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"File type '{ext}' is not supported. "
                f"Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}"
            ),
        )

    # Read up to max_size + 1 byte to detect oversized files without loading everything
    max_bytes = settings.max_upload_size_bytes
    chunk = await file.read(max_bytes + 1)
    if len(chunk) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    if len(chunk) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    # Validate actual content (magic bytes)
    try:
        detected_mime = detect_content_type(chunk[:16], filename)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Could not determine file type from content.",
        )

    content_hash = calculate_sha256(chunk)

    # Assign a server-generated source ID
    source_id = uuid.uuid4()
    file_size = len(chunk)

    # Store file using R2 if enabled, or local filesystem fallback
    if settings.R2_ENABLED:
        from app.services import r2_storage
        from app.services.storage_keys import get_original_document_key

        storage_path = get_original_document_key(current_tenant.id, source_id, ext.lstrip("."))
        try:
            r2_storage.upload_bytes(
                key=storage_path,
                data=chunk,
                content_type=detected_mime,
                metadata={"original_filename": filename, "content_hash": content_hash},
            )
        except Exception as exc:
            logger.error("Failed to upload document to R2 for source %s: %s", source_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to store document in cloud storage. Please try again.",
            )
    else:
        # Create storage directory on local filesystem
        try:
            create_source_directory(str(current_tenant.id), str(source_id))
        except StorageError as exc:
            logger.error("Storage setup failed for source %s: %s", source_id, exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Storage setup failed. Please try again.",
            )

        # Save original file atomically to local filesystem
        file_obj = io.BytesIO(chunk)
        try:
            storage_path, _, file_size = save_uploaded_file(
                str(current_tenant.id),
                str(source_id),
                file_obj,
                ext.lstrip("."),
                max_size_bytes=max_bytes,
            )
        except StorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to save uploaded file: {exc}",
            )

    # Create source record with server-generated source_id
    from app.models.data_source import DataSource, SourceType, SourceStatus
    source = DataSource(
        id=source_id,
        tenant_id=current_tenant.id,
        knowledge_base_id=kb.id,
        source_type=SourceType.DOCUMENT.value,
        original_filename=filename,
        storage_path=storage_path,
        content_hash=content_hash,
        status=SourceStatus.PENDING.value,
    )
    db.add(source)
    db.flush()

    # Create ingestion job
    job = create_job(db, tenant_id=current_tenant.id, source_id=source.id)
    db.commit()

    # Trigger background worker task
    background_tasks.add_task(_run_worker_job)

    logger.info(
        "Document queued: source=%s job=%s tenant=%s filename=%s size=%d",
        source.id,
        job.id,
        current_tenant.id,
        filename,
        file_size,
    )

    return DocumentUploadResponse(
        source_id=source.id,
        job_id=job.id,
        status="queued",
        filename=filename,
    )
