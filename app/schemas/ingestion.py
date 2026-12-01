"""app/schemas/ingestion.py – Pydantic schemas for ingestion job status endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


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


class AuthUserInfo(BaseModel):
    id: str
    email: str


class AuthTenantInfo(BaseModel):
    id: str
    name: str
    slug: Optional[str] = None
    status: str
    is_owner: bool
    owner_id: Optional[str] = None


class AuthSessionResponse(BaseModel):
    user: AuthUserInfo
    tenant: Optional[AuthTenantInfo] = None
    csrf_token: Optional[str] = None


class CsrfTokenResponse(BaseModel):
    csrf_token: str


class LogoutResponse(BaseModel):
    detail: str


class TenantCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: Optional[str] = None


class TenantUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class TransferOwnershipRequest(BaseModel):
    new_owner_id: Optional[uuid.UUID] = None
    new_owner_email: Optional[str] = None


class WorkspaceMemberInviteRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)


class WorkspaceMemberResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    is_owner: bool
    joined_at: datetime


class WorkspaceMembersListResponse(BaseModel):
    items: List[WorkspaceMemberResponse]
    total: int
    owner_id: Optional[uuid.UUID] = None
