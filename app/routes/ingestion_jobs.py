"""app/routes/ingestion_jobs.py – Job status and listing endpoints."""

from __future__ import annotations

import uuid
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_tenant, get_current_user
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.ingestion import JobStatusResponse
from app.services.job_service import get_job

logger = logging.getLogger(__name__)
router = APIRouter(tags=["ingestion-jobs"])


@router.get(
    "/ingestion-jobs/{job_id}",
    response_model=JobStatusResponse,
    summary="Get ingestion job status",
)
def get_job_status(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """
    Return the current status of an ingestion job.
    Verifies the job belongs to the authenticated tenant.
    """
    job = get_job(db, job_id, current_tenant.id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion job not found.",
        )
    return JobStatusResponse.from_model(job)
