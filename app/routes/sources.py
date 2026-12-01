"""app/routes/sources.py – Source listing, detail, and deletion endpoints."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from typing import Optional

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.source import SourceListResponse, SourceResponse
from app.security.authorization import get_authorized_knowledge_base
from app.services.local_storage import StorageError, delete_source_directory
from app.services.source_service import (
    SourceNotFoundError,
    finalize_source_deletion,
    get_source,
    list_sources,
    delete_source,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["sources"])


@router.get(
    "/sources",
    response_model=SourceListResponse,
    summary="List all sources for the current tenant",
)
def list_all_tenant_sources(
    kb_id: Optional[uuid.UUID] = Query(default=None),
    search: Optional[str] = Query(default=None, description="Search by filename or source URL"),
    source_type: Optional[str] = Query(default=None, description="Filter by document or website"),
    sort_by: str = Query(default="created_at", description="Sort column (allowlisted)"),
    order: str = Query(default="desc", description="Sort direction (asc/desc)"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """List all sources across knowledge bases for the authenticated tenant."""
    sources = list_sources(
        db=db,
        tenant_id=current_tenant.id,
        knowledge_base_id=kb_id,
        search=search,
        source_type=source_type,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    return SourceListResponse(
        items=[SourceResponse.from_model(s) for s in sources],
        total=len(sources),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/knowledge-bases/{kb_id}/sources",
    response_model=SourceListResponse,
    summary="List sources in a knowledge base",
)
def list_knowledge_base_sources(
    kb_id: uuid.UUID,
    search: Optional[str] = Query(default=None, description="Search by filename or source URL"),
    source_type: Optional[str] = Query(default=None, description="Filter by document or website"),
    sort_by: str = Query(default="created_at", description="Sort column (allowlisted)"),
    order: str = Query(default="desc", description="Sort direction (asc/desc)"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """List all sources for a knowledge base (tenant-scoped)."""
    get_authorized_knowledge_base(db, current_user, kb_id)
    sources = list_sources(
        db=db,
        tenant_id=current_tenant.id,
        knowledge_base_id=kb_id,
        search=search,
        source_type=source_type,
        sort_by=sort_by,
        order=order,
        limit=limit,
        offset=offset,
    )
    return SourceListResponse(
        items=[SourceResponse.from_model(s) for s in sources],
        total=len(sources),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/sources/{source_id}",
    response_model=SourceResponse,
    summary="Get source metadata",
)
def get_source_detail(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Get metadata for a specific source (tenant-scoped – no filesystem paths exposed)."""
    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    return SourceResponse.from_model(source)


@router.delete(
    "/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a source",
)
def delete_source_endpoint(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Delete a source: cancels pending jobs, marks it DELETING, removes files from R2 and local disk,
    then removes the database records.
    """
    from app.config import get_settings
    settings = get_settings()

    try:
        source = delete_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")

    db.commit()

    # 1. Delete objects in Cloudflare R2 if enabled or if keys are in R2 format
    if settings.R2_ENABLED or (source.storage_path and source.storage_path.startswith("tenants/")):
        try:
            from app.services import r2_storage
            from app.services.storage_keys import get_source_prefix, assert_key_belongs_to_tenant
            prefix = get_source_prefix(current_tenant.id, source_id)
            assert_key_belongs_to_tenant(prefix, current_tenant.id)
            r2_storage.delete_prefix(prefix)
        except Exception as exc:
            logger.warning("R2 deletion partially failed for source %s: %s", source_id, exc)

    # 2. Delete local files AFTER DB is committed to DELETING state.
    try:
        delete_source_directory(str(current_tenant.id), str(source_id))
    except StorageError as exc:
        logger.warning("Filesystem deletion partially failed for source %s: %s", source_id, exc)

    # 3. Delete points from Qdrant Cloud (scoped strictly to current_tenant.id and source_id)
    if settings.is_qdrant_configured is True:
        try:
            from app.services.vector_store.qdrant_writer import delete_source_points
            delete_source_points(current_tenant.id, source_id)
        except Exception as exc:
            logger.warning("Qdrant point deletion failed for source %s: %s", source_id, exc)

    # 3. Finalize DB deletion
    finalize_source_deletion(db, source_id, current_tenant.id)
    db.commit()

    logger.info("Source %s deleted by user %s (tenant=%s)", source_id, current_user.id, current_tenant.id)


@router.get(
    "/sources/{source_id}/download",
    summary="Download original source file",
)
def download_source_file(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Authorized endpoint to download the original document file.
    Enforces strict tenant isolation and streams from Cloudflare R2 or local filesystem.
    """
    from fastapi.responses import Response, StreamingResponse
    from app.config import get_settings
    from app.services.document_parser import detect_content_type
    settings = get_settings()

    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")

    if not source.storage_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No stored file found for this source.")

    filename = source.original_filename or f"source_{source.id}"

    # Cloudflare R2 download
    if settings.R2_ENABLED or source.storage_path.startswith("tenants/"):
        from app.services import r2_storage
        from app.services.storage_keys import assert_key_belongs_to_tenant
        try:
            assert_key_belongs_to_tenant(source.storage_path, current_tenant.id)
            stream = r2_storage.download_stream(source.storage_path)
            return StreamingResponse(
                stream,
                media_type="application/octet-stream",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        except Exception as exc:
            logger.error("Failed to stream file from R2 for source %s: %s", source_id, exc)
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve file from storage.")

    # Local filesystem fallback
    try:
        from app.services.local_storage import read_authorized_file
        data = read_authorized_file(current_tenant.id, source.storage_path)
        return Response(
            content=data,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        logger.error("Failed to read local file for source %s: %s", source_id, exc)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File could not be found.")


@router.get(
    "/sources/{source_id}/extracted",
    summary="Download extracted markdown content",
)
def download_extracted_content(
    source_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Authorized endpoint to retrieve the extracted Markdown content for a source.
    Enforces strict tenant isolation and loads from Cloudflare R2 or local filesystem.
    """
    from fastapi.responses import Response
    from app.config import get_settings
    settings = get_settings()

    try:
        source = get_source(db, source_id, current_tenant.id)
    except SourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")

    if not source.extracted_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extracted content not found or not yet processed.")

    # Cloudflare R2 download
    if settings.R2_ENABLED or source.extracted_path.startswith("tenants/"):
        from app.services import r2_storage
        from app.services.storage_keys import assert_key_belongs_to_tenant
        try:
            assert_key_belongs_to_tenant(source.extracted_path, current_tenant.id)
            text_content = r2_storage.download_text(source.extracted_path)
            return Response(
                content=text_content,
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'inline; filename="extracted_{source.id}.md"'},
            )
        except Exception as exc:
            logger.error("Failed to read extracted content from R2 for source %s: %s", source_id, exc)
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve extracted content.")

    # Local filesystem fallback
    try:
        from app.services.local_storage import read_authorized_file
        data = read_authorized_file(current_tenant.id, source.extracted_path)
        return Response(
            content=data.decode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'inline; filename="extracted_{source.id}.md"'},
        )
    except Exception as exc:
        logger.error("Failed to read local extracted content for source %s: %s", source_id, exc)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extracted content could not be found.")
