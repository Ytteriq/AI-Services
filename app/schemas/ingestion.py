"""app/schemas/ingestion.py – Pydantic schemas for ingestion job status endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class JobStatusResponse(BaseModel):
    job_id: uuid.UUID
    source_id: uuid.UUID
    tenant_id: uuid.UUID
    status: str
    attempts: int
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}

    @classmethod
    def from_model(cls, job) -> "JobStatusResponse":
        return cls(
            job_id=job.id,
            source_id=job.source_id,
            tenant_id=job.tenant_id,
            status=job.status,
            attempts=job.attempts,
            error_message=job.error_message,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
        )


# Auth schemas (for login/register endpoints)
class UserRegisterRequest(BaseModel):
    email: str
    password: str


class UserLoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TenantCreateRequest(BaseModel):
    name: str
    slug: Optional[str] = None
